"""Bridge to the owner's 11 installed YouTube skills (~/.claude/skills/yt-*).

Six skills ship a runnable tool; the pipeline calls them directly and logs every run:
  yt-script/hookscore.py   hooks           -> scored hook panel
  yt-package/title.py      titles + thumb  -> truncation / caps / duplication lint
  yt-viral/swipe.py        competitor list -> outliers over each channel's own median
  yt-chapters/chapters.py  transcript      -> chapter boundaries, validated against YouTube's rules
  yt-edit/deadair.py       transcript      -> edit decision list (dead air, filler, retakes)
  yt-retention/retention.py retention CSV  -> hook leak, cliffs, slide

The other five (yt-audit, yt-plan, yt-seo, yt-shorts, yt-comment) are judgement skills with no tool: Claude runs
them in a session (Skill tool) and their written output is stored in db/longform/skill_runs/. `stage_plan()` says
which skills belong to which pipeline stage so nobody runs all 11 blindly.

Every call is appended to db/longform/skill_runs.jsonl with status executed | failed | skipped and the reason.
SKILLS_DIR can be overridden with the env var YT_SKILLS_DIR (e.g. on a CI runner where the skills are vendored).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import common as C

SKILLS_DIR = Path(os.environ.get("YT_SKILLS_DIR", Path.home() / ".claude" / "skills"))
VOICE = Path(os.environ.get("YT_VOICE_FILE", Path.home() / ".claude" / "youtube" / "voice.md"))
LOG = C.DB / "skill_runs.jsonl"

REGISTRY = {
    "yt-viral": {"tool": "yt-viral/swipe.py", "stage": ["research", "opportunity"], "needs": "public video list, >=4 per channel"},
    "yt-audit": {"tool": None, "stage": ["opportunity", "optimization"], "needs": "channel titles + Studio export"},
    "yt-plan": {"tool": None, "stage": ["idea_scoring", "publishing"], "needs": "capacity in hours + what is half-made"},
    "yt-script": {"tool": "yt-script/hookscore.py", "stage": ["script"], "needs": "idea + voice profile"},
    "yt-package": {"tool": "yt-package/title.py", "stage": ["seo", "thumbnail"], "needs": "title candidates + thumbnail words"},
    "yt-seo": {"tool": None, "stage": ["seo"], "needs": "script + target queries"},
    "yt-chapters": {"tool": "yt-chapters/chapters.py", "stage": ["seo", "publishing"], "needs": "timed transcript (srt/vtt/json)"},
    "yt-edit": {"tool": "yt-edit/deadair.py", "stage": ["production"], "needs": "timed transcript of the RECORDED narration"},
    "yt-shorts": {"tool": None, "stage": ["publishing"], "needs": "long-form transcript"},
    "yt-retention": {"tool": "yt-retention/retention.py", "stage": ["analytics", "optimization"], "needs": "Studio audience-retention CSV"},
    "yt-comment": {"tool": None, "stage": ["analytics"], "needs": "comment thread of a published long-form video"},
}
STAGES = ["research", "opportunity", "idea_scoring", "script", "seo", "thumbnail", "production", "quality_control",
          "publishing", "analytics", "optimization"]


def stage_plan():
    return {s: [k for k, v in REGISTRY.items() if s in v["stage"]] for s in STAGES}


def available():
    out = {}
    for name, spec in REGISTRY.items():
        md = SKILLS_DIR / name / "SKILL.md"
        tool = SKILLS_DIR / spec["tool"] if spec["tool"] else None
        out[name] = {"installed": md.exists(), "tool": str(tool) if tool else None,
                     "tool_present": bool(tool and tool.exists()), "kind": "tool" if spec["tool"] else "judgement",
                     "stages": spec["stage"], "needs": spec["needs"]}
    out["_voice_profile"] = {"path": str(VOICE), "present": VOICE.exists()}
    return out


def log(skill, status, project=None, stage=None, detail=""):
    row = {"at": C.now(), "skill": skill, "status": status, "project": project, "stage": stage, "detail": str(detail)[:400]}
    C.append(LOG, row)
    return row


def _run(skill, args, project=None, stage=None):
    spec = REGISTRY[skill]
    tool = SKILLS_DIR / spec["tool"]
    if not tool.exists():
        log(skill, "skipped", project, stage, f"tool not found: {tool}")
        return None
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}  # the tools read files with the default codec
    r = subprocess.run([sys.executable, str(tool), *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, timeout=120)
    out = r.stdout.strip()
    try:
        data = json.loads(out)
    except ValueError:
        log(skill, "failed", project, stage, (r.stderr or out)[-300:])
        return None
    log(skill, "executed", project, stage, f"{len(out)} bytes of json")
    return data


def _tmp(lines_):
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    f.write("\n".join(lines_) + "\n")
    f.close()
    return f.name


def hookscore(hooks, project=None):
    """Score hook lines with yt-script/hookscore.py. Returns them ranked, best first."""
    path = _tmp(hooks)
    try:
        data = _run("yt-script", ["--json", path], project, "script") or []
    finally:
        os.unlink(path)
    return sorted(data, key=lambda h: -h["verdict"])


def titles(cands, thumb=None, project=None):
    """Lint titles with yt-package/title.py (with the thumbnail words when given). Returns ranked results."""
    res = []
    for t in cands:
        args = ["--json", "--title", t] + (["--thumb", thumb] if thumb else [])
        d = _run("yt-package", args, project, "seo")
        if d:
            res.append(d[0])
    return sorted(res, key=lambda r: -r["score"])


def swipe(collected_json, minimum=2.0, project=None):
    return _run("yt-viral", [collected_json, "--min", minimum, "--json"], project, "research")


def chapters(transcript, target=8, project=None):
    return _run("yt-chapters", [transcript, "--target", target, "--json"], project, "seo")


def deadair(transcript, floor=0.35, project=None):
    return _run("yt-edit", [transcript, "--floor", floor, "--json"], project, "production")


def retention(csv_file, duration=None, transcript=None, project=None):
    args = [csv_file, "--json"] + (["--duration", duration] if duration else []) + (["--transcript", transcript] if transcript else [])
    return _run("yt-retention", args, project, "analytics")


def runs(project=None):
    return [r for r in C.lines(LOG) if project is None or r.get("project") == project]
