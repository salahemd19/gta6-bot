"""Gameplay montage render: 100 % moving gameplay with the game's own sound, no boards and no stills.

Used by `studio render` for a script with "montage": true. Every beat lists its cuts in seconds of the library clip:
  {"cuts": [{"id": clip, "in": s, "out": s, "gamma": 1.0, "lowpass": hz, "gain": dB}], "voice_at": s, "rank": {...}}
The footage sets the length of a beat (nothing is padded or frozen); the narration must fit inside it.
"dialogue" in script.json maps a clip to [[start, end, "translation"]] in clip seconds: the game's spoken lines,
subtitled in the video's language wherever our own narration is not speaking.
"lowpass" removes a car radio's song (licensed music) from a cut and keeps the engine rumble.
"""

from concurrent.futures import ThreadPoolExecutor
import os
import re

from PIL import Image, ImageDraw

from . import common as C
from . import footage as FT
from . import narrate as N
from . import render as R
from . import script as S
from . import skills
from .thumbs import font, hexrgb

FPS = 30
GAME_DB = -20.0   # each cut's game sound is brought to this mean level before ducking


def frames(x):
    return int(round(x * FPS))


def cut_frames(c):
    """Length of a cut on the timeline. "slow": 2 stretches the footage (an instant replay), nothing else changes length."""
    return frames(c["out"]) - frames(c["in"]) if not c.get("slow") else frames((c["out"] - c["in"]) * c["slow"])


def picture(c, e):
    """Filter prefix of a cut: slow motion, then the crop that keeps the streamer's camera out ([x, y, w, h] in pixels)."""
    cr = c.get("crop") or FT.crop_px(e)
    return ((f"setpts={c['slow']}*PTS," if c.get("slow") else "") + f"fps={FPS},"
            + ("crop={2}:{3}:{0}:{1},".format(*cr) if cr else "") + "scale=1920:1080:flags=lanczos")


def layout(s):
    """Beat start and length on the final timeline, from the cuts alone (whole frames)."""
    out, t = [], 0
    for b in s["beats"]:
        n = sum(cut_frames(c) for c in b["cuts"])
        out.append({"beat": b["id"], "start": t / FPS, "dur": n / FPS})
        t += n
    return out


def problems(s, voices=None, clips=None):
    """What would make the montage dishonest or broken; empty list = fine."""
    clips = FT.load()["clips"] if clips is None else clips
    out, spans = [], {}
    for b in s["beats"]:
        listed = {r["id"] for r in b.get("library", [])}
        for c in b["cuts"]:
            e = clips.get(c["id"])
            if not e or e.get("status") != "kept":
                out.append(f"beat {b['id']}: {c['id']} is not a kept library clip")
                continue
            if c["id"] not in listed:
                out.append(f"beat {b['id']}: {c['id']} missing from the beat's library list (it would go uncredited)")
            if not 0 <= c["in"] < c["out"] <= e["metrics"]["seconds"]:
                out.append(f"beat {b['id']}: cut {c['in']}-{c['out']} outside {c['id']}")
            if c.get("replay"):  # an announced replay ("RALENTI" on screen) is the one way to show a moment again
                continue
            for a, z in spans.get(c["id"], []):
                if c["in"] < z - 0.01 and a < c["out"] - 0.01:
                    out.append(f"beat {b['id']}: {c['id']} shows {c['in']}-{c['out']} twice")
            spans.setdefault(c["id"], []).append((c["in"], c["out"]))
    for b, tl, v in zip(s["beats"], layout(s), voices or []):
        end = b.get("voice_at", 0.3) + v["seconds"]
        if end > tl["dur"] + 0.02:
            out.append(f"beat {b['id']}: narration ends at {end:.1f} s, the footage at {tl['dur']:.1f} s")
    return out


def dialogue_cues(s, voice_spans):
    """The game's lines, translated, on the final timeline; a line our narration talks over is dropped."""
    out = []
    for b, tl in zip(s["beats"], layout(s)):
        t = tl["start"]
        for c in b["cuts"]:
            for a, z, txt in s.get("dialogue", {}).get(c["id"], []):
                a2, z2 = max(a, c["in"]), min(z, c["out"])
                st, en = t + a2 - c["in"], t + z2 - c["in"]
                hidden = any(x < en and st < y for x, y in voice_spans)
                if z2 - a2 >= 0.6 and not hidden:
                    out.append((st, en, txt))
            t += cut_frames(c) / FPS
    return out


