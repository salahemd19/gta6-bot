"""Narrated Shorts made entirely in the cloud (owner, 25 Dec 2026: "all the process on the cloud, no laptop").

  python cloud/narrated.py publish [--n 16]   frame sheets of clips worth a story, on the branch `narration-queue`
  python cloud/narrated.py daily [--dry]      take the scripts the cloud writer pushed, make and submit the videos
  python cloud/narrated.py make FILE [--dry]  the same from a local script file

Who does what: this file finds clips and draws sheets (narrated.yml, evening); a Claude cloud task looks at them, researches
and writes scripts (ops/cloud_narration_prompt.md) on `claude/narration-scripts`; this file reads that file as DATA, checks
every field, speaks it (VoxCPM2, a synthetic French voice), edits, runs the automatic QC and queues it (narrated.yml, night).
Fewer good scripts means fewer narrated videos: raw production is off (production.enabled, owner, 31 Dec).
"""
import argparse
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import wave
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import autoqc  # noqa: E402
import contentdb  # noqa: E402
import factory  # noqa: E402
import intelligence  # noqa: E402
import lang  # noqa: E402
import publisher as P  # noqa: E402
import raw  # noqa: E402
import review  # noqa: E402
import safety  # noqa: E402

QUEUE_BRANCH, SCRIPT_BRANCH, SCRIPT_FILE = "narration-queue", "claude/narration-scripts", "scripts/latest.json"
OUT = ROOT / "work" / "narration"
TOPICS = ROOT / "db" / "narrated_topics.json"    # what was already told, so no subject comes back
VOICE_DIR = Path(os.environ.get("VCI_VOICE_DIR") or ROOT.parent / "shared" / "voices")
VOICE = {"ref": "voxcpm_fr_grave.wav", "cfg": 2.0, "steps": 10, "takes": 5, "good": 0.93, "accept": 0.8, "lufs": -20,
         "max_pace": 3.9, "say": {"GTA 6": "gé-té-a six", "GTA VI": "gé-té-a six"}}
W, H, FPS = 1080, 1920, 60
GAP, TAIL = 0.14, 0.5
COLORS = {"yellow": "&H0000D7FF", "red": "&H003030FF", "green": "&H0050E080", "white": "&H00FFFFFF"}
SERIES = ("SECRET", "ARGENT", "VRAI OU FAUX", "ASTUCE", "HISTOIRE")
LABELS = {"COMMUNITY DISCOVERY": "Découvert par les joueurs, pas confirmé par Rockstar", "VISIBLE ON SCREEN": ""}
HYPE = re.compile(r"incroyable|dingue|\bfou\b|épique|abonne|lien en bio|https?:|www\.|@", re.I)
STORY = re.compile(r"secret|easter|\begg|argent|money|\bcash|ovni|\bufo\b|alien|astuce|glitch|\bbug\b|trésor|treasure|caché|hidden|"
                   r"fantôme|ghost|bigfoot|satan|mystery|mystère|trophy|trophée|legendary|légendaire|rare", re.I)
SKIP = re.compile(r"nud|sex|strip|gore|trailer|cutscene|cinemat|not gta|menu|loading|too dark|real life|"
                  r"nothing happens|no event|aucun événement|mineur ou absent", re.I)
FRAMES = (6, 4)


# ------------------------------------------------------------------ 1. clips for the writer
def pool(db, revs, used):
    out = []
    for r in db.values():
        if (not r.get("media_url") or r.get("used_in") or r["content_id"] in used or r.get("rights") not in contentdb.PUBLISHABLE
                or r.get("status") not in ("analysed", "rejected_review") or r.get("authenticity") == "not_gta6"
                or float(r.get("duration") or 0) < 20):
            continue
        rv = revs.get(r["content_id"]) or {}
        if rv.get("not_gta6") or SKIP.search(f"{rv.get('reason', '')} {r.get('title', '')}") or autoqc.official(r, rv):
            continue
        out.append(r)
    return out


def said(r):
    return " ".join(str(x[2]) for x in ((r.get("analysis") or {}).get("speech") or {}).get("segments") or [])


def clip_title(r):
    """The clip's own title. A stream title ("(!drops) EASTER EGGS | DAY 5") says nothing about this moment."""
    t = str(r.get("title") or "")
    return "" if re.search(r"![a-z]|\||\b(?:drops|giveaway|playthrough|!?socials|day \w+)\b", t, re.I) else t


def discovery(r):
    """How much a clip looks like something found: 2 = its title says so, 1 = only the speech does."""
    return 2 if STORY.search(clip_title(r)) else 1 if len(STORY.findall(said(r))) >= 2 else 0


def rank(r, revs):
    rv = revs.get(r["content_id"]) or {}
    strength = (rv.get("strength") or 7) if rv.get("verdict") == "keep" else 0
    return (3 * discovery(r) + strength / 2 + min(3, len(str(int(r.get("views") or 0))) - 1)
            + (r.get("scores") or {}).get("total", 0) / 5 + (1 if review.french(r) else 0))


def mixed(rows, revs):
    """Half discoveries, half strong reviewed moments, alternating: a day without a find still has a story to tell."""
    kept = lambda r: (revs.get(r["content_id"]) or {}).get("verdict") == "keep"
    a = [r for r in rows if discovery(r) and not kept(r)]
    b = [r for r in rows if kept(r)]
    out = [x for pair in zip(a, b) for x in pair]
    return out + a[len(b):] + b[len(a):]


