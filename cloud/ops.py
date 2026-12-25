"""Operations orchestrator and control centre (Phase 8). Supervises the existing workflows; does not duplicate them.

  python cloud/ops.py run [--job NAME]     run due jobs, check the workflows, alert, rebuild the control centre
  python cloud/ops.py build                only rebuild ops/control_center.html
  python cloud/ops.py dry-daily            render and check today's Shorts, submit and post nothing
  python cloud/ops.py pause | resume       global kill switch (also stops cloud posting)
  python cloud/ops.py disable NAME | enable NAME
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "bot"), str(ROOT / "music")]
import analytics  # noqa: E402
import contentdb  # noqa: E402
import publisher as P  # noqa: E402
import safety  # noqa: E402

CFG = P.load(ROOT / "config" / "ops.json", {})
OVER = ROOT / "config" / "overrides.json"
STATE = ROOT / "db" / "ops_state.json"
LOG = ROOT / "db" / "ops_log.jsonl"
HTML = ROOT / "ops" / "control_center.html"
QC_REJECTS = ROOT / "db" / "autoqc_rejects.json"  # clips whose render failed automatic QC: never picked again
UTC = dt.timezone.utc
REPO = os.environ.get("GITHUB_REPOSITORY", "salahemd19/gta6-bot")


def now():
    return dt.datetime.now(UTC)


def log(job, result, detail=""):
    P.append(LOG, {"at": now().isoformat(timespec="seconds"), "job": job, "result": result, "detail": str(detail)[:300]})
    print(f"[{job}] {result} {detail}")


def gh(*args):
    r = subprocess.run(["gh", *args, "--repo", REPO], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-200:])
    return r.stdout


# ------------------------------------------------------------------ jobs
def job_approvals():
    import post_next
    items = P.load(P.MANIFEST, [])
    if not os.environ.get("GH_TOKEN"):
        return "skipped: no GitHub token here"
    changed = post_next.sync_approvals(items)
    if changed:
        P.save(P.MANIFEST, items)
    return "owner decisions applied" if changed else "no new decision"


def candidates():
    """Reviewed footage and what stands between it and production."""
    import factory
    import intelligence
    import raw
    db = contentdb.load()
    by, used, out = factory.index(db), factory.used_sources(), []
    rejects = P.load(QC_REJECTS, {})
    for cid, rv in intelligence.reviews().items():
        r = by.get(cid)
        if r and rv.get("verdict") == "keep":
            why = factory.blockers(r, rv, used)
            level, risks = safety.clip(rv)
            if level == safety.HIGH:  # new videos are built from lower-risk footage only
                why = why + [f"risque TikTok élevé: {', '.join(risks)}"]
            if raw.active():  # owner's reference style: only clean clips (no facecam or overlay, no streamer voice)
                why = why + raw.blockers(rv)
            if cid in rejects:
                why = why + [f"failed automatic QC in {rejects[cid]['id']}: {rejects[cid]['why'][:80]}"]
            if not why and not r.get("media_url") and not (ROOT.parent / "kickclips" / f"{r['id']}.mp4").exists():
                why = ["source file not retrievable from here"]
            out.append({"id": cid, "creator": r["creator"], "category": r.get("category"), "what": rv.get("action_en") or rv.get("action_fr"),
                        "blockers": why, "strength": rv.get("strength", 5)})
    return out


def made_today():
    """Raw and narrated videos created today (Paris day) that were not rejected or retired."""
    day = now().astimezone(P.tz()).date()
    return sum(1 for i in P.load(P.MANIFEST, []) if i.get("type") in ("raw", "narrated") and (t := P.when(i.get("created")))
               and t.astimezone(P.tz()).date() == day
               and not all(str(i[p]).startswith(("rejected", "retired", "deleted")) for p in P.PLATFORMS if i.get(p)))


def reject_clip(cid, meta_id, why):
    rows = P.load(QC_REJECTS, {})
    rows[cid] = {"at": now().isoformat(timespec="seconds"), "id": meta_id, "why": why}
    P.save(QC_REJECTS, rows)


def failed_checks(meta):
    return "; ".join(sorted({f"{k}: {c['detail']}" for e in meta["exports"].values() for k, c in e["checks"].items()
                             if c["result"] == "fail" and k != "tiktok_safety"}))


def job_daily(dry=False):
    """Owner, 23 Dec 2026: every day the cloud makes production.daily_videos Shorts with no approval, then plans them.
    dry: render and run every check, submit nothing, record nothing, plan nothing (python cloud/ops.py dry-daily)."""
    conf = P.cfg()["production"]
    want = int(conf.get("daily_videos", 7)) - (0 if dry else made_today())
    produced = job_produce(limit=max(0, want), keep_going=True, dry=dry) if want > 0 else f"already {made_today()} made today"
    return produced if dry else f"{produced} | {job_calendar()}"


def job_produce(limit=None, keep_going=False, dry=False):
    """Make up to `limit` videos (default production.max_videos_per_run). keep_going (the daily job): a clip that fails
    automatic QC is recorded and skipped, the next one is tried, and a pillar may give several videos in one run."""
    conf = P.cfg()["production"]
    if not conf["enabled"]:
        return "production disabled"
    import factory
    ready = [c for c in candidates() if not c["blockers"]]
    made, skipped = [], []
    limit = conf["max_videos_per_run"] if limit is None else limit
    # the owner's pillar mix: every video comes from ONE pillar, and the pillar used least in the videos made so far
    # (posted, queued or just produced) goes first, so no pillar takes over the channel
    seen, waiting = {}, {}
    for i in P.load(P.MANIFEST, []):  # only videos that went out or are waiting: rejected/retired ones do not count
        st = [str(i[p]) for p in P.PLATFORMS if i.get(p)]
        if all(x.startswith(("rejected", "retired", "deleted")) for x in st):
            continue
        # owner, 7 Dec: the pillar count restarts with the raw style; older formats no longer pause or balance anything
        if conf.get("format") == "raw" and i.get("type") != "raw":
            continue
        cat = i.get("category") or i.get("type")
        seen[cat] = seen.get(cat, 0) + 1
        if not any(x.startswith("posted") for x in st):  # made but not out yet (awaiting approval, scheduled, ...)
            waiting[cat] = waiting.get(cat, 0) + 1
    # the owner's rule: all six pillars rotate. A pillar already ahead of the least-used one by more than max_pillar_lead
    # videos is paused (nothing is produced from it) until the others catch up, even when its footage is the only footage ready.
    six = ["RACING & VEHICLES", "MAP & SECRET DISCOVERIES", "VIRAL MOMENTS & CHAOS", "CHALLENGES & EXPERIMENTS",
           "LEONIDA LIFE & DETAILS", "CHEATS, TIPS & MONEY"]
    # a pillar with no ready footage cannot catch up: with automatic approval it no longer freezes the others
    have = {c["category"] for c in ready} if factory.auto_approval() else set(six)
    floor = min((seen.get(k, 0) for k in six if k in have), default=0)
    lead = conf.get("max_pillar_lead", 2)
    paused = {k for k in six if seen.get(k, 0) - floor > lead and k in have}
    # owner, 6 Dec: at most one unposted video per pillar, so one pillar never stacks up in the approval queue
    paused |= {k for k in six if waiting.get(k, 0) >= conf.get("max_waiting_per_pillar", 1)}
    tries = 0
    # the daily job: about 2 in 3 clips fail automatic QC (game or streamer text cut by the 9:16 crop, cinema bars),
    # so it may try up to 5 clips per video (24 Dec dry run: 5 made in 17 tries, 51 ready clips left)
    cap = limit * 5 + 3 if keep_going else limit * 2 + 3
    while len(made) < limit and tries < cap:
        tries += 1
        best = None
        for cat in sorted({c["category"] for c in ready if c["category"] not in paused}, key=lambda k: (seen.get(k, 0), k or "")):
            pick, creators = [], set()
            need = 1 if conf.get("format") in ("single", "raw") else conf["min_clips"]
            for c in sorted((c for c in ready if c["category"] == cat), key=lambda c: -c["strength"]):
                if len(pick) < need and c["creator"] not in creators:
                    pick.append(c)
                    creators.add(c["creator"])
            if len(pick) >= need:
                best = (cat, pick)
                break
        if not best:
            break
        pick = best[1]
        seen[best[0]] = seen.get(best[0], 0) + 1
        if not keep_going:
            paused.add(best[0])  # never two from the same pillar in one run (the daily job alternates by least used)
        media = ROOT.parent / "kickclips"
        # owner, 5 Dec: no more "Top 3" rankings. One strong moment per video, from one pillar.
        if conf.get("format") == "raw":  # owner, 7 Dec: raw gameplay in the style of their reference Short
            import raw
            try:
                meta = raw.produce(pick[0]["id"])
            except SystemExit as e:  # source not retrievable this time: skip it for this run only
                if not keep_going:
                    raise
                skipped.append(f"{pick[0]['id']} ({str(e)[:60]})")
                ready = [c for c in ready if c not in pick]
                seen[best[0]] -= 1
                continue
        else:
            ordered = pick if conf.get("format") == "single" else factory.countdown(pick)
            meta = factory.produce([c["id"] for c in ordered], media=str(media) if media.exists() else None)
        missing = [p for p, e in meta["exports"].items() if not e["music"].get("id")]
        if not meta["publishable"] or missing:
            why = failed_checks(meta) or f"no library music for {missing}"
            if not keep_going:
                raise RuntimeError(f"{meta['id']} failed quality control: {why}")
            if not dry:
                reject_clip(pick[0]["id"], meta["id"], why)
            skipped.append(f"{pick[0]['id']} ({why[:60]})")
            ready = [c for c in ready if c not in pick]
            seen[best[0]] -= 1
            paused.discard(best[0])
            continue
        if not dry:
            factory.submit(meta)
        made.append(meta["id"])
        ready = [c for c in ready if c not in pick]
    if made or skipped:
        return f"produced {', '.join(made) or 'nothing'}" + (f"; failed automatic QC: {', '.join(skipped)}" if skipped else "")
    free = sorted({c["category"] for c in ready} - paused)
    return (f"nothing to make: pillars with an unposted video or too far ahead are paused ({', '.join(sorted(paused))}); "
            f"approved footage only for {', '.join(free) or 'paused pillars'}")


def job_calendar():
    cal = P.plan()
    return " | ".join(f"{p} {c['filled_today']}/{c['cap']} today" for p, c in cal["platforms"].items())


def job_analytics_collect():
    if not os.environ.get("YT_REFRESH_TOKEN") and not analytics.laptop_token():
        old = ROOT.parent / "stats.csv"  # on the laptop: readings logged by the older collector
        if old.exists():
            return f"{analytics.import_csv(old)} readings imported from the laptop log"
        return "skipped: YouTube credentials only exist in the cloud"
    n = analytics.collect_youtube()
    try:
        extra = analytics.collect_youtube_analytics()
    except Exception as e:  # noqa: BLE001 - retention is a bonus; never break the job
        extra = f"retention unavailable: {str(e)[:100]}"
    return f"{n} YouTube readings; {extra} (TikTok needs a CSV import)"


def job_analytics_report():
    s = analytics.report()
    return "; ".join(f"{p}: {c['videos']} videos, {c['measured_24h']} with 24 h" for p, c in s["platforms"].items())


def job_reviews():
    import review
    return review.apply_remote()


def job_monitor():
    import monitor
    import states
    result = monitor.run() if os.environ.get("YT_REFRESH_TOKEN") or analytics.laptop_token() else {"checks": 0, "alerts": ["no YouTube access"]}
    odd = states.record(monitoring=P.lines(monitor.RESULTS))
    return f"{result['checks']} checks; alerts: {result['alerts'] or 'none'}; unexpected state changes: {len(odd)}"


def job_music_trends():
    sys.path.insert(0, str(ROOT / "music"))
    import trends
    songs = trends.collect()
    return f"{len(songs)} songs tracked"


def job_post_buffer():
    import buffer_post
    return buffer_post.run()


def job_post_youtube():
    import youtube_post
    return youtube_post.run()


def job_verify_youtube():
    if not os.environ.get("YT_REFRESH_TOKEN") and not analytics.laptop_token():
        return "skipped: no YouTube authorisation here"
    return analytics.verify_youtube()


def job_produce_hourly():
    if P.cfg().get("approval") == "auto" and P.cfg()["production"].get("daily_videos"):
        return "automatic approval: the daily job makes the videos (ops.yml daily cron)"
    return job_produce()


JOBS = {"approvals": job_approvals, "reviews": job_reviews, "calendar": job_calendar,
        "post_youtube": job_post_youtube, "post_buffer": job_post_buffer, "verify_youtube": job_verify_youtube,
        "analytics_collect": job_analytics_collect, "analytics_report": job_analytics_report,
        "music_trends": job_music_trends, "monitor": job_monitor, "produce": job_produce_hourly,
        "daily": job_daily}  # last: rendering is slow and must never hold back approvals or posting


def run_jobs(state, over, only=None):
    for name, fn in JOBS.items():
        conf, st = CFG["jobs"][name], state["jobs"].setdefault(name, {"failures": 0})
        if only and name != only:
            continue
        if conf.get("on_request") and name != only:  # the daily job runs from its own cron (JOB=daily), never hourly
            continue
        if name in over.get("disabled_jobs", []):
            st["result"] = "disabled by override"
            continue
        last = st.get("last_ok")
        if not only and last and conf["every_h"] and (now() - dt.datetime.fromisoformat(last)).total_seconds() < conf["every_h"] * 3600 - 600:
            continue
        for attempt in range(1, conf["retries"] + 1):
            try:
                result = fn()
                st.update(failures=0, last_ok=now().isoformat(timespec="seconds"), result=result, error=None)
                log(name, "ok", result)
                break
            except (Exception, SystemExit) as e:  # noqa: BLE001 - one job failing must not stop the others
                log(name, f"error (attempt {attempt}/{conf['retries']})", f"{type(e).__name__}: {e}")
                if attempt == conf["retries"]:
                    st.update(failures=st["failures"] + 1, error=str(e)[:300], result="failed")
                    traceback.print_exc()
                else:
                    time.sleep(10 * attempt)


# ------------------------------------------------------------------ monitoring, recovery, notification
def monitor(state):
    if not os.environ.get("GH_TOKEN") and subprocess.run(["gh", "auth", "status"], capture_output=True).returncode:
        return
    for w in CFG["workflows"]:
        st = state["workflows"].setdefault(w["file"], {"name": w["name"]})
        try:
            runs = json.loads(gh("run", "list", "--workflow", w["file"], "--limit", "5", "--json",
                                 "databaseId,status,conclusion,createdAt,url"))
        except Exception as e:  # noqa: BLE001
            st.update(health="unknown", detail=str(e)[:150])
            continue
        done = next((r for r in runs if r["status"] == "completed" and r["conclusion"] != "cancelled"), None)
        newest = dt.datetime.fromisoformat(runs[0]["createdAt"].replace("Z", "+00:00")) if runs else None
        age = (now() - newest).total_seconds() / 3600 if newest else None
        health = "failed" if done and done["conclusion"] != "success" else "stale" if age is None or age > w["max_age_h"] else "ok"
        st.update(health=health, age_h=round(age, 1) if age is not None else None, url=done and done["url"])
        if health == "ok":
            st.pop("recovered", None)
        elif w.get("recover") and os.environ.get("GH_TOKEN"):
            key = f"{health}:{done and done['databaseId']}"
            if st.get("recovered") != key:  # one automatic recovery per incident, then a human
                try:
                    if health == "failed":
                        gh("run", "rerun", str(done["databaseId"]), "--failed")
                    else:
                        gh("workflow", "run", w["file"])
                    st["recovered"] = key
                    log("recovery", "ok", f"{w['file']} was {health}; started again")
                except Exception as e:  # noqa: BLE001
                    log("recovery", "error", f"{w['file']}: {e}")


def alerts(state):
    out = [f"Workflow {w['name']}: {w.get('health')}" for w in state["workflows"].values() if w.get("health") in ("failed", "stale")]
    out += [f"Job {n}: {s.get('error')}" for n, s in state["jobs"].items() if s.get("failures", 0) >= CFG["alert_after_failures"]]
    items = P.load(P.MANIFEST, [])
    out += [f"Publishing failed: {i['id']} on {p}" for i in items for p in P.PLATFORMS if str(i.get(p, "")).startswith("failed:")]
    out += [f"Not confirmed public: {i} on {p}" for i, p in P.unconfirmed(items)]
    views = {}
    for r in P.lines(analytics.METRICS):
        views[(r["platform"], r["key"])] = r
    out += [f"Public for over 24 h with {r['views']:.0f} view(s): {r['key']} ({p})" for (p, _), r in views.items()
            if r["views"] <= 1 and r.get("published_at") and r.get("source") == "youtube_api"
            and 24 <= (now() - analytics.parse(r["published_at"])).total_seconds() / 3600 <= 96]
    import monitor
    out += monitor.open_alerts()
    out += [f"Upload without an answer, check before sending again: {i['id']} on {p}" for i in items for p in P.PLATFORMS
            if i.get(f"{p}_uploading")]
    ends = CFG.get("buffer_key_expires")  # Buffer keys last 30 days and only the owner can make a new one
    if ends and (dt.date.fromisoformat(ends) - now().date()).days <= 5:
        out.append(f"The Buffer key expires on {ends}: make a new one in Buffer (Settings, API) and replace BUFFER_API_KEY, "
                   "then change buffer_key_expires in config/ops.json")
    return sorted(set(out))


def notify(state, current):
    """One GitHub issue labelled ops-alert in the owner's repository; closed again when everything is healthy."""
    if not os.environ.get("GH_TOKEN") or current == state.get("alerts", []):
        return
    try:
        open_ = json.loads(gh("issue", "list", "--label", "ops-alert", "--state", "open", "--json", "number"))
        body = "\n".join(f"- {a}" for a in current)
        if current and not open_:
            gh("label", "create", "ops-alert", "--color", "B60205", "--force")
            gh("issue", "create", "--title", "Alerte opérations VICECITY INTEL", "--body", body, "--label", "ops-alert")
        elif current:
            gh("issue", "comment", str(open_[0]["number"]), "--body", body)
        elif open_:
            gh("issue", "close", str(open_[0]["number"]), "--comment", "Tout est revenu à la normale.")
        state["alerts"] = current
        import telegram_bot
        if telegram_bot.configured():
            telegram_bot.send("⚠️ Alerte opérations :\n" + body if current else "✅ Tout est revenu à la normale.")
    except Exception as e:  # noqa: BLE001
        log("notify", "error", e)


