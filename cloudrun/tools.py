"""Helpers for the Claude session that prepares a video in the cloud (REST only: no GraphQL there).

  python cloudrun/tools.py list                      assets of the private storage
  python cloudrun/tools.py get "scout_*.tgz" DIR     download assets (and unpack .tgz) into DIR
  python cloudrun/tools.py merge DIR                 add the clips of a search to db/longform/library.json, write DIR/all.json, print them
  python cloudrun/tools.py board DIR OUT.jpg id,id   9 frames per clip, one clip per row, to compare candidates
  python cloudrun/tools.py wait WORKFLOW [MINUTES]   wait for the newest run of a workflow on this branch, print its result"""
import fnmatch
import json
import subprocess
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
REPO, STORE, BRANCH = "salahemd19/gta6-bot", "longform-private", "longform-cloud"


def api(path, *a, raw=False):
    r = subprocess.run(["gh", "api", *a, f"repos/{REPO}/{path}"], capture_output=True, check=True)
    return r.stdout if raw else json.loads(r.stdout)


def assets():
    rel = next(r for r in api("releases?per_page=50") if r["tag_name"] == STORE)
    return api(f"releases/{rel['id']}/assets?per_page=100")


def get(pattern, dest):
    d = Path(dest)
    d.mkdir(parents=True, exist_ok=True)
    for a in assets():
        if fnmatch.fnmatch(a["name"], pattern):
            f = d / a["name"]
            f.write_bytes(api(f"releases/assets/{a['id']}", "-H", "Accept: application/octet-stream", raw=True))
            if f.name.endswith(".tgz"):
                with tarfile.open(f) as t:
                    t.extractall(d, filter="data")
            print(f, f.stat().st_size, a["updated_at"])


def merge(src):
    from longform import footage as FT
    allc = {}
    for f in Path(src).rglob("result_*.json"):
        allc.update(json.loads(f.read_text(encoding="utf-8")))
    lib = FT.load()
    for k, v in allc.items():
        lib["clips"].setdefault(k, v["entry"])
    FT._save(lib)
    (Path(src) / "all.json").write_text(json.dumps(allc, ensure_ascii=False), encoding="utf-8")
    for k, v in sorted(allc.items(), key=lambda x: -(x[1]["entry"]["views"] or 0)):
        e = v["entry"]
        if e["status"] == "awaiting_review":
            print(k, e["creator"], e["views"], f"{e['metrics']['seconds']:.0f}s", e["title"][:80])


def board(src, out, ids, n=9):
    import cv2
    import numpy as np
    allc, rows = json.loads((Path(src) / "all.json").read_text(encoding="utf-8")), []
    for k in ids.split(","):
        im = cv2.imread(str(next(Path(src).rglob(f"{k}.jpg"))))
        total = int(min(allc[k]["entry"]["metrics"]["seconds"], 60) * 2)
        tiles = []
        for j in np.linspace(1, total - 1, n).astype(int):
            y, x = divmod(int(j), 8)
            tiles.append(cv2.resize(im[y * 162:(y + 1) * 162, x * 288:(x + 1) * 288], (230, 130)))
        r = np.hstack(tiles)
        cv2.putText(r, k[-14:], (4, 122), cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 0, 0), 4)
        cv2.putText(r, k[-14:], (4, 122), cv2.FONT_HERSHEY_SIMPLEX, .55, (80, 255, 80), 1)
        rows.append(r)
    cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 82])


def wait(workflow, minutes="9"):
    end = time.time() + float(minutes) * 60
    while True:
        run = api(f"actions/workflows/{workflow}.yml/runs?branch={BRANCH}&per_page=1")["workflow_runs"][0]
        if run["status"] == "completed" or time.time() > end:
            break
        time.sleep(20)
    print(run["id"], run["head_commit"]["message"].splitlines()[0], run["status"], run["conclusion"])
    for j in api(f"actions/runs/{run['id']}/jobs")["jobs"]:
        bad = [s["name"] for s in j["steps"] if s["conclusion"] == "failure"]
        print(" ", j["name"], j["status"], j["conclusion"], bad or "")


if __name__ == "__main__":
    {"list": lambda: [print(a["name"], a["size"], a["updated_at"]) for a in assets()], "get": get, "merge": merge, "board": board, "wait": wait}[sys.argv[1]](*sys.argv[2:])
