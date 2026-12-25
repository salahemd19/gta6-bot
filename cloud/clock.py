"""Second clock for the cloud (25 Dec 2026). GitHub starts scheduled runs late and sometimes skips them for hours, so every
workflow and every push by the Claude cloud tasks also looks at what is overdue and starts it. Never starts a job twice:
it looks at the runs GitHub already has, and the jobs themselves count what the day already holds.

  python cloud/clock.py [--dry]
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

UTC = dt.timezone.utc
ACTIVE = ("queued", "in_progress", "waiting", "pending", "requested")


def due(now, ops_runs, narrated_runs, last_daily):
    """[(workflow, inputs)] to start. Runs are {"status", "createdAt"}; last_daily is when the daily job last started."""
    when = lambda r: dt.datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00"))
    at = lambda h, m: now.replace(hour=h, minute=m, second=0, microsecond=0)
    busy = lambda runs: any(r["status"] in ACTIVE for r in runs)
    out = []
    if not busy(ops_runs):
        if at(5, 50) <= now < at(20, 0) and (not last_daily or last_daily < at(5, 0)):
            out.append(("ops.yml", {"job": "daily"}))
        elif not ops_runs or now - max(map(when, ops_runs)) > dt.timedelta(minutes=65):
            out.append(("ops.yml", {}))
    if not busy(narrated_runs):
        since = lambda t: any(when(r) >= t for r in narrated_runs)
        if at(20, 55) <= now < at(22, 15) and not since(at(20, 30)):
            out.append(("narrated.yml", {"job": "queue", "dry": "false"}))
        elif at(2, 25) <= now < at(9, 0) and not since(at(2, 0)):
            out.append(("narrated.yml", {"job": "make", "dry": "false"}))
    return out


def main():
    import ops
    import publisher as P
    if P.load(ops.OVER, {}).get("paused"):
        return print("paused")
    runs = lambda f: json.loads(ops.gh("run", "list", "--workflow", f, "--limit", "20", "--json", "status,createdAt"))
    last = P.load(ops.STATE, {}).get("jobs", {}).get("daily", {}).get("last_try")
    todo = due(dt.datetime.now(UTC), runs("ops.yml"), runs("narrated.yml"), P.when(last))
    for workflow, inputs in todo:
        print("overdue:", workflow, inputs)
        if "--dry" not in sys.argv:
            ops.gh("workflow", "run", workflow, "--ref", "main", *(x for k, v in inputs.items() for x in ("-f", f"{k}={v}")))
    if not todo:
        print("nothing overdue")


if __name__ == "__main__":
    main()
