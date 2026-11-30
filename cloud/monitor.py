"""Checks every confirmed publication at 1 h, 3 h, 24 h, 48 h and 7 days. Observes only: it never deletes,
re-publishes or changes a video.

Seven situations are kept apart: NOT_PUBLISHED, PROCESSING, PUBLIC_ZERO_VIEWS, PUBLIC_LOW_VIEWS, RESTRICTED_CONFIRMED,
STATS_UNAVAILABLE (the platform gives us no number), STATS_ERROR (we failed to read it). PUBLIC_OK otherwise.
"No data" is never recorded as zero. Impressions are not available to us and stay empty.
"""
import datetime as dt
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "bot")]
import analytics  # noqa: E402
import buffer_post  # noqa: E402
import publisher as P  # noqa: E402

RESULTS = P.ROOT / "db" / "monitoring.jsonl"
CASES = P.ROOT / "db" / "investigations.jsonl"
CHECKS = (("1h", 1, 0.75), ("3h", 3, 1.5), ("24h", 24, 6), ("48h", 48, 8), ("7d", 168, 24))  # name, age, tolerance (h)
UTC = dt.timezone.utc


def video_id(url):
    import re
    found = re.search(r"(?:shorts/|v=|youtu\.be/)([\w-]{11})", url or "")
    return found.group(1) if found else None


def published_at(item, platform):
    return P.when(item.get(platform)) if P.kind(item.get(platform)) in ("posted", "scheduled") else None


def youtube_facts(url):
    """Visibility, processing and statistics from the official API."""
    vid = video_id(url)
    if not vid:
        return {"error": "no video id in the link"}
    items = analytics.youtube_get("videos", part="status,statistics", id=vid)["items"]
    if not items:
        return {"visible": False, "detail": "the API no longer returns this video"}
    s, st = items[0]["status"], items[0].get("statistics", {})
    return {"visible": s.get("privacyStatus") == "public", "privacy": s.get("privacyStatus"), "upload": s.get("uploadStatus"),
            "rejection": s.get("rejectionReason"),
            "views": int(st["viewCount"]) if "viewCount" in st else None}


def manual_reading(item, platform):
    """The latest imported reading (TikTok export) for this video, if any."""
    link = item.get(f"{platform}_url") or ""
    title = analytics.norm(item.get("title", ""))[:60]
    rows = [r for r in P.lines(analytics.METRICS) if r["platform"] == platform and r.get("source") == "csv"
            and (r["key"] in link or analytics.norm(r["title"])[:60] == title)]
    return max(rows, key=lambda r: r["at"]) if rows else None


def channel_median():
    last = {r["key"]: r["views"] for r in P.lines(analytics.METRICS) if r["platform"] == "youtube" and "views" in r}
    return statistics.median(last.values()) if len(last) >= 5 else None


def classify(item, platform, median=None):
    """(classification, facts) from what can really be read now."""
    link = item.get(f"{platform}_url")
    if (item.get("restricted") or {}).get(platform):
        return "RESTRICTED_CONFIRMED", {"evidence": item["restricted"][platform]["evidence"], "url": link}
    if P.kind(item.get(platform)) != "posted" or not link:
        return "NOT_PUBLISHED", {"status": item.get(platform), "url": link}
    if platform == "youtube":
        try:
            facts = youtube_facts(link)
        except Exception as e:  # noqa: BLE001
            return "STATS_ERROR", {"error": str(e)[:200], "url": link}
        facts["url"] = link
        if facts.get("error"):
            return "STATS_ERROR", facts
        if facts.get("upload") in ("uploaded",):
            return "PROCESSING", facts
        if not facts.get("visible") or facts.get("upload") in ("failed", "rejected", "deleted"):
            return "NOT_PUBLISHED", facts
    else:
        reading = manual_reading(item, platform)
        facts = {"url": link, "public_page": buffer_post.is_public(platform, link),
                 "views": int(reading["views"]) if reading else None, "read_at": reading and reading["at"]}
        if facts["views"] is None:
            return "STATS_UNAVAILABLE", facts
    views = facts.get("views")
    if views is None:
        return "STATS_UNAVAILABLE", facts
    if views == 0:
        return "PUBLIC_ZERO_VIEWS", facts
    if views < max(10, 0.1 * (median or 0)):
        return "PUBLIC_LOW_VIEWS", facts
    return "PUBLIC_OK", facts


def investigate(item, platform, facts, median):
    """Everything we can look at for a public video still at zero after a day."""
    case = {"at": dt.datetime.now(UTC).isoformat(timespec="seconds"), "item": item["id"], "issue": item.get("issue"),
            "platform": platform, "url": facts.get("url"), "public_page": buffer_post.is_public(platform, facts.get("url")),
            "visibility": facts.get("privacy"), "processing": facts.get("upload"), "rejection": facts.get("rejection"),
            "restriction_known": (item.get("restricted") or {}).get(platform),
            "restriction_readable": platform == "youtube",
            "publication": {"status": item.get(platform), "buffer_id": item.get(f"{platform}_buffer_id"),
                            "music": ((item.get("music") or {}).get(platform) or {}).get("title")
                            if isinstance((item.get("music") or {}).get(platform), dict) else None},
            "channel_median_views": median, "action": "reported only; nothing deleted or re-published"}
    P.append(CASES, case)
    return case


def run(now=None):
    now = now or dt.datetime.now(UTC)
    items = P.load(P.MANIFEST, [])
    done = {(r["item"], r["platform"], r["checkpoint"]) for r in P.lines(RESULTS)}
    median = channel_median()
    new, alerts = 0, []
    for item in items:
        for p in P.PLATFORMS:
            t = published_at(item, p)
            if not t:
                continue
            age = (now - t).total_seconds() / 3600
            for name, target, tolerance in CHECKS:
                if (item["id"], p, name) in done or age < target - 0.25:
                    continue
                if age > target + tolerance:
                    if age <= 192:  # say it was missed rather than file a late number under an early check
                        P.append(RESULTS, {"at": now.isoformat(timespec="seconds"), "item": item["id"], "platform": p,
                                           "checkpoint": name, "classification": "STATS_UNAVAILABLE", "views": None,
                                           "note": "check window missed"})
                        new += 1
                    continue
                kind, facts = classify(item, p, median if p == "youtube" else None)
                P.append(RESULTS, {"at": now.isoformat(timespec="seconds"), "item": item["id"], "issue": item.get("issue"),
                                   "platform": p, "checkpoint": name, "age_h": round(age, 1), "classification": kind,
                                   "views": facts.get("views"), "impressions": None, "facts": facts})
                new += 1
                if kind == "PUBLIC_ZERO_VIEWS" and target >= 24:
                    investigate(item, p, facts, median)
                    alerts.append(f"vidéo {item.get('issue') or item['id']} {p} : publique, 0 vue à {name}")
                elif kind == "NOT_PUBLISHED" and target >= 3:
                    alerts.append(f"vidéo {item.get('issue') or item['id']} {p} : non publiée à {name}")
    return {"checks": new, "alerts": alerts}


def open_alerts(now=None):
    """Zero-view cases of the last three days, for the operations alert."""
    since = ((now or dt.datetime.now(UTC)) - dt.timedelta(days=3)).isoformat()
    return sorted({f"Public, 0 view after 24 h: video {c.get('issue') or c['item']} ({c['platform']})"
                   for c in P.lines(CASES) if c["at"] >= since})


if __name__ == "__main__":
    print(run())
