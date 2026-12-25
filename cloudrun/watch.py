"""Did the scheduled long videos really become public? Tells the owner once per video, with the comment to pin, or warns them.
Reads <id>_upload.json in the private storage, writes <id>_live.json. Started by longform-watch (main) around the two daily slots."""
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import slots  # noqa: E402
import tools as T  # noqa: E402
from upload import tell  # noqa: E402

LATE = dt.timedelta(minutes=30)


def verdict(status, when, now):
    """'live', 'late', or None = nothing to say yet."""
    if now < when:
        return None
    if status and status.get("privacyStatus") == "public":
        return "live"
    return "late" if now > when + LATE else None


def main():
    sys.path.insert(0, str(T.ROOT / "bot"))
    import yt
    names, keep, now = {a["name"] for a in T.assets()}, T.ROOT / "keep", dt.datetime.now(dt.timezone.utc)
    for n in sorted(n for n in names if n.endswith("_upload.json")):
        pid = n.split("_")[0]
        T.get(n, keep)
        u = json.loads((keep / n).read_text(encoding="utf-8"))
        old = None
        if f"{pid}_live.json" in names:
            T.get(f"{pid}_live.json", keep)
            old = json.loads((keep / f"{pid}_live.json").read_text(encoding="utf-8"))["state"]
        if not u.get("publish_at") or old == "live" or now < slots.moment(u["publish_at"]):
            continue
        items = slots._get("videos", yt.access_token(), part="status", id=u["video_id"])["items"]
        state = verdict(items[0]["status"] if items else None, slots.moment(u["publish_at"]), now)
        if state in (None, old):
            continue
        url = f"https://youtu.be/{u['video_id']}"
        if state == "live":
            tell(f"🟢 {pid} est en ligne : {url}" + (f"\nCommentaire à publier puis épingler :\n{u['pinned_comment']}" if u.get("pinned_comment") else ""))
        else:
            tell(f"⚠️ {pid} devait être publique {slots.say(slots.moment(u['publish_at']))} et ne l'est pas : {url}\nDites-le à Claude.")
        f = keep / f"{pid}_live.json"
        f.write_text(json.dumps({"state": state, "at": now.isoformat()}), encoding="utf-8")
        subprocess.run(["gh", "release", "upload", T.STORE, str(f), "--clobber"], check=True)
        print(pid, state)


if __name__ == "__main__":
    main()
