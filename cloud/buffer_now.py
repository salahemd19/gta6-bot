"""Move approved videos to "now", on the owner's explicit decision in chat (owner, 7 Dec: "all four at once").

  python cloud/buffer_now.py 55 56 57 58      re-send those approval issues' videos to Buffer, due in a few minutes

For each issue and platform: the planned Buffer post (if still waiting) is deleted and a new one is created, due
NOW_MINUTES from now, with the same file, text and music. Only videos already approved by the owner are touched.
Env: BUFFER_API_KEY.
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import buffer_cancel as C  # noqa: E402
import buffer_post as B  # noqa: E402
import publisher as P  # noqa: E402

NOW_MINUTES = 5


def now_post(issues):
    found = B.channels()
    due = (dt.datetime.now(B.UTC) + dt.timedelta(minutes=NOW_MINUTES)).replace(second=0, microsecond=0)
    results = {}
    for number in issues:
        for p in P.PLATFORMS:
            key = f"{number} {p}"
            items = P.load(P.MANIFEST, [])
            item = next((i for i in items if i.get("issue") == int(number)), None)
            if not item or P.kind(item.get(p)) not in ("scheduled", "ready"):
                results[key] = f"left alone: status '{item and item.get(p)}' (only approved, unpublished videos)"
                continue
            why = P.gate(item, p)  # safety, music and rights rules still apply
            if why:
                results[key] = f"left alone: {'; '.join(why)}"
                continue
            if p not in found:
                results[key] = "no connected Buffer channel"
                continue
            old = item.get(f"{p}_buffer_id")
            if old:
                state = str(C.status(old)).lower()
                if state != "scheduled":
                    results[key] = f"left alone: Buffer says '{state}'"
                    continue
                C.delete(old)
                item.pop(f"{p}_buffer_id", None)
            item[f"slot_{p}"] = due.isoformat(timespec="minutes")
            P.save(P.MANIFEST, items)
            data = B.post_input(item, p, found[p])
            data["dueAt"] = due.strftime("%Y-%m-%dT%H:%M:%S.000Z")  # now: no fallback delay
            try:
                post_id = B.create(data)
            except RuntimeError as e:
                P.mark(item["id"], p, "failed", error=str(e))
                results[key] = f"FAILED: {str(e)[:150]}"
                continue
            B.remember(item["id"], p, post_id)
            P.mark(item["id"], p, "scheduled", at=due.isoformat(timespec="minutes"))
            results[key] = f"due {due.isoformat(timespec='minutes')}"
    P.record()
    return results


if __name__ == "__main__":
    out = now_post(sys.argv[1:])
    for k, v in out.items():
        print("video", k, v)
    raise SystemExit(1 if any(v.startswith("FAILED") for v in out.values()) else 0)
