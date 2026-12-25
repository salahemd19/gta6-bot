"""Long-form editing plan, 16:9 render and quality control (independent of cloud/factory.py, which is 9:16).

edit_plan(pid)  -> edit_plan.json: per beat the footage to capture, overlays, transition, music section, sfx,
                   target length in the final cut; it maps any capture dropped in projects/<id>/footage/ to its beat.
render(pid)     -> r/<id>_animatic.mp4 (or _final.mp4 when every beat has footage and every [RESULT] is filled):
                   cards or footage per beat, slow push-in, voice per beat, whisper captions (ASS, burned in),
                   music bed ducked under the voice, chapter transition sfx, EBU R128 loudness to -14 LUFS.
qc(pid)         -> r/qc.json: resolution, fps, duration, audio present, integrated loudness and true peak, black
                   segments, open results, frames extracted for a person to look at. Animatics never pass as finals.
"""
import hashlib
import json
import re
import subprocess
import wave
from pathlib import Path

from PIL import Image, ImageDraw

from . import common as C
from . import music as M
from . import narrate as N
from . import script as S
from . import skills
from .thumbs import font, hexrgb

LABEL_COL = {"CONFIRMED": "cyan", "TESTED": "white", "COMMUNITY": "magenta", "UNVERIFIED": "amber"}
BED = C.ROOT / "music" / "original" / "vci-night-drive.mp3"   # channel-owned original, APPROVED for YouTube
SFX = C.ROOT / "music" / "sfx" / "vci_transition.wav"


def rdir(pid):
    d = C.folder(pid) / "r"
    d.mkdir(parents=True, exist_ok=True)
    return d


def footage_for(pid, beat):
    """Own capture first (footage/beat_<n>*.mp4), then reviewed library clips assigned to the beat in script.json
    ({"library": [{"id": ...}]}): only clips the library marks usable, cut to their reviewed window, with a credit."""
    fd = C.folder(pid) / "footage"
    own = sorted(str(p) for p in fd.glob(f"beat_{beat}_*.mp4")) + sorted(str(p) for p in fd.glob(f"beat_{beat}.mp4")) if fd.exists() else []
    from . import footage as FT  # noqa: PLC0415
    lib = FT.load()["clips"]
    b = next((x for x in S.load(pid)["beats"] if x["id"] == beat), {}) if (C.folder(pid) / "script.json").exists() else {}
    used = []
    f = FT.cfg()
    for ref in b.get("library", []):
        e = lib.get(ref["id"])
        if e and f.get("gameplay_only") and e.get("source") in f.get("trailer_sources", []):
            continue  # owner rule: real gameplay only, never trailer footage
        if e and e["status"] == "kept" and FT.media_for(ref["id"]):
            w = e["review"]["window"]
            credit = e["attribution"] + (" - atmosphere, not the claim" if ref.get("atmosphere") else "")
            used.append({"file": FT.media_for(ref["id"]), "start": w[0], "len": min(w[1] - w[0], FT.cfg()["max_use_seconds"]),
                         "credit": credit, "id": ref["id"], "crop": FT.crop_px(e)})
    return own + used


def used_elsewhere(pid):
    """{clip id: [other projects]} for every library clip this project shares with another project."""
    me = {r["id"] for b in S.load(pid)["beats"] for r in b.get("library", [])}
    # used_clips.json: clips of videos whose script is not in this checkout
    out = {k: [q for q in v if q != pid] for k, v in C.read(C.DB / "used_clips.json", {}).items() if k in me}
    out = {k: v for k, v in out.items() if v}
    for sp in sorted((C.ROOT / "db" / "longform" / "projects").glob("*/script.json")):
        other = sp.parent.name
        if other == pid:
            continue
        for b in json.loads(sp.read_text(encoding="utf-8-sig")).get("beats", []):
            for r in b.get("library", []):
                if r["id"] in me:
                    out.setdefault(r["id"], []).append(other)
    return {k: sorted(set(v)) for k, v in out.items()}


