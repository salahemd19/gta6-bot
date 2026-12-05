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


def candidates(n=20):
    """Unseen clips ranked by value: Short-Form keeps first, then views and radar priority. Read-only on Short-Form data."""
    f, lib = cfg(), load()["clips"]
    db = C.read(C.ROOT / "db" / "clips.json", {})
    revs = _short_reviews()
    out = []
    for rec in db.values():
        if rec["id"] in lib or rec.get("source") not in f["sources"] or rec.get("rights") not in f["allowed_rights"]:
            continue
        if rec.get("authenticity") == "not_gta6" or rec.get("duplicate_of") or rec.get("state") == "duplicated":
            continue
        rv = revs.get(rec.get("content_id"), {})
        if rv.get("verdict") == "reject":
            continue
        local = (KICKCLIPS / f"{rec['id']}.mp4").exists()
        value = (math.log10(1 + (rec.get("views") or 0)) + (rec.get("radar") or {}).get("priority", 0) / 2
                 + (4 if rv.get("verdict") == "keep" else 0) + (1 if local else 0))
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
    sys.path.insert(0, str(C.ROOT / "cloud"))
    import sources  # noqa: PLC0415  Short-Form grab helper, called read-only
    try:
        return out if sources.grab(rec, out) else None
    except Exception:  # noqa: BLE001  expired links, network
        return None


def _probe(path):
    r = _run("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,avg_frame_rate,bit_rate:format=duration,bit_rate",
             "-of", "json", path)
    j = json.loads(r.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = any(s.get("codec_type") == "audio" for s in j.get("streams", []))
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    dur = float(j.get("format", {}).get("duration") or 0)
    kbps = int(v.get("bit_rate") or j.get("format", {}).get("bit_rate") or 0) / 1000
    return {"width": v.get("width", 0), "height": v.get("height", 0), "fps": round(float(num) / float(den or 1), 2),
            "seconds": round(dur, 2), "kbps": round(kbps), "audio": a}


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
    if not m["audio"] or (m["mean_db"] is not None and m["mean_db"] < f["min_audio_db"]):
        why.append("no usable audio")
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
    d.text((12, 38), (rec.get("title") or "")[:140], fill=(244, 246, 255), font=small)
    dur = metrics["seconds"]
    for i in range(cols * rows):
        t = dur * (i + 0.5) / (cols * rows)
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1", "-vf", f"scale={tw}:{th}",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, timeout=60)
        if r.stdout:
            import io
            img.paste(Image.open(io.BytesIO(r.stdout)).convert("RGB"), ((i % cols) * tw, head + (i // cols) * th))
        d.text(((i % cols) * tw + 8, head + (i // cols) * th + 6), f"{int(t // 60)}:{int(t % 60):02d}", fill=(255, 176, 32), font=small)
    img.save(out, quality=85)
    return out


# ---------------------------------------------------------------- harvest / review / supply
def harvest(n=20, fetch_remote=True):
    lib = load()
    done = {"kept_for_review": 0, "rejected_quality": 0, "fetch_failed": 0}
    for value, rec, rv, local in candidates(n):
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
                        "attribution": e["attribution"], "url": e["url"], "media": e["media"]})
    return sorted(res, key=lambda x: -x["strength"])


def report():
    from collections import Counter
    lib = load()["clips"]
    st = Counter(e["status"] for e in lib.values())
    tags = Counter(t for e in lib.values() if e["status"] == "kept" for t in e["review"]["tags"])
    return {"clips": len(lib), "by_status": dict(st), "usable_by_tag": dict(tags.most_common())}
