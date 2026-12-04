"""Script engine: one script.json per project -> validation, runtime, readable script, narration text.

script.json holds hooks (scored by yt-script/hookscore.py), claims (each with a label, sources and a test protocol)
and beats (narration, on-screen direction, overlay text, music cue, the claims it uses).

Rules enforced here, because a script is where invented facts get in:
  - every claim has one of the five labels and at least one source;
  - a claim may only be labelled TESTED when its `result` is filled from our own capture;
  - narration containing an unfilled [RESULT ...] slot keeps the project at FOOTAGE_NEEDED: it cannot be approved;
  - words the voice profile bans are reported;
  - runtime is estimated at the configured words per minute and checked against the chosen duration band.
"""
import re

from . import common as C
from . import skills

RESULT = re.compile(r"\[RESULT[^\]]*\]")
BANNED = ["insane", "crazy", "you won't believe", "mind-blowing", "smash that like", "let's dive in",
          "without further ado", "in this video i will"]


def path(pid):
    return C.folder(pid) / "script.json"


def load(pid):
    s = C.read(path(pid))
    if s is None:
        raise FileNotFoundError(path(pid))
    return s


def words(text):
    return len(re.findall(r"[A-Za-z0-9'][A-Za-z0-9'-]*", RESULT.sub("", text)))


def runtime(s, wpm=None):
    wpm = wpm or C.cfg()["words_per_minute"]
    spoken = sum(words(b["narration"]) for b in s["beats"])
    return {"words": spoken, "narration_s": round(spoken / wpm * 60), "planned_s": sum(b.get("est_s", 0) for b in s["beats"])}


def validate(s):
    conf = C.cfg()
    problems, open_results = [], []
    ids = {c["id"] for c in s["claims"]}
    for c in s["claims"]:
        if c["label"] not in conf["claim_labels"]:
            problems.append(f"{c['id']}: label {c['label']!r} is not one of {conf['claim_labels']}")
        if not c.get("sources"):
            problems.append(f"{c['id']}: no source")
        if c["label"] == "TESTED" and not c.get("result"):
            problems.append(f"{c['id']}: labelled TESTED without a filmed result")
    for b in s["beats"]:
        for cid in b.get("claims", []):
            if cid not in ids:
                problems.append(f"beat {b['id']}: unknown claim {cid}")
        for m in RESULT.findall(b["narration"]):
            open_results.append({"beat": b["id"], "slot": m[:60]})
        low = b["narration"].lower()
        for w in BANNED:
            if w in low:
                problems.append(f"beat {b['id']}: banned phrase {w!r} (voice profile)")
        if not b.get("on_screen"):
            problems.append(f"beat {b['id']}: no ON SCREEN direction")
    rt = runtime(s)
    lo, hi = conf["durations"][s.get("target_duration", "standard")]
    est = rt["planned_s"]
    if not lo * 0.85 <= est <= hi * 1.1:
        problems.append(f"planned {est}s outside the {s.get('target_duration')} band {lo}-{hi}s: change the band, never pad")
    if s.get("spoilers") is None:
        problems.append("spoiler status not declared")
    return {"ok": not problems, "problems": problems, "open_results": open_results, "runtime": rt,
            "ready_for_approval": not problems and not open_results}


def rescore_hooks(s, pid=None):
    """Re-run yt-script/hookscore.py on the script's hooks and store the scores."""
    ranked = skills.hookscore([h["text"] for h in s["hooks"]], project=pid)
    by_text = {r["hook"]: r for r in ranked}
    for h in s["hooks"]:
        r = by_text.get(h["text"])
        if r:
            h.update(score=r["verdict"], band=r["band"], formula=r["formula"], panel=r["properties"])
    return s


def chapters_estimate(s):
    """Chapter list from planned beat lengths (before the edit). Final chapters come from the real transcript
    through yt-chapters (render step)."""
    out, t, seen = [], 0, set()
    for b in s["beats"]:
        if b["chapter"] not in seen:
            seen.add(b["chapter"])
            out.append({"start_s": t, "title": b["chapter"]})
        t += b.get("est_s", 0)
    return out


def mmss(sec):
    sec = int(round(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


def narration_text(s, fill_results=False):
    """Plain narration for TTS. Unfilled [RESULT] slots become a spoken placeholder only when asked (animatic)."""
    out = []
    for b in s["beats"]:
        t = b["narration"]
        t = RESULT.sub("Result pending: this test has not been filmed yet." if fill_results else "", t)
        out.append({"beat": b["id"], "text": re.sub(r"\s+", " ", t).strip()})
    return out


def markdown(s, report=None):
    report = report or validate(s)
    L = [f"# {s['working_title']}  ({s['id']})", "",
         f"Pillar {s['pillar']} - {C.cfg()['pillars'][s['pillar']]} | format: {s['format']} | band: {s['target_duration']} | spoilers: {s['spoilers']}",
         "", f"**Thesis.** {s['thesis']}", "", f"**Protocol.** {s['protocol']}", "", "## Hooks (yt-script / hookscore.py)", ""]
    for h in s["hooks"]:
        mark = " <- chosen" if h["id"] == s.get("chosen_hook") else ""
        L.append(f"- **{h['id']}** [{h['score']} {h['band']}, {h['formula']}]{mark}: {h['text']}")
    L += ["", "## Claims", "", "| id | claim | label | protocol | result |", "|---|---|---|---|---|"]
    for c in s["claims"]:
        L.append(f"| {c['id']} | {c['text']} | **{c['label']}** | {c.get('protocol') or '-'} | {c.get('result') or 'NOT FILMED YET'} |")
    L += ["", "## Script", ""]
    t = 0
    for b in s["beats"]:
        L += [f"### {mmss(t)} - beat {b['id']} ({b['kind']}) - {b['chapter']}", "",
              f"[ON SCREEN: {b['on_screen']}]", f"[TEXT: {b.get('text', '')}]  [MUSIC: {b.get('music', '')}]", "",
              b["narration"], ""]
        t += b.get("est_s", 0)
    rt = report["runtime"]
    L += ["## Checks", "", f"- spoken words: {rt['words']} -> {mmss(rt['narration_s'])} of narration at {C.cfg()['words_per_minute']} wpm; planned cut {mmss(rt['planned_s'])}",
          f"- validation: {'OK' if report['ok'] else 'PROBLEMS'}"]
    L += [f"  - {p}" for p in report["problems"]]
    L += [f"- open [RESULT] slots: {len(report['open_results'])} (cannot be approved until filled from capture)"]
    return "\n".join(L) + "\n"