def recent_queue():
    """Clips shown to the writer on the last days: a clip that inspired nothing is not shown again."""
    return {c for q in P.load(TOPICS, {}).get("shown", [])[-10:] for c in q["clips"]}


def told():
    return P.load(TOPICS, {}).get("told", [])


def sheet(f, length, path, start=0.0):
    cols, rows = FRAMES
    step = length / (cols * rows)
    vf = (f"fps=1/{step:.3f},scale=320:180:force_original_aspect_ratio=decrease:force_divisible_by=2,"
          f"pad=320:180:(ow-iw)/2:(oh-ih)/2,tile={cols}x{rows}:padding=3:color=magenta")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", str(f), "-vf", vf, "-frames:v", "1", str(path)])
    return r.returncode == 0 and path.exists()


def queue(n):
    db, revs, used = contentdb.load(), intelligence.reviews(), factory.used_sources()
    shown = recent_queue()
    rows = mixed(sorted((r for r in pool(db, revs, used) if r["content_id"] not in shown), key=lambda r: -rank(r, revs)), revs)
    shutil.rmtree(OUT / "queue", ignore_errors=True)
    (OUT / "queue").mkdir(parents=True)
    clips, creators, tries = [], {}, 0
    for r in rows:
        if len(clips) == n or tries >= n * 3:
            break
        if creators.get(r["creator"], 0) >= 2:
            continue
        tries += 1
        f = intelligence.media_for(r, None)
        if not f:
            continue
        w, h, _, dur = raw.probe(f)
        dur = min(dur, 60)
        if h < 720 or w < h or dur < 15:
            continue
        parts = 2 if dur > 32 else 1  # a long clip gets two sheets: a frame every 1.3 s or closer, or details are missed
        names = [f"clip{len(clips) + 1:02d}{'ab'[k] if parts > 1 else ''}.jpg" for k in range(parts)]
        if not all([sheet(f, dur / parts, OUT / "queue" / x, k * dur / parts) for k, x in enumerate(names)]):
            continue
        creators[r["creator"]] = creators.get(r["creator"], 0) + 1
        speech = (((r.get("analysis") or {}).get("speech") or {}).get("segments") or [])[:20]
        clips.append({"id": r["content_id"], "sheets": [{"file": x, "from_s": round(k * dur / parts, 2)} for k, x in enumerate(names)], "creator": r["creator"], "title": r.get("title"), "views": r.get("views"),
                      "seconds": round(dur, 1), "seconds_per_frame": round(dur / parts / (FRAMES[0] * FRAMES[1]), 2), "speech": speech,
                      "earlier_review": (revs.get(r["content_id"]) or {}).get("action_fr") or (revs.get(r["content_id"]) or {}).get("reason")})
    seen = [r for r in P.lines(ROOT / "db" / "metrics.jsonl") if r.get("platform") == "youtube" and r.get("title")]
    last = {r["key"]: {"title": r["title"], "views": r.get("views")} for r in seen}
    best = sorted(last.values(), key=lambda x: -(x["views"] or 0))[:10]
    return {"clips": clips, "wanted": int(P.cfg()["production"].get("narrated_daily", 0)), "already_told": told()[-60:],
            "recent_titles": [i.get("title") for i in P.load(P.MANIFEST, [])[-40:]], "best_so_far": best}


def publish(n):
    q = queue(n)
    if not q["clips"]:
        return "no clip for a story"
    q["queue_id"] = dt.datetime.now(dt.timezone.utc).strftime("n%Y%m%d-%H%M%S")
    folder = OUT / "queue"
    (folder / "queue.json").write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    names = sorted([x["file"] for c in q["clips"] for x in c["sheets"]] + ["queue.json"])
    tree = "".join(f"100644 blob {review.must('hash-object', '-w', str(folder / x))}\t{x}\n" for x in names)
    commit = review.must("commit-tree", review.must("mktree", text_in=tree), "-m", f"narration queue {q['queue_id']}")
    review.must("push", "-f", "origin", f"{commit}:refs/heads/{QUEUE_BRANCH}")
    book = P.load(TOPICS, {})
    book.setdefault("shown", []).append({"queue": q["queue_id"], "clips": [c["id"] for c in q["clips"]]})
    book["shown"] = book["shown"][-30:]
    P.save(TOPICS, book)
    return f"published {len(q['clips'])} clips as {q['queue_id']}"


