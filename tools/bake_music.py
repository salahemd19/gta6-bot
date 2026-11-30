"""Mix an original track into an already produced export so the cloud poster can publish it.

  python tools/bake_music.py            every queued video whose pending platform still has no mixed music
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "cloud"), str(ROOT / "music")]
import factory  # noqa: E402
import publisher as P  # noqa: E402
import recommend  # noqa: E402
import requests  # noqa: E402

REPO = "salahemd19/gta6-bot"


def main():
    work = ROOT / "work" / "bake"
    work.mkdir(parents=True, exist_ok=True)
    for item in P.load(P.MANIFEST, []):
        for p in P.PLATFORMS:
            mode = ((item.get("music") or {}).get(p) or {})
            mode = mode.get("mode") if isinstance(mode, dict) else None
            if P.kind(item.get(p)) != "ready" or not mode or mode == "mixed into file":
                continue
            url = item.get(f"video_url_{p}") or item["video_url"]
            src, out = work / f"{item['id']}_{p}_src.mp4", work / f"{item['id']}_{p}_music.mp4"
            src.write_bytes(requests.get(url, timeout=300).content)
            r = recommend.recommend("chaos", p, 20, baked=True)[0]
            track = next(t for t in recommend.load()[0]["tracks"] if t["id"] == r["id"])
            length = float(factory.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src]).stdout)
            fc = (f"[1:a]aresample=48000,atrim=0:{length:.3f},volume={track['volume_db']}dB,afade=out:st={length - 1.5:.3f}:d=1.5[m];"
                  "[0:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
            factory.run(["ffmpeg", "-y", "-i", src, "-i", ROOT / "music" / "original" / f"{track['id']}.mp3", "-filter_complex", fc,
                         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{length:.3f}",
                         "-movflags", "+faststart", out])
            factory.run(["gh", "release", "upload", "clips", out, "--repo", REPO, "--clobber"])
            items = P.load(P.MANIFEST, [])
            row = next(i for i in items if i["id"] == item["id"])
            row[f"video_url_{p}"] = f"https://github.com/{REPO}/releases/download/clips/{out.name}"
            row["music"][p] = {"mode": "mixed into file", **factory.meta_track(track, p)}
            P.save(P.MANIFEST, items)
            recommend.use(track["id"], item["id"], p)
            print(item.get("issue"), p, "now carries", track["title"])
    P.plan()


if __name__ == "__main__":
    main()