def footage_policy(pid):
    """Problems with the owner's footage rule (empty list = fine): trailer clips, clips reused from another video,
    and footage beats with no real gameplay (own capture or a kept, non-trailer library clip)."""
    from . import footage as FT  # noqa: PLC0415
    f, lib = FT.cfg(), FT.load()["clips"]
    if not f.get("gameplay_only"):
        return []
    problems = []
    for b in S.load(pid)["beats"]:
        trailer = [r["id"] for r in b.get("library", []) if (lib.get(r["id"]) or {}).get("source") in f.get("trailer_sources", [])]
        if trailer:
            problems.append(f"beat {b['id']}: Rockstar trailer footage {trailer}")
        if not is_graphic(pid, b["id"]) and not footage_for(pid, b["id"]):
            problems.append(f"beat {b['id']}: no real gameplay clip")
    if f.get("no_reuse_across_projects"):
        for cid, others in used_elsewhere(pid).items():
            problems.append(f"clip {cid} already used in {', '.join(others)}")
    return problems


def platform_sound(pid):
    """script.json "platform_sound": {"file", "track", "volume_pct"}: a YouTube Audio Library track mixed under the
    whole video at a fixed volume. Refused (None) above the owner's cap or when the file is missing."""
    from . import publish as P  # noqa: PLC0415
    if not (C.folder(pid) / "script.json").exists():
        return None
    ps = S.load(pid).get("platform_sound")
    if not ps or not (C.ROOT / ps.get("file", "")).exists() or not 0 < float(ps.get("volume_pct", 0)) <= P.MAX_SOUND_PCT:
        return None
    return ps


def is_graphic(pid, beat):
    """A beat marked "graphic": true in script.json is meant to be a card (rules, scoreboard, end screen): its card is
    the finished visual, not a placeholder for missing footage."""
    if not (C.folder(pid) / "script.json").exists():
        return False
    return bool(next((x for x in S.load(pid)["beats"] if x["id"] == beat), {}).get("graphic"))


def credit_png(text, path):
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = font(30)
    label = f"CLIP: {text}"
    w = d.textlength(label, font=f)
    d.rounded_rectangle((40, 40, 40 + w + 36, 96), radius=10, fill=(7, 6, 13, 200))
    d.text((58, 50), label, font=f, fill=(0, 240, 255, 255))
    im.save(path)