# ------------------------------------------------------------------ 2. the script is data: check everything
def problems(v, by, used, titles=()):
    """Why a script cannot be made (empty list = fine)."""
    why = []
    if not isinstance(v, dict):
        return ["a video must be an object"]
    text = lambda x, n: isinstance(x, str) and 0 < len(x.strip()) <= n
    if v.get("series") not in SERIES:
        why.append(f"series must be one of {', '.join(SERIES)}")
    if not text(v.get("title_fr"), 90) or HYPE.search(v.get("title_fr") or "") or "GTA 6" not in (v.get("title_fr") or ""):
        why.append("title_fr: 1-90 characters, names GTA 6, no hype word")
    elif v["title_fr"].lower() in {str(t).lower() for t in titles}:
        why.append("title already used")
    if not text(v.get("topic"), 120):
        why.append("topic is missing")
    if v.get("claim") not in LABELS:
        why.append(f"claim must be one of {', '.join(LABELS)}")
    if v.get("category") not in review.CATEGORIES:
        why.append("category must be one of the six pillars")
    facts = v.get("facts") if isinstance(v.get("facts"), list) else []
    solid = []
    for f in facts:
        urls = f.get("urls") if isinstance(f, dict) else None
        ok = isinstance(urls, list) and all(isinstance(u, str) and u.startswith("https://") and len(u) < 400 for u in urls)
        hosts = {urlparse(u).netloc.lower().removeprefix("www.") for u in urls} if ok else set()
        solid.append(bool(ok and text(f.get("fact"), 400) and len(hosts) >= 2))
    lines = v.get("lines")
    if not isinstance(lines, list) or not 5 <= len(lines) <= 11:
        return why + ["5 to 11 lines are needed"]
    words, clips = 0, set()
    for n, x in enumerate(lines, 1):
        if not isinstance(x, dict) or not text(x.get("text"), 190) or not re.search(r"[.?!]$", x["text"].strip()):
            why.append(f"line {n}: a sentence of 190 characters at most, ending with . ? or !")
            continue
        if HYPE.search(x["text"]) or re.search(r"\d", re.sub(r"GTA 6", "", x["text"])):
            why.append(f"line {n}: hype word, link, or a digit (write numbers in words; digits go in \"caption\")")
        if "caption" in x and not text(x["caption"], 190):
            why.append(f"line {n}: caption")
        words += len(x["text"].split())
        b = x.get("basis")
        if not (b == "frames" or b == "question" or (isinstance(b, int) and not isinstance(b, bool) and 0 <= b < len(solid) and solid[b])):
            why.append(f"line {n}: basis must be \"frames\", \"question\", or the index of a fact with links from 2 different sites")
        if isinstance(b, int) and v.get("claim") != "COMMUNITY DISCOVERY":
            why.append(f"line {n}: a researched fact makes the claim a COMMUNITY DISCOVERY")
        shots = x.get("shots")
        if not isinstance(shots, list) or not 1 <= len(shots) <= 2:
            why.append(f"line {n}: 1 or 2 shots")
            continue
        for s in shots:
            rec = by.get(s.get("clip")) if isinstance(s, dict) else None
            num = lambda k: isinstance(s.get(k), (int, float)) and not isinstance(s.get(k), bool)
            if not rec:
                why.append(f"line {n}: unknown clip")
            elif not (num("start") and 0 <= s["start"] <= min(float(rec.get("duration") or 0), 60) - 1.5
                      and num("focus_x") and 0 <= s["focus_x"] <= 1):
                why.append(f"line {n}: start must be inside the clip and focus_x between 0 and 1")
            else:
                clips.add(rec["content_id"])
        st = x.get("stamp")
        if st is not None and not (isinstance(st, dict) and text(st.get("text"), 24) and st.get("color") in COLORS):
            why.append(f"line {n}: stamp needs a text of 24 characters at most and a colour ({', '.join(COLORS)})")
    if not (isinstance(lines[0], dict) and lines[0].get("stamp")):  # owner, 31 Dec: the event or question is on screen at once
        why.append("line 1: stamp is needed (the event or the question, in big letters)")
    if not 45 <= words <= 120:
        why.append(f"{words} words; 45 to 120 are needed (about 20 to 45 s)")
    risk = v.get("risk") if isinstance(v.get("risk"), dict) else {}
    for c in clips:
        r = by[c]
        if r.get("rights") not in contentdb.PUBLISHABLE or r.get("used_in") or c in used or r.get("authenticity") == "not_gta6":
            why.append(f"{c}: not available (rights, already used, or not GTA 6)")
        if not (isinstance(risk.get(c), dict) and set(safety.FLAGS) <= set(risk[c]) and all(isinstance(x, bool) for x in risk[c].values())):
            why.append(f"{c}: risk needs every flag ({', '.join(safety.FLAGS)})")
        elif risk[c]["sexual"]:
            why.append(f"{c}: sexual content")
    return why


def ass_safe(t):
    return re.sub(r"[{}\\\r\n]", " ", str(t)).strip()


# ------------------------------------------------------------------ 3. voice
def seconds(f):
    with wave.open(str(f)) as w:
        return w.getnframes() / w.getframerate()