def badge_png(rank, path):
    """Rank, mission name and its figure, on the right where the game draws no tooltip, minimap or watermark."""
    brand = C.cfg()["brand"]
    cyan, mag, white = (hexrgb(brand[k]) for k in ("cyan", "magenta", "white"))
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    name, sub = rank["name"].upper(), rank["sub"]
    fn, fs, fr = font(74), font(36), font(210)
    num = str(rank["n"])
    wn = d.textlength(num, font=fr)
    wt = max(d.textlength(name, font=fn), d.textlength(sub, font=fs))
    x0 = 1860 - int(wn + wt + 110)
    y0 = 540
    d.rounded_rectangle((x0, y0, 1860, y0 + 220), 18, fill=(7, 6, 13, 205))
    d.rectangle((x0, y0 + 14, x0 + 8, y0 + 206), fill=cyan + (255,))
    d.text((x0 + 34, y0 + 110), num, font=fr, fill=mag + (255,), anchor="lm")
    d.text((x0 + 70 + wn, y0 + 84), name, font=fn, fill=white + (255,), anchor="lm")
    d.text((x0 + 70 + wn, y0 + 156), sub, font=fs, fill=cyan + (255,), anchor="lm")
    im.save(path)


def banner_png(text, path):
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = font(64)
    w = d.textlength(text, font=f)
    d.rounded_rectangle((960 - w / 2 - 36, 130, 960 + w / 2 + 36, 230), 14, fill=hexrgb(C.cfg()["brand"]["amber"]) + (240,))
    d.text((960, 180), text, font=f, fill=(7, 6, 13, 255), anchor="mm")
    im.save(path)


def captions(path, spoken, game):
    """Our narration in white, the game's translated lines in yellow italics, both above the game's own subtitles."""
    def t(x):
        cs = int(round(x * 100))
        return f"{cs // 360000}:{cs % 360000 // 6000:02d}:{cs % 6000 // 100:02d}.{cs % 100:02d}"
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: Cap,Bahnschrift,56,&H00FFFFFF,&H00000000,&H64000000,1,0,1,4,1,2,200,200,185\n"
            "Style: Game,Bahnschrift,50,&H0060E6FF,&H00000000,&H64000000,1,1,1,4,1,2,200,200,185\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Text\n")
    rows = [(a, b, "Cap", x) for a, b, x in spoken] + [(a, b, "Game", x) for a, b, x in game]
    path.write_text(head + "".join(f"Dialogue: 0,{t(a)},{t(b)},{st},{x}\n" for a, b, st, x in sorted(rows)), encoding="utf-8")


def spread(text, seconds):
    """Script text in cues of at most 7 words, timed by word length over the line."""
    chunks = []
    for sent in re.split(r"(?<=[.?!,:]) ", text):
        w = sent.split()
        chunks += [" ".join(w[i:i + 7]) for i in range(0, len(w), 7)]
    total, t, out = sum(map(len, chunks)), 0.0, []
    for c in chunks:
        d = seconds * len(c) / total
        out.append((t, t + d, c))
        t += d
    return out


def spoken_cues(pid, out, timeline, voices):
    """Captions timed one narration line at a time: a transcript of the whole track would stretch a line's last words
    across the gameplay-only pause that follows it. Writes narration.srt for the whole video."""
    cues, hows, terms = [], set(), N.glossary(v["text"] for v in voices)
    for tl, v in zip(timeline, voices):
        how, cs = N.transcribe(v["file"], out / "vo" / f"b{v['beat']:02d}.srt", [(0.0, v["seconds"], v["text"])],
                               terms=terms, script=v["text"], lang=C.language(pid))
        if how != "whisper+script":  # misheard: never caption words that were not said, spread the script instead
            how, cs = "script, estimated timing", spread(v["text"], v["seconds"])
        hows.add(how)
        for a, b, x in cs:
            a, b = min(a, v["seconds"] - 0.3), min(b + 0.1, v["seconds"])
            cues.append((tl["voice_at"] + a, tl["voice_at"] + max(b, a + 0.3), x))
    cues = [(a, min(b, cues[i + 1][0]) if i + 1 < len(cues) else b, x) for i, (a, b, x) in enumerate(cues)]
    (out / "narration.srt").write_text("".join(f"{i}\n{N.srt_time(a)} --> {N.srt_time(b)}\n{x}\n\n"
                                               for i, (a, b, x) in enumerate(cues, 1)), encoding="utf-8")
    return "+".join(sorted(hows)), cues


