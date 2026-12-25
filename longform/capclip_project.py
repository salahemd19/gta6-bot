"""Builds a layered CapClip project from a gameplay montage (script.json) and its edit list (edit.json).

python longform/capclip_project.py <project-id>
  -> r/cc_*.mp4|wav|png   one clean picture file per cut, its game sound, the narration and the sound track
  -> r/cc_project.json    the CapClip timeline (loaded in the editor by /loader.js, see capclip_server.py)

edit.json is written by the editor, one entry per cut, every time in seconds of that cut's own footage:
  "speed":  [[until, speed], ..., [end, null]]  speed ramp; the last piece is solved so the cut keeps its length,
                                                 which keeps the narration, captions and chapters in place
  "punch":  [[t, scale, fx, fy], ...]            quick zoom on an impact, centred on a point of the picture (0..1)
  "hold":   [[from, to, scale, fx, fy], ...]     zoom held on what the narrator is describing
  "push":   [scale_from, scale_to, fx, fy]       slow camera push over the whole cut
  "trans", "look"                                transition into the cut, colour settings
"text", "fx" (see montage_fx.py) and "sfx" are in seconds of the final video. "badges": true opens each place with an
access card scanned and refused, and adds the countdown strip; "choices": [at, dur] is the numbered end card. Nothing here changes which footage is shown or what is said.
"""
import json
import re
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from longform import common as C      # noqa: E402
from longform import footage as FT    # noqa: E402
from longform import montage as MT    # noqa: E402
from longform import montage_fx as FX  # noqa: E402
from longform import narrate as N     # noqa: E402
from longform import render as R      # noqa: E402
from longform import script as S      # noqa: E402

FPS, SR = 30, 48000
MASTER = 0.7       # headroom: CapClip adds the tracks without a limiter
DUCK_DB = -12.0
CAP = {"font": "Bahnschrift, Segoe UI, sans-serif", "bold": True, "shadow": True, "stroke": "#000000", "strokeW": 7, "y": 30.5}
BIG = {"font": "Impact, Bahnschrift, sans-serif", "bold": False, "shadow": True, "stroke": "#07060d", "strokeW": 14}


