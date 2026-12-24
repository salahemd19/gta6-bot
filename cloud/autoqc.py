"""Automatic quality control that replaces the owner's look before a Short goes out (owner, 23 Dec 2026: "No approval
at all"). Every check gives pass / warn / fail; one fail keeps the video off every platform. These checks come on top
of factory.qc (format, loudness, black frames, music licence, duplicate footage).

  python cloud/autoqc.py check work/factory/<id>          run the checks again on a rendered video
  python cloud/autoqc.py edges work/factory/<id>/<file>   only the cut-text check, with the frames it saw

What each check can and cannot see (nothing here is a guarantee; the limits are written down so nobody trusts it more):
 - credit: the creator's name and the clip's own link are in the YouTube description and the TikTok caption.
 - reuse: the source clip is in no other production and in no queued video (same id or a near-identical frame).
 - real_gameplay: the source is a streamer's gameplay clip, not Rockstar's own footage (trailer, official channel,
   "official"/"trailer" in its title). Reads the source record and the reviewer's verdict only.
 - edge_text: text cut by the 9:16 crop (a streamer's burned-in captions, chat, alerts). OCR on frames of the
   rendered file; a text box that touches the left or right edge in two frames or more fails. Our own subtitles keep
   a margin of 70 px or more, so they never touch an edge.
 - radio_song: a song in the game audio (the car radio plays licensed music, which Content ID claims). The reviewer's
   "radio" flag blocks outright; otherwise the sound of the cut is measured: a steady beat with sustained pitched
   sound over most of the cut fails. It cannot tell a licensed song from game score, so it fails both.
 - letterbox: black bars (a cinematic letterbox some clips switch to at the crash) over 5% of the picture for
   0.75 s or more.
 - tiktok_safety: the TikTok risk level from cloud/safety.py. HIGH blocks TikTok only, never YouTube.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

W, H = 1080, 1920
EDGE_PX = 8           # a text box this close to the left or right edge of the 1080 px picture is cut
EDGE_FPS = 2          # frames per second read for cut text
EDGE_MIN_FRAMES = 2   # in at least this many frames (one frame alone is often a road sign seen in passing)
BAR_SHARE = 0.05      # black bars covering 5% of the picture or more...
BAR_SECONDS = 0.75    # ...for this long fail (a cut through black is the black_frames check)
STEADY_PX = 14        # ...at the same height (in 1920 px) each time: drawn on the picture, not part of the scene
OFFICIAL = re.compile(r"\btrailers?\b|bande[- ]annonce|\bofficial\b|\bofficiel(?:le)?\b|rockstar ?games|rockstar newswire", re.I)
OFFICIAL_CREATORS = {"rockstargames", "rockstar games", "rockstar"}
# song detector thresholds, set on 23 Dec 2026 on 15 cached source clips (all below), the channel's own track vci-drift
# (pitched 0.57-0.62, beat 0.65-0.73) and a library song mixed 6 dB under a game clip (6 of 9 windows above both).
# A song mixed 14 dB under the game was NOT caught: a quiet radio gets through. The reviewer's "radio" flag covers that.
BEAT_CLARITY = 0.45   # 0-1, how regular the onsets are at a musical tempo (60-180 BPM)
HARMONIC = 0.45       # share of the sound energy that is pitched (median-filter HPSS)
SONG_SHARE = 0.5      # part of the cut that has to sound like a song


def put(res, name, ok, detail, level="fail"):
    res[name] = {"result": "pass" if ok else level, "detail": detail}


# ------------------------------------------------------------------ credit, reuse, real gameplay
def credit(copy, rec):
    """The creator's name and the clip link must be in what each platform shows."""
    out = {}
    for platform, c in copy.items():
        text = c.get("description") if platform == "youtube" else c.get("caption")
        missing = [x for x in (rec.get("creator"),) if x and x.lower() not in str(text or "").lower()]
        if platform == "youtube" and rec.get("url") and rec["url"] not in str(text or ""):
            missing.append("clip link")
        out[platform] = missing
    return out


def queued_sources(exclude=None):
    import publisher as P
    out = {}
    for i in P.load(P.MANIFEST, []):
        if i["id"] == exclude:
            continue
        for s in i.get("sources") or []:
            out.setdefault(s.get("content_id"), i["id"])
    return out


def official(rec, rv):
    """Why this source looks like Rockstar's own footage (None when it is a player's gameplay clip)."""
    if str(rec.get("creator") or "").strip().lower() in OFFICIAL_CREATORS:
        return f"creator {rec['creator']}"
    text = " ".join(str(rec.get(k) or "") for k in ("title", "url", "channel", "source_title"))
    m = OFFICIAL.search(text)
    if m:
        return f"'{m.group()}' in the source"
    if (rv or {}).get("not_gta6") or rec.get("authenticity") == "not_gta6":
        return "reviewer: not GTA VI gameplay"
    if (rv or {}).get("official") or (rv or {}).get("trailer"):
        return "reviewer: official footage"
    return None