def plain(text):
    text = unicodedata.normalize("NFD", text.lower().replace("gta vi", "gta 6"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    small = dict(zip("0123456789", "zero un deux trois quatre cinq six sept huit neuf".split()))
    return "".join(small.get(w, w) for w in re.findall(r"[a-z0-9]+", text))


def take_score(text, heard, length):
    pace = len(text.split()) / max(length, 0.1)
    return difflib.SequenceMatcher(None, plain(text), plain(heard), autojunk=False).ratio() - (0.2 if not 1.6 <= pace <= 5.6 else 0)


_ears = None


def listen(f):
    """[(word, start, end)] heard in a wav."""
    global _ears
    if _ears is None:
        from faster_whisper import WhisperModel
        _ears = WhisperModel(os.environ.get("WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
    segs, _ = _ears.transcribe(np.frombuffer(pcm, np.int16).astype(np.float32) / 32768, language="fr", word_timestamps=True)
    return [(w.word, w.start, w.end) for s in segs for w in s.words or []]


def level(src, dst, pace):
    trim = "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.04"
    tempo = min(1.0, max(0.85, VOICE["max_pace"] / pace))
    chain = f"{trim},areverse,{trim},areverse" + (f",atempo={tempo:.3f}" if tempo < 0.995 else "")
    log = factory.run(["ffmpeg", "-hide_banner", "-i", src, "-af", chain + ",apad=pad_dur=1,ebur128=peak=sample", "-f", "null", "-"]).stderr
    tail = log[log.rfind("Summary:"):]
    now, peak = (float(re.search(p + r":\s+(-?[\d.]+)", tail)[1]) for p in ("I", "Peak"))
    factory.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", f"{chain},volume={min(VOICE['lufs'] - now, -1 - peak):.2f}dB",
                 "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", dst])


def speak(lines, work, spare_last=False):
    """One wav per line: read, checked by whisper against the text, read again while unclear; the best take wins."""
    win = sys.platform == "win32"
    py = VOICE_DIR / ".venv-voxcpm" / ("Scripts/python.exe" if win else "bin/python")
    ref = VOICE_DIR / "refs" / VOICE["ref"]
    for need in (py, ref, VOICE_DIR / "voxcpm2" / "model.safetensors"):
        if not need.exists():
            raise RuntimeError(f"voice engine incomplete: {need.name} is missing")
    best, kept = {}, OUT / "vo"  # a take is kept: a failure later on does not cost the reading again
    kept.mkdir(parents=True, exist_ok=True)
    for take in range(1, VOICE["takes"] + 1):
        todo = [i for i in range(len(lines)) if best.get(i, (0,))[0] < VOICE["good"]]
        if not todo:
            break
        jobs = []
        for i in todo:
            text = lines[i]
            for a, b in VOICE["say"].items():
                text = text.replace(a, b)
            jobs.append({"text": text, "seed": 11 * take, "out": str(kept / f"{hashlib.sha1(json.dumps([text, VOICE['ref'], VOICE['cfg'], VOICE['steps']]).encode()).hexdigest()[:12]}_{take}.wav")})
        spec = work / "voice_jobs.json"
        spec.write_text(json.dumps({"model_dir": str(VOICE_DIR / "voxcpm2"), "voice_ref": str(ref), "cfg": VOICE["cfg"],
                                    "steps": VOICE["steps"], "jobs": [j for j in jobs if not Path(j["out"]).exists()]}, ensure_ascii=False), encoding="utf-8")
        # the worker has its own folder: next to it, cloud/packaging.py would hide a library it needs
        r = subprocess.run([str(py), str(HERE / "voice" / "tts_voxcpm.py"), str(spec)], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=3600, env={**os.environ, "PYTHONUTF8": "1"})
        if r.returncode:
            raise RuntimeError(f"voice engine failed: {r.stderr[-400:]}")
        for i, j in zip(todo, jobs):
            heard = " ".join(w for w, *_ in listen(j["out"]))
            score = take_score(lines[i], heard, seconds(j["out"]))
            if score > best.get(i, (0,))[0]:
                best[i] = (round(score, 3), j["out"], heard)
        print(f"take {take}: {[best.get(i, (0,))[0] for i in range(len(lines))]}", flush=True)
    weak = [i + 1 for i in range(len(lines)) if best.get(i, (0,))[0] < VOICE["accept"]]
    if spare_last and weak == [len(lines)]:  # only the closing question is unclear: the video ends without it
        lines, weak = lines[:-1], []
    if weak:
        raise SystemExit(f"voice unclear on line(s) {weak}: {[best.get(i - 1, (0, '', ''))[2] for i in weak]}")
    wavs = []
    for i, text in enumerate(lines):
        dst = work / f"line_{i:02d}.wav"
        level(best[i][1], dst, len(text.split()) / seconds(best[i][1]))
        wavs.append(dst)
    return wavs, [best[i][0] for i in range(len(lines))]


# ------------------------------------------------------------------ 4. captions
def timed(wav, text):
    """Script words with times: whisper gives the clock, the script gives the spelling."""
    text = re.sub(r" ([?!:;»])", "\u00a0\\1", re.sub(r"(\d) (\d)", "\\1\u00a0\\2", text))
    heard, toks, total = listen(wav), text.split(" "), seconds(wav)
    heard = heard or [("x", 0, total)]
    sizes = [max(len(w.strip()), 1) for w, *_ in heard]
    marks, c = [(0, heard[0][1])], 0
    for (_, _, end), k in zip(heard, sizes):
        c += k
        marks.append((c / sum(sizes), end))

    def at(f):
        for (a, ta), (b, tb) in zip(marks, marks[1:]):
            if f <= b:
                return ta + (tb - ta) * (f - a) / max(b - a, 1e-6)
        return marks[-1][1]
    out, c, n = [], 0, sum(map(len, toks))
    for t in toks:
        out.append((t, at(c / n), at((c + len(t)) / n)))
        c += len(t)
    return out


def groups(words):
    out, cur = [], []
    for w in words:
        cur.append(w)
        if sum(len(x[0]) + 1 for x in cur) >= 14 or re.search(r"[.,?!:]$", w[0]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    merged = []
    for g in out:  # no orphan word of one or two letters
        if merged and sum(len(x[0]) for x in g) <= 2:
            merged[-1] = merged[-1] + g
        else:
            merged.append(g)
    return merged


def fit_size(text, size, width=960):
    """Anton is about 0.47 em wide per character: a long text gets smaller so that it never touches the edges."""
    return int(min(size, width / max(1, len(text)) / 0.47))


def subtitles(path, v, wavs, starts, lengths, credits, total):
    ev, subs = [], []
    for i, line in enumerate(v["lines"]):
        gs = groups(timed(wavs[i], ass_safe(line.get("caption") or line["text"])))
        t, d = starts[i], lengths[i]
        for j, g in enumerate(gs):
            a = t + g[0][1] if j else t
            b = t + gs[j + 1][0][1] if j + 1 < len(gs) else t + d
            b = min(max(b, a + 0.12), t + d)
            if subs and a < subs[-1][1]:
                a = subs[-1][1]
            if b <= a:
                continue
            txt = " ".join(x[0] for x in g).upper().rstrip(".,:")
            subs.append([round(a, 3), round(b, 3), txt])
            fs = fit_size(txt, 124)
            ev.append(f"Dialogue: 1,{factory.ts(a)},{factory.ts(b)},Cap,,0,0,0,,{{\\pos(540,1370)\\fs{fs}\\fscx88\\fscy88\\t(0,90,\\fscx100\\fscy100)}}{txt}")
        if line.get("stamp"):
            txt, col = ass_safe(line["stamp"]["text"]).upper(), COLORS[line["stamp"]["color"]]
            ev.append(f"Dialogue: 2,{factory.ts(t + 0.05 * d if i else 0)},{factory.ts(t + d)},Stamp,,0,0,0,,{{\\an5\\pos(540,520)\\fs{fit_size(txt, 170)}\\c{col}&"
                      f"\\fscx140\\fscy140\\alpha&H60&\\t(0,130,\\fscx100\\fscy100\\alpha&H00&)}}{txt}")
    for a, b, who in credits:
        ev.append(f"Dialogue: 1,{factory.ts(a)},{factory.ts(b)},Cred,,0,0,0,,Clip : {ass_safe(who)}")
    note = LABELS[v["claim"]]
    if note:
        ev.append(f"Dialogue: 0,{factory.ts(total * .5)},{factory.ts(total)},Cred,,0,0,326,,{note}")
    head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "", "[V4+ Styles]",
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
            "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
            "Style: Cap,Anton,124,&H00FFFFFF,&H0,&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,7,3,5,40,40,0,1",
            "Style: Stamp,Anton,100,&H00FFFFFF,&H0,&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,9,5,5,40,40,0,1",
            "Style: Tag,Anton,56,&H00000000,&H0,&H0000D7FF,&H0000D7FF,0,0,0,0,100,100,2,0,3,14,0,8,40,40,170,1",
            "Style: Cred,Anton,42,&H20FFFFFF,&H0,&H80000000,&H0,0,0,0,0,100,100,1,0,1,3,0,8,40,40,268,1", "", "[Events]",
            "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
            f"Dialogue: 0,{factory.ts(0)},{factory.ts(total)},Tag,,0,0,0,,{v['series']}  •  GTA 6"]
    path.write_text("\n".join(head + ev) + "\n", encoding="utf-8")
    return subs


# ------------------------------------------------------------------ 5. picture and sound
LAYOUTS = ("tall", "close", "inner", "whole")


def segment(src, start, frames, focus, out, layout="tall", sound=True):
    """One shot. tall: full height. close: 1.32 x closer on the top of the picture, so that the bottom quarter (game subtitles,
    streamer captions) is outside. inner: as close, on the middle (the game's cinematic black bars are outside). whole: the whole 16:9 picture over a blurred copy."""
    dur = frames / FPS
    if layout == "whole":
        vf = (f"fps={FPS},split[a][b];[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,gblur=sigma=14,"
              f"eq=brightness=-0.12,scale={W}:{H}[bg];[b]scale={W}:-2:flags=lanczos[fg];[bg][fg]overlay=0:660,setsar=1,format=yuv420p")
    else:
        zoom, top = {"tall": (1.0, 0.35), "close": (1.32, 0.02), "inner": (1.32, 0.5)}[layout]
        vf = (f"fps={FPS},scale=w=-2:h='trunc({H}*{zoom}*(1+0.05*n/{frames})/2)*2':eval=frame:flags=lanczos,"
              f"crop={W}:{H}:'min(max(iw*{focus:.3f}-{W // 2},0),iw-{W})':'(ih-{H})*{top}',setsar=1,format=yuv420p")
    af = f"aresample=48000,apad=whole_dur={dur + 0.1:.3f}" + ("" if sound else ",volume=0")
    factory.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", src, "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]",
                 "-map", "0:a", "-frames:v", frames, "-af", af, "-ac", "2", "-t", f"{dur:.4f}", "-c:v", "libx264", "-crf", "17",
                 "-preset", "fast", "-c:a", "pcm_s16le", out])


