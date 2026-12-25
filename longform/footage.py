"""Long-form footage library: find, measure and review third-party gameplay clips without the owner.

Library first, idea second. Ideas are scored and scripted from what the library can PROVE, so nothing is claimed that
no kept clip shows.

  harvest(n)        pick the n most valuable unseen clips from the Short-Form discovery database (read-only), fetch
                    them (local ../kickclips copy first, else the Short-Form grab helper), measure them and, if they
                    pass every gate, make a frame sheet for review
  measure(file)     objective gates: resolution, frame rate, bitrate, length, black, frozen, static overlay
                    (facecam / alerts / letterbox), audio. Any failure = rejected, with the reason
  pending()         sheets waiting for a reviewer (Claude reads the sheet; the owner can too)
  apply(verdicts)   record reviews: keep needs a literal description of what is on screen, tags from the controlled
                    list, a window and a strength; only strength >= min_strength is ever used
  supply(words)     kept clips that evidence a topic, for idea scoring and scripts

Rights: the owner's 26 Nov 2026 policy (credited third party: credit on screen and in the description, removed on
request). Reddit and other unresolved rights are never taken. Clips the Short-Form reviewer rejected are not
re-reviewed. Media and sheets live under db/longform/library/ (gitignored); library.json is tracked.
"""
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from . import common as C

LIB = C.DB / "library"
LIBRARY = C.DB / "library.json"
KICKCLIPS = C.ROOT.parent / "kickclips"


def cfg():
    return C.cfg()["footage"]


def load():
    return C.read(LIBRARY, {"clips": {}})


def _save(lib):
    C.save(LIBRARY, lib)


# ---------------------------------------------------------------- candidates
def _short_reviews():
    r = C.read(C.ROOT / "db" / "reviews.json", {})
    return r.get("reviews", r) if isinstance(r, dict) else {}


def track_record(lib):
    """Per creator: how their clips fared here. usable = kept at full strength; judged = every clip measured or reviewed."""
    rec = {}
    for e in lib.values():
        r = rec.setdefault(e.get("creator"), {"judged": 0, "usable": 0, "weak": 0})
        if e["status"] in ("kept", "kept_weak", "rejected_review", "rejected_quality"):
            r["judged"] += 1
            r["usable"] += e["status"] == "kept"
            r["weak"] += e["status"] == "kept_weak"
    return rec


def creator_bonus(r):
    """+3 for a creator whose clips are all usable, down to -3 for one with 3+ judged clips and nothing usable."""
    if not r or not r["judged"]:
        return 0.0
    rate = (r["usable"] + 0.4 * r["weak"]) / r["judged"]
    return round(-3 + 6 * rate, 2) if r["judged"] >= 3 else round(3 * rate - 0.5, 2)


def candidates(n=20, pattern=None):
    """Unseen clips ranked by value: Short-Form keeps first, then views, radar priority and the creator's track record
    here. Read-only on Short-Form data."""
    f, lib = cfg(), load()["clips"]
    tr = track_record(lib)
    db = C.read(C.ROOT / "db" / "clips.json", {})
    revs = _short_reviews()
    out = []
    for rec in db.values():
        if rec["id"] in lib or rec.get("source") not in f["sources"] or rec.get("rights") not in f["allowed_rights"]:
            continue
        if rec.get("authenticity") == "not_gta6" or rec.get("duplicate_of") or rec.get("state") == "duplicated":
            continue
        if pattern and not re.search(pattern, rec.get("title") or "", re.I):
            continue  # topic harvest: only clips whose title names the subject
        rv = revs.get(rec.get("content_id"), {})
        if rv.get("verdict") == "reject":
            continue
        local = (KICKCLIPS / f"{rec['id']}.mp4").exists()
        value = (math.log10(1 + (rec.get("views") or 0)) + (rec.get("radar") or {}).get("priority", 0) / 2
                 + (4 if rv.get("verdict") == "keep" else 0) + (1 if local else 0) + creator_bonus(tr.get(rec.get("creator"))))
        out.append((value, rec, rv, local))
    out.sort(key=lambda x: -x[0])
    return out[:n]


