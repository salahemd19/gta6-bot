"""Selective link between the two studios. Neither depends on the other.

Long-form -> Short-form: suggestions only. A long-form project can propose 3-5 Shorts (yt-shorts picks, hooks scored
by hookscore). They are written to db/longform/shorts_suggestions.json, never to queue/manifest.json: the Short-Form
Studio (its reviewer, approval label and slots) decides whether any of them is made.

Short-form -> Long-form: the related-video link and a pinned-comment line are proposed per Short; YouTube's
"related video" field is set by hand in Studio (the Data API does not expose it).

Shared resources, read-only: research (db/longform/research is readable by the Shorts side, and long-form reads
db/topics.json, db/reviews.json), footage metadata (db/clips.json), the music library, and the analytics token.
"""
from . import common as C
from . import script as S
from . import skills

OUT = C.DB / "shorts_suggestions.json"


def suggest(pid, picks):
    """picks: [{beat, hook, on_screen, loop, vertical_note}] chosen with yt-shorts from the long-form transcript."""
    render = C.read(C.folder(pid) / "r" / "render.json", {})
    tl = {t["beat"]: t for t in render.get("timeline", [])}
    scored = {h["hook"]: h for h in skills.hookscore([p["hook"] for p in picks], project=pid)}
    s = S.load(pid)
    beats = {b["id"]: b for b in s["beats"]}
    out = []
    for p in picks:
        b, t = beats[p["beat"]], tl.get(p["beat"], {})
        h = scored.get(p["hook"], {})
        out.append({**p, "from_project": pid, "chapter": b["chapter"], "claims": b.get("claims", []),
                    "animatic_span": [t.get("start"), round(t.get("start", 0) + t.get("dur", 0), 2)] if t else None,
                    "hook_score": h.get("verdict"), "hook_band": h.get("band"), "hook_formula": h.get("formula"),
                    "needs_result": bool(S.RESULT.search(b["narration"])),
                    "link_to_long_form": "set this Short's Related video to the long-form video in Studio",
                    "pinned_comment": f"Full test, all 7 claims: {s['working_title']} (link)",
                    "status": "SUGGESTED - for the Short-Form Studio to accept or ignore"})
    data = C.read(OUT, {"_note": "Suggestions only. Not part of queue/manifest.json.", "suggestions": []})
    data["suggestions"] = [x for x in data["suggestions"] if x["from_project"] != pid] + out
    C.save(OUT, data)
    return out