def clean(f):
    """No text cut at the edge and no black bars, on more than one frame of this shot."""
    return (len(autoqc.edge_hits(f, fps=4)) < 2
            and sum(share >= autoqc.BAR_SHARE for _, share in autoqc.bars(f)[0]) < 2)


def place(shots, d, dur_of, busy):
    """[(clip, start, length, focus)] for one line. A shot that would run past the end of its clip starts earlier."""
    out = []
    for s in shots:
        length = d / len(shots)
        end = dur_of[s["clip"]] - 0.1
        if length > end:
            raise SystemExit(f"{s['clip']}: the clip is shorter than the line")
        start = min(float(s["start"]), end - length)
        out.append((s["clip"], max(0.0, start), length, float(s["focus_x"])))
        busy.append((s["clip"], start, start + length))
    return out


def repeated(busy):
    """Share of the video that shows the same seconds of a clip twice."""
    total = sum(b - a for _, a, b in busy)
    twice = sum(max(0, min(b, y) - max(a, x)) for i, (c, a, b) in enumerate(busy) for (k, x, y) in busy[:i] if k == c)
    return twice / max(total, 0.1)


def produce(v, name, dry=False):
    started = dt.datetime.now()
    db, used = contentdb.load(), factory.used_sources()
    by, revs = factory.index(db), intelligence.reviews()
    why = problems(v, by, used, [i.get("title") for i in P.load(P.MANIFEST, [])] + [t.get("title") for t in told()])
    if why:
        raise SystemExit("script refused: " + "; ".join(why))
    work = factory.OUT / name
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    ids = list(dict.fromkeys(s["clip"] for x in v["lines"] for s in x["shots"]))
    files, info = {}, {}
    for c in ids:
        files[c] = intelligence.media_for(by[c], None)
        if not files[c]:
            raise SystemExit(f"{c}: the clip cannot be downloaded any more")
        info[c] = raw.probe(files[c])
    wavs, scores = speak([x["text"] for x in v["lines"]], work, spare_last=v["lines"][-1]["basis"] == "question")
    v = {**v, "lines": v["lines"][:len(wavs)]}
    starts, lengths, t = [], [], 0.0
    for i, w in enumerate(wavs):
        d = seconds(w) + GAP + (TAIL if i == len(wavs) - 1 else 0)
        starts.append(t)
        lengths.append(d)
        t += d
    total = round(t, 3)
    busy, parts, credits, layouts, clock = [], [], [], [], 0.0
    fr = lambda x: round(x * FPS)
    for i, x in enumerate(v["lines"]):
        for c, start, length, focus in place(x["shots"], lengths[i], {k: q[3] for k, q in info.items()}, busy):
            n = fr(clock + length) - fr(clock)
            out = work / f"seg_{len(parts):02d}.mov"
            song, _ = autoqc.song_share(files[c], max(0, start - 1), min(info[c][3], start + max(length, 5)))
            quiet = song >= autoqc.SONG_SHARE or (revs.get(c) or {}).get("radio") is True
            for layout in LAYOUTS:  # the first layout with no cut text and no black bars
                segment(files[c], start, n, focus, out, layout, sound=not quiet)
                if layout == LAYOUTS[-1] or clean(out):
                    break
            layouts.append({"clip": c, "start": round(start, 2), "len": round(length, 2), "layout": layout, "muted_song": quiet})
            credits.append((clock, clock + length, by[c]["creator"]))
            parts.append(out)
            clock += length
    if sum(x["len"] for x in layouts if x["layout"] == "whole") > 0.2 * total:
        raise SystemExit("text on screen in most shots: the small whole picture would fill the video")
    if repeated(busy) > 0.25:
        raise SystemExit(f"{repeated(busy):.0%} of the video repeats the same seconds")
    subs = subtitles(work / "subs.ass", v, wavs, starts, lengths, credits, total)
    (work / "parts.txt").write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    shutil.copy(HERE / "fonts" / "Anton-Regular.ttf", work / "Anton-Regular.ttf")
    factory.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "parts.txt", "-c", "copy", "all.mov"], cwd=work)
    ins, fc, vo, fx = ["-i", "all.mov"], [], [], []
    for i, w in enumerate(wavs):
        ins += ["-i", w.name]
        fc.append(f"[{i + 1}:a]aresample=48000,adelay={int(starts[i] * 1000)}:all=1[v{i}]")
        vo.append(f"[v{i}]")
    k = len(wavs) + 1
    for i, x in enumerate(v["lines"]):
        if x.get("stamp"):
            green = x["stamp"]["color"] == "green"
            ins += ["-i", ROOT / "music" / "sfx" / ("vci_reveal.wav" if green else "vci_impact.wav")]
            fc.append(f"[{k}:a]aresample=48000,volume={0.17 if green else 0.1},adelay={int((starts[i] + 0.05 * lengths[i]) * 1000)}:all=1[x{k}]")
            fx.append(f"[x{k}]")
            k += 1
    fc.append(f"{''.join(vo)}amix={len(vo)}:normalize=0,highpass=f=70,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=120,"
              "loudnorm=I=-15:TP=-2:LRA=7,aresample=48000,aformat=channel_layouts=stereo[vo]")
    fc.append("[0:a]volume=0.07[game]")
    fc.append(f"[vo][game]{''.join(fx)}amix={2 + len(fx)}:normalize=0:duration=longest,apad=whole_dur={total},atrim=0:{total}[a]")
    fc.append("[0:v]ass=subs.ass:fontsdir=.[v]")
    factory.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", "-t", total,
                 "-r", FPS, "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-maxrate", "12M", "-bufsize", "24M",
                 "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "base.mov"], cwd=work, timeout=2400)
    meta = describe(v, name, by, files, info, ids, layouts, credits, total, subs, scores, started)
    export(v, meta, work, by, revs, files, layouts)
    meta["render_seconds"] = round((dt.datetime.now() - started).total_seconds())
    contentdb.write_json(work / "meta.json", meta)
    for p in [*work.glob("seg_*.mov"), work / "all.mov", work / "base.mov"]:
        p.unlink(missing_ok=True)
    return meta


