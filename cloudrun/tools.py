"""Helpers for the Claude session that prepares a video in the cloud (REST only: no GraphQL there).

  python cloudrun/tools.py list                      assets of the private storage
  python cloudrun/tools.py get "scout_*.tgz" DIR     download assets (and unpack .tgz) into DIR
  python cloudrun/tools.py merge DIR                 add the clips of a search to db/longform/library.json, write DIR/all.json, print them
  python cloudrun/tools.py board DIR OUT.jpg id,id   9 frames per clip, one clip per row, to compare candidates
  python cloudrun/tools.py open [ID]                 unlock the newest box (or ID's): unpublished projects, clip library, manifest
  python cloudrun/tools.py send ID                   lock everything unpublished into cloudrun/box/ID.enc, ask for a build, push
  python cloudrun/tools.py preview ID                send the checked preview to the owner's Telegram (workflow longform-preview)
  python cloudrun/tools.py upload ID --owner-said-yes  private YouTube upload of the version shown (workflow longform-upload)
  python cloudrun/tools.py wait WORKFLOW [MINUTES]   wait for the newest run of a workflow on this branch, print its result"""
import fnmatch
import io
import json
import re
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


ROOT = Path(__file__).resolve().parents[1]
KEY, BOX = Path.home() / ".longform_box.key", ROOT / "cloudrun" / "box"
STATE = ["db/longform/library.json", "queue/longform_manifest.json"]


def crypt(data, *mode):
    """AES-256; the key is only in the private draft release, never in the repository."""
    if not KEY.exists():
        a = next(a for a in assets() if a["name"] == "box.key")
        KEY.touch(0o600)
        KEY.write_bytes(api(f"releases/assets/{a['id']}", "-H", "Accept: application/octet-stream", raw=True).strip())
    return subprocess.run(["openssl", "enc", *mode, "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-pass", f"file:{KEY}"],
                          input=data, capture_output=True, check=True).stdout


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, encoding="utf-8", check=True).stdout


def guard():
    """Nothing but cloudrun/ can be committed from a folder where a box was opened: the repository is public."""
    h = ROOT / git("rev-parse", "--git-path", "hooks/pre-commit").strip()
    h.parent.mkdir(parents=True, exist_ok=True)
    h.write_text("#!/bin/sh\nif git diff --cached --name-only | grep -qv '^cloudrun/'; then echo 'refused: unpublished work stays out of the public repository'; exit 1; fi\n",
                 encoding="utf-8", newline="\n")
    h.chmod(0o755)


def open_box(pid=None):
    boxes = sorted(BOX.glob("lf*.enc"), key=lambda f: int(re.sub(r"\D", "", f.stem)))
    f = BOX / f"{pid}.enc" if pid else boxes[-1]
    with tarfile.open(fileobj=io.BytesIO(crypt(f.read_bytes(), "-d")), mode="r:gz") as t:
        t.extractall(ROOT, filter="data")
        print(f.name, "opened,", len(t.getnames()), "files")
    guard()


def pack(pid):
    done, files = set(git("ls-files", "db/longform/projects").split()), [ROOT / s for s in STATE]
    for d in sorted((ROOT / "db/longform/projects").glob("lf*")):
        if f"db/longform/projects/{d.name}/script.json" not in done:
            files += [f for f in sorted(d.rglob("*")) if f.suffix in (".json", ".py", ".md") and "r" not in f.relative_to(d).parts]
    if not (ROOT / f"db/longform/projects/{pid}/script.json").exists():
        raise SystemExit(f"{pid} has no script.json")
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        for f in files:
            t.add(f, f.relative_to(ROOT).as_posix())
    BOX.mkdir(exist_ok=True)
    (BOX / f"{pid}.enc").write_bytes(crypt(out.getvalue(), "-e", "-salt"))
    print(f"{pid}.enc", len(files), "files locked")


def send(pid):
    guard()
    pack(pid)
    b = ROOT / "cloudrun" / "build.json"
    run = json.loads(b.read_text(encoding="utf-8"))["run"] + 1
    b.write_text(json.dumps({"id": pid, "run": run}) + "\n", encoding="utf-8", newline="\n")
    git("add", f"cloudrun/box/{pid}.enc", "cloudrun/build.json")
    git("commit", "-m", f"Cloud build {pid}, run {run}")
    git("pull", "--rebase", "--autostash", "origin", BRANCH)  # the pipeline may have been fixed meanwhile
    git("push", "origin", f"HEAD:{BRANCH}")
    print("build requested:", pid, "run", run)


def ask(name, body, message):
    f = ROOT / "cloudrun" / f"{name}.json"
    run = json.loads(f.read_text(encoding="utf-8")).get("run", 0) + 1 if f.exists() else 1
    f.write_text(json.dumps({**body, "run": run}) + "\n", encoding="utf-8", newline="\n")
    git("add", f"cloudrun/{name}.json")
    git("commit", "-m", message)
    git("pull", "--rebase", "--autostash", "origin", BRANCH)
    git("push", "origin", f"HEAD:{BRANCH}")
    print(message)


def preview(pid):
    ask("preview", {"id": pid}, f"Preview {pid}")


def upload(pid, how=""):
    if how not in ("--test", "--owner-said-yes"):
        raise SystemExit("only after the owner answered yes for this video in chat: --owner-said-yes (or --test)")
    ask("upload", {"id": pid, "test": how == "--test"}, f"Upload {pid}{' (test)' if how == '--test' else ''}")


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
    {"list": lambda: [print(a["name"], a["size"], a["updated_at"]) for a in assets()], "get": get, "merge": merge, "board": board, "wait": wait, "open": open_box, "pack": pack, "send": send, "preview": preview, "upload": upload}[sys.argv[1]](*sys.argv[2:])
