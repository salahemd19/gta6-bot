"""Long-form analytics, stored apart from the Shorts readings (db/longform/metrics.jsonl, never db/metrics.jsonl).

Ways in:
  import_studio(csv)  YouTube Studio "table data" export (English or French headers). Only rows that are long-form
                      videos are kept: ids in queue/longform_manifest.json, or, for older uploads, longer than 3 min.
  collect_api()       YouTube Analytics API for the long-form ids only (views, watch time, average view duration and
                      percentage, subscribers gained) + traffic sources. Uses the read helper the Shorts side already
                      authorised (yt-analytics.readonly); impressions, CTR and returning viewers come from the Studio
                      export because the API does not return them for this channel's setup.
  retention(pid, csv) the audience-retention export of one video -> yt-retention (hook leak, cliffs, slide).

compare() groups videos by pillar, format, duration band, hook formula, title shape and weekday and reports medians,
only where n >= 3, with the line "association, not cause" on every comparison.
"""
import csv
import datetime as dt
import re
import statistics
import sys

from . import common as C
from . import skills

METRICS = C.DB / "metrics.jsonl"
MIN_N = 3
HEADERS = {  # Studio export header -> field (en and fr)
    "content": "key", "contenu": "key", "video title": "title", "titre de la vidéo": "title",
    "video publish time": "published", "heure de publication de la vidéo": "published", "duration": "duration_s", "durée": "duration_s",
    "average view duration": "avg_view_duration", "durée moyenne d'une vue": "avg_view_duration",
    "average percentage viewed (%)": "avg_pct", "pourcentage moyen de vidéo regardé (%)": "avg_pct",
    "views": "views", "vues": "views", "watch time (hours)": "watch_hours", "durée de visionnage (heures)": "watch_hours",
    "subscribers": "subs", "abonnés": "subs", "impressions": "impressions", "impressions de miniatures": "impressions",
    "impressions click-through rate (%)": "ctr", "taux de clics sur la miniature (%)": "ctr",
    "returning viewers": "returning", "spectateurs connus": "returning", "likes": "likes", "j'aime": "likes"}


def _num(x):
    if x in (None, ""):
        return None
    x = str(x).strip()
    if re.fullmatch(r"\d+:\d{2}(:\d{2})?", x):
        p = [int(v) for v in x.split(":")]
        return sum(v * 60 ** i for i, v in enumerate(reversed(p)))
    try:
        return float(x.replace(",", "."))
    except ValueError:
        return None


def longform_ids():
    return {p["youtube_id"]: p["id"] for p in C.manifest()["projects"] if p.get("youtube_id")}


