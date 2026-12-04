"""Idea scoring out of 100 and the prioritised backlog (db/longform/ideas.json).

Each idea carries 0-10 ratings with a one-line reason per criterion, written by the researcher (Claude or the owner)
from the evidence in db/longform/research. Saturation is not rated by hand when the research has evidence for it:
the landscape's level (OPEN / CROWDED / SATURATED) overrides it, so a popular-but-covered idea cannot score high.

Hard rejects (outdated, pre-launch speculation, unsupported, misleading, repost) send an idea to REJECTED whatever
its score. High search volume alone does not make an idea good: novelty, value and evidence carry 35 of 100.
"""
from . import common as C
from . import research

IDEAS = C.DB / "ideas.json"
CRITERIA = ["audience_interest", "novelty", "search_demand", "saturation_inverse", "entertainment", "visual",
            "genuine_value", "evidence", "production_ease"]


def score(idea):
    conf = C.cfg()["scoring"]
    w = conf["weights"]
    r = dict(idea["ratings"])
    sat = research.saturation(idea.get("topic_words", []), idea.get("saturation_topic"))
    if sat:
        r["saturation_inverse"] = {"value": round(10 * research.LEVEL[sat["level"]], 1),
                                   "why": f"research says {sat['level']}: {sat['evidence'][:120]}"}
    missing = [c for c in CRITERIA if c not in r]
    if missing:
        raise ValueError(f"{idea['id']}: missing ratings {missing}")
    total = sum(w[c] * float(r[c]["value"]) / 10 for c in CRITERIA)
    rejects = [x for x in idea.get("flags", []) if x in conf["hard_rejects"]]
    verdict = "REJECT" if rejects or total < conf["reject_below"] else ("PRIORITY" if total >= 75 else "BACKLOG")
    return {**idea, "ratings": r, "score": round(total, 1), "verdict": verdict, "reject_reasons": rejects,
            "saturation": sat["level"] if sat else "NO EVIDENCE"}


def backlog():
    ideas = C.read(IDEAS, {"ideas": []})["ideas"]
    scored = [score(i) for i in ideas]
    return sorted(scored, key=lambda i: (i["verdict"] == "REJECT", -i["score"]))


def save_scored():
    b = backlog()
    C.save(C.DB / "backlog.json", {"at": C.now(), "ideas": b})
    return b