# ------------------------------------------------------------------ control centre
def collect():
    db = contentdb.load()
    items = P.load(P.MANIFEST, [])
    cal = P.load(P.CALENDAR, {"platforms": {}, "blocked": []})
    state = P.load(STATE, {"jobs": {}, "workflows": {}})
    day = (now() - dt.timedelta(hours=24)).isoformat()
    fresh = sorted((r for r in db.values() if str(r.get("discovered_at", "")) >= day), key=lambda r: -(r.get("views") or 0))
    unreviewed = sorted((r for r in db.values() if r.get("scores") and r.get("state") == "active" and not r.get("used_in")
                         and r.get("authenticity") != "verified_by_review"), key=lambda r: -r["scores"].get("total", 0))
    count = lambda key: sorted(((k, sum(1 for r in db.values() if r.get(key) == k)) for k in {r.get(key) for r in db.values()}),
                               key=lambda z: -z[1])
    local = now().astimezone(P.tz()).date()
    done_today = {p: sum(1 for i in items if P.kind(i.get(p)) in P.DONE and (t := P.when(i.get(p)))
                         and t.astimezone(P.tz()).date() == local) for p in P.PLATFORMS}
    conf = P.cfg()
    queue = lambda k: [{"id": i["id"], "platform": p, "title": i.get("title"), "status": i.get(p), "issue": i.get("issue"),
                        "slot": i.get(f"slot_{p}")} for i in items for p in P.PLATFORMS if P.kind(i.get(p)) == k]
    return {"generated": now().isoformat(timespec="minutes"), "repo": REPO, "override": P.load(OVER, {}),
            "alerts": alerts(state), "workflows": state["workflows"], "jobs": state["jobs"],
            "targets": [{"platform": p, "done": done_today[p], "cap": conf["levels"][p][conf["level"]], "target": conf["targets"][p]}
                        for p in P.PLATFORMS],
            "discoveries": {"count_24h": len(fresh), "total": len(db) + len(contentdb.archived_ids() - set(db)),
                            "top": [{"creator": r["creator"], "title": r.get("title"), "views": r.get("views"), "url": r.get("url")}
                                    for r in fresh[:12]]},
            "candidates": candidates(),
            "unreviewed": [{"id": r["content_id"], "creator": r["creator"], "score": r["scores"].get("total"), "url": r.get("url")}
                           for r in unreviewed[:12]],
            "review": queue("review"), "ready": queue("ready"), "published": queue("posted")[-20:], "planned": queue("scheduled")[-20:],
            "calendar": {p: c["days"][:2] for p, c in cal["platforms"].items()}, "blocked": cal.get("blocked", []),
            "rights": count("rights"), "authenticity": count("authenticity"),
            "failures": P.lines(P.ERRORS)[-15:] + [x for x in P.lines(LOG)[-200:] if x["result"].startswith("error")][-15:],
            "log": P.lines(LOG)[-30:], "analytics": P.load(analytics.SUMMARY, {})}


