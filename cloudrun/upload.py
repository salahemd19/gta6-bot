"""Uploads one video the owner approved to YouTube: private, and public at the slot the owner was shown (or the next free one if it has passed).
cloudrun/upload.json: {"id": "lf012", "test": true|false}.
Refuses unless the final is exactly the one shown to the owner, its checks passed and it was never uploaded. test = every step except
the upload. LONGFORM_ANSWER (set when the owner pressed a Telegram button) replaces upload.json. Details go to the private storage; the public log only says what happened."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import slots  # noqa: E402
import tools as T  # noqa: E402

CHANNEL = "UCEomwlv9XMvzft7aEuWUJtQ"  # VICECITY INTEL


def refuse(have, pid, shown, digest):
    """Why this video may not be uploaded (None = it may)."""
    if f"{pid}_upload.json" in have:
        return "already uploaded"
    if shown.get("id") != pid or shown.get("final") != digest:
        return "this is not the version that was shown to the owner"
    return None


def tell(text):
    """One line on the owner's Telegram, when this run answers a button."""
    import requests
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat:
        try:
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": chat, "text": text}, timeout=60)
        except requests.RequestException:
            print("Telegram message not sent")  # never print the address: it holds the token


def decided(pid, what):
    """cloudrun/approved.json: the nightly session stops when two videos wait for an answer."""
    path = "contents/cloudrun/approved.json"
    now = T.api(f"{path}?ref={T.BRANCH}")
    d = {**json.loads(base64.b64decode(now["content"])), pid: what}
    T.api(path, "-X", "PUT", "-f", f"message={pid}: {what}", "-f", f"branch={T.BRANCH}", "-f", f"sha={now['sha']}",
          "-f", "content=" + base64.b64encode((json.dumps(d) + "\n").encode()).decode())


def asked():
    """(id, test, yes, version): from the owner's Telegram button, else from cloudrun/upload.json."""
    if os.environ.get("LONGFORM_ANSWER"):
        a = json.loads(os.environ["LONGFORM_ANSWER"])
        if not re.fullmatch(r"lf\d{3,4}", a["id"]) or a["yes"] not in (True, False):
            raise SystemExit("not a valid answer")
        return a["id"], False, a["yes"], a.get("version", "")
    a = json.loads((T.ROOT / "cloudrun/upload.json").read_text(encoding="utf-8"))
    return a["id"], a.get("test", True), True, ""


def main():
    import requests
    from longform import common as C
    from longform import publish as P
    pid, test, yes, version = asked()
    have = {a["name"] for a in T.assets()}
    if f"{pid}_shown.json" not in have:
        raise SystemExit("never shown to the owner")
    T.get(f"{pid}_shown.json", T.ROOT / "keep")
    shown = json.loads((T.ROOT / f"keep/{pid}_shown.json").read_text(encoding="utf-8"))
    if version and shown["final"].split(":")[1][:12] != version:
        raise SystemExit("a newer version was sent since: answer under the newest preview")
    if not yes:
        if f"{pid}_upload.json" in have:
            raise SystemExit("already uploaded (private)")
        decided(pid, "rejected")
        print("recorded: rejected")
        return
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
    token = yt.access_token()
    mine = requests.get("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true", timeout=60,
                        headers={"Authorization": f"Bearer {token}"}).json()
    if [c["id"] for c in mine.get("items", [])] != [CHANNEL]:
        raise SystemExit("the YouTube access is not for the VICECITY INTEL channel")
    when = slots.choose(token, shown.get("slot"))
    if test:
        print("test: everything is ready, nothing uploaded; slot", when.isoformat())
        return
    C.move(pid, "AWAITING_APPROVAL", "preview sent on Telegram")
    C.move(pid, "APPROVED", ("the owner's yes, button on Telegram" if os.environ.get("LONGFORM_ANSWER") else
                              "the owner's yes in chat, passed on by the Claude session that asked for this upload"))
    try:
        res = P.upload(pid, video, True, publish_at=when.strftime("%Y-%m-%dT%H:%M:%SZ"))
    finally:  # whatever happens next, a video that exists on YouTube is recorded: never a second upload
        p = C.project(pid)
        if p.get("youtube_id"):
            f = T.ROOT / f"keep/{pid}_upload.json"
            f.write_text(json.dumps({"video_id": p["youtube_id"], "final": digest, "publish_at": when.isoformat(), "project": p,
                                     "pinned_comment": C.read(C.folder(pid) / "package_meta.json", {}).get("pinned_comment")}, ensure_ascii=False, indent=1), encoding="utf-8")
            subprocess.run(["gh", "release", "upload", T.STORE, str(f), "--clobber"], check=True)
    if not res.get("uploaded"):
        raise RuntimeError(json.dumps(res))
    decided(pid, "scheduled")
    ok = slots.check(yt.access_token(), res["video_id"], when)
    late = shown.get("slot") and slots.moment(shown["slot"]) != when
    tell(f"✅ {pid} est sur YouTube, encore privée : https://youtu.be/{res['video_id']}\n"
         + ("" if res["thumbnail"] == "set" else "⚠️ La miniature n'a pas pu être ajoutée.\n") + (f"Elle sera publique {slots.say(when)}." if ok else "⚠️ YouTube n'a pas confirmé l'heure de publication : dites-le à Claude.")
         + (" (Le créneau prévu n'était plus possible.)" if late else ""))
    print("uploaded, private until its slot; schedule", "confirmed" if ok else "NOT confirmed", "; thumbnail", "set" if res["thumbnail"] == "set" else "NOT set")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code and os.environ.get("LONGFORM_ANSWER"):
            tell(f"⚠️ Vidéo longue : rien n'a été fait ({e.code}).")
        raise
    except Exception:  # noqa: BLE001  the public log must not show titles or addresses
        (T.ROOT / "keep").mkdir(exist_ok=True)
        log = T.ROOT / "keep/upload_error.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        subprocess.run(["gh", "release", "upload", T.STORE, str(log), "--clobber"], check=False)
        if os.environ.get("LONGFORM_ANSWER"):
            tell("⚠️ Vidéo longue : la mise en ligne a échoué. Dites-le à Claude dans l'application.")
        raise SystemExit("failed: see upload_error.log in the private storage") from None
