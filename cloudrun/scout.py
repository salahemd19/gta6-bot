"""Clip search on a cloud computer: python cloudrun/scout.py [shard shards]. Reads cloudrun/scout.json:
{"run": 1, "n": 90, "pattern": null, "min_views": 0}. Writes scout_out/: one dense sheet (2 frames a second) per clip that passes the
measured gates, and result_<shard>.json with the library entries, transcript and loudness of each clip."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from longform import common as C  # noqa: E402
from longform import footage as FT  # noqa: E402

REQ = C.read(C.ROOT / "cloudrun" / "scout.json")
OUT = C.ROOT / "scout_out"


def dense(path, cid, seconds):
    """Every half second, 8 per row, time written on each frame."""
    cap, tiles, t = cv2.VideoCapture(str(path)), [], 0.0
    while t < min(seconds, 60):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, f = cap.read()
        if not ok:
            break
        f = cv2.resize(f, (288, 162))
        cv2.putText(f, f"{t:.1f}", (4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3)
        cv2.putText(f, f"{t:.1f}", (4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)
        tiles.append(f)
        t += 0.5
    while len(tiles) % 8:
        tiles.append(np.zeros((162, 288, 3), np.uint8))
    img = np.vstack([np.hstack(tiles[i:i + 8]) for i in range(0, len(tiles), 8)])
    cv2.imwrite(str(OUT / f"{cid}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 80])


def one(row):
    value, rec, rv, local = row
    e = {"source": rec["source"], "creator": rec.get("creator"), "title": rec.get("title"), "url": rec.get("url"), "media_url": rec.get("media_url"),
         "content_id": rec.get("content_id"), "views": rec.get("views"), "rights": rec.get("rights"),
         "attribution": rec.get("attribution") or f"{rec.get('creator')} on {str(rec.get('source')).title()}",
         "value": round(value, 2), "short_form_review": rv.get("verdict"), "at": C.now()}
    try:
        path = FT.fetch(rec, False)
        if not path:
            return rec["id"], {**e, "status": "fetch_failed"}, None
        m = FT.measure(path)
        e["metrics"] = m
        if not m["pass"]:
            path.unlink()
            return rec["id"], {**e, "status": "rejected_quality"}, None
        dense(path, rec["id"], m["seconds"])
        return rec["id"], {**e, "status": "awaiting_review"}, path
    except Exception as x:  # noqa: BLE001  one broken clip never stops the search
        return rec["id"], {**e, "status": "fetch_failed", "why": str(x)[:120]}, None


def listen(path, ears):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout
    x = np.frombuffer(pcm, np.int16).astype("f4") / 32768
    if len(x) < 16000:
        return []
    segs, info = ears.transcribe(x, vad_filter=True)
    return [info.language] + [[round(s.start, 1), round(s.end, 1), s.text.strip()] for s in segs]


if __name__ == "__main__":
    i, n = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
    OUT.mkdir(exist_ok=True)
    rows = FT.candidates(10 ** 6, REQ.get("pattern"))
    rows = [r for r in rows if (r[1].get("views") or 0) >= REQ.get("min_views", 0)][:REQ["n"]][i::n]
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(one, rows))
    from faster_whisper import WhisperModel  # noqa: E402
    if all("no attribute" in (e.get("why") or "") for _, e, _ in got):
        raise SystemExit(got[0][1]["why"])
    ears = WhisperModel("base", device="cpu", compute_type="int8")
    res = {}
    for cid, e, path in got:
        res[cid] = {"entry": e, "speech": listen(path, ears) if path else []}
        print(e["status"], cid, (e.get("metrics") or {}).get("reasons", ""), flush=True)
    (OUT / f"result_{i}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