def still(frame, out, credit, tag, circles=(), crop=None, rows=(), lift=False):
    """An annotated freeze-frame (a beat's "still"): the source frame cropped to 16:9, circles on what the narration
    points at (1920x1080 coordinates after the crop), a tag line at the bottom, optional checklist rows on the right
    [(label, state, colour)], and the source credit baked in so a still is never shown uncredited."""
    brand = C.cfg()["brand"]
    im = Image.open(frame).convert("RGB")
    if crop:
        im = im.crop(crop)
    im = im.resize((1920, 1080), Image.LANCZOS)
    if lift:  # the frame's own bottom is evidence (an on-screen caption): shrink it above the burned-in caption band
        k = 0.82
        small = im.resize((int(1920 * k), int(1080 * k)), Image.LANCZOS)
        im = Image.new("RGB", (1920, 1080), (7, 6, 13))
        im.paste(small, ((1920 - small.width) // 2, 20))
        circles = [((x0 * k) + (1920 - small.width) // 2, y0 * k + 20, (x1 * k) + (1920 - small.width) // 2, y1 * k + 20)
                   for x0, y0, x1, y1 in circles]
    d = ImageDraw.Draw(im, "RGBA")
    cyan, mag = hexrgb(brand["cyan"]), hexrgb(brand["magenta"])
    for x0, y0, x1, y1 in circles:
        for k, a in ((14, 70), (6, 255)):
            d.ellipse((x0 - k, y0 - k, x1 + k, y1 + k), outline=cyan + (a,), width=6)
    if rows:
        f = font(46)
        d.rounded_rectangle((1280, 300, 1880, 330 + 90 * len(rows)), 16, fill=(7, 6, 13, 215))
        for i, (label, state, col) in enumerate(rows):
            c = hexrgb(brand[col])
            d.text((1310, 325 + 90 * i), label, font=f, fill=(240, 242, 255, 255))
            d.text((1310 + 300, 335 + 90 * i), state, font=font(32), fill=c + (255,))
    if tag:
        f = font(54)
        w = d.textlength(tag, font=f)
        ty = 120  # under the credit: the bottom band belongs to the burned-in captions
        d.rounded_rectangle((60, ty, 60 + w + 48, ty + 76), 12, fill=(7, 6, 13, 220))
        d.text((84, ty + 8), tag, font=f, fill=mag + (255,) if tag.startswith("NOT") else (255, 255, 255, 255))
    label = f"CLIP: {credit}"
    f = font(30)
    d.rounded_rectangle((40, 40, 40 + d.textlength(label, font=f) + 36, 96), 10, fill=(7, 6, 13, 200))
    d.text((58, 50), label, font=f, fill=cyan + (255,))
    im.save(out, quality=90)
    return out


def has_still(pid, beat):
    if not (C.folder(pid) / "script.json").exists():
        return False
    return still_for(pid, next((x for x in S.load(pid)["beats"] if x["id"] == beat), {})) is not None


def still_for(pid, b):
    """A beat's annotated still (script.json "still": path inside the project), or None."""
    p = C.folder(pid) / b["still"] if b.get("still") else None
    return p if p and p.exists() else None


SEG_VERSION = 3  # bump when the segment-building code changes, so cached beats are rebuilt


def _stat(p):
    p = Path(p)
    return [str(p), p.stat().st_size, int(p.stat().st_mtime)] if p.exists() else [str(p), None]


def seg_key(b, dur, files, crf, chapter_no, total, animatic, still_png):
    """Everything a beat's video segment is built from. Same key -> the segment on disk is still right."""
    src = [dict(f, file=_stat(f["file"])) if isinstance(f, dict) else _stat(f) for f in files]
    blob = json.dumps([SEG_VERSION, b, dur, crf, chapter_no, total, animatic, src, _stat(still_png) if still_png else None],
                      sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()


def edit_plan(pid):
    s = S.load(pid)
    mp = M.plan(s)
    cue_of = {b: sec for sec in mp["sections"] for b in sec["beats"]}
    beats, prev_ch = [], None
    for b in s["beats"]:
        new_ch = b["chapter"] != prev_ch
        prev_ch = b["chapter"]
        sec = cue_of.get(b["id"], {})
        beats.append({
            "beat": b["id"], "chapter": b["chapter"], "kind": b["kind"], "final_cut_target_s": b.get("est_s"),
            "capture": b["on_screen"], "overlay_text": b.get("text"), "claims": b.get("claims", []),
            "transition_in": "chapter card 0.6 s + transition sfx" if new_ch and b["id"] != 1 else ("cold open, hard cut" if b["id"] == 1 else "straight cut on action"),
            "motion": "slow push-in 5 % on stills; no shake; freeze-frame + zoom on each test result",
            "map": "animated pin on the Leonida map" if re.search(r"map|pin", b["on_screen"], re.I) else None,
            "music": {"cue": b.get("music"), "track_options": [t["id"] for t in sec.get("tracks", [])], "brief": sec.get("audio_library_brief")},
            "sfx": ["vci-transition"] if new_ch and b["id"] != 1 else [],
            "captions": "burned-in, 7 words max per cue, bottom third, white on black outline",
            "footage_files": footage_for(pid, b["id"]),
            "results_open": bool(S.RESULT.search(b["narration"]))})
    plan = {"id": pid, "at": C.now(), "frame": "1920x1080 30 fps", "beats": beats, "music": mp,
            "audio_mix": {"voice": "-14 LUFS integrated after mix", "music_under_voice_db": C.cfg()["render"]["music_db_under_voice"],
                          "ducking": "sidechain on the voice, 250 ms release", "true_peak": C.cfg()["render"]["loudness_tp"]},
            "missing_footage": [x["beat"] for x in beats if not x["footage_files"] and not is_graphic(pid, x["beat"]) and not has_still(pid, x["beat"])],
            "open_results": [x["beat"] for x in beats if x["results_open"]]}
    C.save(C.folder(pid) / "edit_plan.json", plan)
    return plan


def card(b, chapter_no, total, path, animatic=True):
    brand = C.cfg()["brand"]
    W, H = 1920, 1080
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im, "RGBA")
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(7 + 12 * t), int(6 + 26 * t), int(16 + 14 * (1 - t))))
    cyan, mag, white, amber = (hexrgb(brand[k]) for k in ("cyan", "magenta", "white", "amber"))
    d.rectangle((0, 0, 14, H), fill=cyan + (255,))
    d.text((70, 60), f"{chapter_no:02d} / {total:02d}   {b['chapter'].upper()}", font=font(44), fill=cyan + (255,))
    big = (b.get("text") or "").replace("[VERDICT]", "VERDICT PENDING")
    size = 120
    while size > 50 and d.textbbox((0, 0), big, font=font(size))[2] > W - 200:
        size -= 6
    d.text((W // 2, H // 2 - 80), big, font=font(size), fill=white + (255,), anchor="mm", stroke_width=6, stroke_fill=(0, 0, 0, 255))
    for i, lab in enumerate(re.findall(r"[/-]\s*(CONFIRMED|TESTED|COMMUNITY|UNVERIFIED)", big)):  # explicit labels only
        col = {"cyan": cyan, "white": white, "magenta": mag, "amber": amber}[LABEL_COL[lab]]
        d.rounded_rectangle((W // 2 - 220 + i * 460, H // 2 + 20, W // 2 + 220 + i * 460, H // 2 + 90), 14, fill=col + (230,))
        d.text((W // 2 + i * 460, H // 2 + 55), lab, font=font(46), fill=(5, 5, 12, 255), anchor="mm")
    if animatic:
        d.rounded_rectangle((70, H - 330, W - 70, H - 200), 16, fill=(255, 255, 255, 16), outline=(255, 255, 255, 60), width=2)
        cap = "FOOTAGE TO CAPTURE: " + b["on_screen"]
        f = font(30)
        lines, cur = [], ""
        for w in cap.split():
            if d.textbbox((0, 0), cur + " " + w, font=f)[2] > W - 200:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        for i, ln in enumerate(lines[:3]):
            d.text((100, H - 315 + i * 38), ln, font=f, fill=(210, 215, 235, 230))
        d.text((W - 70, 60), "ANIMATIC - NOT FOR UPLOAD", font=font(40), fill=amber + (255,), anchor="ra")
    logo = C.ROOT / "docs" / "logo.jpg"
    if logo.exists():
        im.paste(Image.open(logo).convert("RGB").resize((96, 96)), (W - 166, H - 136))
    im.save(path)


def _probe(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                        "-of", "json", str(f)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def _ass(cues, path):
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: Cap,Bahnschrift,52,&H00FFFFFF,&H00000000,&H64000000,1,1,4,1,2,200,200,40\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Text\n")

    def t(x):
        cs = int(round(x * 100))
        return f"{cs // 360000}:{cs % 360000 // 6000:02d}:{cs % 6000 // 100:02d}.{cs % 100:02d}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(head)
        for a, b, txt in cues:
            f.write(f"Dialogue: 0,{t(a)},{t(b)},Cap,{txt.replace(chr(10), ' ')}\n")


def render(pid, quality="final"):
    s = S.load(pid)
    plan = edit_plan(pid)
    animatic = bool(plan["missing_footage"] or plan["open_results"])
    out = rdir(pid)
    voices = N.voice_beats(pid, fill_results=True)
    chapters = []
    timeline, t = [], 0.0
    seen = []
    for b, v in zip(s["beats"], voices):
        if b["chapter"] not in seen:
            seen.append(b["chapter"])
            chapters.append({"start_s": round(t), "title": b["chapter"]})
        dur = max(4.0, v["seconds"] + 1.2)
        timeline.append({"beat": b["id"], "start": round(t, 3), "dur": round(dur, 3), "voice": v["file"], "source": v["source"]})
        t += dur
    total = t
    seg_list = out / "segments.txt"
    crf = str(C.cfg()["render"]["crf"])
    with open(seg_list, "w", encoding="utf-8") as sl:
        for b, tl in zip(s["beats"], timeline):
            seg = out / f"s{b['id']:02d}.mp4"
            files = footage_for(pid, b["id"])
            dur = f"{tl['dur']:.3f}"
            fit = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p"
            key = seg_key(b, dur, files, crf, seen.index(b["chapter"]) + 1, len(seen), animatic, still_for(pid, b))
            kf = seg.with_suffix(".key")
            if seg.exists() and kf.exists() and kf.read_text() == key:  # unchanged beat: reuse its segment
                sl.write(f"file '{seg.name}'\n")
                continue
            if files and isinstance(files[0], dict):
                # reviewed library clips, each its own window and credit, played in order (never looped: a repeated
                # 2 s shot reads as filler); the beat's card holds the rest of the narration with a slow push-in
                parts, used_s = [], 0.0
                for k, f0 in enumerate(x for x in files if isinstance(x, dict)):
                    if used_s >= tl["dur"] - 0.5:
                        break
                    ln = min(f0["len"], tl["dur"] - used_s)
                    win = out / f"w{b['id']:02d}_{k}.mp4"
                    cr = out / f"cr{b['id']:02d}_{k}.png"
                    credit_png(f0["credit"], cr)
                    cut = (f"crop={f0['crop'][2]}:{f0['crop'][3]}:{f0['crop'][0]}:{f0['crop'][1]}," if f0.get("crop") else "") + fit
                    N.ffmpeg("-ss", f"{f0['start']:.2f}", "-t", f"{ln:.3f}", "-i", f0["file"], "-i", cr, "-an", "-filter_complex",
                             f"[0:v]{cut}[v];[v][1:v]overlay=0:0,format=yuv420p", "-r", "30",
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, win)
                    parts.append(win)
                    used_s += ln
                rest = tl["dur"] - used_s
                if rest > 0.05:
                    png = still_for(pid, b) or out / f"c{b['id']:02d}.png"
                    if not still_for(pid, b):
                        card(b, seen.index(b["chapter"]) + 1, len(seen), png, animatic=False)
                    frames = max(1, int(round(rest * 30)))
                    hold = out / f"w{b['id']:02d}_card.mp4"
                    N.ffmpeg("-i", png, "-vf", f"zoompan=z='1+0.04*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                             f":d={frames}:s=1920x1080:fps=30,format=yuv420p", "-frames:v", frames,
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, hold)
                    parts.append(hold)
                lst = out / f"w{b['id']:02d}.txt"
                lst.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
                N.ffmpeg("-f", "concat", "-safe", "0", "-i", lst.name, "-t", dur, "-c:v", "libx264", "-preset", "veryfast",
                         "-crf", crf, "-pix_fmt", "yuv420p", seg.name, cwd=out)
            elif files:
                N.ffmpeg("-stream_loop", "-1", "-i", files[0], "-t", dur, "-an", "-vf", fit,
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, seg)
            else:
                png = still_for(pid, b) or out / f"c{b['id']:02d}.png"
                if not still_for(pid, b):
                    card(b, seen.index(b["chapter"]) + 1, len(seen), png, animatic and not b.get("graphic"))
                frames = max(1, int(round(tl["dur"] * 30)))
                # centred 5 % push-in over the beat (zoompan keeps the frame centred; a moving crop would pan)
                N.ffmpeg("-i", png, "-vf", f"zoompan=z='1+0.05*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                         f":d={frames}:s=1920x1080:fps=30,format=yuv420p", "-frames:v", frames,
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, seg)
            kf.write_text(key)
            sl.write(f"file '{seg.name}'\n")
    N.ffmpeg("-f", "concat", "-safe", "0", "-i", seg_list.name, "-c", "copy", "video.mp4", cwd=out)
    # narration: each beat's voice padded to its slot, then joined
    vlist = out / "voice.txt"
    with open(vlist, "w", encoding="utf-8") as vl:
        for tl in timeline:
            pad = out / f"v{tl['beat']:02d}.wav"
            N.ffmpeg("-i", tl["voice"], "-af", f"adelay=300|300,apad=whole_dur={tl['dur']:.3f}", "-ar", "48000", "-ac", "1", pad)
            vl.write(f"file '{pad.name}'\n")
    N.ffmpeg("-f", "concat", "-safe", "0", "-i", vlist.name, "-c", "pcm_s16le", "narration.wav", cwd=out)
    how, cues = N.transcribe(out / "narration.wav", out / "narration.srt",
                             [(tl["start"] + 0.3, tl["start"] + 0.3 + v["seconds"], v["text"]) for tl, v in zip(timeline, voices)],
                             terms=N.glossary(v["text"] for v in voices), script=" ".join(v["text"] for v in voices), lang=C.language(pid))
    _ass(cues, out / "captions.ass")
    # mix: voice + ducked owned bed + transition sfx at each chapter start after the first
    r = C.cfg()["render"]
    inputs = ["-i", "narration.wav"]
    fc = []
    ps = platform_sound(pid)
    if ps:  # owner rule: a platform library track at a fixed volume (<= the cap) replaces the owned bed
        inputs += ["-stream_loop", "-1", "-i", str(C.ROOT / ps["file"])]
        fc.append(f"[1:a]atrim=0:{total:.3f},volume={ps['volume_pct'] / 100:.3f},aformat=channel_layouts=stereo[duck]")
        fc.append("[0:a]aformat=channel_layouts=stereo[vo]")
        mix = ["[vo]", "[duck]"]
    elif BED.exists():
        inputs += ["-stream_loop", "-1", "-i", str(BED)]
        fc.append(f"[1:a]atrim=0:{total:.3f},volume={r['music_db_alone']}dB,aformat=channel_layouts=stereo[bed]")
        fc.append("[0:a]aformat=channel_layouts=stereo,asplit=2[vo][key]")
        fc.append("[bed][key]sidechaincompress=threshold=0.02:ratio=12:attack=20:release=250[duck]")
        mix = ["[vo]", "[duck]"]
    else:
        fc.append("[0:a]aformat=channel_layouts=stereo[vo]")
        mix = ["[vo]"]
    if SFX.exists():
        k = 2 if (ps or BED.exists()) else 1   # next input index: 0 = narration, 1 = bed (when present)
        for i, ch in enumerate(chapters[1:]):
            inputs += ["-i", str(SFX)]
            k += 1 if i else 0
            ms = int(ch["start_s"] * 1000)
            fc.append(f"[{k}:a]volume=-6dB,adelay={ms}|{ms},aformat=channel_layouts=stereo[s{i}]")
            mix.append(f"[s{i}]")
    fc.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,"
              f"loudnorm=I={r['loudness_i']}:TP={r['loudness_tp']}:LRA=11,aresample=48000[mix]")
    N.ffmpeg(*inputs, "-filter_complex", ";".join(fc), "-map", "[mix]", "-c:a", "pcm_s16le", "mix.wav", cwd=out)
    name = f"{pid}_{'animatic' if animatic else 'final'}.mp4"
    N.ffmpeg("-i", "video.mp4", "-i", "mix.wav", "-vf", "subtitles=captions.ass", "-c:v", "libx264", "-preset", r["preset"],
             "-crf", crf, "-maxrate", r["maxrate"], "-bufsize", r["bufsize"], "-pix_fmt", "yuv420p", "-c:a", "aac",
             "-b:a", "192k", "-shortest", "-movflags", "+faststart", name, cwd=out)
    # skills on the REAL transcript: chapter boundaries and an edit decision list
    ych = skills.chapters(out / "narration.srt", target=len(chapters), project=pid)
    edl = skills.deadair(out / "narration.srt", floor=0.6, project=pid)  # 0.6 s: long-form keeps sentence breaths
    info = {"id": pid, "at": C.now(), "file": str((out / name).relative_to(C.ROOT)), "animatic": animatic,
            "duration_s": round(total, 2), "voice_sources": sorted({tl["source"] for tl in timeline}),
            "captions": how, "music_bed": (ps["track"] if ps else (BED.name if BED.exists() else None)), "platform_sound": ps, "timeline": timeline,
            "chapters": chapters, "yt_chapters": ych, "yt_edit": edl}
    C.save(out / "render.json", info)
    return info


def finish_audio(r):
    """Loudness, then a limiter 2 dB under the peak target, because AAC raises the peaks it is given. The limiter runs
    at loudnorm's own 192 kHz, before the 48 kHz resample: at 48 kHz it misses the peaks between samples."""
    return (f"loudnorm=I={r['loudness_i']}:TP={r['loudness_tp']}:LRA=11,"
            f"alimiter=limit={10 ** ((r['loudness_tp'] - 2) / 20):.4f}:attack=2:release=60:level=false,aresample=48000")


def finish_capclip(pid, export):
    """Owner rule (11 Dec 2026): no long video is published without a pro montage edit in CapClip. CapClip exports by
    recording its canvas in real time (MediaRecorder, variable frame rate, webm or mp4), so the export is conformed here
    to 1920x1080, constant 30 fps, H.264 + AAC 48 kHz at -14 LUFS, recorded as the project's final, then QC runs."""
    out = rdir(pid)
    src = Path(export)
    if not src.exists():
        return {"finished": False, "why": f"no such export: {src}"}
    info = C.read(out / "render.json")
    r = C.cfg()["render"]
    dst = out / f"{pid}_final_capclip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src),
                    "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
                    "-af", finish_audio(r),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-r", "30", "-c:a", "aac", "-b:a", "320k",
                    "-movflags", "+faststart", str(dst)], check=True)
    dur = float(_probe(dst).get("format", {}).get("duration", 0))
    info.update(file=str(dst.relative_to(C.ROOT)), duration_s=round(dur, 2), animatic=False,
                edited_in="capclip", capclip_export=str(src), capclip_at=C.now())
    C.save(out / "render.json", info)
    return {"finished": True, "file": info["file"], "qc": qc(pid)}


def qc(pid):
    out = rdir(pid)
    info = C.read(out / "render.json")
    f = C.ROOT / info["file"]
    p = _probe(f)
    v = next((x for x in p.get("streams", []) if x["codec_type"] == "video"), {})
    a = [x for x in p.get("streams", []) if x["codec_type"] == "audio"]
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-af", "ebur128=peak=true", "-vf",
                        "blackdetect=d=1.5:pix_th=0.05", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    log = r.stderr
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    peak = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", log)
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)
    dur = float(p.get("format", {}).get("duration", 0))
    frames = []
    for i, frac in enumerate((0.08, 0.5, 0.92)):
        img = out / f"qc_{i}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * frac:.2f}", "-i", str(f), "-frames:v", "1", str(img)])
        frames.append(str(img.relative_to(C.ROOT)))
    target = C.cfg()["render"]
    checks = {
        "resolution_1920x1080": (v.get("width"), v.get("height")) == (1920, 1080),
        "fps_30": v.get("r_frame_rate") == "30/1",
        "audio_present": bool(a),
        "duration_matches_timeline": abs(dur - info["duration_s"]) < 1.0,
        "loudness_within_1.5_LU": bool(I) and abs(float(I[-1]) - target["loudness_i"]) <= 1.5,
        "true_peak_ok": bool(peak) and float(peak[-1]) <= target["loudness_tp"] + 0.5,
        "no_black_over_1.5s": not blacks,
        "chapters_valid": (info.get("yt_chapters") or {}).get("valid", False) or len(info["chapters"]) >= 3}
    policy = footage_policy(pid)
    checks["real_gameplay_only"] = not policy
    checks["edited_in_capclip"] = info.get("edited_in") == "capclip"
    res = {"at": C.now(), "file": info["file"], "duration_s": round(dur, 2), "integrated_lufs": float(I[-1]) if I else None,
           "true_peak_dbfs": float(peak[-1]) if peak else None, "black_segments": blacks, "checks": checks,
           "footage_problems": policy,
           "pass": all(checks.values()), "animatic": info["animatic"], "frames_to_inspect": frames,
           "draft_voice": any("draft" in s or s == "none" for s in info.get("voice_sources", [])),
           "uploadable": all(checks.values()) and not info["animatic"]
           and not any("draft" in s or s == "none" for s in info.get("voice_sources", []))}
    C.save(out / "qc.json", res)
    return res


def wav_seconds(f):
    with wave.open(str(f)) as w:
        return w.getnframes() / w.getframerate()