def describe(v, name, by, files, info, ids, layouts, credits, total, subs, scores, started):
    segs = []
    for c in ids:
        first = next(x for x in layouts if x["clip"] == c)
        at = first["start"] + first["len"] / 2
        segs.append({"content_id": c, "creator": by[c]["creator"], "platform": by[c].get("platform"), "url": by[c].get("url"),
                     "rights": by[c]["rights"], "start": first["start"], "end": round(first["start"] + first["len"], 2),
                     "at": round(next(a for a, _, who in credits if who == by[c]["creator"]), 2), "len": first["len"],
                     "height": info[c][1], "dhash": factory.frame_hash(files[c], at), "rank": None})
    makers = ", ".join(dict.fromkeys(s["creator"] for s in segs))
    note = f"\n{LABELS[v['claim']]}." if LABELS[v["claim"]] else ""
    links = "\n".join(lang.s("raw_credit", creator=s["creator"], platform=raw.PLATFORM_NAME.get(s["platform"], str(s["platform"]).title()))
                      + (f" – {s['url']}" if s["url"] else "") for s in segs)
    title = v["title_fr"].strip()
    story = " ".join(x["text"] for x in v["lines"][:2])
    return {"id": name, "created": started.astimezone(dt.timezone.utc).isoformat(timespec="seconds"), "template": "narrated",
            "badge": v["series"], "format": "narrated", "category": v["category"], "duration_s": total, "sources": segs,
            "hook": v["lines"][0]["text"], "language": "fr", "claim": v["claim"], "facts": v.get("facts") or [], "topic": v["topic"],
            "narration": {"status": "generated", "engine": "VoxCPM2 (synthetic voice)", "scores": scores}, "layouts": layouts,
            "subtitles": subs, "edits": {"narrated": True, "layouts": [x["layout"] for x in layouts]},
            "duplicates": factory.duplicates([s["dhash"] for s in segs], ids), "exports": {},
            "copy": {"youtube": {"title": title[:100], "description": f"{story}{note}\n\n{links}\n\n{lang.s('raw_hashtags_youtube')}"},
                     "tiktok": {"caption": f"{title}{note}\n🎥 {makers}\n{lang.s('raw_hashtags_tiktok')}"}}}