# ------------------------------------------------------------------ text cut at the frame edge
_ocr = None


def ocr():
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    return _ocr


def frames(video, fps=EDGE_FPS, width=540):
    hgt = int(width * H / W) // 2 * 2
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={width}:{hgt}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    n = len(raw) // (width * hgt * 3)
    return np.frombuffer(raw[:n * width * hgt * 3], np.uint8).reshape(n, hgt, width, 3), width


def edge_hits(video, fps=EDGE_FPS):
    """[(second, side, text)] for text boxes that touch the left or right edge of the picture."""
    pics, width = frames(video, fps)
    margin = EDGE_PX * width / W
    hits = []
    for n, img in enumerate(pics):
        found, _ = ocr()(img)
        for box, text, conf in found or []:
            if float(conf) < 0.7 or len(re.findall(r"[^\W\d_]", text)) < 5:
                continue
            xs = [p[0] for p in box]
            side = "left" if min(xs) <= margin else "right" if max(xs) >= width - 1 - margin else None
            if side:
                ys = [p[1] for p in box]
                hits.append((round(n / fps, 1), side, text, round(sum(ys) / 4 / width * W), round((max(ys) - min(ys)) / width * W)))
    return hits


def edge_verdict(hits):
    """Fails on cut text that stays at one place on screen in two frames or more (a subtitle, caption or chat line is
    drawn on the picture; a sign or a boat's name moves with the camera)."""
    hits = [h + (None,) * (5 - len(h)) for h in hits]
    steady = [h for h in hits if any(o[0] != h[0] and o[1] == h[1] and (h[3] is None or abs(o[3] - h[3]) <= STEADY_PX)
                                     for o in hits)]
    seconds = sorted({t for t, *_ in steady})
    ok = len(seconds) < EDGE_MIN_FRAMES
    sample = "; ".join(f"{h[0]}s {h[1]} '{h[2][:20]}'" for h in (steady or hits)[:4])
    return ok, (f"{len(seconds)} frame(s) with text cut at the edge and steady on screen ({len(hits)} cut boxes in all)"
                + (f": {sample}" if hits else ""))


# ------------------------------------------------------------------ black bars in the picture
def bars(video, fps=4, width=270):
    """[(second, share of the height or width that is black bars, counted only when both sides have one)]. Some sources switch to a cinematic letterbox at
    the crash (e.g. VCI-2db9868bdb: 120 of 1080 rows): in a 9:16 Short that is a black band over the impact."""
    hgt = int(width * H / W) // 2 * 2
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={width}:{hgt},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    n = len(raw) // (width * hgt)
    out = []
    for k, g in enumerate(np.frombuffer(raw[:n * width * hgt], np.uint8).reshape(n, hgt, width)):
        dark = g < 12

        def edge_run(line):  # how many full black lines from one side
            return int(np.argmin(line)) if not line.all() else len(line)
        rows, cols = dark.mean(1) > 0.98, dark.mean(0) > 0.98
        if rows.all():  # a fully black frame is the black_frames check's business
            continue
        def pair(line, size):  # a letterbox has two bars of the same size; a night sky over a dark road does not
            a, b = edge_run(line), edge_run(line[::-1])
            return 2 * min(a, b) / size if min(a, b) and abs(a - b) <= 0.25 * max(a, b) + 1 else 0.0
        share = max(pair(rows, hgt), pair(cols, width))
        out.append((round(k / fps, 2), round(share, 3)))
    return out, fps


def bars_verdict(measured):
    """Fails on bars held without a break for BAR_SECONDS (a letterbox is continuous; a dark night frame here and
    there is not)."""
    rows, fps = measured
    longest = run = 0
    for _, share in rows:
        run = run + 1 if share >= BAR_SHARE else 0
        longest = max(longest, run)
    worst = max((share for _, share in rows), default=0)
    ok = longest / fps < BAR_SECONDS
    return ok, f"black bars held {longest / fps:.2f} s (worst {worst:.0%} of the picture; limit {BAR_SHARE:.0%} for {BAR_SECONDS} s)"


# ------------------------------------------------------------------ a song in the game audio
def pcm(f, start, end, sr):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{float(start):.3f}", "-t", f"{float(end - start):.3f}", "-i", str(f),
                          "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw[:len(raw) // 4 * 4], np.float32)


