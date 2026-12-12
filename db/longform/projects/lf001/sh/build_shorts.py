"""lf001 -> the three best vertical Shorts (yt-shorts ranks 2, 1, 4). Suggestions for the Short-Form Studio only.

  PYTHONUTF8=1 python db/longform/projects/lf001/sh/build_shorts.py

Each Short = a NEW spoken hook (Chatterbox, voiced into sh/hN_raw.wav) over a slow push-in on a frame of the span,
then the span itself, cut from the final picture (r/video.mp4, no burned captions) and the final mix (r/mix.wav).
9:16 layout: blurred fill, the full 16:9 frame in the middle (labels, circles and boards stay readable), on-screen
words on top, captions under the frame. Output: ../long-form/exports/lf001_shorts/ (outside git).
"""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent / "r"
ROOT = HERE.parents[4]
OUT = ROOT.parent / "long-form" / "exports" / "lf001_shorts"
FONT_DIR = ROOT / "cloud" / "fonts"
TAIL = 0.6  # breath after the last word

SHORTS = [
    {"id": "s1_eleven_seconds", "hook": "h2", "from": "So here's what the proof", "to": (113, "Rockstar's screen."),
     "freeze": 199.0, "words": ["WE TIMED", "IT"]},
    {"id": "s2_hidden_alligators", "hook": "h1", "from": "Trailer one,", "to": (53, "lying still."),
     "freeze": 79.2, "words": ["LOOK", "CLOSER"]},
    {"id": "s3_one_of_three", "hook": "h4", "from": "Twenty seconds in,", "to": (90, "Rockstar's screen."),
     "freeze": 143.0, "words": ["1 OF 3"]},
]
HOOKS = {
    "h1": "Before you rewatch GTA 6's first trailer, look at the grass under the flamingos. Did you catch it?",
    "h2": "Before you trust another GTA 6 animal list, ask how many seconds of animals Rockstar actually showed you.",
    "h4": "Before you believe every GTA 6 invasive species list, check which animal Rockstar actually put on screen.",
}


def run(*a):
    subprocess.run(a, check=True, capture_output=True)


def dur(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                capture_output=True, text=True).stdout)