def build():
    data = json.dumps(collect(), ensure_ascii=False).replace("<", "\\u003c")
    tpl = (ROOT / "ops" / "control_template.html").read_text(encoding="utf-8")
    HTML.write_text(tpl.replace("/*DATA*/null", data), encoding="utf-8")


def run(only=None):
    over = P.load(OVER, {})
    state = P.load(STATE, {"jobs": {}, "workflows": {}})
    if over.get("paused"):
        log("ops", "paused", over.get("note", ""))
    else:
        run_jobs(state, over, only)
        monitor(state)
        notify(state, alerts(state))
    P.save(STATE, state)
    rows = P.lines(LOG)
    if len(rows) > 2000:
        LOG.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows[-1500:]), encoding="utf-8")
    build()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "build", "pause", "resume", "disable", "enable", "dry-daily"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--job", choices=list(JOBS))
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.job)
    elif a.cmd == "dry-daily":  # renders and checks today's Shorts locally; submits, posts and records nothing
        print(job_daily(dry=True))
    elif a.cmd == "build":
        build()
    else:
        o = P.load(OVER, {"paused": False, "disabled_jobs": [], "note": ""})
        if a.cmd in ("pause", "resume"):
            o["paused"] = a.cmd == "pause"
        else:
            if a.name not in JOBS:
                raise SystemExit(f"jobs: {', '.join(JOBS)}")
            off = set(o["disabled_jobs"])
            off.add(a.name) if a.cmd == "disable" else off.discard(a.name)
            o["disabled_jobs"] = sorted(off)
        P.save(OVER, o)
        print(o)


if __name__ == "__main__":
    main()