def render(pid):
    s = S.load(pid)
    out = R.rdir(pid)
    voices = N.voice_beats(pid)
    bad = problems(s, voices)
    if bad:
        raise ValueError("montage refused:\n  " + "\n  ".join(bad))
    lib, lay = FT.load()["clips"], layout(s)
    total = lay[-1]["start"] + lay[-1]["dur"]
    def segment(job):
        k, c = job
        e, n = lib[c["id"]], cut_frames(c)
        cr, seg, wav = out / f"cr{k:02d}.png", out / f"m{k:02d}.mp4", out / f"m{k:02d}.wav"
        R.credit_png(e["attribution"], cr)
        g = f",eq=gamma={c['gamma']}" if c.get("gamma") else ""
        src = FT.media_for(c["id"])
        N.ffmpeg("-ss", f"{c['in']:.3f}", "-i", src, "-i", cr, "-an", "-filter_complex",
                 f"[0:v]{picture(c, e)}{g}[v];[v][1:v]overlay=0:0,format=yuv420p", "-frames:v", n,
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-r", FPS, seg)
        gain = max(-12.0, min(12.0, GAME_DB - e["metrics"]["mean_db"])) + c.get("gain", 0)
        lp = f"lowpass=f={c['lowpass']},lowpass=f={c['lowpass']}," if c.get("lowpass") else ""
        d = n / FPS
        N.ffmpeg("-ss", f"{c['in']:.3f}", "-t", f"{d:.4f}", "-i", src, "-vn", "-af",
                 f"aresample=48000,{lp}volume={gain:.1f}dB,afade=t=in:d=0.04,afade=t=out:st={d - 0.06:.3f}:d=0.06,apad=whole_len={int(n * 48000 / FPS)}",
                 "-ac", "2", "-ar", "48000", wav)
        return seg, wav

    cuts = [c for b in s["beats"] for c in b["cuts"]]
    with ThreadPoolExecutor(5) as pool:  # each cut is independent: five at a time
        vids, auds = map(list, zip(*pool.map(segment, enumerate(cuts))))
    (out / "montage_v.txt").write_text("".join(f"file '{p.name}'\n" for p in vids), encoding="utf-8")
    (out / "montage_a.txt").write_text("".join(f"file '{p.name}'\n" for p in auds), encoding="utf-8")
    N.ffmpeg("-f", "concat", "-safe", "0", "-i", "montage_a.txt", "-c", "pcm_s16le", "game.wav", cwd=out)

    # narration on the final timeline
    timeline, spans, fc, inputs, chapters = [], [], [], [], []
    for i, (b, tl, v) in enumerate(zip(s["beats"], lay, voices)):
        at = tl["start"] + b.get("voice_at", 0.3)
        spans.append((at - 0.1, at + v["seconds"] + 0.1))
        inputs += ["-i", v["file"]]
        fc.append(f"[{i}:a]loudnorm=I=-16:TP=-2:LRA=7,aresample=48000,adelay={int(at * 1000)}:all=1[v{i}]")
        timeline.append({"beat": b["id"], "start": round(tl["start"], 3), "dur": round(tl["dur"], 3), "voice": v["file"],
                         "source": v["source"], "voice_at": round(at, 3)})
        if not chapters or chapters[-1]["title"] != b["chapter"]:
            chapters.append({"start_s": round(tl["start"]), "title": b["chapter"]})
    fc.append("".join(f"[v{i}]" for i in range(len(voices))) + f"amix=inputs={len(voices)}:normalize=0,apad=whole_dur={total:.3f}[a]")
    N.ffmpeg(*inputs, "-filter_complex", ";".join(fc), "-map", "[a]", "-t", f"{total:.3f}", "-ac", "1", "-ar", "48000", "narration.wav", cwd=out)
    how, cues = spoken_cues(pid, out, timeline, voices)
    game = dialogue_cues(s, spans)
    captions(out / "captions.ass", cues, game)

    # sound: game ducked under the voice, platform track at its fixed volume, a light whoosh on each new mission
    ps = R.platform_sound(pid)
    ain, af = ["-i", "game.wav", "-i", "narration.wav"], [
        "[1:a]aformat=channel_layouts=stereo,asplit=2[vx][key]",
        "[vx]volume=2dB[vo]",
        "[0:a][key]sidechaincompress=threshold=0.005:ratio=14:attack=10:release=400[game]"]
    mix = ["[game]", "[vo]"]
    if ps:
        ain += ["-stream_loop", "-1", "-i", str(C.ROOT / ps["file"])]
        af.append(f"[2:a]atrim=0:{total:.3f},volume={ps['volume_pct'] / 100:.3f},aformat=channel_layouts=stereo,"
                  f"aresample=48000,afade=t=out:st={total - 2:.2f}:d=2[mus]")
        mix.append("[mus]")
    if R.SFX.exists():
        base = 3 if ps else 2
        for i, b in enumerate(x for x in s["beats"] if x.get("rank")):
            st = next(x["start"] for x in lay if x["beat"] == b["id"])
            ain += ["-i", str(R.SFX)]
            af.append(f"[{base + i}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.35,adelay={max(0, int(st * 1000) - 120)}:all=1[x{i}]")
            mix.append(f"[x{i}]")
    r = C.cfg()["render"]
    af.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,loudnorm=I={r['loudness_i']}:TP={r['loudness_tp']}:LRA=11,aresample=48000[a]")
    N.ffmpeg(*ain, "-filter_complex", ";".join(af), "-map", "[a]", "-t", f"{total:.3f}", "-c:a", "pcm_s16le", "mix.wav", cwd=out)

    # picture: concat, rank badges, spoiler banner, captions
    vin, vf, last = ["-f", "concat", "-safe", "0", "-i", "montage_v.txt"], [], "[0:v]"
    overlays = []
    if s.get("spoiler_banner"):
        banner_png(s["spoiler_banner"], out / "banner.png")
        overlays.append(("banner.png", 0.0, 7.0))
    for b, tl in zip(s["beats"], lay):
        if b.get("rank"):
            png = f"rank{b['rank']['n']}.png"
            badge_png(b["rank"], out / png)
            overlays.append((png, tl["start"] + 0.1, tl["start"] + min(5.0, tl["dur"])))
    for i, (png, a, z) in enumerate(overlays, 1):
        ln = z - a
        vin += ["-loop", "1", "-framerate", str(FPS), "-t", f"{ln:.3f}", "-i", png]
        vf.append(f"[{i}:v]format=rgba,fade=t=in:d=0.2:alpha=1,fade=t=out:st={ln - 0.25:.3f}:d=0.25:alpha=1,setpts=PTS+{a:.3f}/TB[o{i}]")
        vf.append(f"{last}[o{i}]overlay=0:0:eof_action=pass:enable='between(t,{a:.3f},{z:.3f})'[p{i}]")
        last = f"[p{i}]"
    vf.append(f"{last}ass=captions.ass,format=yuv420p[v]")
    name = f"{pid}_final.mp4"
    if os.environ.get("LONGFORM_ROUGH") == "plain":  # cloud: CapClip draws the badges and captions again, so this file is only the timing
        N.ffmpeg("-f", "concat", "-safe", "0", "-i", "montage_v.txt", "-i", "mix.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                 "-t", f"{total:.3f}", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", name, cwd=out)
    else:
        N.ffmpeg(*vin, "-i", "mix.wav", "-filter_complex", ";".join(vf), "-map", "[v]", "-map", f"{len(overlays) + 1}:a",
                 "-t", f"{total:.3f}", "-r", FPS, "-c:v", "libx264", "-preset", r["preset"], "-crf", r["crf"], "-maxrate", r["maxrate"],
                 "-bufsize", r["bufsize"], "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart", name, cwd=out)
    info = {"id": pid, "at": C.now(), "file": str((out / name).relative_to(C.ROOT)), "animatic": False, "montage": True,
            "duration_s": round(total, 2), "voice_sources": sorted({x["source"] for x in timeline}), "captions": how,
            "music_bed": ps["track"] if ps else None, "platform_sound": ps, "timeline": timeline, "chapters": chapters,
            "game_lines_subtitled": len(game), "yt_chapters": skills.chapters(out / "narration.srt", target=len(chapters), project=pid)}
    C.save(out / "render.json", info)
    return info
