"""Sends the checked 720p preview of one video to the owner's own Telegram chat (same bot as the Shorts), then records in the private
storage which exact final was shown (<id>_shown.json). The buttons are read by the Shorts bot (main: cloud/longform_answers.py), which starts
the private upload of that exact version."""
import json
import os
import subprocess
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools as T  # noqa: E402

LIMIT = 49 * 1024 * 1024  # Telegram bots cannot send more than 50 MB


def main():
    pid = json.loads(Path("cloudrun/preview.json").read_text(encoding="utf-8"))["id"]
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not (token and chat):
        raise SystemExit("Telegram is not connected")
    final = {a["name"]: a for a in T.assets()}[f"{pid}_final_capclip.mp4"]
    work = Path("keep")
    T.get(f"{pid}_report.json", work)
    T.get(f"{pid}_preview_720p.mp4", work)
    rep = json.loads((work / f"{pid}_report.json").read_text(encoding="utf-8"))
    if not rep["qc"]["pass"]:
        raise SystemExit("the checks of this video did not pass: not shown")
    video, s = work / f"{pid}_preview_720p.mp4", rep["qc"]["duration_s"]
    if video.stat().st_size > LIMIT:
        small = work / "small.mp4"
        k = int(LIMIT * 8 * .92 / s / 1000) - 128
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-c:v", "libx264", "-preset", "medium", "-b:v", f"{k}k", "-maxrate", f"{k}k",
                        "-bufsize", f"{2 * k}k", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(small)], check=True)
        video = small
    text = (f"🎬 Vidéo longue {pid}, à valider\n{rep['package']['title']}\nDurée : {int(s // 60)} min {int(s % 60):02d}. Contrôles réussis.\n"
            "Oui = mise en ligne en PRIVÉ sur YouTube, rien de public.\n"
            "Pour demander une correction, écrivez à Claude dans l'application.")
    version = final["digest"].split(":")[1][:12]
    keys = json.dumps({"inline_keyboard": [[{"text": "✅ Oui, en privé", "callback_data": f"lf:ok:{pid}:{version}"},
                                            {"text": "❌ Non", "callback_data": f"lf:no:{pid}:{version}"}]]})
    try:
        with video.open("rb") as f:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo", timeout=300, files={"video": (f"{pid}.mp4", f, "video/mp4")},
                              data={"chat_id": chat, "caption": text, "reply_markup": keys, "supports_streaming": True, "width": 1280, "height": 720, "duration": int(s)}).json()
    except (requests.RequestException, ValueError) as e:  # never print the address: it holds the token
        raise SystemExit(f"Telegram: {type(e).__name__}") from None
    if not r.get("ok"):
        raise SystemExit(f"not sent: {r.get('description')}")
    (work / f"{pid}_shown.json").write_text(json.dumps({"id": pid, "final": final["digest"], "at": r["result"]["date"]}), encoding="utf-8")
    subprocess.run(["gh", "release", "upload", T.STORE, str(work / f"{pid}_shown.json"), "--clobber"], check=True)
    print("sent")


if __name__ == "__main__":
    main()
