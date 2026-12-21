"""Narration: per-beat voice files and a real timed transcript.

Voice sources, first available wins:
  1. recorded   - the owner's own recording, db/longform/projects/<id>/vo/beat_<n>.wav
  2. chatterbox - Resemble AI Chatterbox (MIT), the most human voice; isolated venv in shared/voices (tts_chatterbox.py)
  French: voxcpm - VoxCPM2 (Apache-2.0), a designed synthetic narrator, best of several takes (tts_voxcpm.py)
  3. kokoro     - Kokoro-82M (Apache-2.0) via kokoro-onnx, natural and fast
  4. piper      - the Short-Form TTS (draft only for long-form)
  5. sapi       - Windows built-in voice (draft only)
  Order and settings: config/longform.json "narration".
Then the full narration is transcribed with faster-whisper (word timings) into an SRT, which is what yt-chapters and
yt-edit read. If whisper is unavailable the SRT falls back to sentence timings estimated from word counts (labelled).
"""
import hashlib
import json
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


CHATTERBOX_DIR = SHARED_VOICES / "chatterbox"
CHATTERBOX_MTL_DIR = SHARED_VOICES / "chatterbox_mtl"  # multilingual weights (French and 22 other languages)
CHATTERBOX_PY = SHARED_VOICES / ".venv-chatterbox" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
KOKORO_MODEL, KOKORO_VOICES = SHARED_VOICES / "kokoro-v1.0.onnx", SHARED_VOICES / "voices-v1.0.bin"


