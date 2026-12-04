"""BPM from the free 30-second iTunes preview, measured with librosa. Cache: db/bpm.json. Previews are deleted after analysis."""
import json, subprocess, sys, tempfile, urllib.parse
from pathlib import Path
import requests

CACHE = Path(__file__).resolve().parent.parent / "db" / "bpm.json"


def load():
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def preview_url(title, artist):
    q = urllib.parse.quote(f"{title} {artist}")
    r = requests.get(f"https://itunes.apple.com/search?term={q}&media=music&entity=song&limit=5", timeout=20).json()
    t0 = title.lower().split(" (")[0].split(" - ")[0]
    for x in r.get("results", []):
        if x.get("previewUrl") and t0[:12] in x["trackName"].lower() and artist.lower().split(",")[0][:8] in x["artistName"].lower():
            return x["previewUrl"]


def measure(url):
    import librosa
    with tempfile.TemporaryDirectory() as d:
        src, wav = Path(d, "p.m4a"), Path(d, "p.wav")
        src.write_bytes(requests.get(url, timeout=30).content)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "22050", str(wav)], check=True)
        y, sr = librosa.load(str(wav), sr=22050)
        tempo = librosa.beat.beat_track(y=y, sr=sr)[0]
        bpm = float(tempo[0] if hasattr(tempo, "__len__") else tempo)
    while bpm < 70: bpm *= 2   # fold half/double-time readings into 70-160
    while bpm > 160: bpm /= 2
    return round(bpm)


def measure_isolated(url):
    """Own process: the pipeline's cloud/packaging.py would otherwise shadow the 'packaging' library librosa needs."""
    out = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), url], capture_output=True, text=True, timeout=120)
    if out.returncode:
        raise RuntimeError(out.stderr.strip().splitlines()[-1][:80] if out.stderr.strip() else "measure failed")
    return int(out.stdout.strip())


def update(songs, limit=80, wanted=()):
    """Measure up to `limit` songs not in the cache yet, `wanted` keys first. Returns the cache."""
    cache, done = load(), 0
    order = [k for k in wanted if k in songs] + [k for k in songs if k not in wanted]
    for k in order:
        if done >= limit:
            break
        if k in cache:
            continue
        s = songs[k]
        try:
            u = preview_url(s["title"], s["artist"])
            cache[k] = {"bpm": measure_isolated(u) if u else None}
        except Exception as e:  # noqa: BLE001
            cache[k] = {"bpm": None, "err": str(e)[:80]}
        done += 1
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return cache



if __name__ == "__main__":
    print(measure(sys.argv[1]))
