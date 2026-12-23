"""Raw gameplay Shorts: the owner's reference style (7 Dec 2026, youtube.com/shorts/_Lz1x-c6uFA).

One unbroken moment of 8-20 s, cropped to 9:16 around the action, game audio, no narration, no logo, a plain
searchable title in the content language ("GTA 6 Gameplay FR - <what happens> [60FPS]"). Owner, 8 Dec: French again,
plus the reviewer's first hook on screen for HOOK_S seconds, a punch-in zoom on the impact second (reviewer's
"impact_s"), the streamer's French words as subtitles, and a fade from the last frames into the first so it loops. Library music stays under the game
at 5% (MUSIC_MAX_DB; owner, 23 Dec 2026: never a video without music).

Only clips the reviewer marked clean can be used: no facecam, webcam, chat, alerts, streamer overlay or burned-in
streamer captions, and a window without the streamer talking. The game's own subtitles are usually wider than a
9:16 crop: they are covered with a patch of the same spot taken from the nearest moment without subtitles, and the
same line is drawn again in a plain white style (text read from the screen with OCR, never guessed).

  python cloud/raw.py produce VCI-... [--test] [--submit]
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import autoqc  # noqa: E402
import contentdb  # noqa: E402
import factory  # noqa: E402
import intelligence  # noqa: E402
import lang  # noqa: E402
import publisher  # noqa: E402

MIN_S, MAX_S = 8.0, 20.0
MIN_STRENGTH = 8  # reviewer's 1-10 scale. Owner, 8 Dec: "keep only the strongest ones": 8 and up, moments people share
MUSIC_MAX_DB = -26.0          # 5% of full amplitude (owner, 23 Dec 2026)
BAND = (0.29, 0.71, 0.82, 0.945)  # where GTA VI draws its subtitles: x0, x1, y0, y1 as parts of the frame
PLATFORM_NAME = {"twitch": "Twitch", "kick": "Kick", "youtube": "YouTube"}


VOICES = ("game", "none", "streamer")
HOOK_S = 1.8      # the reviewer's first hook sits on screen this long at the start
LOOP_S = 0.35     # the last frames fade into the first one, so the Short loops without a jump
ZOOM = 0.12       # punch-in on the impact moment (12% closer, about 0.4 s each side)
# "extra creative editing" (owner, 23 Dec 2026), all built around the impact second:
SLOW = (0.15, 0.45, 0.5)  # speed ramp: from 0.15 s before to 0.45 s after the impact, played at half speed
FLASH_S = 0.07            # white flash on the impact frame
SFX_DIR = HERE.parent / "music" / "sfx"  # our own generated sounds (music/make_sfx.py)
HOOK_MAX = 34             # the on-screen hook stays short: the shortest reviewer hook when the first is longer


def creative():
    """Speed ramp, flash, sound hits and a guessed impact (config production.creative, default on)."""
    return (publisher.cfg().get("production") or {}).get("creative", True) is not False


def title_key():
    return f"title_{lang.code()}"


def title_text(rv):
    return str((rv or {}).get(title_key()) or "").strip()


def active():
    """True when production makes raw gameplay Shorts (config/publishing.json production.format)."""
    fmt = os.environ.get("VCI_FORMAT") or (publisher.cfg().get("production") or {}).get("format")  # env: tests
    return fmt == "raw"


def needs_check(rv):
    """A clip judged before the owner's 7 Dec rule (overlays are fine) must be looked at again: keeps without the raw
    fields, and clips rejected only for facecam, chat or captions."""
    rv = rv or {}
    if not active():
        return False
    if rv.get("verdict") == "keep":
        return not (rv.get("voice") and title_text(rv))
    reason = str(rv.get("reason") or "")
    return reason.startswith("not clean") or "streamer talk" in reason


def check_fields(v):
    """Problems in the raw-format fields of a keep verdict (None when fine)."""
    if "clean" in v and not isinstance(v["clean"], bool):
        return "clean must be true or false"
    if active() and v.get("voice") not in VOICES:
        return f"voice is required, one of {', '.join(VOICES)}"
    if "voice" in v and v["voice"] not in VOICES:
        return f"voice must be one of {', '.join(VOICES)}"
    if "focus_x" in v and not (isinstance(v["focus_x"], (int, float)) and 0 <= v["focus_x"] <= 1):
        return "focus_x must be a number from 0 (left edge) to 1 (right edge)"
    for key in ("title_en", "title_fr"):
        if key in v and not (isinstance(v[key], str) and 0 < len(v[key].strip()) <= 60):
            return f"{key} must be a plain description of 60 characters at most"
    if active() and not v.get(title_key()):
        return f"{title_key()} is required (plain words, e.g. 'Jason braque un passant')"
    if "impact_s" in v and not (isinstance(v["impact_s"], (int, float)) and v["impact_s"] >= 0):
        return "impact_s must be the second of the impact in the clip"
    if "captions" in v and not isinstance(v["captions"], bool):
        return "captions must be true or false"
    if "radio" in v and not isinstance(v["radio"], bool):
        return "radio must be true or false (true: a song plays in the game sound, e.g. the car radio)"
    return None


def blockers(rv):
    """What keeps a reviewed clip out of the raw format (on top of factory.blockers).
    Owner, 7 Dec: facecams, chat, goal bars, streamer captions and the streamer's voice are all fine."""
    rv = rv or {}
    why = []
    # owner, 7 Dec: "one scene without any event" is rejected; only moments with a clear payoff are produced
    if (rv.get("strength") or 0) < MIN_STRENGTH:
        why.append(f"not enough of an event for a video (strength {rv.get('strength')} < {MIN_STRENGTH})")
    if not rv.get("voice") or not title_text(rv):
        why.append(f"not reviewed for raw gameplay yet (voice, {title_key()})")
    return why