def _chatterbox(jobs, out_dir, lang="en"):
    """jobs: [(text, raw_wav)] -> the raw wavs produced. One worker process for all of them (the model loads once).
    English uses the English model; another language the multilingual one, with config narration.chatterbox_<lang>."""
    n = C.cfg()["narration"]
    if lang == "en":
        model_dir, conf, weights = CHATTERBOX_DIR, dict(n["chatterbox"]), "t3_cfg.safetensors"
    else:
        model_dir, conf, weights = CHATTERBOX_MTL_DIR, dict(n.get(f"chatterbox_{lang}") or n["chatterbox"]), \
            "t3_mtl23ls_v2.safetensors"
        conf["language"] = lang
    if not (CHATTERBOX_PY.exists() and (model_dir / weights).exists()):
        return set()
    if conf.get("voice_ref"):  # a reference clip in shared/voices sets the timbre (a synthetic voice, never a real person's)
        ref = SHARED_VOICES / conf["voice_ref"]
        if not ref.exists():
            return set()
        conf["voice_ref"] = str(ref)
    def tag(text):  # a finished wav carries this next to it: same text + same settings = reusable after an interruption
        return hashlib.sha1(json.dumps([text, conf], sort_keys=True).encode()).hexdigest()

    def done(text, w):
        side = Path(str(w) + ".done")
        return Path(w).exists() and Path(w).stat().st_size > 1000 and side.exists() and side.read_text() == tag(text)

    todo = [(t, w) for t, w in jobs if not done(t, w)]
    if todo:
        spec = out_dir / "chatterbox_jobs.json"
        spec.write_text(json.dumps({"model_dir": str(model_dir), **conf,
                                    "jobs": [{"text": t, "out": str(w), "tag": tag(t)} for t, w in todo]}), encoding="utf-8")
        subprocess.run([str(CHATTERBOX_PY), str(Path(__file__).with_name("tts_chatterbox.py")), str(spec)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=6 * 3600)
    return {str(w) for t, w in jobs if done(t, w)}


def _azure_credentials():
    """AZURE_SPEECH_KEY / AZURE_SPEECH_REGION from the environment, else from VICECITY-INTEL/.env (those two names
    only). Never printed or logged."""
    key, region = os.environ.get("AZURE_SPEECH_KEY"), os.environ.get("AZURE_SPEECH_REGION")
    env = C.ROOT.parent / ".env"
    if not (key and region) and env.exists():
        for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
            name, _, value = line.partition("=")
            value = value.strip().strip('"').strip("'")
            if name.strip() == "AZURE_SPEECH_KEY" and not key:
                key = value
            elif name.strip() == "AZURE_SPEECH_REGION" and not region:
                region = value
    return key, region


def azure_ssml(text, voice, lang, rate="0%", pitch="0%", say=None):
    """SSML for one beat. `say` maps written forms to how they are spoken (e.g. "GTA 6" -> "GTA six")."""
    from xml.sax.saxutils import escape  # noqa: PLC0415
    for written, spoken in (say or {}).items():
        text = text.replace(written, spoken)
    locale = {"fr": "fr-FR", "en": "en-US"}.get(lang, lang)
    return (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{locale}">'
            f'<voice name="{voice}"><prosody rate="{rate}" pitch="{pitch}">{escape(text)}</prosody></voice></speak>')


def _azure(jobs, out_dir, lang="en"):
    """Microsoft Azure neural voices (REST, no SDK). Config narration.azure_<lang> (else narration.azure):
    {"voice": "fr-FR-HenriNeural", "rate": "0%", "pitch": "0%", "say": {...}}. Needs the owner's Azure key."""
    n = C.cfg()["narration"]
    conf = n.get(f"azure_{lang}") or n.get("azure")
    key, region = _azure_credentials()
    if not (conf and key and region):
        return set()
    import requests  # noqa: PLC0415
    url = f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
    headers = {"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
               "X-Microsoft-OutputFormat": "riff-48khz-16bit-mono-pcm", "User-Agent": "vicecity-longform"}
    done = set()
    for text, w in jobs:
        ssml = azure_ssml(text, conf["voice"], lang, conf.get("rate", "0%"), conf.get("pitch", "0%"), conf.get("say"))
        r = requests.post(url, data=ssml.encode("utf-8"), headers=headers, timeout=120)
        if r.ok and len(r.content) > 1000:
            Path(w).write_bytes(r.content)
            done.add(str(w))
    return done


POCKET_PY = SHARED_VOICES / ".venv-pocket" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def spoken(text, say):
    """The text as the voice should read it (`say` maps written forms, e.g. "GTA 6" -> "GTA six"); captions keep the
    written form."""
    for written, sp in (say or {}).items():
        text = text.replace(written, sp)
    return text


def _pocket(jobs, out_dir, lang="en"):
    """Kyutai Pocket TTS (MIT code, CC BY 4.0 weights): a native-sounding voice on CPU, a few seconds per sentence.
    Config narration.pocket_<lang>: {"language": "french", "voice": "charles", "say": {...}}. Catalog voices only."""
    conf = C.cfg()["narration"].get(f"pocket_{lang}")
    if not (conf and POCKET_PY.exists()):
        return set()

    def tag(text):
        return hashlib.sha1(json.dumps([text, conf], sort_keys=True).encode()).hexdigest()

    def done(text, w):
        side = Path(str(w) + ".done")
        return Path(w).exists() and Path(w).stat().st_size > 1000 and side.exists() and side.read_text() == tag(text)

    todo = [(t, w) for t, w in jobs if not done(t, w)]
    if todo:
        spec = out_dir / "pocket_jobs.json"
        spec.write_text(json.dumps({"language": conf.get("language", "french"), "voice": conf["voice"],
                                    "jobs": [{"text": spoken(t, conf.get("say")), "out": str(w), "tag": tag(t)}
                                             for t, w in todo]}, ensure_ascii=False), encoding="utf-8")
        subprocess.run([str(POCKET_PY), str(Path(__file__).with_name("tts_pocket.py")), str(spec)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3 * 3600)
    return {str(w) for t, w in jobs if done(t, w)}


VOXCPM_PY = SHARED_VOICES / ".venv-voxcpm" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
VOXCPM_DIR = SHARED_VOICES / "voxcpm2"


def plain_words(text):
    """Words for comparing what was read with what was written: digits and accents never count as a difference."""
    import unicodedata  # noqa: PLC0415
    text = unicodedata.normalize("NFD", text.lower().replace("gta vi", "gta 6"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    names = {"1": "un", "2": "deux", "3": "trois", "4": "quatre", "5": "cinq", "6": "six", "7": "sept", "8": "huit",
             "33": "trente trois"}
    return " ".join(names.get(w, w) for w in re.findall(r"[a-z0-9]+", text)).split()


def take_score(text, heard, seconds):
    """0..1: how much of the script is heard, less a penalty when the take is far too slow or fast (a ramble or a
    skipped phrase)."""
    import difflib  # noqa: PLC0415
    a, b = plain_words(text), plain_words(heard)
    pace = len(a) / max(seconds, 0.1)
    return difflib.SequenceMatcher(None, "".join(a), "".join(b), autojunk=False).ratio() - (0.2 if not 1.6 <= pace <= 5.6 else 0)


def hear(model, wav, lang):
    import numpy as np  # noqa: PLC0415
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    segs, _ = model.transcribe(np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0, language=lang, beam_size=5)
    return " ".join(x.text.strip() for x in segs)


def _voxcpm(jobs, out_dir, lang="en"):
    """VoxCPM2 (Apache-2.0): a designed, synthetic narrator. Config narration.voxcpm_<lang>: {"voice_ref", "takes",
    "good", "cfg", "steps", "lufs", "max_pace" (words a second), "say", "pick"}. Each beat is read, checked by whisper against the script, and read
    again (up to "takes") while it scores under "good"; the best take wins. "pick" {"beat text start": take} overrides."""
    conf = C.cfg()["narration"].get(f"voxcpm_{lang}")
    if not (conf and VOXCPM_PY.exists() and (VOXCPM_DIR / "model.safetensors").exists()):
        return set()
    ref = SHARED_VOICES / conf["voice_ref"]
    if not ref.exists():
        return set()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    from faster_whisper import WhisperModel  # noqa: PLC0415
    ears = WhisperModel(os.environ.get("WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
    heard = {}  # wav of a beat -> [(score, take number, file, transcript)]

    def take(text, i):
        read = spoken(text, conf.get("say"))
        key = hashlib.sha1(json.dumps([read, conf["voice_ref"], conf["cfg"], conf["steps"]]).encode()).hexdigest()[:12]
        return read, out_dir / f"take_{key}_{i}.wav"

    for i in range(1, conf["takes"] + 1):
        todo = [(t, w) for t, w in jobs if max((r[0] for r in heard.get(str(w), [])), default=0) < conf["good"]]
        new = [{"text": take(t, i)[0], "seed": 11 * i, "out": str(take(t, i)[1])} for t, _ in todo if not take(t, i)[1].exists()]
        if new:
            spec = out_dir / "voxcpm_jobs.json"
            spec.write_text(json.dumps({"model_dir": str(VOXCPM_DIR), "voice_ref": str(ref), "cfg": conf["cfg"],
                                        "steps": conf["steps"], "jobs": new}, ensure_ascii=False), encoding="utf-8")
            subprocess.run([str(VOXCPM_PY), str(Path(__file__).with_name("tts_voxcpm.py")), str(spec)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=6 * 3600,
                           env={**os.environ, "PYTHONUTF8": "1"})
        for t, w in todo:
            f = take(t, i)[1]
            if f.exists():
                x = hear(ears, f, lang)
                heard.setdefault(str(w), []).append((round(take_score(t, x, _dur(f)), 3), i, f.name, x))
    report = []
    for t, w in jobs:
        rows = sorted(heard.get(str(w), []), key=lambda r: (-r[0], r[1]))
        if rows:
            forced = next((n for k, n in conf.get("pick", {}).items() if t.startswith(k)), None)
            best = next((r for r in rows if r[1] == forced), rows[0])
            pace = len(plain_words(t)) / _dur(out_dir / best[2])
            level(out_dir / best[2], w, conf["lufs"], tempo=min(1.0, max(0.85, conf.get("max_pace", 9) / pace)))
            report.append({"text": t, "best": best[1], "takes": rows})
    C.save(out_dir / "voxcpm_takes.json", report)
    return {str(w) for _, w in jobs if str(w) in heard}


def level(src, dst, lufs, tempo=1.0):
    """Silence trimmed at both ends, a rushed take slowed a little (same pitch), then one gain to the target loudness (no compression: the delivery stays intact)."""
    trim = "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.04"
    chain = f"{trim},areverse,{trim},areverse" + (f",rubberband=tempo={tempo:.3f}:formant=preserved" if tempo < 0.995 else "")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af", chain + ",apad=pad_dur=1,ebur128=peak=sample", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    now, peak = float(re.search(r"I:\s+(-?[\d.]+)", tail)[1]), float(re.search(r"Peak:\s+(-?[\d.]+)", tail)[1])
    ffmpeg("-i", src, "-af", f"{chain},volume={min(lufs - now, -1.0 - peak):.2f}dB", "-c:a", "pcm_s16le", dst)


def _kokoro(jobs, out_dir, lang="en"):
    if lang != "en" or not (KOKORO_MODEL.exists() and KOKORO_VOICES.exists()):
        return set()
    try:
        import soundfile as sf  # noqa: PLC0415
        from kokoro_onnx import Kokoro  # noqa: PLC0415
    except ImportError:
        return set()
    conf = C.cfg()["narration"]["kokoro"]
    k = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
    done = set()
    for text, w in jobs:
        a, sr = k.create(text, voice=conf["voice"], speed=conf.get("speed", 1.0),
                         lang="en-gb" if conf["voice"].startswith("b") else "en-us")
        sf.write(str(w), a, sr)
        done.add(str(w))
    return done


def _one_by_one(fn):  # piper and sapi are English voices here: they never read another language
    return lambda jobs, out_dir, lang="en": {str(w) for t, w in jobs if lang == "en" and fn(t, w)}


ENGINES = {"voxcpm": _voxcpm, "pocket": _pocket, "azure": _azure, "chatterbox": _chatterbox, "kokoro": _kokoro, "piper": _one_by_one(_piper), "sapi": _one_by_one(_sapi)}


def engine_settings(name):
    n = C.cfg()["narration"]
    return {"voxcpm": n.get("voxcpm_fr"), "pocket": n.get("pocket_fr"), "azure": n.get("azure_fr") or n.get("azure"), "chatterbox": n.get("chatterbox"), "kokoro": n.get("kokoro"),
            "piper": os.environ.get("PIPER_VOICE") or DEFAULT_VOICE}.get(name)


def voice_beats(pid, fill_results=True):
    """One 48 kHz mono wav per beat. Returns [{beat, file, seconds, source}].

    Order: the owner's recording, then the engines in config narration.engines (most human first). Each engine gets
    every beat still missing in one batch. A beat voiced by a draft engine (piper, sapi) is marked "(draft voice)"
    and retried on the next render, so a finished video never keeps a robotic voice by accident."""
    s = S.load(pid)
    narr = C.cfg()["narration"]
    out_dir = C.folder(pid) / "r" / "vo"
    out_dir.mkdir(parents=True, exist_ok=True)
    rec_dir = C.folder(pid) / "vo"
    rows, todo = {}, []
    order = narr.get(f"engines_{C.language(pid)}", narr["engines"])
    for item in S.narration_text(s, fill_results=fill_results):
        n, text = item["beat"], item["text"]
        final, raw, rec = out_dir / f"b{n:02d}.wav", out_dir / f"b{n:02d}_raw.wav", rec_dir / f"beat_{n}.wav"
        kf = out_dir / f"b{n:02d}.key"
        if rec.exists():
            shutil.copy(rec, raw)
            todo.append((n, text, final, raw, kf, "recorded"))
            continue
        if final.exists() and kf.exists():  # same text, first-choice engine, same settings: reuse. A beat voiced by a
            # fallback is tried again, so a change of voice never leaves two narrators in one video
            c = json.loads(kf.read_text(encoding="utf-8"))
            if c.get("source") == order[0] and c.get("key") == _voice_key(text, rec, c["source"]):
                rows[n] = {"beat": n, "file": str(final), "seconds": c["seconds"], "source": c["source"], "text": text}
                continue
        todo.append((n, text, final, raw, kf, None))
    pending = [t for t in todo if t[5] is None]
    for name in order:
        if not pending:
            break
        made = ENGINES[name]([(t[1], t[3]) for t in pending], out_dir, C.language(pid))
        todo = [(*t[:5], name) if t[5] is None and str(t[3]) in made else t for t in todo]
        pending = [t for t in todo if t[5] is None]
    for n, text, final, raw, kf, src in todo:
        if src:
            ffmpeg("-i", raw, "-ar", "48000", "-ac", "1", final)
            raw.unlink(missing_ok=True)
            Path(str(raw) + ".done").unlink(missing_ok=True)
            secs = _dur(final)
        else:
            src, secs = "none", S.words(text) / C.cfg()["words_per_minute"] * 60
            ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{secs:.2f}", final)
        label = f"{src} (draft voice)" if src in narr["draft_engines"] else src
        rows[n] = {"beat": n, "file": str(final), "seconds": round(secs, 2), "source": label, "text": text}
        kf.write_text(json.dumps({"key": _voice_key(text, rec_dir / f"beat_{n}.wav", src), "source": src,
                                  "seconds": round(secs, 2)}), encoding="utf-8")
    return [rows[k] for k in sorted(rows)]


def _voice_key(text, rec, engine="recorded"):
    st = [rec.stat().st_size, int(rec.stat().st_mtime)] if rec.exists() else None
    return hashlib.sha1(json.dumps([text, st, engine, engine_settings(engine)], sort_keys=True).encode()).hexdigest()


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


def norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


def align(script, timed):
    """Script words carrying whisper's timings. `timed` is [(start, end, word)]. Whisper mishears names ("Rockstar" ->
    "Rock stur", "macaques" -> "macx"), but the script is what was read, so the caption text comes from the script
    and only the timing from whisper. Unmatched script words are spread between their matched neighbours. Returns
    None when the two disagree too much (the recording does not follow the script): keep whisper's text then."""
    import difflib  # noqa: PLC0415
    toks = script.split()
    a, b = [norm(x) for x in toks], [norm(w) for _, _, w in timed]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if not toks or sm.ratio() < 0.6:
        return None
    at = [None] * len(toks)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            at[blk.a + k] = timed[blk.b + k][:2]
    i = 0
    while i < len(toks):
        if at[i] is None:
            j = i
            while j < len(toks) and at[j] is None:
                j += 1
            lo = at[i - 1][1] if i else (timed[0][0] if timed else 0.0)
            hi = at[j][0] if j < len(toks) else (timed[-1][1] if timed else lo)
            step = max(hi - lo, 0.0) / (j - i)
            for k in range(i, j):
                at[k] = (lo + step * (k - i), lo + step * (k - i + 1))
            i = j
        else:
            i += 1
    return [(s, e, w) for (s, e), w in zip(at, toks)]


def transcribe(wav, srt, fallback_segments=None, terms=(), script=None, lang="en"):
    """Whisper word timings -> SRT cues of <= 7 words. With `script` (the exact text that was voiced) the cue text is
    the script's, timed by whisper (see align). Returns ('whisper'|'whisper+script'|'estimated', cues)."""
    cache = Path(srt).with_suffix(".cues.json")
    key = hashlib.sha1(Path(wav).read_bytes() + json.dumps([script, list(terms), lang]).encode()).hexdigest() \
        if Path(wav).exists() else None
    if key and cache.exists() and Path(srt).exists():  # same audio, same script: the transcript cannot change
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("key") == key:
            return c["how"], [tuple(x) for x in c["cues"]]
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
        segs, _ = model.transcribe(audio, language=lang, word_timestamps=True, vad_filter=False,
                                  initial_prompt=("GTA 6. " + ", ".join(terms))[:800] if terms else None)
        timed = [(w.start, w.end, w.word.strip()) for sg in segs for w in (sg.words or [])]
        aligned = align(script, timed) if script else None
        how = "whisper+script" if aligned else "whisper"
        chunk = []
        for w in aligned or timed:
            chunk.append(w)
            if len(chunk) >= 7 or re.search(r"[.?!,:]$", w[2]):
                cues.append((chunk[0][0], chunk[-1][1], " ".join(x[2] for x in chunk)))
                chunk = []
        if chunk:
            cues.append((chunk[0][0], chunk[-1][1], " ".join(x[2] for x in chunk)))
        if not aligned:
            cues = [(s, e, fix_terms(x, terms)) for s, e, x in cues]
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
    if key and how.startswith("whisper"):
        cache.write_text(json.dumps({"key": key, "how": how, "cues": cues}), encoding="utf-8")
    return how, cues
