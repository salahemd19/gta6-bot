"""Paths, JSON helpers and the long-form production status machine (separate from cloud/states.py)."""
import datetime as dt
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG_FILE = ROOT / "config" / "longform.json"
DB = ROOT / "db" / "longform"
PROJECTS = DB / "projects"
MANIFEST = ROOT / "queue" / "longform_manifest.json"
OPS = ROOT / "ops"
UTC = dt.timezone.utc

# Files the Long-Form Studio must never write. Checked by tests and by save().
SHORT_FORM_FILES = [ROOT / p for p in (
    "queue/manifest.json", "config/publishing.json", "config/templates.json", "cloud/states.py", "db/metrics.jsonl",
    "db/analytics_summary.json", "db/productions.json", "db/states.jsonl", "db/publish_history.jsonl", "music/usage_log.json")]

STATUSES = [
    "IDEA", "RESEARCHED", "SCORED", "REJECTED", "SCRIPTED", "PACKAGED", "FOOTAGE_NEEDED", "EDITING", "RENDERED",
    "QC_PASSED", "QC_FAILED", "AWAITING_APPROVAL", "APPROVED", "SCHEDULED", "PUBLISHED", "ANALYTICS", "COMPLETED"]
TRANSITIONS = {
    "IDEA": {"RESEARCHED", "REJECTED"},
    "RESEARCHED": {"SCORED", "REJECTED"},
    "SCORED": {"SCRIPTED", "REJECTED"},
    "SCRIPTED": {"PACKAGED", "SCRIPTED"},
    "PACKAGED": {"FOOTAGE_NEEDED", "EDITING", "PACKAGED"},
    "FOOTAGE_NEEDED": {"EDITING"},
    "EDITING": {"RENDERED", "EDITING"},
    "RENDERED": {"QC_PASSED", "QC_FAILED"},
    "QC_FAILED": {"EDITING", "RENDERED"},
    "QC_PASSED": {"AWAITING_APPROVAL", "EDITING"},
    "AWAITING_APPROVAL": {"APPROVED", "EDITING", "REJECTED"},
    "APPROVED": {"SCHEDULED", "PUBLISHED"},
    "SCHEDULED": {"PUBLISHED"},
    "PUBLISHED": {"ANALYTICS"},
    "ANALYTICS": {"COMPLETED", "ANALYTICS"},
    "REJECTED": set(), "COMPLETED": set()}


def now():
    return dt.datetime.now(UTC).isoformat(timespec="seconds")


def cfg():
    return json.loads(CFG_FILE.read_text(encoding="utf-8"))


def language(pid):
    """The project's narration language: script.json "language", else config "language" (default for new projects)."""
    s = read(folder(pid) / "script.json", {}) or {}
    return s.get("language") or cfg().get("language", "en")


def read(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8-sig"))


def guard(path):
    p = Path(path).resolve()
    for f in SHORT_FORM_FILES:
        if p == f.resolve():
            raise PermissionError(f"Long-Form Studio refuses to write a Short-Form file: {f.relative_to(ROOT)}")


def save(path, data):
    """Atomic JSON write, refusing every Short-Form file."""
    guard(path)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, p)
    return p


def append(path, row):
    guard(path)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def lines(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


# ------------------------------------------------------------------ manifest (queue/longform_manifest.json)
def manifest():
    return read(MANIFEST, {"_note": "Long-form production queue. Separate from queue/manifest.json (Shorts).", "projects": []})


def project(pid):
    for p in manifest()["projects"]:
        if p["id"] == pid:
            return p
    raise KeyError(pid)


def folder(pid):
    return PROJECTS / pid


def upsert(entry):
    m = manifest()
    for i, p in enumerate(m["projects"]):
        if p["id"] == entry["id"]:
            m["projects"][i] = {**p, **entry}
            break
    else:
        entry.setdefault("status", "IDEA")
        entry.setdefault("history", [{"at": now(), "status": entry["status"], "note": "created"}])
        m["projects"].append(entry)
    save(MANIFEST, m)
    return project(entry["id"])


def move(pid, status, note=""):
    """Advance a project through the long-form status machine; illegal jumps raise."""
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    m = manifest()
    for p in m["projects"]:
        if p["id"] == pid:
            if status != p["status"] and status not in TRANSITIONS[p["status"]]:
                raise ValueError(f"{pid}: {p['status']} -> {status} is not allowed")
            p["status"] = status
            p.setdefault("history", []).append({"at": now(), "status": status, "note": note})
            save(MANIFEST, m)
            return p
    raise KeyError(pid)
