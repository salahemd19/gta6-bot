"""Narration: per-beat voice files and a real timed transcript.

Voice sources, first available wins:
  1. recorded  - the owner's own recording, db/longform/projects/<id>/vo/beat_<n>.wav (the publishable option)
  2. piper     - the Short-Form TTS (env PIPER_VOICE, PIPER_DIR), same engine as cloud/factory.py speak()
  3. sapi      - Windows built-in voice (draft only: good enough to time an animatic, not to publish)
Then the full narration is transcribed with faster-whisper (word timings) into an SRT, which is what yt-chapters and
yt-edit read. If whisper is unavailable the SRT falls back to sentence timings estimated from word counts (labelled).
"""
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

from . import common as C
from . import script as S


def _dur(wav):
    with wave.open(str(wav)) as w:
        return w.getnframes() / w.getframerate()


def ffmpeg(*args, cwd=None, timeout=1800):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], cwd=cwd,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if r.returncode:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-800:])
    return r


def _sapi(text, wav, voice="Microsoft Zira Desktop", rate=0):
    if sys.platform != "win32":
        return False
    txt = Path(str(wav) + ".txt")
    txt.write_text(text, encoding="utf-8")
    ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          f"$s.SelectVoice('{voice}'); $s.Rate={rate}; $s.SetOutputToWaveFile('{wav}'); "
          f"$s.Speak([IO.File]::ReadAllText('{txt}')); $s.Dispose()")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=300)
    txt.unlink(missing_ok=True)
    return r.returncode == 0 and Path(wav).exists()


SHARED_VOICES = C.ROOT.parent / "shared" / "voices"  # VICECITY-INTEL/shared/voices, outside git
DEFAULT_VOICE = "en_US-ljspeech-medium"  # the voice the Shorts factory uses, so both formats sound the same


def _piper(text, wav):
    voice, data = os.environ.get("PIPER_VOICE"), os.environ.get("PIPER_DIR", ".")
    if not voice and (SHARED_VOICES / f"{DEFAULT_VOICE}.onnx").exists():
        voice, data = DEFAULT_VOICE, str(SHARED_VOICES)
    if not voice:
        return False
    r = subprocess.run([sys.executable, "-m", "piper", "-m", voice, "--data-dir", data,
                        "-f", str(wav), "--", text], capture_output=True, text=True, timeout=300)
    return r.returncode == 0 and Path(wav).exists()


def voice_beats(pid, fill_results=True):
    """One 48 kHz mono wav per beat. Returns [{beat, file, seconds, source}]."""
    s = S.load(pid)
    out_dir = C.folder(pid) / "r" / "vo"
    out_dir.mkdir(parents=True, exist_ok=True)
    rec_dir = C.folder(pid) / "vo"
    rows = []
    for item in S.narration_text(s, fill_results=fill_results):
        n, text = item["beat"], item["text"]
        final = out_dir / f"b{n:02d}.wav"
        raw = out_dir / f"b{n:02d}_raw.wav"
        rec = rec_dir / f"beat_{n}.wav"
        if rec.exists():
            src, ok = "recorded", True
            shutil.copy(rec, raw)
        elif _piper(text, raw):
            src, ok = "piper", True
        elif _sapi(text, raw):
            src, ok = "sapi (draft voice)", True
        else:
            src, ok = "none", False
        if ok:
            ffmpeg("-i", raw, "-ar", "48000", "-ac", "1", final)
            raw.unlink(missing_ok=True)
            secs = _dur(final)
        else:
            secs = S.words(text) / C.cfg()["words_per_minute"] * 60
            ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{secs:.2f}", final)
        rows.append({"beat": n, "file": str(final), "seconds": round(secs, 2), "source": src, "text": text})
    return rows


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"


def glossary(texts):
    """Proper nouns and game terms from the script, used to prompt whisper and to fix its spelling."""
    words = set()
    for t in texts:
        words |= set(re.findall(r"\b[A-Z][a-z]+(?:\s[A-Z][a-z]+)*\b", t))
    return sorted(w for w in words if len(w) > 3)


def fix_terms(text, terms):
    import difflib  # noqa: PLC0415
    singles = {w for t in terms for w in t.split()}
    out = []
    for tok in re.split(r"(\W+)", text):
        if tok.istitle() and tok not in singles:
            m = difflib.get_close_matches(tok, singles, n=1, cutoff=0.8)
            tok = m[0] if m else tok
        out.append(tok)
    return "".join(out)


def transcribe(wav, srt, fallback_segments=None, terms=()):
    """Whisper word timings -> SRT cues of <= 7 words. Returns ('whisper'|'estimated', cues)."""
    cues = []
    # use the cached model without contacting the hub (the hub check fails on this PC's SSL setup; CI may set 0)
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    try:
        from faster_whisper import WhisperModel  # noqa: PLC0415
        import numpy as np  # noqa: PLC0415
        model = WhisperModel(os.environ.get("WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
        # decode with ffmpeg ourselves: faster-whisper's own decoder breaks on newer PyAV versions
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                             capture_output=True, check=True).stdout
        audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
        segs, _ = model.transcribe(audio, language="en", word_timestamps=True, vad_filter=False,
                                  initial_prompt=("GTA 6. " + ", ".join(terms))[:800] if terms else None)
        words = [w for sg in segs for w in (sg.words or [])]
        chunk = []
        for w in words:
            chunk.append(w)
            if len(chunk) >= 7 or re.search(r"[.?!,]$", w.word.strip()):
                cues.append((chunk[0].start, chunk[-1].end, fix_terms("".join(x.word for x in chunk).strip(), terms)))
                chunk = []
        if chunk:
            cues.append((chunk[0].start, chunk[-1].end, fix_terms("".join(x.word for x in chunk).strip(), terms)))
        how = "whisper"
    except Exception as e:  # noqa: BLE001
        how = f"estimated ({type(e).__name__})"
        for start, end, text in fallback_segments or []:
            sents = re.split(r"(?<=[.?!])\s+", text)
            total = sum(len(x.split()) for x in sents) or 1
            t = start
            for x in sents:
                d = (end - start) * len(x.split()) / total
                cues.append((t, t + d, x))
                t += d
    with open(srt, "w", encoding="utf-8") as f:
        for i, (a, b, t) in enumerate(cues, 1):
            f.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{t}\n\n")
    return how, cues