def risk_level(v, ids):
    level, why = safety.SAFE, []
    for c in ids:
        one, reasons = safety.clip({"risk": v["risk"][c]})
        level = one if one == safety.HIGH or level == safety.SAFE else level
        why += reasons
    if any(safety.FLAGS[f][0] == safety.HIGH for f in safety.text_flags(v["title_fr"])):
        level = safety.HIGH
    return level, list(dict.fromkeys(why))


def export(v, meta, work, by, revs, files, layouts):
    ids = [s["content_id"] for s in meta["sources"]]
    edge = None
    for platform in ("youtube", "tiktok"):
        music, m = factory.music_for(factory.template(factory.CFG["pillars"].get(meta["category"], "chaos")), platform, meta["duration_s"])
        out = work / f"{meta['id']}_{platform}.mp4"
        ins, mix = ["-i", work / "base.mov"], "[0:a]anull[b]"
        if music:
            m["volume_db"] = min(music[2], raw.MUSIC_MAX_DB)
            ins += ["-stream_loop", "-1", "-ss", music[1], "-i", music[0]]
            mix = (f"[1:a]aresample=48000,loudnorm=I=-16,aresample=48000,aformat=channel_layouts=stereo,volume={m['volume_db']}dB,"
                   f"afade=out:st={meta['duration_s'] - 0.6:.2f}:d=0.6[m];[0:a][m]amix=2:normalize=0:duration=first[b]")
        factory.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", f"{mix};[b]alimiter=limit=0.84:level=false[a]", "-map", "0:v",
                     "-map", "[a]", "-t", meta["duration_s"], "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                     "-movflags", "+faststart", out], timeout=900)
        raw.fix_loudness(out)
        copy = meta["copy"][platform]
        checks = factory.qc(out, {**meta, "format": "raw", "music": m})  # "raw": 60 fps allowed, no logo expected
        if edge is None:
            edge = {"edge_text": autoqc.edge_verdict(autoqc.edge_hits(out)), "letterbox": autoqc.bars_verdict(autoqc.bars(out))}
        for k, x in edge.items():
            autoqc.put(checks, k, *x)
        missing = [y for c in ids for y in autoqc.credit({platform: copy}, by[c])[platform]]
        autoqc.put(checks, "credit", not missing, f"missing: {', '.join(missing)}" if missing else "every creator credited")
        queued = autoqc.queued_sources(meta["id"])
        again = [c for c in ids if c in queued or [p for p in by[c].get("used_in") or [] if p != meta["id"]]]
        autoqc.put(checks, "reuse", not again, f"already used: {again}" if again else "first use")
        bad = [f"{c}: {w}" for c in ids if (w := autoqc.official(by[c], revs.get(c)))]
        autoqc.put(checks, "real_gameplay", not bad, "; ".join(bad) or "player gameplay clips")
        autoqc.put(checks, "radio_song", True, f"{sum(x['muted_song'] for x in layouts)} shot(s) muted because a song was playing")
        if platform == "tiktok":
            lvl, reasons = risk_level(v, ids)
            autoqc.put(checks, "tiktok_safety", lvl != safety.HIGH, f"{lvl}: {', '.join(reasons) or 'nothing flagged'}")
        rest = [c for k, c in checks.items() if k != "tiktok_safety"]
        verdict = ("fail" if any(c["result"] == "fail" for c in rest) else "blocked" if checks.get("tiktok_safety", {}).get("result") == "fail"
                   else "warn" if any(c["result"] == "warn" for c in rest) else "pass")
        meta["exports"][platform] = {"file": out.name, "music": m, "copy": copy, "qc": verdict, "checks": checks}
        factory.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", f"fps=24/{meta['duration_s']},scale=180:-2,tile=8x3", "-frames:v", "1",
                     work / f"{meta['id']}_{platform}_sheet.jpg"])
    ok = all(e["qc"] != "fail" for e in meta["exports"].values()) and all(e["music"].get("id") for e in meta["exports"].values())
    meta.update(status="ready_for_approval" if ok else "failed_qc", publishable=ok)


