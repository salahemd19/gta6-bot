"""TikTok and Instagram numbers from the cloud (25 Dec 2026), so nobody has to open the apps.

  python cloud/social_stats.py            show what each source gives, store nothing
TikTok: the channel's own public profile page (yt-dlp, no sign-in), read every hour. A video listed there is public, so
this also confirms the scheduled TikToks. Instagram: Buffer's post metrics, refreshed by Buffer once a day, for every
Reel on the account. Buffer's TikTok numbers are the fallback when TikTok refuses the cloud machine.
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analytics as A  # noqa: E402
import publisher as P  # noqa: E402

UTC = dt.timezone.utc
PROFILE = "https://www.tiktok.com/@vicecity_intel1"
BUFFER = P.ROOT / "db" / "buffer_metrics.json"
BUFFER_EVERY_H = 12  # Buffer counts every request and refreshes its numbers once a day
NAMES = {"views": "views", "reactions": "likes", "likes": "likes", "comments": "comments", "shares": "shares"}


def tiktok_rows(now, limit=40):
    import yt_dlp
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "playlistend": limit, "socket_timeout": 30}
    with yt_dlp.YoutubeDL(opts) as y:
        entries = [e for e in (y.extract_info(PROFILE, download=False) or {}).get("entries") or [] if e]
    rows = [{"platform": "tiktok", "key": str(e["id"]), "title": e.get("title") or e.get("description") or str(e["id"]),
             "at": now.isoformat(timespec="minutes"),
             "published_at": dt.datetime.fromtimestamp(e["timestamp"], UTC).isoformat(),
             "views": int(e["view_count"]), "likes": int(e.get("like_count") or 0),
             "comments": int(e.get("comment_count") or 0), "source": "tiktok_public"}
            for e in entries if e.get("timestamp") and e.get("view_count") is not None]
    if not rows:
        raise RuntimeError("TikTok gave no video list to this machine")
    return rows


def confirm(rows, now, platform="tiktok"):
    """Marks as posted the scheduled videos that the platform lists: by link, else by title and time."""
    done = []
    rows = [r for r in rows if r["platform"] == platform]
    listed = {r["key"]: r for r in rows}
    for i in P.load(P.MANIFEST, []):
        t, link = P.when(i.get(platform)), i.get(f"{platform}_url")
        if P.kind(i.get(platform)) != "scheduled" or not t or t > now:
            continue
        r = listed.get((link or "").rstrip("/").split("/")[-1])
        if not r and not link:
            name = A.norm(i.get("title", ""))[:60]
            r = next((x for x in rows if name and A.norm(x["title"]).startswith(name)
                      and abs((A.parse(x["published_at"]) - t).total_seconds()) < 3 * 3600), None)
        if r:
            P.mark(i["id"], platform, "posted", url=r.get("url") or link or f"{PROFILE}/video/{r['key']}", at=t.isoformat(timespec="minutes"))
            done.append(i["id"])
    return done


def buffer_rows(now):
    """The last 50 sent posts and their numbers, in one request per organisation."""
    import buffer_post as B
    rows = []
    for org in B.gql("query { account { organizations { id } } }")["account"]["organizations"]:
        data = B.gql("query { posts(first: 50, input: { organizationId: %s, filter: { status: [sent] }, "
                     "sort: [{ field: dueAt, direction: desc }] }) { edges { node { id text sentAt channelService externalLink "
                     "metrics { type value } metricsUpdatedAt } } } }" % json.dumps(org["id"]))
        for n in (e["node"] for e in data["posts"]["edges"]):
            platform, link = str(n.get("channelService")).lower(), n.get("externalLink") or ""
            if platform not in ("tiktok", "instagram") or not link.startswith("https://") or not n.get("metricsUpdatedAt"):
                continue
            got = {NAMES[m["type"]]: m["value"] for m in n.get("metrics") or [] if m["type"] in NAMES}
            if "views" in got:
                rows.append({"platform": platform, "key": link.split("?")[0].rstrip("/").split("/")[-1],
                             "title": (n.get("text") or "").split("\n")[0][:120], "at": P.when(n["metricsUpdatedAt"]).isoformat(timespec="minutes"),
                             "published_at": n.get("sentAt"), **got, "url": link, "source": "buffer"})
    return rows


def buffer_due(now):
    last = P.when(P.load(BUFFER, {}).get("at"))
    return not last or now - last > dt.timedelta(hours=BUFFER_EVERY_H)


def collect(now=None):
    """Stores the new readings. Fails (so the owner is alerted) only when TikTok could not be read at all."""
    import buffer_post as B
    now = now or dt.datetime.now(UTC)
    said, error, tiktok = [], None, False
    try:
        rows = tiktok_rows(now)
        tiktok = True
        said.append(f"TikTok: {A.store(rows)} readings, confirmed public: {confirm(rows, now) or 'none new'}")
    except Exception as e:  # noqa: BLE001 - yt-dlp raises many kinds; Buffer is tried before giving up
        error = f"TikTok profile: {str(e)[:150]}"
    if B.configured() and buffer_due(now):
        try:
            rows = buffer_rows(now)
            kept = [r for r in rows if r["platform"] == "instagram" or not tiktok]
            said.append(f"Buffer: {A.store(kept)} readings ({sum(r['platform'] == 'instagram' for r in rows)} Reels), "
                        f"Reels confirmed: {confirm(rows, now, 'instagram') or 'none new'}")
            tiktok = tiktok or any(r["platform"] == "tiktok" for r in kept)
            P.save(BUFFER, {"at": now.isoformat(timespec="seconds"), "ok": True, "tiktok_fallback": bool(error and tiktok)})
        except Exception as e:  # noqa: BLE001
            said.append(f"Buffer metrics: {str(e)[:150]}")
            P.save(BUFFER, {"at": now.isoformat(timespec="seconds"), "ok": False, "error": str(e)[:300]})
    if error and not tiktok and not P.load(BUFFER, {}).get("tiktok_fallback"):
        raise RuntimeError("; ".join([error, *said]))
    return "; ".join([*said, *([error] if error else [])])


def low_view_alerts(rows, now):
    """One line per platform: public videos that nobody is shown. TikTok and YouTube after 6 h; Instagram after 36 h,
    because Buffer's numbers are up to a day old."""
    last = {}
    for r in rows:
        if r.get("published_at") and "views" in r:
            k = (r["platform"], r["key"])
            if k not in last or r["at"] >= last[k]["at"]:
                last[k] = r
    out = []
    for p, wait in (("youtube", 6), ("tiktok", 6), ("instagram", 36)):
        stuck = [r for (q, _), r in last.items() if q == p and r["views"] <= 2
                 and wait <= (now - A.parse(r["published_at"])).total_seconds() / 3600 <= 72
                 and (A.parse(r["at"]) - A.parse(r["published_at"])).total_seconds() / 3600 >= min(wait, 6)]
        if stuck:
            names = "; ".join(f"{r['title'][:55]} ({A.parse(r['published_at']).astimezone(P.tz()):%d/%m %H:%M})"
                              for r in sorted(stuck, key=lambda r: r["published_at"]))
            out.append(f"{len(stuck)} {p} video(s) public but not shown to anyone (0 to 2 views): {names}")
    return out


if __name__ == "__main__":
    import buffer_post
    t = dt.datetime.now(UTC)
    for name, fn in (("TIKTOK", tiktok_rows), ("BUFFER", buffer_rows)):
        if name == "BUFFER" and not buffer_post.configured():
            print("BUFFER no key here")
            continue
        try:
            got = fn(t)
            print(name, len(got), "videos")
            for r in got[:12]:
                print("  ", r["platform"], r["published_at"], r["views"], "views", r.get("likes"), "likes", r["title"][:50])
        except Exception as e:  # noqa: BLE001
            print(name, "FAILED", type(e).__name__, str(e)[:400])
