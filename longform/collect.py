"""Weekly long-form research from the YouTube Data API (public data only; read requests, never an upload).

Auth: YT_API_KEY when set, else the channel's existing OAuth secrets (YT_CLIENT_ID/SECRET/REFRESH_TOKEN) through
bot/yt.py's token helper, used read-only.

  python -m longform.collect            -> db/longform/research/landscape_<date>_api.json + competitors_<date>_api.json

For each topic in config/longform.json "research.topics" it searches long videos (> 4 min) published in the last
`window_days`, ordered by views, and counts how many passed `big_views`. That count sets the saturation level the idea
scorer reads (research.saturation). Topics not searched this run are carried over from the previous landscape and
marked as such. Facts are carried over unchanged: facts are added by a person or a session with sources, never by
this job.

The top channels found get their recent uploads listed so yt-viral's swipe.py can rank outliers against each
channel's own median. Quota: about 100 units per topic plus ~2 per channel; config "research.max_units" caps it.
"""
import datetime as dt
import os
import statistics

from . import common as C
from . import research as RS

API = "https://www.googleapis.com/youtube/v3/"


def _cfg():
    return C.cfg()["research"]


def _get(session, path, key, units, wait=(15, 60), **params):
    import time  # noqa: PLC0415
    for pause in (*wait, None):
        if isinstance(key, tuple):  # ("bearer", token)
            r = session.get(API + path, params=params, headers={"Authorization": f"Bearer {key[1]}"}, timeout=30)
        else:
            r = session.get(API + path, params={**params, "key": key}, timeout=30)
        if r.status_code != 429 or pause is None:
            break
        time.sleep(pause)  # rate limited: back off, then retry
    if r.status_code != 200:
        why = ""
        try:
            why = r.json()["error"]["errors"][0]["reason"]
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(f"YouTube Data API {path} refused ({r.status_code} {why})")
    units[0] += 100 if path == "search" else 1
    return r.json()


def _iso_seconds(d):
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return None
    dd, h, mi, s = (int(x or 0) for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + s


def _videos(session, key, units, ids):
    out = []
    for i in range(0, len(ids), 50):
        for v in _get(session, "videos", key, units, part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))["items"]:
            out.append({"id": v["id"], "channel": v["snippet"]["channelTitle"], "channel_id": v["snippet"]["channelId"],
                        "title": v["snippet"]["title"], "published": v["snippet"]["publishedAt"][:10],
                        "views": int(v["statistics"].get("viewCount", 0)),
                        "duration": _iso_seconds(v["contentDetails"].get("duration")),
                        "url": f"https://www.youtube.com/watch?v={v['id']}"})
    return out


def level(n_big, cfg):
    return "SATURATED" if n_big >= cfg["saturated_at"] else "CROWDED" if n_big >= cfg["crowded_at"] else "OPEN"


def collect(key=None, session=None, today=None):
    import requests  # noqa: PLC0415
    key = key or os.environ.get("YT_API_KEY")
    if not key and os.environ.get("YT_REFRESH_TOKEN"):
        import sys  # noqa: PLC0415
        sys.path.insert(0, str(C.ROOT / "bot"))
        import yt  # noqa: PLC0415  Short-Form token helper, read-only use
        key = ("bearer", yt.access_token())
    if not key:
        return {"collected": False, "why": "neither YT_API_KEY nor the YT_* OAuth secrets are set"}
    cfg, session, units = _cfg(), session or requests.Session(), [0]
    today = today or dt.date.today()
    after = (today - dt.timedelta(days=cfg["window_days"])).isoformat() + "T00:00:00Z"
    sat, seen = [], {}
    stopped = None
    for t in cfg["topics"]:
        if units[0] + 110 > cfg["max_units"]:
            break
        try:
            res = _get(session, "search", key, units, part="id", q=t["query"], type="video", order="viewCount",
                   videoDuration="medium" if t.get("medium") else "any", publishedAfter=after, maxResults=25,
                   relevanceLanguage="en")
        except RuntimeError as e:  # keep what was collected so far
            stopped = str(e)
            break
        ids = [i["id"]["videoId"] for i in res.get("items", [])]
        vids = [v for v in _videos(session, key, units, ids) if (v["duration"] or 0) >= 240]
        for v in vids:
            seen[v["id"]] = v
        big = sorted((v for v in vids if v["views"] >= cfg["big_views"]), key=lambda v: -v["views"])
        sat.append({"topic": t["topic"], "level": level(len(big), cfg), "query": t["query"],
                    "evidence": f"{len(big)} long videos above {cfg['big_views']:,} views in {cfg['window_days']} days "
                                f"(API search '{t['query']}', {today}): " +
                                ", ".join(f"{v['channel']} {v['views']:,}" for v in big[:6]),
                    "demand_max_views": max((v["views"] for v in vids), default=0)})
    # competitor medians for yt-viral: recent uploads of the biggest channels found
    by_ch = {}
    for v in seen.values():
        by_ch.setdefault(v["channel_id"], []).append(v)
    top = sorted(by_ch, key=lambda c: -max(v["views"] for v in by_ch[c]))[:cfg["channels"]]
    listing = []
    for ch in top:
        if units[0] + 2 > cfg["max_units"]:
            break
        pl = _get(session, "playlistItems", key, units, part="contentDetails", playlistId="UU" + ch[2:], maxResults=15)
        ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
        vids = [v for v in _videos(session, key, units, ids) if (v["duration"] or 0) >= 240]
        if len(vids) >= 4:
            med = statistics.median(v["views"] for v in vids)
            listing += [{"channel": v["channel"], "title": v["title"], "views": v["views"], "url": v["url"],
                         "duration": v["duration"], "channel_median": med} for v in vids]
    if not sat:
        return {"collected": False, "why": stopped or "no topic searched", "quota_units": units[0]}
    prev = RS.latest()
    searched = {s["topic"] for s in sat}
    carried = [dict(s, carried_over_from=prev.get("at")) for s in prev.get("saturation", []) if s["topic"] not in searched]
    stamp = today.strftime("%Y%m%d")
    land = {"at": today.isoformat(), "method": "YouTube Data API search (public, API key), long videos only; levels from "
            "config research thresholds. Facts carried over unchanged from the previous landscape.",
            "facts": prev.get("facts", []), "saturation": sat + carried, "quota_units": units[0]}
    C.save(RS.RESEARCH / f"landscape_{stamp}_api.json", land)
    if listing:
        C.save(RS.RESEARCH / f"competitors_{stamp}_api.json", listing)
    return {"collected": True, "stopped_early": stopped, "auth": "oauth" if isinstance(key, tuple) else "api_key", "topics": len(sat), "channels": len({x['channel'] for x in listing}),
            "quota_units": units[0], "levels": {s["topic"]: s["level"] for s in sat}}


if __name__ == "__main__":
    import json
    print(json.dumps(collect(), indent=1, ensure_ascii=False))
