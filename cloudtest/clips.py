"""Plain downloads, no account, no cookies: does each site serve a cloud computer? `probe` tests, `fetch` fills the library."""
import json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def get(url, out, *extra):
    t = time.time()
    r = subprocess.run(["yt-dlp", "--no-playlist", "-q", "-f", "bv*[height<=1080]+ba/b[height<=1080]/b", "--merge-output-format", "mp4", *extra, "-o", str(out), url], capture_output=True, text=True, timeout=600)
    ok = r.returncode == 0 and Path(out).exists()
    return ok, round(time.time() - t), "" if ok else r.stderr.strip()[-260:]
if sys.argv[1] == "probe":
    tmp = Path("probe"); tmp.mkdir(exist_ok=True); bad = 0
    for i, (site, u) in enumerate([("youtube", "https://www.youtube.com/watch?v=g6pNfpij-JE"), ("youtube", "https://www.youtube.com/watch?v=ZZdJmu00bME"), ("youtube", "https://www.youtube.com/watch?v=K-m4pwgmIA0" if 0 else "https://www.youtube.com/watch?v=MUQpt6U4N20")]):
        print(site, u, *get(u, tmp / f"{i}.mp4", "--download-sections", "*20-30"), flush=True)
else:
    f = ROOT / "db/longform/library.json"; lib = json.loads(f.read_text(encoding="utf-8")); d = ROOT / "db/longform/library/media"; d.mkdir(parents=True, exist_ok=True)
    for k, e in lib["clips"].items():
        ok, s, why = get(e["url"], d / f"{k}.mp4"); print("twitch", ok, s, why, flush=True)
        if not ok: sys.exit(1)
        e["media"] = str(d / f"{k}.mp4")
    f.write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
