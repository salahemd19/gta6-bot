"""Publication state machine (Phase "fiabilité"). The state is derived from evidence in the queue, never declared.

  python cloud/states.py            table of every queued video; changes are appended to db/states.jsonl

A video is PUBLICATION_CONFIRMED only when its public link is recorded (set by a check that asked the platform).
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publisher as P  # noqa: E402

LOG = P.ROOT / "db" / "states.jsonl"
UTC = dt.timezone.utc
(DISCOVERED, READY_FOR_PRODUCTION, READY_FOR_REVIEW, APPROVED, SCHEDULED, UPLOADING, PROCESSING, PUBLICATION_CONFIRMED,
 PUBLICATION_FAILED, RECOMMENDATION_RESTRICTED, ZERO_VIEWS_UNEXPLAINED, ANALYTICS_PENDING, COMPLETED) = STATES = (
    "DISCOVERED", "READY_FOR_PRODUCTION", "READY_FOR_REVIEW", "APPROVED", "SCHEDULED", "UPLOADING", "PROCESSING",
    "PUBLICATION_CONFIRMED", "PUBLICATION_FAILED", "RECOMMENDATION_RESTRICTED", "ZERO_VIEWS_UNEXPLAINED", "ANALYTICS_PENDING",
    "COMPLETED")
LIVE = {PUBLICATION_CONFIRMED, ANALYTICS_PENDING, ZERO_VIEWS_UNEXPLAINED, RECOMMENDATION_RESTRICTED, COMPLETED}
# what may follow what; anything else is recorded as an anomaly to look at
NEXT = {
    DISCOVERED: {READY_FOR_PRODUCTION}, READY_FOR_PRODUCTION: {READY_FOR_REVIEW},
    READY_FOR_REVIEW: {APPROVED}, APPROVED: {UPLOADING, SCHEDULED, PUBLICATION_FAILED, READY_FOR_REVIEW},
    UPLOADING: {SCHEDULED, APPROVED, PUBLICATION_FAILED},
    SCHEDULED: {PROCESSING, PUBLICATION_CONFIRMED, ANALYTICS_PENDING, PUBLICATION_FAILED, APPROVED, RECOMMENDATION_RESTRICTED},
    PROCESSING: {PUBLICATION_CONFIRMED, ANALYTICS_PENDING, PUBLICATION_FAILED, RECOMMENDATION_RESTRICTED},
    PUBLICATION_FAILED: {APPROVED, UPLOADING, SCHEDULED},
    PUBLICATION_CONFIRMED: LIVE, ANALYTICS_PENDING: LIVE, ZERO_VIEWS_UNEXPLAINED: LIVE,
    RECOMMENDATION_RESTRICTED: {COMPLETED}, COMPLETED: {RECOMMENDATION_RESTRICTED},
}


def clip_state(record, review):
    """State of a source clip, before any video exists."""
    return READY_FOR_PRODUCTION if (review or {}).get("verdict") == "keep" and not record.get("used_in") else DISCOVERED


def state(item, platform, monitoring=None, now=None):
    """(state, evidence) for one video on one platform; None when the owner rejected or retired it."""
    now = now or dt.datetime.now(UTC)
    status = str(item.get(platform) or "")
    kind = P.kind(status) if status else "closed"
    link = item.get(f"{platform}_url")
    rows = [r for r in (monitoring or []) if r["item"] == item["id"] and r["platform"] == platform]
    if (item.get("restricted") or {}).get(platform):
        return RECOMMENDATION_RESTRICTED, item["restricted"][platform]["evidence"]
    if kind == "posted":
        if not link:
            return PROCESSING, "announced as published but no public link is recorded: not proven"
        if any(r["checkpoint"] == "7d" for r in rows):
            return COMPLETED, f"public link and 7-day check recorded: {link}"
        if rows and rows[-1]["classification"] == "PUBLIC_ZERO_VIEWS" and rows[-1]["checkpoint"] in ("24h", "48h"):
            return ZERO_VIEWS_UNEXPLAINED, f"public, 0 view at {rows[-1]['checkpoint']}: {link}"
        if any(r.get("views") is not None for r in rows):
            return PUBLICATION_CONFIRMED, f"public link and statistics: {link}"
        return ANALYTICS_PENDING, f"public link, no statistics yet: {link}"
    if kind == "failed" or (kind == "ready" and status.startswith("failed")):
        return PUBLICATION_FAILED, status
    if item.get(f"{platform}_uploading"):
        return UPLOADING, f"sent to the poster at {item[f'{platform}_uploading']}, no answer recorded"
    if kind == "scheduled":
        t = P.when(status)
        if t and now > t:
            return PROCESSING, "time passed, public page not confirmed"
        return SCHEDULED, status
    if kind == "ready":
        return APPROVED, "owner approved"
    if kind == "review":
        return READY_FOR_REVIEW, "waiting for the owner"
    return None, status


def snapshot(items=None, monitoring=None, now=None):
    items = items if items is not None else P.load(P.MANIFEST, [])
    out = []
    for i in items:
        for p in P.PLATFORMS:
            s, why = state(i, p, monitoring, now)
            if s:
                out.append({"item": i["id"], "issue": i.get("issue"), "platform": p, "state": s, "evidence": why})
    return out


def record(items=None, monitoring=None, now=None):
    """Append state changes; return those that break the allowed order."""
    last = {(r["item"], r["platform"]): r["state"] for r in P.lines(LOG)}
    stamp = (now or dt.datetime.now(UTC)).isoformat(timespec="seconds")
    odd = []
    for r in snapshot(items, monitoring, now):
        before = last.get((r["item"], r["platform"]))
        if before == r["state"]:
            continue
        row = {"at": stamp, **r, "from": before}
        if before and r["state"] not in NEXT.get(before, set()):
            row["anomaly"] = True
            odd.append(row)
        P.append(LOG, row)
    return odd


if __name__ == "__main__":
    mon = P.lines(P.ROOT / "db" / "monitoring.jsonl")
    for r in snapshot(monitoring=mon):
        print(r["issue"], r["platform"], r["state"], "|", r["evidence"][:90])
    print("anomalies:", len(record(monitoring=mon)))