def import_studio(path, min_seconds=180):
    ids = longform_ids()
    with open(path, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    kept, skipped = 0, 0
    at = C.now()
    for r in rows:
        rec = {HEADERS[k.strip().lower()]: v for k, v in r.items() if k and k.strip().lower() in HEADERS}
        if rec.get("key") in (None, "", "Total"):
            continue
        dur = _num(rec.get("duration_s"))
        if rec["key"] not in ids and not (dur and dur >= min_seconds):
            skipped += 1  # a Short: it belongs to the Short-Form analytics, not here
            continue
        row = {"at": at, "source": "studio_csv", "key": rec["key"], "project": ids.get(rec["key"]), "title": rec.get("title")}
        for f in ("duration_s", "avg_view_duration", "avg_pct", "views", "watch_hours", "subs", "impressions", "ctr", "returning", "likes"):
            row[f] = _num(rec.get(f))
        C.append(METRICS, row)
        kept += 1
    return {"file": str(path), "rows": len(rows), "long_form_kept": kept, "shorts_skipped": skipped}


def collect_api(days=28):
    ids = longform_ids()
    if not ids:
        return {"collected": 0, "why": "no long-form video has been published yet (no youtube_id in the long-form manifest)"}
    sys.path[:0] = [str(C.ROOT / "cloud"), str(C.ROOT / "bot")]
    import requests  # noqa: PLC0415
    import analytics as SA  # noqa: PLC0415  Short-Form helper, used read-only for its token
    import os  # noqa: PLC0415
    import yt  # noqa: PLC0415
    token = yt.access_token() if os.environ.get("YT_REFRESH_TOKEN") else SA.laptop_token()
    if not token:
        return {"collected": 0, "why": "no YouTube authorisation on this machine"}
    end = dt.datetime.now(C.UTC).date()
    base = {"ids": "channel==MINE", "startDate": str(end - dt.timedelta(days=days)), "endDate": str(end),
            "filters": "video==" + ",".join(ids)}
    H = {"Authorization": f"Bearer {token}"}
    url = "https://youtubeanalytics.googleapis.com/v2/reports"
    r = requests.get(url, headers=H, timeout=30, params={**base, "dimensions": "video",
                     "metrics": "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained"})
    if r.status_code != 200:
        return {"collected": 0, "why": f"YouTube Analytics refused ({r.status_code})"}
    at, n = C.now(), 0
    for vid, views, minutes, avd, avp, subs in r.json().get("rows", []):
        C.append(METRICS, {"at": at, "source": "analytics_api", "key": vid, "project": ids.get(vid), "views": views,
                           "watch_hours": round(minutes / 60, 2), "avg_view_duration": avd, "avg_pct": avp, "subs": subs})
        n += 1
    t = requests.get(url, headers=H, timeout=30, params={**base, "dimensions": "video,insightTrafficSourceType", "metrics": "views"})
    if t.status_code == 200:
        for vid, src, views in t.json().get("rows", []):
            C.append(METRICS, {"at": at, "source": "analytics_api_traffic", "key": vid, "project": ids.get(vid),
                               "traffic_source": src, "views": views})
    return {"collected": n, "traffic_sources": t.status_code == 200}


def latest():
    best = {}
    for r in C.lines(METRICS):
        if r.get("source") == "analytics_api_traffic":
            continue
        best.setdefault(r["key"], {}).update({k: v for k, v in r.items() if v is not None})
    return list(best.values())


def traffic(key):
    out = {}
    for r in C.lines(METRICS):
        if r.get("key") == key and r.get("source") == "analytics_api_traffic":
            out[r["traffic_source"]] = r["views"]
    return out


def _band(sec):
    if not sec:
        return None
    d = C.cfg()["durations"]
    return next((k for k, (lo, hi) in d.items() if lo <= sec <= hi), "other")


def compare():
    vids = latest()
    projects = {p["id"]: p for p in C.manifest()["projects"]}
    for v in vids:
        p = projects.get(v.get("project")) or {}
        s = C.read(C.folder(p["id"]) / "script.json", {}) if p else {}
        hook = next((h for h in s.get("hooks", []) if h["id"] == s.get("chosen_hook")), {})
        v.update(pillar=p.get("pillar"), format=p.get("format"), band=_band(v.get("duration_s")),
                 hook_formula=hook.get("formula"), title_shape="question" if "?" in (v.get("title") or "") else "statement",
                 weekday=p.get("published_weekday"))
    out = {"n_videos": len(vids), "note": "association, not cause - small samples, one channel, many confounders", "groups": {}}
    for dim in ("pillar", "format", "band", "hook_formula", "title_shape", "weekday"):
        groups = {}
        for v in vids:
            if v.get(dim):
                groups.setdefault(v[dim], []).append(v)
        res = {}
        for g, vs in groups.items():
            if len(vs) < MIN_N:
                res[g] = {"n": len(vs), "verdict": f"n < {MIN_N}: not enough to compare"}
                continue
            res[g] = {"n": len(vs)}
            for m in ("views", "avg_pct", "ctr", "watch_hours", "subs"):
                vals = [x[m] for x in vs if x.get(m) is not None]
                if vals:
                    res[g][f"median_{m}"] = statistics.median(vals)
        out["groups"][dim] = res
    return out


def retention(pid, csv_file, transcript=None):
    p = C.project(pid)
    info = C.read(C.folder(pid) / "r" / "render.json", {})
    return skills.retention(csv_file, duration=info.get("duration_s"), transcript=transcript, project=pid) if p else None
