"""Research and competitor intelligence for long-form.

Inputs (all files, so a cloud agent, a scheduled task or a person can feed them):
  db/longform/research/landscape_*.json      facts with status + sources, and topic saturation evidence
  db/longform/research/competitors_*.json    public video listings -> yt-viral swipe.py outliers
Read-only from the Short-Form side (never written): db/topics.json, db/competitors.json, db/reviews.json, db/clips.json.

What it answers for each idea: is the topic current, how saturated is it, what can we verify, what is new.
It does not scrape logged-in pages and does not copy anyone's script or footage.
"""
import glob
import re

from . import common as C
from . import skills

RESEARCH = C.DB / "research"
SHORT_READONLY = {"topics": C.ROOT / "db" / "topics.json", "competitors": C.ROOT / "db" / "competitors.json",
                  "reviews": C.ROOT / "db" / "reviews.json", "clips": C.ROOT / "db" / "clips.json"}
LEVEL = {"OPEN": 1.0, "CROWDED": 0.5, "SATURATED": 0.15}


def landscapes():
    return [C.read(f) for f in sorted(glob.glob(str(RESEARCH / "landscape_*.json")))]


def latest():
    ls = landscapes()
    return ls[-1] if ls else {"facts": [], "saturation": []}


def saturation(topic_words, topic=None):
    """Saturation entry for an idea: the explicit topic name when given, else the entry sharing at least TWO keywords
    (one shared word such as "npc" is too weak a link to mark an idea saturated)."""
    entries = latest().get("saturation", [])
    if topic:
        return next((s for s in entries if s["topic"] == topic), None)
    words = {w.lower() for w in topic_words}
    best, hits = None, 1
    for s in entries:
        h = len(words & set(re.findall(r"[a-z0-9]+", s["topic"].lower())))
        if h > hits:
            best, hits = s, h
    return best


def facts(status=None):
    return [f for f in latest().get("facts", []) if status is None or f["status"] == status]


def competitor_outliers(minimum=2.0):
    files = sorted(glob.glob(str(RESEARCH / "competitors_*.json")))
    if not files:
        return None
    return skills.swipe(files[-1], minimum)


def shared_short_form():
    """What the Short-Form side already knows (read-only). Counts only, so the dashboard can show reuse."""
    out = {}
    for k, p in SHORT_READONLY.items():
        d = C.read(p)
        if d is None:
            out[k] = None
        elif isinstance(d, dict):
            inner = d.get("items") or d.get("clips") or d.get("snapshots") or d.get("topics") or d
            out[k] = len(inner) if hasattr(inner, "__len__") else 1
        else:
            out[k] = len(d)
    return out