def probe(f):
    p = json.loads(factory.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height,r_frame_rate:format=duration", "-of", "json", f]).stdout)
    s = p["streams"][0]
    num, den = (s["r_frame_rate"].split("/") + ["1"])[:2]
    return int(s["width"]), int(s["height"]), float(num) / float(den or 1), float(p["format"]["duration"])


def window(rv, dur):
    s, e = (rv.get("window") or [0, dur])
    s = max(0.0, float(s))
    e = min(float(e), dur, s + MAX_S)
    if e - s < MIN_S:
        e = min(dur, s + MIN_S)
        s = max(0.0, e - MIN_S)
    return round(s, 2), round(e, 2)


def crop_box(w, h, focus):
    cw = int(round(h * 9 / 16)) // 2 * 2
    cw = min(cw, w // 2 * 2)
    x = int(round(focus * w - cw / 2))
    return cw, max(0, min(w - cw, x))


def subtitle_mask(f, s, e, w, h, fps=10):
    """True per 1/fps s where bright text sits in the game's subtitle band."""
    x0, x1, y0, y1 = BAND
    bw, bh = int(w * (x1 - x0)) // 2 * 2, int(h * (y1 - y0)) // 2 * 2
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(s), "-t", str(e - s), "-i", str(f), "-vf",
                          f"fps={fps},crop={bw}:{bh}:{int(w * x0)}:{int(h * y0)},scale=320:-2,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    sh = (int(320 * bh / bw) // 2 * 2) or 2
    n = len(raw) // (320 * sh)
    frames = np.frombuffer(raw[:n * 320 * sh], np.uint8).reshape(n, sh, 320)
    frac = (frames > 225).mean(axis=(1, 2))
    return [bool(0.003 < x < 0.15) for x in frac]


def intervals(mask, step=0.1, gap=0.4, shortest=0.5):
    out = []
    for i, on in enumerate(mask):
        if not on:
            continue
        t = i * step
        if out and t - out[-1][1] <= gap:
            out[-1][1] = t + step
        else:
            out.append([t, t + step])
    return [(round(a, 2), round(b, 2)) for a, b in out if b - a >= shortest]


_ocr = None
OCR_BAND = (0.2, 0.8)  # wider than the detection band: names and question marks reach past it


def read_band(f, at, w, h):
    """The game's subtitle at one moment, read from the screen (RapidOCR). Lines joined with the ASS line break."""
    global _ocr
    if _ocr is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError:
            raise RuntimeError("raw format needs OCR for the game subtitles: pip install rapidocr-onnxruntime") from None
        _ocr = RapidOCR()
    x0, x1 = OCR_BAND
    _, _, y0, y1 = BAND
    bw, bh = int(w * (x1 - x0)) // 2 * 2, int(h * (y1 - y0)) // 2 * 2
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.3f}", "-i", str(f), "-frames:v", "1", "-vf",
                          f"crop={bw}:{bh}:{int(w * x0)}:{int(h * y0)},format=gray,scale={bw * 2}:{bh * 2}:flags=bicubic",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    if len(raw) != bw * bh * 4:
        return ""
    g = np.frombuffer(raw, np.uint8).reshape(bh * 2, bw * 2)
    ink = np.where(g > 150, 0, 255).astype(np.uint8)  # bright text becomes black on white
    found, _ = _ocr(np.stack([ink] * 3, -1))
    rows = []
    for box, text, conf in sorted(found or [], key=lambda x: sum(p[1] for p in x[0]) / 4):
        if conf < 0.6:
            continue
        y = sum(p[1] for p in box) / 4
        if rows and abs(rows[-1][0] - y) < 20:
            rows[-1][1].append((box[0][0], text))
        else:
            rows.append([y, [(box[0][0], text)]])
    return "\\N".join(" ".join(t for _, t in sorted(r)).strip() for _, r in rows)


def lines_for(f, subs, s, w, h, total):
    """Text for each on-screen subtitle interval (times relative to the cut). A new line inside one interval splits it."""
    out = []
    for a, b in subs:
        b = min(b, total)
        times = [a + 0.3 + k for k in range(int(max(0, b - a - 0.5)) + 1)]
        reads = [(t, x) for t in times if (x := read_band(f, s + t, w, h))]
        runs = []  # OCR differs by a dot between frames: readings this close are the same line
        for t, text in reads:
            if runs and SequenceMatcher(None, runs[-1][1][-1], text).ratio() > 0.8:
                runs[-1][1].append(text)
            else:
                runs.append([t, [text]])
        for i, (t, texts) in enumerate(runs):
            start = a if i == 0 else round((runs[i - 1][2] + t) / 2, 2)
            end = b if i + 1 == len(runs) else None
            best = max(set(texts), key=lambda x: (texts.count(x), len(x)))
            runs[i].append(t + len(texts) - 1)
            out.append([start, end, best])
            if i:
                out[-2][1] = start
    # bright shoes, shirts or road marks read as ">" or "I": only real dialogue (two words, letters) is hidden and redrawn
    return [(round(a, 2), round(b, 2), t) for a, b, t in out if is_dialogue(t)]


def is_dialogue(text):
    words = re.findall(r"[A-Za-z']{2,}", text or "")
    return len(words) >= 2 and sum(len(x) for x in words) >= 6


def styled(text):
    """Speaker name in the game's yellow, the rest white."""
    head, sep, rest = text.partition(": ")
    if sep and len(head) <= 24 and "\\N" not in head:
        return f"{{\\c&H55D7F5&}}{head}:{{\\c&HFFFFFF&}} {rest}"
    return text


def ass(path, lines, hook=None, speech=()):
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, "
            "MarginV, Encoding\nStyle: Game,Arial,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,"
            "2.2,1.2,2,70,70,230,1\nStyle: Hook,Arial,82,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,"
            "6,2,8,90,90,300,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = "".join(f"Dialogue: 0,{factory.ts(a)},{factory.ts(b)},Game,,0,0,0,,{styled(t)}\n" for a, b, t in lines if t)
    # the streamer's own words in the content language, only where no game line is on screen
    ev += "".join(f"Dialogue: 0,{factory.ts(a)},{factory.ts(b)},Game,,0,0,0,,{t}\n" for a, b, t in speech
                  if t and not any(x < b and a < y for x, y, _ in lines))
    if hook:
        pop = "\\fscx130\\fscy130\\t(0,160,\\fscx100\\fscy100)"  # lands a little big, then settles
        ev += f"Dialogue: 1,{factory.ts(0)},{factory.ts(HOOK_S)},Hook,,0,0,0,,{{\\fad(80,250){pop}}}{hook}\n"
    path.write_text(head + ev, encoding="utf-8")
    return ev.count("Dialogue:")


def title_for(rv, h, fps):
    what = title_text(rv).rstrip(".!?")
    tag = " • ".join(x for x in ("4K" if h >= 2160 else "", "60FPS" if fps >= 50 else "") if x)
    base = lang.s("raw_title", what=what) if what else lang.s("raw_title_none")
    return f"{base} [{tag}]" if tag else base


def impact_at(rv, s, e):
    """The impact second inside the cut (None when the reviewer gave none or it falls outside)."""
    t = rv.get("impact_s")
    if not isinstance(t, (int, float)) or not s + 0.3 <= t <= e - 0.3:
        return None
    return round(t - s, 2)


def short_hook(hooks):
    """The hook drawn on screen: the reviewer's first one, or the shortest when the first is too long to read at once."""
    hooks = [x.strip() for x in hooks or [] if x and x.strip()]
    if not hooks:
        return None
    return hooks[0] if len(hooks[0]) <= HOOK_MAX else min(hooks, key=len)


def loudest_moment(f, s, e):
    """Second (inside the cut) where the game sound jumps most: the impact when the reviewer gave none."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{s:.3f}", "-t", f"{e - s:.3f}", "-i", str(f), "-vn", "-ac", "1",
                          "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout
    y = np.frombuffer(raw[:len(raw) // 2 * 2], np.int16).astype(float)
    hop = 400  # 50 ms
    if len(y) < hop * 40:
        return None
    rms = np.sqrt(np.convolve(y[:len(y) // hop * hop].reshape(-1, hop).__pow__(2).mean(1), np.ones(3) / 3, "same"))
    rise = np.diff(rms, prepend=rms[0])
    lo, hi = 20, len(rise) - 20  # not in the first or last second
    if hi <= lo:
        return None
    return round(int(np.argmax(rise[lo:hi]) + lo) * hop / 8000, 2)


def ramp(impact, total):
    """(a, b, rate) of the slow-motion stretch in cut time, or None when the impact is too close to an end."""
    if impact is None:
        return None
    before, after, rate = SLOW
    a, b = round(impact - before, 3), round(impact + after, 3)
    if a < 0.4 or b > total - 1.0:
        return None
    return a, b, rate


def out_time(t, r):
    """Where a moment of the cut lands in the output once the slow-motion stretch is applied."""
    if not r or t <= r[0]:
        return t
    a, b, rate = r
    return a + (min(t, b) - a) / rate + max(0.0, t - b)


def render(f, work, s, e, w, h, fps, focus, lines, music, out, subs=False, impact=None, slow=None):
    cw, cx = crop_box(w, h, focus)
    x0, _, y0, y1 = BAND
    py, ph = int(h * y0) - 6, int(h * (y1 - y0)) + 12
    px, pw = max(0, cx - 10), min(w - max(0, cx - 10), cw + 20)
    total = e - s
    ins, fc, k = ["-ss", f"{s:.3f}", "-t", f"{total:.3f}", "-i", str(f)], [], 1
    v = "[0:v]"
    off = [i / 10 for i in range(int(total * 10))]
    for n, (a, b, _) in enumerate(lines):
        # a clean copy of the band from the closest moment without subtitles (inside the source, before or after)
        free = [t for t in off if not any(x - 0.6 <= t <= y + 0.6 for x, y, _ in lines)]
        at = min(free, key=lambda t: abs(t - (a + b) / 2)) if free else max(0.0, a - 0.5)
        plate = work / f"plate{n}.png"
        factory.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s + at:.3f}", "-i", f, "-frames:v", "1", "-vf",
                     f"crop={pw}:{ph}:{px}:{py}", plate])
        ins += ["-loop", "1", "-i", plate.name]
        fc.append(f"[{k}:v]format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*min(1,min(Y,H-1-Y)/12)'[p{k}];"
                  f"{v}[p{k}]overlay={px}:{py}:shortest=1:enable='between(t,{max(0, a - 0.4):.2f},{b + 0.15:.2f})'[v{k}]")
        v, k = f"[v{k}]", k + 1
    rate = 60 if fps >= 50 else 30
    sub = ",subtitles=subs.ass:fontsdir=." if subs else ""
    zoom = ""
    if impact is not None:  # punch-in: the picture grows ZOOM around the impact and settles back; text stays still
        z = f"(1+{ZOOM}*exp(-pow((t-{impact:.2f})/0.4,2)))"  # quoted below, so the comma needs no escape
        zoom = f",scale=w='2*trunc(540*{z})':h='2*trunc(960*{z})':eval=frame:flags=bicubic,crop=1080:1920"
    look = f"crop={cw}:{h}:{cx}:0,scale=1080:1920:flags=lanczos,unsharp=5:5:0.5"
    flash = ""
    if impact is not None:
        flash = f",drawbox=x=0:y=0:w=iw:h=ih:color=white@0.35:t=fill:enable='between(t,{impact:.2f},{impact + FLASH_S:.2f})'"
    cut_len = total
    if slow:  # speed ramp: the stretch around the impact plays at `rate`, the game sound slows and drops with it
        a, b, r = slow
        total = round(out_time(cut_len, slow), 3)
        fc.append(f"{v}{look}{zoom}{flash}{sub},fps={rate},format=yuv420p,settb=AVTB,split=3[q0][q1][q2];"
                  f"[q0]trim=0:{a:.3f},setpts=PTS-STARTPTS[r0];[q1]trim={a:.3f}:{b:.3f},setpts=(PTS-STARTPTS)/{r}[r1];"
                  f"[q2]trim={b:.3f},setpts=PTS-STARTPTS[r2];[r0][r1][r2]concat=n=3:v=1:a=0,fps={rate},settb=AVTB[main]")
        fc.append(f"[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=3[g0][g1][g2];"
                  f"[g0]atrim=0:{a:.3f},asetpts=PTS-STARTPTS[h0];"
                  f"[g1]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,asetrate={int(48000 * r)},aresample=48000[h1];"
                  f"[g2]atrim={b:.3f},asetpts=PTS-STARTPTS[h2];[h0][h1][h2]concat=n=3:v=0:a=1[gr]")
        game_in = "[gr]"
    else:
        fc.append(f"{v}{look}{zoom}{flash}{sub},fps={rate},format=yuv420p,settb=AVTB[main]")
        game_in = "[0:a]"
    # loop: the opening frames fade in over the last LOOP_S seconds, so the end meets the start
    ins += ["-ss", f"{s:.3f}", "-t", f"{LOOP_S + 0.2:.2f}", "-i", str(f)]
    fc.append(f"[{k}:v]{look},fps={rate},format=yuv420p,settb=AVTB[head];"
              f"[main][head]xfade=transition=fade:duration={LOOP_S}:offset={max(0.0, total - LOOP_S):.3f}[v]")
    k += 1
    fc.append(f"{game_in}aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.15,"
              f"afade=t=out:st={max(0, total - 0.4):.2f}:d=0.4[game]")
    bed = ["[game]"]
    if impact is not None:  # sound-effect hits: a riser into the impact, then the hit on it
        hit = out_time(impact, slow)
        for name, at, db in (("riser", hit - 0.42, -18), ("impact", hit, -11)):
            sfx = SFX_DIR / f"vci_{name}.wav"
            if not sfx.exists():
                continue
            ms = max(0, int(at * 1000))
            ins += ["-i", str(sfx)]
            fc.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume={db}dB,adelay={ms}|{ms}[x{k}]")
            bed.append(f"[x{k}]")
            k += 1
    if music:
        mf, start, db = music
        ins += ["-ss", str(start), "-i", str(mf)]
        fc.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.2f},asetpts=PTS-STARTPTS,"
                  f"volume={min(db, MUSIC_MAX_DB)}dB,afade=out:st={max(0, total - 1.5):.2f}:d=1.5[mus]")
        bed.append("[mus]")
    fc.append(f"{''.join(bed)}amix=inputs={len(bed)}:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    factory.run(["ffmpeg", "-y", *ins, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt",
                 "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out.resolve()], cwd=work)
    fix_loudness(out)
    return total


def loudness(f):
    log = factory.run(["ffmpeg", "-i", f, "-af", "ebur128=peak=true", "-f", "null", "-"], check=False).stderr
    tail = log[log.rfind("Summary:"):]
    i, p = re.search(r"I:\s+(-?[\d.]+) LUFS", tail), re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail)
    return (float(i.group(1)) if i else None), (float(p.group(1)) if p else None)


def fix_loudness(out, target=-14.0, ceiling=-1.5):
    """One-pass loudnorm undershoots on 10-20 s clips with sharp hits: bring the mix to -14 LUFS afterwards, picture
    copied untouched, peaks held under the ceiling by a limiter."""
    i, peak = loudness(out)
    if i is None or abs(i - target) <= 1.0:
        return i
    gain = round(target - i, 2)
    lim = 10 ** (ceiling / 20)
    tmp = out.with_name(out.stem + "_lev.mp4")
    factory.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-c:v", "copy", "-af",
                 f"volume={gain}dB,alimiter=limit={lim:.3f}:level=disabled,aresample=48000", "-c:a", "aac", "-b:a", "192k",
                 "-ar", "48000", "-movflags", "+faststart", tmp])
    tmp.replace(out)
    return loudness(out)[0]


def fonts(work):
    for name in ("arial.ttf", "arialbd.ttf"):
        for d in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/msttcorefonts"), HERE / "fonts"):
            if (d / name).exists():
                shutil.copy(d / name, work / name)
                break
    # Linux runners: libass falls back to a system sans (DejaVu/Liberation) when Arial is missing


def produce(cid, name=None, test=False):
    started = dt.datetime.now()
    db = contentdb.load()
    by, revs, used = factory.index(db), intelligence.reviews(), factory.used_sources()
    rec, rv = by.get(cid), revs.get(cid)
    if not rec:
        raise SystemExit(f"BLOCKED: unknown content id {cid}")
    why = factory.blockers(rec, rv, used) + blockers(rv)
    if test:
        why = [x for x in why if x != "footage already used"]
    if why:
        raise SystemExit("BLOCKED, nothing exported:\n" + json.dumps({cid: why}, ensure_ascii=False, indent=1))
    f = intelligence.media_for(rec, None)
    if not f:
        raise SystemExit(f"BLOCKED: source for {cid} cannot be retrieved")
    w, h, fps, dur = probe(f)
    s, e = window(rv, dur)
    name = name or f"vci-{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}"
    work = factory.OUT / name
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    fonts(work)
    # game subtitles are hidden and redrawn only on a clip the reviewer called clean. With streamer captions or overlays
    # on screen, OCR reads the streamer's own captions and the redraw showed the same words twice: leave the picture as is.
    on = intervals(subtitle_mask(f, s, e, w, h)) if rv.get("clean") is True else []
    if on and sum(b - a for a, b in on) > 0.85 * (e - s):
        on = []  # bright all the time: road, sky or HUD, not dialogue
    total = round(e - s, 3)
    lines = lines_for(f, on, s, w, h, total)
    speech = []
    if rv.get("voice") == "streamer" and not rv.get("captions"):  # burned-in streamer captions already say it
        speech, _ = factory.french_speech(f, s, e)
    hooks = lang.hooks(rv)
    hook = short_hook(hooks)
    n_subs = ass(work / "subs.ass", lines, hook=hook, speech=speech)
    impact = impact_at(rv, s, e)
    impact_from = "reviewer" if impact is not None else None
    if impact is None and creative():
        found = loudest_moment(f, s, e)
        impact, impact_from = (found, "loudest moment of the game sound") if found is not None else (None, None)
    slow = ramp(impact, total) if creative() else None
    out_len = round(out_time(total, slow), 3)
    title = title_for(rv, h, fps)
    action = lang.action(rv) or ""
    plat = PLATFORM_NAME.get(rec.get("source") or rec.get("platform"), str(rec.get("platform") or "").title())
    credit = lang.s("raw_credit", creator=rec["creator"], platform=plat) + (f" – {rec['url']}" if rec.get("url") else "")
    tags_yt, tags_tt = lang.s("raw_hashtags_youtube"), lang.s("raw_hashtags_tiktok")
    copy = {"youtube": {"title": title[:100], "description": f"{action}\n\n{credit}\n\n{tags_yt}"},
            "tiktok": {"caption": f"{title} 🎥 {rec['creator']} ({plat}) {tags_tt}"}}
    seg = {"content_id": cid, "creator": rec["creator"], "platform": rec.get("platform"), "url": rec.get("url"),
           "rights": rec["rights"], "start": s, "end": e, "at": 0.0, "len": total, "height": h,
           "dhash": factory.frame_hash(f, (s + e) / 2), "rank": None}
    meta = {"id": name, "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "template": "raw",
            "badge": "", "format": "raw", "category": rec.get("category"), "duration_s": out_len, "sources": [seg],
            "hook": hook or title_text(rv) or action, "alternative_hooks": [x for x in hooks if x != hook], "language": lang.code(),
            "impact_s": impact, "impact_from": impact_from, "cut_s": total,
            "edits": {"zoom_punch": impact is not None, "speed_ramp": list(slow) if slow else None,
                      "flash": impact is not None, "sfx": ["riser", "impact"] if impact is not None else [],
                      "hook_pop": bool(hook)}, "speech_subtitles": len(speech), "loop_s": LOOP_S,
            "narration": {"status": "none: raw gameplay format", "lines": [], "dropped": []},
            "subtitles": [list(x) for x in lines if x[2]], "game_subtitles_redrawn": len([x for x in lines if x[2]]),
            "crop": {"focus_x": rv.get("focus_x", 0.5), "source": f"{w}x{h}@{fps:.0f}"},
            "duplicates": [] if test else factory.duplicates([seg["dhash"]], [cid]), "test": test, "exports": {}}
    song = edge = None
    for platform in ("youtube", "tiktok"):
        music, mmeta = factory.music_for(factory.template(factory.CFG["pillars"].get(rec.get("category"), "chaos")),
                                         platform, out_len)
        if music:
            mmeta["volume_db"] = min(music[2], MUSIC_MAX_DB)
        out = work / f"{name}_{platform}.mp4"
        render(f, work, s, e, w, h, fps, float(rv.get("focus_x", 0.5)), lines, music, out, subs=n_subs > 0, impact=impact,
               slow=slow)
        checks = factory.qc(out, {**meta, "music": mmeta})
        # the hard gate that replaces the owner's look (cloud/autoqc.py): credit, reuse, real gameplay, cut text, radio
        # song, TikTok safety. The picture is the same on both exports, so cut text is read once.
        if song is None:
            song = autoqc.song_share(f, s, e)
        extra, edge = autoqc.run(out, {**meta, "copy": copy}, rec, rv, platform, song, edge)
        checks.update(extra)
        tiktok_only = platform == "tiktok" and extra.get("tiktok_safety", {}).get("result") == "fail"
        rest = {k: c for k, c in checks.items() if k != "tiktok_safety"}
        verdict = "fail" if any(c["result"] == "fail" for c in rest.values()) else "blocked" if tiktok_only else \
            "warn" if any(c["result"] == "warn" for c in checks.values()) else "pass"
        meta["exports"][platform] = {"file": out.name, "music": mmeta, "copy": copy[platform], "qc": verdict, "checks": checks}
        factory.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "fps=1,scale=180:-2,tile=8x3", "-frames:v", "1",
                     work / f"{name}_{platform}_sheet.jpg"])
    ok = all(x["qc"] != "fail" for x in meta["exports"].values())  # "blocked" = TikTok safety: YouTube still goes out
    meta["status"] = "test_only" if test else "ready_for_approval" if ok else "failed_qc"
    meta["publishable"] = ok and not test
    meta["render_seconds"] = round((dt.datetime.now() - started).total_seconds())
    contentdb.write_json(work / "meta.json", meta)
    for p in [*work.glob("plate*.png"), *work.glob("*.ttf")]:
        p.unlink(missing_ok=True)
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["produce"])
    ap.add_argument("id")
    ap.add_argument("--name")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--submit", action="store_true", help="upload and open the approval issue")
    a = ap.parse_args()
    meta = produce(a.id, a.name, a.test)
    print(meta["id"], meta["status"], meta["duration_s"], "s", meta["exports"]["youtube"]["copy"]["title"])
    for platform, x in meta["exports"].items():
        print(platform, x["qc"], x["music"]["mode"], {k: c["detail"] for k, c in x["checks"].items() if c["result"] != "pass"})
    if a.submit:
        print("approval issue", factory.submit(meta)["issue"])


if __name__ == "__main__":
    main()