# ------------------------------------------------------------------ 6. the daily run
def record_risk(v, meta):
    """The writer's visual risk flags go where the TikTok gate reads them (db/reviews.json); a flag is only ever added."""
    revs = intelligence.reviews()
    for s in meta["sources"]:
        c = s["content_id"]
        rv = revs.setdefault(c, {"verdict": "narrated", "by": f"cloud narration writer {dt.date.today().isoformat()}"})
        old = rv.get("risk") if isinstance(rv.get("risk"), dict) else {}
        rv["risk"] = {k: bool(old.get(k)) or v["risk"][c][k] for k in safety.FLAGS}
    contentdb.write_json(intelligence.ROOT / "db" / "reviews.json", revs)


def remember(v, name):
    book = P.load(TOPICS, {})
    book.setdefault("told", []).append({"id": name, "title": v["title_fr"], "topic": v["topic"], "at": dt.date.today().isoformat()})
    P.save(TOPICS, book)


def made_today():
    day = dt.datetime.now(P.tz()).date()
    return sum(1 for i in P.load(P.MANIFEST, []) if i.get("type") == "narrated" and (t := P.when(i.get("created")))
               and t.astimezone(P.tz()).date() == day)


def remote_scripts():
    if review.git("fetch", "-q", "origin", SCRIPT_BRANCH).returncode:
        return None, "no script from the cloud writer yet"
    shown = review.git("show", f"FETCH_HEAD:{SCRIPT_FILE}")
    if shown.returncode:
        return None, "the script branch has no script file"
    data = json.loads(shown.stdout.lstrip("\ufeff"))
    if not isinstance(data, dict) or not isinstance(data.get("videos"), list):
        raise RuntimeError("script file: an object with a \"videos\" list is expected")
    return data, None


def daily(data, dry=False):
    want = int(P.cfg()["production"].get("narrated_daily", 0)) - (0 if dry else made_today())
    book = P.load(TOPICS, {})
    if P.load(ROOT / "config" / "overrides.json", {}).get("paused"):
        return "paused"
    if not dry and data.get("queue_id") in book.get("done", []):
        return f"{data.get('queue_id')} already made"
    made, refused = [], []
    for k, v in enumerate(data["videos"][:7], 1):
        if len(made) >= want:
            break
        name = f"vci-n{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}"
        try:
            meta = produce(v, name, dry)
        except SystemExit as e:
            refused.append(f"script {k}: {str(e)[:400]}")
            continue
        if not meta["publishable"]:
            refused.append(f"script {k}: QC {factory_failed(meta)}")
            continue
        if not dry:
            record_risk(v, meta)
            factory.submit(meta)
            remember(v, name)
        made.append(name)
    if not dry:
        book = P.load(TOPICS, {})
        book["done"] = (book.get("done", []) + [data.get("queue_id")])[-30:]
        P.save(TOPICS, book)
        P.plan()
    return f"narrated: {', '.join(made) or 'none'}" + (f"; refused: {' | '.join(refused)}" if refused else "")


def factory_failed(meta):
    return "; ".join(sorted({f"{k}: {c['detail']}" for e in meta["exports"].values() for k, c in e["checks"].items() if c["result"] == "fail"}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["publish", "daily", "make", "check"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--n", type=int, default=16)
    ap.add_argument("--dry", action="store_true", help="make and check the videos; submit, record and plan nothing")
    a = ap.parse_args()
    if a.cmd == "publish":
        print(publish(a.n))
    elif a.cmd == "daily":
        data, why = remote_scripts()
        print(why or daily(data, a.dry))
    else:
        data = json.loads(Path(a.file).read_text(encoding="utf-8-sig"))
        if a.cmd == "make":
            print(daily(data, a.dry))
            return
        by, used = factory.index(contentdb.load()), factory.used_sources()  # check: what the writer runs before pushing
        bad = {k: why for k, v in enumerate(data["videos"], 1) if (why := problems(v, by, used, [i.get("title") for i in P.load(P.MANIFEST, [])]))}
        print(json.dumps(bad, ensure_ascii=False, indent=1) if bad else "scripts are valid")
        raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