# ---------------------------------------------------------------- fetch + measure
def _run(*a, timeout=240):
    return subprocess.run([str(x) for x in a], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def fetch(rec, local):
    if local:
        return KICKCLIPS / f"{rec['id']}.mp4"
    out = LIB / "media" / f"{rec['id']}.mp4"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    if _grab_best(rec, out):
        return out
    sys.path.insert(0, str(C.ROOT / "cloud"))
    import sources  # noqa: PLC0415  Short-Form grab helper, called read-only
    try:
        return out if sources.grab(rec, out) else None
    except Exception:  # noqa: BLE001  expired links, network
        return None


def _probe(path):
    r = _run("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,avg_frame_rate,bit_rate:format=duration,bit_rate",
             "-of", "json", path)
    j = json.loads(r.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = any(s.get("codec_type") == "audio" for s in j.get("streams", []))
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    dur = float(j.get("format", {}).get("duration") or 0)
    kbps = int(v.get("bit_rate") or j.get("format", {}).get("bit_rate") or 0) / 1000
    return {"width": v.get("width", 0), "height": v.get("height", 0), "fps": round(float(num) / float(den or 1), 2),
            "seconds": round(dur, 2), "kbps": round(kbps), "audio": a, "codec": v.get("codec_name")}


def _shares(path, dur):
    """black and frozen time shares (ffmpeg detectors) and the share of the frame that never changes (overlays)."""
    r = _run("ffmpeg", "-v", "info", "-i", path, "-vf", "blackdetect=d=0.3:pix_th=0.10,freezedetect=n=0.003:d=1", "-an", "-f", "null", "-")
    import re
    black = sum(float(x) for x in re.findall(r"black_duration:([\d.]+)", r.stderr))
    frozen = sum(float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", r.stderr))
    vol = _run("ffmpeg", "-v", "info", "-i", path, "-af", "volumedetect", "-vn", "-f", "null", "-")
    m = re.search(r"mean_volume: (-?[\d.]+) dB", vol.stderr)
    return {"black_share": round(black / max(dur, 1), 3), "frozen_share": round(frozen / max(dur, 1), 3),
            "mean_db": float(m.group(1)) if m else None}


def _raw_frames(path, dur):
    """Grey 160x90 frames as bytes (binary-safe; _run decodes text)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={24 / max(dur, 1):.4f},scale=160:90,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, timeout=240)
    return r.stdout


def _frames_bgr(path, dur, n=12, width=640):
    """n evenly spaced frames, scaled to `width`, as BGR arrays."""
    import numpy as np  # noqa: PLC0415
    out = []
    for i in range(n):
        t = dur * (i + 0.5) / n
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1", "-vf", f"scale={width}:-2",
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, timeout=60)
        h = len(r.stdout) // (width * 3)
        if h:
            out.append(np.frombuffer(r.stdout[: h * width * 3], dtype=np.uint8).reshape(h, width, 3))
    return out


def best_crop(W, H, box):
    """Largest 16:9 rectangle that does not touch `box` (x, y, w, h), trying the strips left of, right of, above and below it."""
    x, y, w, h = box
    strips = [(x + w, 0, W - x - w, H), (0, 0, x, H), (0, y + h, W, H - y - h), (0, 0, W, y)]
    best = None
    for sx, sy, sw, sh in strips:
        cw = min(sw, sh * 16 / 9)
        ch = cw * 9 / 16
        if cw <= 0:
            continue
        cx = sx + (sw - cw) / 2 if sx > 0 or sw < W else (sx if x > W / 2 else sx + sw - cw)
        cy = sy + (sh - ch) / 2
        if best is None or cw > best[2]:
            best = (int(cx), int(cy), int(cw), int(ch))
    return best


def facecam(path, dur, width=960):
    """A streamer camera: a face found at the same place (within 4 % of the frame) in at least half the sampled frames,
    near an edge. Returns the camera box (face grown to the usual webcam frame) and the best clean 16:9 crop, in source
    pixels. Game characters move between frames, so a cutscene close-up does not count unless it never moves."""
    import cv2  # noqa: PLC0415
    frames = _frames_bgr(path, dur, width=width)
    if not frames:
        return None
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    H, W = frames[0].shape[:2]
    hits = []
    for fr in frames:
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        hits.append([tuple(int(v) for v in b) for b in casc.detectMultiScale(g, 1.08, 4, minSize=(int(H * 0.035), int(H * 0.035)))])
    best = None
    for i, fs in enumerate(hits):
        for (x, y, w, h) in fs:
            cx, cy = x + w / 2, y + h / 2
            n = sum(any(abs(a + c / 2 - cx) < W * 0.04 and abs(b + d / 2 - cy) < H * 0.04 for a, b, c, d in other) for other in hits)
            edge = min(cx, W - cx) < W * 0.3 or min(cy, H - cy) < H * 0.3
            if n >= len(frames) / 2 and edge and (best is None or n > best[0]):
                best = (n, x, y, w, h)
    if not best:
        return None
    _, x, y, w, h = best
    bw, bh = w * 4.0, h * 3.4  # a webcam frame is about 4x the face wide, 3.4x tall
    bx, by = max(0, x + w / 2 - bw / 2), max(0, y + h / 2 - bh / 2)
    bx2, by2 = min(W, bx + bw), min(H, by + bh)
    # webcams sit flush against the frame edge: snap a box that comes within 12 % of an edge onto it
    if bx < W * 0.12:
        bx = 0
    if by < H * 0.12:
        by = 0
    if W - bx2 < W * 0.12:
        bx2 = W
    if H - by2 < H * 0.12:
        by2 = H
    # safety margin: the camera frame (border, name plate) is wider than the face suggests
    mx, my = W * 0.07, H * 0.07
    bx, by, bx2, by2 = max(0, bx - mx), max(0, by - my), min(W, bx2 + mx), min(H, by2 + my)
    box = (bx, by, bx2 - bx, by2 - by)
    crop = best_crop(W, H, box)
    s = (cv2.VideoCapture(str(path)).get(cv2.CAP_PROP_FRAME_WIDTH) or W * 3) / W
    sc = lambda r: [int(round(v * s)) for v in r]  # noqa: E731
    return {"box": sc(box), "crop": sc(crop) if crop else None, "crop_share": round(crop[2] / W, 3) if crop else 0}


def measure(path):
    f = cfg()
    m = _probe(path)
    if m["seconds"] <= 0:
        return {**m, "pass": False, "reasons": ["unreadable"]}
    s = _shares(path, m["seconds"])
    import numpy as np  # noqa: PLC0415
    raw = _raw_frames(path, m["seconds"])
    fr = np.frombuffer(raw, dtype=np.uint8)
    fr = fr[: (len(fr) // 14400) * 14400].reshape(-1, 90, 160) if len(fr) >= 14400 else None
    s["static_share"] = round(float((fr.std(axis=0) < 4).mean()), 3) if fr is not None and len(fr) >= 6 else None
    m.update(s)
    why = []
    if m["height"] < f["min_height"] or m["width"] < m["height"]:
        why.append(f"resolution {m['width']}x{m['height']}")
    if m["fps"] < f["min_fps"]:
        why.append(f"{m['fps']} fps")
    need = f["min_kbps_1080"] if m["height"] >= 1080 else f["min_kbps_720"]
    # the floors are H.264 figures; VP9/AV1/HEVC reach the same picture at about half the bits
    need = round(need * f.get("codec_efficiency", {}).get(m.get("codec") or "", 1.0))
    if m["kbps"] and m["kbps"] < need:
        why.append(f"{m['kbps']} kbps < {need}")
    if m["seconds"] < f["min_seconds"]:
        why.append(f"{m['seconds']} s long")
    if m["black_share"] > f["max_black_share"]:
        why.append(f"black {m['black_share']:.0%}")
    if m["frozen_share"] > f["max_frozen_share"]:
        why.append(f"frozen {m['frozen_share']:.0%}")
    if m["static_share"] is not None and m["static_share"] > f["max_static_share"]:
        why.append(f"static overlay {m['static_share']:.0%} of frame (facecam, alerts or bars)")
    if f.get("require_audio") and (not m["audio"] or (m["mean_db"] is not None and m["mean_db"] < f["min_audio_db"])):
        why.append("no usable audio")  # off for long-form: renders drop clip audio (narration + our own music)
    if not why:
        cam = facecam(path, m["seconds"])
        m["facecam"] = cam
        if cam and (not cam["crop"] or cam["crop_share"] < f["min_crop_share"]
                    or cam["crop"][3] < f["min_height"]):
            why.append(f"facecam {cam['box']}: the clean crop keeps only {cam['crop_share']:.0%} of the width")
    return {**m, "pass": not why, "reasons": why}


# ---------------------------------------------------------------- frame sheet
def sheet(path, cid, rec, metrics, cols=4, rows=3):
    from PIL import Image, ImageDraw, ImageFont  # noqa: PLC0415
    out = LIB / "sheets" / f"{cid}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    tw, th, head = 480, 270, 70
    img = Image.new("RGB", (tw * cols, th * rows + head), (8, 8, 14))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arialbd.ttf", 22)
        small = ImageFont.truetype("arialbd.ttf", 18)
    except OSError:
        font = small = ImageFont.load_default()
    d.text((12, 8), f"{cid}  |  {rec.get('creator')} ({rec.get('source')})  |  {metrics['seconds']:.0f}s  {metrics['width']}x{metrics['height']}", fill=(0, 240, 255), font=font)
    cam = metrics.get("facecam")
    note = f"   [facecam cropped out: cyan box = what the video keeps, {cam['crop_share']:.0%} of the width]" if cam else ""
    d.text((12, 38), (rec.get("title") or "")[:110] + note, fill=(244, 246, 255), font=small)
    dur = metrics["seconds"]
    for i in range(cols * rows):
        t = dur * (i + 0.5) / (cols * rows)
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1", "-vf", f"scale={tw}:{th}",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, timeout=60)
        if r.stdout:
            import io
            img.paste(Image.open(io.BytesIO(r.stdout)).convert("RGB"), ((i % cols) * tw, head + (i // cols) * th))
            crop = (metrics.get("facecam") or {}).get("crop")
            if crop:  # the part the render keeps, so the reviewer judges what will actually be seen
                k = tw / metrics["width"]
                ox, oy = (i % cols) * tw, head + (i // cols) * th
                d.rectangle((ox + crop[0] * k, oy + crop[1] * k, ox + (crop[0] + crop[2]) * k, oy + (crop[1] + crop[3]) * k),
                            outline=(0, 240, 255), width=3)
        d.text(((i % cols) * tw + 8, head + (i // cols) * th + 6), f"{int(t // 60)}:{int(t % 60):02d}", fill=(255, 176, 32), font=small)
    img.save(out, quality=85)
    return out


# ---------------------------------------------------------------- harvest / review / supply
def harvest(n=20, fetch_remote=True, pattern=None):
    lib = load()
    done = {"kept_for_review": 0, "rejected_quality": 0, "fetch_failed": 0}
    for value, rec, rv, local in candidates(n, pattern):
        if not local and not fetch_remote:
            continue
        cid = rec["id"]
        path = fetch(rec, local)
        entry = {"source": rec.get("source"), "creator": rec.get("creator"), "title": rec.get("title"), "url": rec.get("url"),
                 "content_id": rec.get("content_id"), "views": rec.get("views"), "rights": rec.get("rights"),
                 "attribution": rec.get("attribution") or f"{rec.get('creator')} on {str(rec.get('source')).title()}",
                 "value": round(value, 2), "short_form_review": rv.get("verdict"), "at": C.now()}
        if not path:
            lib["clips"][cid] = {**entry, "status": "fetch_failed"}
            done["fetch_failed"] += 1
            continue
        m = measure(path)
        entry.update(media=str(path), metrics=m)
        if not m["pass"]:
            lib["clips"][cid] = {**entry, "status": "rejected_quality"}
            done["rejected_quality"] += 1
            continue
        entry["sheet"] = str(sheet(path, cid, rec, m))
        lib["clips"][cid] = {**entry, "status": "awaiting_review"}
        done["kept_for_review"] += 1
        _save(lib)
    _save(lib)
    return done



def _grab_best(rec, out):
    """Twitch and Kick serve clips up to 1440p (about 10 Mbit/s); the Short-Form helper stops at 1080p, which Twitch
    serves at 1-4 Mbit/s and our bitrate gate rejects. Long-form takes the best rendition up to 1440p itself."""
    url = rec.get("url") or ""
    if not any(h in url for h in ("twitch.tv", "kick.com")):
        return False
    try:
        r = _run("yt-dlp", "--no-playlist", "-q", "-f", "b[height<=1440]/bv*[height<=1440]+ba/b", "--merge-output-format", "mp4",
                 "-o", out, url, timeout=300)
    except Exception:  # noqa: BLE001  network, timeout
        return False
    return r.returncode == 0 and out.exists() and out.stat().st_size > 0


def refetch(ids):
    """Download again, at the best rendition, clips rejected for low bitrate; measure and sheet them like harvest."""
    lib = load()
    done = {"kept_for_review": 0, "rejected_quality": 0, "fetch_failed": 0}
    for cid in ids:
        e = lib["clips"][cid]
        out = LIB / "media" / f"{cid}.mp4"
        if out.exists():
            out.unlink()
        out.parent.mkdir(parents=True, exist_ok=True)
        if not _grab_best(e, out):
            done["fetch_failed"] += 1
            continue
        m = measure(out)
        e.update(media=str(out), metrics=m, at=C.now())
        if not m["pass"]:
            e["status"] = "rejected_quality"
            done["rejected_quality"] += 1
        else:
            e["sheet"] = str(sheet(out, cid, e, m))
            e["status"] = "awaiting_review"
            done["kept_for_review"] += 1
        _save(lib)
    return done

def heat_peaks(heatmap, k=2, gap=45.0, floor=0.45):
    """Most-replayed peaks of a YouTube video: the k highest heatmap bins at least `gap` seconds apart and at least
    `floor` of the top value. This is YouTube's own viewer signal, so the excerpt is the moment people rewatched,
    not one we picked."""
    peaks = []
    for h in sorted(heatmap or [], key=lambda h: -h["value"]):
        if h["value"] < floor:
            break
        t = (h["start_time"] + h["end_time"]) / 2
        if all(abs(t - p) >= gap for p in peaks):
            peaks.append(t)
        if len(peaks) == k:
            break
    return [round(p, 1) for p in peaks]


def excerpt_window(peak, duration, before=8.0, after=20.0):
    s = max(0.0, peak - before)
    return round(s, 1), round(min(duration, peak + after), 1)


def ingest_excerpt(meta, start, end, mission=None):
    """Download one short section of a YouTube video (owner's 17 Dec 2026 decision: credited 10-30 s excerpts of
    no-commentary walkthroughs), then measure and sheet it like harvest. `meta` is yt-dlp's JSON for the video."""
    cid = f"yt-{meta['id']}-{int(start)}"
    lib = load()
    out = LIB / "media" / f"{cid}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    entry = {"source": "youtube", "creator": meta.get("channel"), "title": meta.get("title"),
             "url": f"https://www.youtube.com/watch?v={meta['id']}&t={int(start)}s", "views": meta.get("view_count"),
             "rights": "credited_third_party", "attribution": f"{meta.get('channel')} (YouTube)",
             "excerpt": [start, end], "mission": mission, "at": C.now()}
    if not out.exists():
        r = _run("yt-dlp", "--no-playlist", "-q", "-f", "bv*[height<=1440]+ba/b",
                 "--download-sections", f"*{start}-{end}", "--merge-output-format", "mp4",
                 "-o", out, f"https://www.youtube.com/watch?v={meta['id']}", timeout=600)
        if r.returncode != 0 or not out.exists():
            lib["clips"][cid] = {**entry, "status": "fetch_failed", "error": r.stderr[-300:]}
            _save(lib)
            return cid, "fetch_failed"
    m = measure(out)
    entry.update(media=str(out), metrics=m)
    if not m["pass"]:
        lib["clips"][cid] = {**entry, "status": "rejected_quality"}
    else:
        entry["sheet"] = str(sheet(out, cid, entry, m))
        lib["clips"][cid] = {**entry, "status": "awaiting_review"}
    _save(lib)
    return cid, lib["clips"][cid]["status"]


OFFICIAL = C.ROOT.parent / "short-form" / "archive" / "official"


def _scenes(path, threshold=0.3):
    import re  # noqa: PLC0415
    r = _run("ffmpeg", "-v", "info", "-i", path, "-vf", f"select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-", timeout=900)
    return [float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stderr)]


def segments(cuts, dur, lo=8.0, hi=16.0):
    """Group shots into segments of lo..hi seconds, always cutting on a scene change when one is available."""
    out, start = [], 0.0
    pts = [c for c in cuts if 0 < c < dur] + [dur]
    for c in pts:
        if c - start >= lo or c == dur:
            if c - start > hi:  # one long shot: cut it at hi
                while c - start > hi:
                    out.append((start, start + hi))
                    start += hi
            if c - start >= 2:
                out.append((start, c))
            start = c
    return out


def ingest_official(folder=OFFICIAL):
    """Rockstar's own videos (clean, 4K): cut at scene changes into 8-16 s segments, each measured and sheeted for review.
    Credited "Rockstar Games"; used as commentary footage, never as the whole video."""
    lib, n = load(), 0
    for f in sorted(Path(folder).glob("*.mp4")):
        dur = _probe(f)["seconds"]
        for i, (a, b) in enumerate(segments(_scenes(f), dur)):
            cid = f"rockstar_{f.stem}_{i:02d}"
            if cid in lib["clips"]:
                continue
            out = LIB / "media" / f"{cid}.mp4"
            out.parent.mkdir(parents=True, exist_ok=True)
            _run("ffmpeg", "-v", "error", "-y", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", f, "-vf", "scale=1920:1080,fps=30",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-c:a", "aac", "-b:a", "160k", out, timeout=600)
            rec = {"creator": "Rockstar Games", "source": "rockstar", "title": f"official video {f.stem}, {a:.0f}-{b:.0f} s"}
            m = measure(out)
            e = {"source": "rockstar", "creator": "Rockstar Games", "title": rec["title"], "url": f"https://www.youtube.com/watch?v={f.stem}",
                 "content_id": None, "views": None, "rights": "official_media", "attribution": "Rockstar Games (official video)",
                 "value": 10.0, "short_form_review": None, "at": C.now(), "media": str(out), "metrics": m, "source_window": [a, b]}
            if m["pass"]:
                e.update(sheet=str(sheet(out, cid, rec, m)), status="awaiting_review")
            else:
                e["status"] = "rejected_quality"
            lib["clips"][cid] = e
            n += 1
        _save(lib)
    return n


def pending():
    return [{"id": k, "sheet": v["sheet"], "title": v["title"], "creator": v["creator"], "seconds": v["metrics"]["seconds"]}
            for k, v in load()["clips"].items() if v["status"] == "awaiting_review"]


def check(cid, v, entry):
    f = cfg()
    if v.get("verdict") not in ("keep", "reject"):
        return "verdict must be keep or reject"
    if v["verdict"] == "reject":
        return None if v.get("reason") else "a reject needs a reason"
    bad = [t for t in v.get("tags", []) if t not in f["tags"]]
    if bad:
        return f"unknown tags {bad}"
    if not v.get("tags") or len((v.get("shows") or "").split()) < 6:
        return "a keep needs tags and a literal description of what is on screen (6+ words)"
    w = v.get("window") or []
    if len(w) != 2 or not 0 <= w[0] < w[1] <= entry["metrics"]["seconds"] + 0.5:
        return "window must be [start_s, end_s] inside the clip"
    if not isinstance(v.get("strength"), int) or not 1 <= v["strength"] <= 10:
        return "strength must be an integer 1-10"
    c = v.get("crop")
    if c is not None and (len(c) != 4 or not all(0 <= x <= 1 for x in c) or c[2] < f["min_crop_share"]):
        return f"crop must be [x, y, w, h] as fractions of the frame, w >= {f['min_crop_share']}"
    return None


def apply(verdicts, by):
    lib, out = load(), {"recorded": 0, "refused": {}}
    for cid, v in verdicts.items():
        e = lib["clips"].get(cid)
        if not e or e["status"] != "awaiting_review":
            out["refused"][cid] = "not awaiting review"
            continue
        why = check(cid, v, e)
        if why:
            out["refused"][cid] = why
            continue
        usable = v["verdict"] == "keep" and v["strength"] >= cfg()["min_strength"]
        e.update(review={**v, "by": by, "at": C.now()}, status="kept" if usable else ("kept_weak" if v["verdict"] == "keep" else "rejected_review"))
        out["recorded"] += 1
    _save(lib)
    return out


def media_for(cid):
    """Path to a library clip's media, downloading it again when this machine does not have it (a library built in the
    cloud keeps only the link and the reviewed window)."""
    lib = load()
    e = lib["clips"].get(cid)
    if not e:
        return None
    if e.get("media") and Path(e["media"]).exists():
        return e["media"]
    rec = C.read(C.ROOT / "db" / "clips.json", {}).get(cid)
    path = fetch(rec, (KICKCLIPS / f"{cid}.mp4").exists()) if rec else None
    if path:
        e["media"] = str(path)
        _save(lib)
    return str(path) if path else None


def crop_px(e):
    """The crop the render applies: the reviewer's (fractions) when given, else the facecam detector's, else none."""
    c = (e.get("review") or {}).get("crop")
    if c:
        W, H = e["metrics"]["width"], e["metrics"]["height"]
        w = int(c[2] * W) // 2 * 2
        return [int(c[0] * W), int(c[1] * H), w, int(w * 9 / 16) // 2 * 2]
    cam = (e.get("metrics") or {}).get("facecam")
    return cam["crop"] if cam and cam.get("crop") else None


def remeasure(statuses=("awaiting_review", "kept_weak", "kept")):
    """Re-run the gates (now with facecam detection) on clips already in the library and rebuild their sheets."""
    lib, n = load(), 0
    db = C.read(C.ROOT / "db" / "clips.json", {})
    for cid, e in lib["clips"].items():
        if e["status"] not in statuses or not e.get("media") or not Path(e["media"]).exists():
            continue
        m = measure(e["media"])
        e["metrics"] = m
        if not m["pass"] and e["status"] == "awaiting_review":
            e["status"] = "rejected_quality"
        elif m["pass"]:
            if e["status"] == "rejected_quality":
                e["status"] = "awaiting_review"
            e["sheet"] = str(sheet(e["media"], cid, db.get(cid) or {"creator": e["creator"], "source": e["source"], "title": e["title"]}, m))
        n += 1
    _save(lib)
    return n


def supply(words=None):
    """Usable clips (kept, strength >= min) matching any of the words in tags or description; all usable if no words."""
    words = {w.lower() for w in (words or [])}
    res = []
    for cid, e in load()["clips"].items():
        if e["status"] != "kept":
            continue
        r = e["review"]
        hay = set(r["tags"]) | set(r["shows"].lower().replace(",", " ").split())
        if not words or words & hay:
            res.append({"id": cid, "strength": r["strength"], "tags": r["tags"], "shows": r["shows"], "window": r["window"],
                        "attribution": e["attribution"], "url": e["url"], "media": e["media"], "crop": crop_px(e)})
    return sorted(res, key=lambda x: -x["strength"])


def report():
    from collections import Counter
    lib = load()["clips"]
    st = Counter(e["status"] for e in lib.values())
    tags = Counter(t for e in lib.values() if e["status"] == "kept" for t in e["review"]["tags"])
    return {"clips": len(lib), "by_status": dict(st), "usable_by_tag": dict(tags.most_common())}
