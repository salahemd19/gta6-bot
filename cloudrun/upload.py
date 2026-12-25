"""Uploads one video the owner approved to YouTube, always as PRIVATE. cloudrun/upload.json: {"id": "lf012", "test": true|false}.
Refuses unless the final is exactly the one shown to the owner, its checks passed and it was never uploaded. test = every step except
the upload. Details go to the private storage; the public log only says what happened."""
import hashlib
import json
import subprocess
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools as T  # noqa: E402

CHANNEL = "UCEomwlv9XMvzft7aEuWUJtQ"  # VICECITY INTEL


def refuse(have, pid, shown, digest):
    """Why this video may not be uploaded (None = it may)."""
    if f"{pid}_upload.json" in have:
        return "already uploaded"
    if shown.get("id") != pid or shown.get("final") != digest:
        return "this is not the version that was shown to the owner"
    return None


def main():
    import requests
    from longform import common as C
    from longform import publish as P
    ask = json.loads((T.ROOT / "cloudrun/upload.json").read_text(encoding="utf-8"))
    pid, test = ask["id"], ask.get("test", True)
    have = {a["name"] for a in T.assets()}
    if f"{pid}_shown.json" not in have:
        raise SystemExit("never shown to the owner")
    T.get(f"{pid}_shown.json", T.ROOT / "keep")
    shown = json.loads((T.ROOT / f"keep/{pid}_shown.json").read_text(encoding="utf-8"))
    T.open_box(pid)
    T.get(f"{pid}_review.tgz", T.ROOT)  # checks, thumbnails and status as the build left them
    out = C.folder(pid) / "r"
    subprocess.run(["gh", "release", "download", T.STORE, "-p", f"{pid}_final_capclip.mp4", "-D", str(out), "--clobber"], check=True)
    video = out / f"{pid}_final_capclip.mp4"
    with video.open("rb") as f:
        digest = "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()
    why = refuse(have, pid, shown, digest)
    if why:
        raise SystemExit(why)
    if not P.sound_ok(pid):
        raise SystemExit("no platform sound recorded")
    if C.project(pid)["status"] != "QC_PASSED" or not C.read(out / "qc.json", {}).get("uploadable"):
        raise SystemExit("the checks have not passed")
    sys.path.insert(0, str(T.ROOT / "bot"))
    import yt
    mine = requests.get("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true", timeout=60,
                        headers={"Authorization": f"Bearer {yt.access_token()}"}).json()
    if [c["id"] for c in mine.get("items", [])] != [CHANNEL]:
        raise SystemExit("the YouTube access is not for the VICECITY INTEL channel")
    if test:
        print("test: everything is ready, nothing uploaded")
        return
    C.move(pid, "AWAITING_APPROVAL", "preview sent on Telegram")
    C.move(pid, "APPROVED", "the owner's yes in chat, passed on by the Claude session that asked for this upload")
    try:
        res = P.upload(pid, video, True)
    finally:  # whatever happens next, a video that exists on YouTube is recorded: never a second upload
        p = C.project(pid)
        if p.get("youtube_id"):
            f = T.ROOT / f"keep/{pid}_upload.json"
            f.write_text(json.dumps({"video_id": p["youtube_id"], "final": digest, "project": p}, ensure_ascii=False, indent=1), encoding="utf-8")
            subprocess.run(["gh", "release", "upload", T.STORE, str(f), "--clobber"], check=True)
    if not res.get("uploaded"):
        raise RuntimeError(json.dumps(res))
    print("uploaded as private; thumbnail", "set" if res["thumbnail"] == "set" else "NOT set")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  the public log must not show titles or addresses
        (T.ROOT / "keep").mkdir(exist_ok=True)
        log = T.ROOT / "keep/upload_error.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        subprocess.run(["gh", "release", "upload", T.STORE, str(log), "--clobber"], check=False)
        raise SystemExit("failed: see upload_error.log in the private storage") from None