def read_wav(p):
    with wave.open(str(p)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        return x.reshape(-1, w.getnchannels())


def write_wav(p, x):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


# ---------- speed ramps ----------
def ramp(pieces, dur, ease=0.10):
    """[[source_until, speed], ..., [dur, None]] -> CapClip ramp points {u, s}; same footage, same length."""
    a, out, used = 0.0, [], 0.0
    for z, sp in pieces:
        ln = (z - a) / sp if sp else dur - used
        if ln <= 2 * ease:
            raise ValueError(f"speed piece until {z} leaves {ln:.2f} s")
        out.append((used, used + ln, sp or (z - a) / ln))
        used, a = used + ln, z
    if not 0.4 <= out[-1][2] <= 2.5:
        raise ValueError(f"the last speed piece would need {out[-1][2]:.2f}x")
    pts = []
    for i, (x, y, sp) in enumerate(out):
        pts += [(x if i == 0 else x + ease, sp), (y if i == len(out) - 1 else y - ease, sp)]
    k = (dur - 0.02) / source_at([{"u": u / dur, "s": s} for u, s in pts], dur, np.array([dur]))[0]
    return [{"u": round(u / dur, 5), "s": round(s * k, 5)} for u, s in pts]


def source_at(r, dur, t):
    """Footage time shown at output time t (same maths as CapClip's srcAt)."""
    if not r:
        return np.asarray(t, float)
    g = np.linspace(0, dur, 4001)
    s = np.interp(g / dur, [p["u"] for p in r], [p["s"] for p in r])
    cum = np.concatenate([[0], np.cumsum((s[1:] + s[:-1]) / 2 * np.diff(g))])
    return np.interp(t, g, cum)


def output_at(r, dur, src):
    if not r:
        return float(src)
    g = np.linspace(0, dur, 4001)
    return float(np.interp(src, source_at(r, dur, g), g))


# ---------- camera ----------
def camera(e, r, dur):
    """Keyframes for scale/x/y. The offset never shows the edge of the picture."""
    keys = []
    out = lambda s: output_at(r, dur, s)  # noqa: E731
    if e.get("push"):
        a, b, fx, fy = e["push"]
        keys += [(0.0, a, fx, fy), (dur, b, fx, fy)]
    for t, s, fx, fy in e.get("punch", []):
        t = out(t)
        keys += [(max(0, t - 0.04), None, fx, fy), (t + 0.04, s, fx, fy), (t + 0.11, 1 + (s - 1) * .62, fx, fy), (min(dur, t + 0.42), None, fx, fy)]
    for a, b, s, fx, fy in e.get("hold", []):
        a, b = out(a), out(b)
        keys += [(a, None, fx, fy), (min(a + 0.32, b), s, fx, fy), (max(b - 0.28, a + .33), s * 1.03, fx, fy), (b, None, fx, fy)]
    if not keys:
        return {}
    keys.sort(key=lambda k: k[0])
    base = e.get("push") or [1, 1, .5, .5]
    kf = {"scale": [], "x": [], "y": []}
    last = -1
    for t, s, fx, fy in keys:
        if t <= last + 0.005:
            continue
        last = t
        s = base[0] + (base[1] - base[0]) * t / dur if s is None else s
        for n, f in (("x", fx), ("y", fy)):
            lim = (s - 1) * 50
            kf[n].append({"t": round(t, 4), "v": round(max(-lim, min(lim, (.5 - f) * 100 * s)), 3)})
        kf["scale"].append({"t": round(t, 4), "v": round(s, 4)})
    return kf


# ---------- captions ----------
WEAK_END = {"et", "ou", "de", "des", "du", "la", "le", "les", "un", "une", "en", "à", "sa", "son", "sans", "sur", "dans", "se", "il", "pas", "pour", "que", "trop", "est", "on", "notre", "votre", "qui"}


def size(words):
    return sum(len(w[2]) + 1 for w in words) - 1


def cut_phrase(ph, limit):
    """Cuts a phrase in balanced parts, never leaving an article or a preposition hanging at the end of a caption."""
    if size(ph) <= limit or len(ph) < 4:
        return [ph]
    cost = lambda i: abs(size(ph[:i]) - size(ph[i:])) + (14 if ph[i - 1][2].lower() in WEAK_END else 0)  # noqa: E731
    i = min(range(2, len(ph) - 1), key=cost)
    return cut_phrase(ph[:i], limit) + cut_phrase(ph[i:], limit)


def regroup(cues, limit=27):
    """Short caption chunks (two to five words), timed inside the aligned cues, never across a sentence end."""
    lines, cur = [], []
    for a, b, x in cues:
        if cur and (a - cur[-1][1] > 0.25 or re.search(r"[.!?:]$", cur[-1][2])):
            lines.append(cur); cur = []
        cur.append((a, b, x))
    lines.append(cur)
    out = []
    for ln in lines:
        words = []
        for a, b, x in ln:
            n = sum(len(w) + 1 for w in x.split())
            t = a
            for w in x.split():
                d = (b - a) * (len(w) + 1) / n
                words.append([t, t + d, w]); t += d
        glued = []
        for w in words:  # never start a chunk with ":", "?" or the 6 of "GTA 6"
            if glued and re.fullmatch(r"[:?!;]|\d+", w[2]):
                glued[-1][1], glued[-1][2] = w[1], glued[-1][2] + "\u00a0" + w[2]
            else:
                glued.append(w)
        # phrases at the commas first (a very short one joins the next), then the long ones cut where it reads best
        phrases, cur = [], []
        for w in glued:
            cur.append(w)
            if w[2].endswith(",") and size(cur) >= 9:
                phrases.append(cur); cur = []
        if cur:
            phrases.append(cur)
        for ph in phrases:
            for chunk in cut_phrase(ph, limit):
                out.append((chunk[0][0], chunk[-1][1], " ".join(c[2] for c in chunk)))
    return out


def read_srt(p):
    out = []
    for block in p.read_text(encoding="utf-8").strip().split("\n\n"):
        _, tm, *tx = block.split("\n")
        a, b = [sum(float(v) * m for v, m in zip(x.replace(",", ".").split(":"), (3600, 60, 1))) for x in tm.split(" --> ")]
        out.append((a, b, " ".join(tx)))
    return out


# ---------- build ----------
def duck_curve(narr):
    """Gain of the game sound over the video: down under the voice, back up in its pauses."""
    hop = SR // 100
    m = np.abs(narr[:len(narr) // hop * hop, 0]).reshape(-1, hop).max(1) > 0.02
    on = np.convolve(m, np.ones(45), "same") > 0          # 0.22 s either side: no pumping between words
    g = np.where(on, 10 ** (DUCK_DB / 20), 1.0)
    k = np.hanning(21)
    return np.convolve(np.pad(g, 10, "edge"), k / k.sum(), "valid")


def keys(*pts):
    return [{"t": round(t, 3), "v": round(v, 3)} for t, v in pts]


def access(clip, asset, sfx, out, rank, st, words):
    """1.4 s opening of a place: the badge drops in, is scanned, refused, and flies off. The footage keeps playing behind."""
    n = rank["n"]
    FX.dim(out / "cc_dim.png"); FX.denied(out / "cc_denied.png", words[1]); FX.access_card(out / f"cc_card{n}.png", n, rank["name"], words[0])
    clip(type="image", lane="overlay", asset=asset("cc_dim.png", "image/png"), name="Fond", start=st, dur=1.45, inn=0,
         kf={"opacity": keys((0, 0), (.15, .5), (1.15, .5), (1.45, 0))})
    clip(type="image", lane="overlay", asset=asset(f"cc_card{n}.png", "image/png"), name=f"Badge {n}", start=st + .01, dur=1.43, inn=0,
         kf={"y": keys((0, -100), (.22, 3), (.32, 0), (1.12, 0), (1.42, 0)), "x": keys((0, -12), (.25, 0), (1.12, 0), (1.42, 110)),
             "rot": keys((0, -22), (.25, 2), (.34, -2), (1.12, -2), (1.42, 18)), "scale": keys((.3, 1), (.5, 1.05), (1.12, 1.08))})
    clip(type="image", lane="overlay", asset=asset("cc_denied.png", "image/png"), name="Accès interdit", start=st + .66, dur=.56, inn=0,
         kf={"scale": keys((0, 1.7), (.1, .98), (.16, 1)), "rot": keys((0, -9), (.1, -4)), "opacity": keys((0, 0), (.05, 1), (.46, 1), (.56, 0))})
    for k, off, v in (("riser", -1.9, .16), ("whoosh", -.35, .3), ("hit", .12, .5), ("scan", .42, .2), ("deny", .68, .16), ("whoosh", .95, .22)):
        sfx.append([k, st + off, v])


def graphic(clip, asset, sfx, out, i, q):
    """One "fx" entry of edit.json: a viewfinder following a target, a verdict stamp or a label."""
    f, at, dur, col = out / f"cc_fx{i}.png", q["at"], q["dur"], q.get("color", "red")
    x, y = (q.get("x", .5) - .5) * 100, (q.get("y", .42) - .5) * 100
    base = dict(type="image", lane="overlay", name=q.get("text") or q.get("label"), start=at, dur=dur, inn=0)
    if q["fx"] == "track":
        FX.viewfinder(f, q["label"], col)
        ks = q["keys"]
        sc = [k[3] * FX.H / FX.BOX for k in ks]
        clip(**base, asset=asset(f.name, "image/png"), p={"fadeOut": .12},
             kf={"x": keys(*[(k[0], (k[1] - .5) * 100) for k in ks]), "y": keys(*[(k[0], (k[2] - .5) * 100) for k in ks]),
                 "scale": keys((0, sc[0] * 2.2), (.2, sc[0] * .92), (.28, sc[0]), *[(k[0], z) for k, z in zip(ks, sc) if k[0] > .3]),
                 "opacity": keys((0, 0), (.1, 1))})
        sfx.append(["lock", at + .05, .2])
    elif q["fx"] == "stamp":
        FX.stamp(f, q["text"], col)
        clip(**base, asset=asset(f.name, "image/png"), p={"x": x, "y": y, "fadeOut": .12},
             kf={"scale": keys((0, 2.6), (.13, .94), (.2, 1), (dur, 1.03)), "rot": keys((0, -16), (.13, -6)), "opacity": keys((0, 0), (.08, 1))})
        sfx.append(["stamp", at + .1, .7])
    elif q["fx"] == "chip":
        FX.chip(f, q["text"], col)
        clip(**base, asset=asset(f.name, "image/png"), p={"y": y, "fadeOut": .15}, kf={"x": keys((0, x - 45), (.24, x + 1), (.34, x))})
        sfx.append(["pop", at + .05, .28])
    else:
        raise ValueError(q["fx"])


def build(pid):
    s, out = S.load(pid), R.rdir(pid)
    e = C.read(C.folder(pid) / "edit.json")
    info = C.read(out / "render.json")
    bad = MT.problems(s)
    if bad:
        raise ValueError("\n".join(bad))
    lib, lay = FT.load()["clips"], MT.layout(s)
    total = lay[-1]["start"] + lay[-1]["dur"]
    narr = read_wav(out / "narration.wav")
    duck = duck_curve(narr)
    assets, clips = {}, []

    def asset(name, kind):
        assets[name] = kind
        return name

    def clip(**k):
        p = k.pop("p", {})
        clips.append({**k, "p": p})

    k, t, game_lines = 0, 0.0, []
    cues = read_srt(out / "narration.srt")
    spans = [(a, b) for a, b, _ in cues]
    for b, tl in zip(s["beats"], lay):
        for c in b["cuts"]:
            n = MT.cut_frames(c)
            dur, ed = n / FPS, e["cuts"].get(str(k), {})
            r = ramp(ed["speed"], dur) if ed.get("speed") else None
            vid, wav = out / f"cc_{k:02d}.mp4", out / f"cc_{k:02d}.wav"
            g = f",eq=gamma={c['gamma']}" if c.get("gamma") else ""
            if not vid.exists() or "--fresh" in sys.argv:
                N.ffmpeg("-ss", f"{c['in']:.3f}", "-i", FT.media_for(c["id"]), "-an", "-vf",
                         f"{MT.picture(c, lib[c['id']])}{g},format=yuv420p", "-frames:v", n, "-c:v", "libx264",
                         "-preset", "fast", "-crf", "15", "-g", "8", "-bf", "0", "-r", FPS, "-movflags", "+faststart", vid)
            x = read_wav(out / f"m{k:02d}.wav").copy()
            at = np.arange(len(x)) / SR                    # footage time -> where it lands -> how far it is ducked
            grid = np.linspace(0, dur, 2001)
            land = t + np.interp(at, source_at(r, dur, grid), grid)
            x *= np.interp(land, np.arange(len(duck)) / 100, duck)[:, None]
            write_wav(wav, x)
            look = {"contrast": 1.06, "sat": 1.12, **ed.get("look", {})}
            tr = {"transType": ed["trans"][0], "transDur": ed["trans"][1]} if ed.get("trans") else {}
            clip(type="video", lane="main", asset=asset(vid.name, "video/mp4"), name=f"{b['chapter']} #{k}", start=t, dur=dur,
                 inn=0.0 if r else 1 / 60, ramp=r, kf=camera(ed, r, dur), p={**look, **tr, "volume": 0, "fx": ed.get("fx", [])})
            clip(type="audio", lane="audio", asset=asset(wav.name, "audio/wav"), name=f"Jeu #{k}", start=t, dur=dur, inn=0, ramp=r,
                 p={"volume": MASTER * ed.get("volume", 1.0)})
            for a, z, txt in s.get("dialogue", {}).get(c["id"], []):
                a2, z2 = max(a, c["in"]) - c["in"], min(z, c["out"]) - c["in"]
                if z2 - a2 < 0.6:
                    continue
                a3, z3 = t + output_at(r, dur, a2), t + output_at(r, dur, z2)
                if not any(p < z3 and a3 < q for p, q in spans):
                    game_lines.append((a3, z3, txt))
            t += dur
            k += 1

    write_wav(out / "cc_narration.wav", narr)
    ps = info["platform_sound"]
    N.ffmpeg("-stream_loop", "-1", "-i", C.ROOT / ps["file"], "-t", f"{total:.3f}", "-ac", "2", "-ar", SR, "-c:a", "pcm_s16le", out / "cc_music.wav")
    clip(type="audio", lane="audio", asset=asset("cc_narration.wav", "audio/wav"), name="Voix", start=0, dur=total, inn=0, p={"volume": MASTER * 1.26})
    clip(type="audio", lane="audio", asset=asset("cc_music.wav", "audio/wav"), name=f"{ps['track']} ({ps['volume_pct']} %)", start=0, dur=total, inn=0,
         p={"volume": MASTER * ps["volume_pct"] / 100, "fadeOut": 2})

    runs, at = [], 0.0                                   # the credit follows the source on screen
    for c in (c for b in s["beats"] for c in b["cuts"]):
        who, d = lib[c["id"]]["attribution"], MT.cut_frames(c) / FPS
        if runs and runs[-1][0] == who:
            runs[-1][2] += d
        else:
            runs.append([who, at, d])
        at += d
    whos = sorted({r[0] for r in runs})
    for i, who in enumerate(whos):
        R.credit_png(who, out / f"cc_credit{i}.png")
    for who, a, d in runs:
        clip(type="image", lane="overlay", asset=asset(f"cc_credit{whos.index(who)}.png", "image/png"), name=f"Source : {who}", start=a, dur=d, inn=0)
    if s.get("spoiler_banner"):
        MT.banner_png(s["spoiler_banner"], out / "cc_banner.png")
        clip(type="image", lane="overlay", asset=asset("cc_banner.png", "image/png"), name="Spoilers", start=0, dur=7, inn=0, p={"fadeOut": .25})
    for b, tl in zip(s["beats"], lay):
        if not b.get("rank"):
            continue
        n, st = b["rank"]["n"], tl["start"]
        MT.badge_png(b["rank"], out / f"cc_rank{n}.png")
        if e.get("badges"):
            access(clip, asset, e["sfx"], out, b["rank"], st, e.get("card", ["BADGE D'ACCÈS", "ACCÈS INTERDIT"]))
            a, d = st + 1.42, min(e.get("panel", 4.2), tl["dur"]) - 1.42
            clip(type="image", lane="overlay", asset=asset(f"cc_rank{n}.png", "image/png"), name=b["rank"]["name"], start=a, dur=d, inn=0,
                 kf={"x": [{"t": 0, "v": 48}, {"t": .26, "v": -1.2}, {"t": .38, "v": 0}]}, p={"fadeOut": .22, "y": e.get("panel_y", {}).get(str(n), 0)})
            continue
        clip(type="text", lane="text", name=f"N{n}", start=st + .02, dur=.62, inn=0,
             p={**BIG, "text": str(n), "size": 430, "color": "#ff2bd6", "stroke": "#ffffff", "strokeW": 16, "anim": "pop", "fadeOut": .14, "y": -4})
        a, d = st + .55, min(5.2, tl["dur"]) - .55
        clip(type="image", lane="overlay", asset=asset(f"cc_rank{n}.png", "image/png"), name=b["rank"]["name"], start=a, dur=d, inn=0,
             kf={"x": [{"t": 0, "v": 48}, {"t": .26, "v": -1.2}, {"t": .38, "v": 0}]}, p={"fadeOut": .22})
        for kind, off, vol in (("whoosh", -.5, .30), ("hit", .0, .62), ("whoosh", .42, .16)):
            e["sfx"].append([kind, st + off, vol])

    ranks = [(b["rank"], tl["start"]) for b, tl in zip(s["beats"], lay) if b.get("rank")]
    if e.get("badges"):
        for i, (rk, st) in enumerate(ranks):
            end = ranks[i + 1][1] if i + 1 < len(ranks) else total
            FX.progress(out / f"cc_prog{i}.png", i + 1, len(ranks))
            clip(type="image", lane="overlay", asset=asset(f"cc_prog{i}.png", "image/png"), name=f"Progression {i + 1}", start=st, dur=end - st, inn=0)
    if e.get("choices"):
        FX.choices(out / "cc_choices.png", [(rk["n"], rk["name"]) for rk, _ in reversed(ranks)])
        clip(type="image", lane="overlay", asset=asset("cc_choices.png", "image/png"), name="Votre numéro ?", start=e["choices"][0], dur=e["choices"][1], inn=0,
             kf={"x": [{"t": 0, "v": -48}, {"t": .3, "v": 1}, {"t": .42, "v": 0}]})
    for i, q in enumerate(e.get("fx", [])):
        graphic(clip, asset, e["sfx"], out, i, q)

    names = {b["rank"]["name"].lower() for b in s["beats"] if b.get("rank")} | {w.lower() for w in e.get("highlight", [])}
    for a, b_, x in regroup(cues):
        hot = re.sub(r"[ \u00a0.,:!?]+$", "", x).lower() in names
        clip(type="text", lane="text", name=x, start=a, dur=b_ - a, inn=0,
             p={**CAP, "text": x, "size": 48 if hot else 44, "color": "#00f0ff" if hot else "#ffffff", "anim": "pop"})
    for a, z, x in game_lines:
        clip(type="text", lane="text", name=x, start=a, dur=z - a, inn=0, p={**CAP, "text": x, "size": 38, "color": "#ffe660", "anim": "none", "fadeIn": .08})
    for q in e.get("text", []):
        q = dict(q)
        clip(type="text", lane="text", name=q["text"], start=q.pop("at"), dur=q.pop("dur"), inn=0, p={**BIG, **q})
    for kind, at, vol in e["sfx"]:
        if kind in FX.SOUNDS:
            w = out / f"cc_s_{kind}.wav"
            if str(w.name) not in assets:
                write_wav(w, FX.sound(kind))
            clip(type="audio", lane="audio", asset=asset(w.name, "audio/wav"), name=f"SFX {kind}", start=max(0, round(at, 3)),
                 dur=round(N._dur(w), 3), inn=0, p={"volume": round(MASTER * vol, 3)})
            continue
        clip(type="audio", lane="audio", sfx=kind, name=f"SFX {kind}", start=max(0, round(at, 3)), dur=0, inn=0, p={"volume": round(MASTER * vol, 3)})
    C.save(out / "cc_project.json", {"name": f"{pid} montage", "aspect": "16:9", "total": total, "assets": assets, "clips": clips})
    return {"cuts": k, "clips": len(clips), "seconds": round(total, 2), "game_lines": len(game_lines),
            "captions": [x for _, _, x in regroup(cues)]}


if __name__ == "__main__":
    print(json.dumps(build(sys.argv[1]), ensure_ascii=False, indent=1))
