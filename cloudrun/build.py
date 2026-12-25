"""Steps of the cloud build, one project (cloudrun/build.json {"id": "lf011", "run": 1}):
  clips            downloads every clip the project uses (Twitch/Kick only)
  voice I N        reads every N-th line, starting at I
  voicecheck       every line was read by the studio narrator; prints what whisper heard
  thumbs           frames for the thumbnail, then the project's own th/make.py
  report           r/report.json + 720p preview + contact sheets: everything a reviewer needs"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from longform import common as C  # noqa: E402
from longform import footage as FT  # noqa: E402
from longform import narrate as N  # noqa: E402
from longform import script as S  # noqa: E402

PID = C.read(C.ROOT / "cloudrun" / "build.json")["id"]
OUT = C.folder(PID) / "r"


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)


def clips():
    lib = FT.load()
    ids = {c["id"] for b in S.load(PID)["beats"] for c in b["cuts"]}
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(ids, ex.map(lambda k: FT.fetch({**lib["clips"][k], "id": k}, False), ids)))
    lost = [k for k, p in got.items() if not p]
    if lost:
        raise SystemExit(f"clips no longer available: {lost}")
    for k, p in got.items():
        m = FT._probe(p)
        if abs(m["seconds"] - lib["clips"][k]["metrics"]["seconds"]) > 0.5:
            raise SystemExit(f"{k} changed length since its review")
        lib["clips"][k]["media"] = str(p)
    FT._save(lib)
    print(len(got), "clips ready")


def voice(i, n):
    every = S.narration_text
    S.narration_text = lambda s, **k: every(s, **k)[i::n]
    rows = N.voice_beats(PID)
    print([(r["beat"], r["seconds"], r["source"]) for r in rows])
    if any(r["source"] != "voxcpm" for r in rows):
        raise SystemExit("a line was not read by the studio narrator")
    f = OUT / "vo" / "voxcpm_takes.json"
    if f.exists():
        f.rename(OUT / "vo" / f"takes_{i}.json")


def voicecheck():
    rows = N.voice_beats(PID)
    bad = [r["beat"] for r in rows if r["source"] != "voxcpm"]
    if bad:
        raise SystemExit(f"lines without the studio narrator: {bad}")
    lay = __import__("longform.montage", fromlist=["x"])
    late = lay.problems(S.load(PID), rows)
    print("voice", sum(r["seconds"] for r in rows), "s; problems:", late)
    (OUT / "voice.json").write_text(json.dumps({"rows": [{k: r[k] for k in ("beat", "seconds", "text")} for r in rows], "problems": late},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
    if late:
        raise SystemExit("\n".join(late))


def thumbs():
    th = C.folder(PID) / "th"
    want = C.read(th / "frames.json", {})
    lib = FT.load()["clips"]
    (th / "frames").mkdir(parents=True, exist_ok=True)
    for name, (cid, t) in want.items():
        ff("-ss", t, "-i", lib[cid]["media"], "-frames:v", 1, th / "frames" / f"{name}.png")
    if (th / "make.py").exists():
        subprocess.run([sys.executable, str(th / "make.py")], check=True, cwd=C.ROOT)


def report():
    import difflib
    import re
    import numpy as np
    from faster_whisper import WhisperModel
    final = C.ROOT / C.read(OUT / "qc.json")["file"]
    keep = C.ROOT / "keep"
    keep.mkdir(exist_ok=True)
    ff("-i", final, "-vf", "scale=1280:720", "-c:v", "libx264", "-preset", "medium", "-crf", 25, "-maxrate", "1500k", "-bufsize", "3000k",
       "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", keep / f"{PID}_preview_720p.mp4")
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(final), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout
    segs, _ = WhisperModel("medium", device="cpu", compute_type="int8").transcribe(np.frombuffer(pcm, np.int16).astype("f4") / 32768, language="fr", beam_size=5)
    heard = [[round(s.start, 1), round(s.end, 1), s.text.strip()] for s in segs]
    said = " ".join(b["narration"] for b in S.load(PID)["beats"])
    a, b = N.plain_words(said), N.plain_words(" ".join(h[2] for h in heard))
    share = sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) / len(a)
    rep = {"id": PID, "qc": C.read(OUT / "qc.json"), "words_heard_in_the_final_mix": round(share, 3), "heard": heard,
           "package": {k: C.read(C.folder(PID) / "package.json", {}).get(k) for k in ("title", "package_ok", "problems", "script_ready", "queries")},
           "status": C.project(PID)["status"]}
    (keep / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "heard"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    {"clips": clips, "voicecheck": voicecheck, "thumbs": thumbs, "report": report}[sys.argv[1]]() if sys.argv[1] != "voice" \
        else voice(int(sys.argv[2]), int(sys.argv[3]))