def ts(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def chunks(text, start, end, n=4):
    """Hook captions: split into short lines, timed by character share (the hook is one take, read evenly)."""
    words, lines, cur = text.split(), [], []
    for w in words:
        cur.append(w)
        if len(" ".join(cur)) > 26 or w.endswith((".", "?", ",")):
            lines.append(" ".join(cur))
            cur = []
    if cur:
        lines.append(" ".join(cur))
    total = sum(len(x) for x in lines)
    t, out = start, []
    for x in lines:
        d = (end - start) * len(x) / total
        out.append((t, t + d, x))
        t += d
    return out


def ass(events, words, hook_end):
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: Cap,Anton,74,&H00FFFFFF,&H00000000,&H64000000,0,1,6,2,8,60,60,1330\n"
            "Style: Top,Anton,150,&H00FFFFFF,&H00000000,&H64000000,0,1,9,3,8,40,40,220\n"
            "Style: Top2,Anton,150,&H00FFE600,&H00000000,&H64000000,0,1,9,3,8,40,40,390\n"
            "Style: Brand,Anton,60,&H00FFE600,&H00000000,&H64000000,0,1,4,1,8,40,40,330\n"
            "Style: Credit,Anton,34,&H00DDDDDD,&H00000000,&H64000000,0,1,3,1,2,40,40,40\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Text\n")
    body = []
    top_end = max(2.5, hook_end)
    body.append(f"Dialogue: 1,{ts(0)},{ts(top_end)},Top,{words[0]}")
    if len(words) > 1:
        body.append(f"Dialogue: 1,{ts(0)},{ts(top_end)},Top2,{words[1]}")
    body.append(f"Dialogue: 1,{ts(top_end)},{ts(999)},Brand,FULL INVESTIGATION ON THE CHANNEL")
    body.append(f"Dialogue: 1,{ts(0)},{ts(999)},Credit,Footage: Rockstar Games official trailers - analysis by VICECITY INTEL")
    for a, b, t in events:
        body.append(f"Dialogue: 0,{ts(a)},{ts(b)},Cap,{t}")
    return head + "\n".join(body) + "\n"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cues = json.loads((R / "narration.cues.json").read_text(encoding="utf-8"))["cues"]
    report = []
    for s in SHORTS:
        i0 = next(i for i, c in enumerate(cues) if c[2].startswith(s["from"]))
        i1, last = s["to"]
        assert cues[i1][2] == last, (s["id"], cues[i1])
        a, b = cues[i0][0] - 0.15, cues[i1][1] + TAIL
        w = HERE / s["id"]
        w.mkdir(exist_ok=True)
        hook = w / "hook.wav"
        run("ffmpeg", "-y", "-i", str(HERE / f"{s['hook']}_raw.wav"), "-af",
            "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
            "apad=pad_dur=0.35", "-ar", "48000", "-ac", "2", str(hook))
        hd = dur(hook)
        # hook picture: slow push-in on a frame of the span
        run("ffmpeg", "-y", "-ss", str(s["freeze"]), "-i", str(R / "video.mp4"), "-frames:v", "1", str(w / "f.png"))
        run("ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-t", f"{hd:.3f}", "-i", str(w / "f.png"), "-vf",
            f"scale=3840:2160,zoompan=z='1+0.06*on/({hd:.3f}*30)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1920x1080:fps=30,format=yuv420p",
            "-c:v", "libx264", "-preset", "faster", "-crf", "18", str(w / "hook.mp4"))
        run("ffmpeg", "-y", "-ss", f"{a:.3f}", "-i", str(R / "video.mp4"), "-t", f"{b - a:.3f}",  # output-side -t: exact length
            "-vf", "fps=30,format=yuv420p", "-an", "-c:v", "libx264", "-preset", "faster", "-crf", "18", str(w / "body.mp4"))
        run("ffmpeg", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(R / "mix.wav"), "-af",
            f"afade=t=in:d=0.15,afade=t=out:st={b - a - 0.5:.3f}:d=0.5", "-ar", "48000", "-ac", "2", str(w / "body.wav"))
        # captions: hook split evenly, then the script-aligned cues of the span, shifted
        ev = chunks(HOOKS[s["hook"]], 0, hd - 0.35)
        ev += [(c[0] - a + hd, c[1] - a + hd, c[2]) for c in cues[i0:i1 + 1]]
        (w / "c.ass").write_text(ass(ev, s["words"], hd), encoding="utf-8")
        (w / "v.txt").write_text(f"file 'hook.mp4'\nfile 'body.mp4'\n", encoding="utf-8")
        (w / "a.txt").write_text(f"file 'hook.wav'\nfile 'body.wav'\n", encoding="utf-8")
        run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(w / "v.txt"), "-c", "copy", str(w / "wide.mp4"))
        run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(w / "a.txt"), str(w / "wide.wav"))
        out = OUT / f"lf001_{s['id']}.mp4"
        fc = ("[0:v]split[a][b];[a]scale=-2:1920,crop=1080:1920,boxblur=30:3,eq=brightness=-0.25[bg];"
              "[b]scale=1080:-2[fg];[bg][fg]overlay=0:(H-h)/2-40,"
              f"subtitles=c.ass:fontsdir='{FONT_DIR.as_posix().replace(':', chr(92) + ':')}'[v]")
        subprocess.run(["ffmpeg", "-y", "-i", "wide.mp4", "-i", "wide.wav", "-filter_complex", fc, "-map", "[v]", "-map", "1:a",
                        "-af", "loudnorm=I=-14:TP=-2.0:LRA=11,alimiter=limit=0.85:level=false", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
                        "-movflags", "+faststart", str(out)], check=True, capture_output=True, cwd=w)
        report.append({"file": str(out), "seconds": round(dur(out), 1), "hook_s": round(hd, 1),
                       "span_in_final": [round(a, 2), round(b, 2)]})
        print(report[-1])
    (OUT / "shorts.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