def song_window(part, sr, n_fft=2048, hop=512):
    """(harmonic share, beat clarity) of a few seconds of sound. numpy/scipy only: cloud/packaging.py shadows the
    `packaging` module that librosa imports."""
    from scipy.ndimage import median_filter
    win = np.hanning(n_fft).astype(np.float32)
    n = 1 + (len(part) - n_fft) // hop
    spec = np.abs(np.fft.rfft(np.stack([part[i * hop:i * hop + n_fft] * win for i in range(n)]), axis=1)).T  # freq x time
    harm = median_filter(spec, size=(1, 17))   # steady along time = pitched
    perc = median_filter(spec, size=(17, 1))   # spread along frequency = hits
    mask = harm ** 2 / (harm ** 2 + perc ** 2 + 1e-12)
    e = (spec ** 2).sum() + 1e-12
    harmonic = float(((spec * mask) ** 2).sum() / e)
    flux = np.maximum(0, np.diff(np.log1p(100 * spec), axis=1)).sum(0)
    env = flux - flux.mean()
    ac = np.correlate(env, env, "full")[len(env) - 1:]
    fps = sr / hop
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 60)  # beat periods from 180 to 60 BPM
    clarity = float(ac[lo:hi].max() / ac[0]) if ac[0] > 0 and hi < len(ac) else 0.0
    return harmonic, clarity


def song_share(f, start, end, sr=22050):
    """Part of [start, end] that sounds like a song: steady beat at a musical tempo and mostly pitched sound."""
    y = pcm(f, start, end, sr)
    if len(y) < sr * 2 or float(np.abs(y).max()) < 1e-3:
        return 0.0, []
    win, hop = 4 * sr, 2 * sr
    rows = []
    for a in range(0, max(1, len(y) - win + 1), hop):
        harmonic, clarity = song_window(y[a:a + win], sr)
        rows.append({"at": round(start + a / sr, 1), "harmonic": round(harmonic, 2), "beat": round(clarity, 2),
                     "song": harmonic >= HARMONIC and clarity >= BEAT_CLARITY})
    return sum(r["song"] for r in rows) / len(rows), rows


# ------------------------------------------------------------------ all of it
def run(video, meta, rec, rv, platform, song, edge=None):
    """Checks for one rendered export. `song` is song_share() of the SOURCE cut (the render carries our own music bed,
    which has a beat). `edge` is what was read from the picture ({"edge_text": .., "bars": ..}), returned so the other
    export (same picture, other music) is not read again."""
    import safety
    res = {}
    missing = credit({platform: meta["exports"][platform]["copy"]} if platform in meta.get("exports", {})
                     else {platform: meta["copy"][platform]}, rec)[platform]
    put(res, "credit", not missing, f"missing: {', '.join(missing)}" if missing else f"{rec.get('creator')} credited")
    elsewhere = queued_sources(meta["id"]).get(rec["content_id"])
    used = [p for p in (rec.get("used_in") or []) if p != meta["id"]]
    put(res, "reuse", not (elsewhere or used or meta.get("duplicates")),
        f"already in {elsewhere or used or meta.get('duplicates')}" if (elsewhere or used or meta.get("duplicates")) else "first use")
    why = official(rec, rv)
    put(res, "real_gameplay", not why, why or "player gameplay clip")
    edge = dict(edge or {})
    if "edge_text" not in edge:
        edge["edge_text"] = edge_verdict(edge_hits(video))
    if "bars" not in edge:
        edge["bars"] = bars_verdict(bars(video))
    put(res, "edge_text", *edge["edge_text"])
    put(res, "letterbox", *edge["bars"])
    if (rv or {}).get("radio") is True:
        put(res, "radio_song", False, "reviewer heard a radio song")
    else:
        share = song[0]
        put(res, "radio_song", share < SONG_SHARE, f"{share:.0%} of the cut sounds like a song (limit {SONG_SHARE:.0%})")
    if platform == "tiktok":
        level, reasons = safety.clip(rv)
        put(res, "tiktok_safety", level != safety.HIGH, f"{level}: {', '.join(reasons) or 'nothing flagged'}")
    return res, edge


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "edges"])
    ap.add_argument("path")
    a = ap.parse_args()
    if a.cmd == "edges":
        hits = edge_hits(a.path)
        for h in hits:
            print(*h)
        print(edge_verdict(hits))
        return
    import contentdb
    import factory
    import intelligence
    work = Path(a.path)
    meta = json.loads((work / "meta.json").read_text(encoding="utf-8"))
    cid = meta["sources"][0]["content_id"]
    rec = factory.index(contentdb.load()).get(cid) or {"content_id": cid, **meta["sources"][0]}
    rv = intelligence.reviews().get(cid)
    src = intelligence.media_for(rec, None)
    seg = meta["sources"][0]
    song = song_share(src, seg["start"], seg["end"]) if src else (0.0, [])
    print("song windows:", song[1])
    edge = None
    for platform, e in meta["exports"].items():
        res, edge = run(work / e["file"], meta, rec, rv, platform, song, edge)
        print(platform, json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
