"""Content safety before publishing (TikTok first). Two sources, both limited:
 - the reviewer's visual declaration (db/reviews.json, field "risk"), made from still frames;
 - words in the French descriptions and titles.
Sound is not analysed and nothing here predicts or guarantees what TikTok will recommend.

  python cloud/safety.py report                      level and reasons of every queued video
  python cloud/safety.py override <issue> "reason"   owner accepts a HIGH_RISK video for TikTok
  python cloud/safety.py restricted <issue> "evidence"   record a restriction TikTok itself showed
  python cloud/safety.py alternative <issue>         lower-risk reviewed clips that could replace the risky ones
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publisher as P  # noqa: E402

SAFE, REVIEW, HIGH, RESTRICTED = "SAFE", "REVIEW_REQUIRED", "HIGH_RISK", "RESTRICTED"
FLAGS = {"weapons": (HIGH, "arme visible"), "gunfire": (HIGH, "tirs"), "blood": (HIGH, "sang"),
         "violence_on_person": (HIGH, "violence contre une personne"), "sexual": (HIGH, "nudité ou contenu sexuel"),
         "explosion": (REVIEW, "explosion ou incendie"), "fight_or_crime": (REVIEW, "bagarre, vol ou police")}
WORDS = {
    # French, then English (the content language is English since 2 Dec 2026; old French text is still checked)
    "gunfire": r"fusill|\btir(?:e|es|ent|s)?\b|coups? de feu|mitraill"
               r"|shoot(?:ing|out|s)?\b|gunfire|gunshot|firefight|machine ?gun|opens? fire",
    "weapons": r"\barm[ée]e?s?\b|\bfusil|pistolet|\bflingue|mena[cç]"
               r"|\bguns?\b|\bpistols?\b|\brifles?\b|\bweapons?\b|\bknife|\bthreaten|\barmed\b",
    "blood": r"\bsang\b|sanglant|écran (?:vire au )?rouge|\bblood|bloody|red screen",
    "violence_on_person": r"coups? de (?:pied|poing)|(?:piéton|piétonne|joggeu|motard|pilote)\w*[^.]{0,60}(?:percut|projet|renvers|écras|au sol)"
                          r"|(?:percut|écras|renvers)\w*[^.]{0,40}(?:piéton|piétonne|joggeu|motard)"
                          r"|\b(?:kicks?|kicked|punch(?:es|ed)?|punching)\b"
                          r"|(?:pedestrian|jogger|cyclist|biker|motorcyclist|rider)\w*[^.]{0,60}(?:\bhit\b|run over|thrown|flung|knocked|crush|slam)"
                          r"|(?:\bhits?\b|run over|runs over|crush\w*|knocks?|slams?)\w*[^.]{0,40}(?:pedestrian|jogger|cyclist|biker|motorcyclist)",
    "sexual": r"\bnue?s?\b|nudit|strip|\bnude|naked",
    "explosion": r"explo|embrase|incendie|\bfeu\b|flamme|\bfire\b|\bburn|flames?\b|blaze",
    "fight_or_crime": r"bagarre|braqu|police|voleur|poursuite|\bfight|robber|\bheist|\bcops?\b|\bthief|\bchase|\bcrime",
}
UTC = dt.timezone.utc


def reviews():
    f = P.ROOT / "db" / "reviews.json"
    return json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else {}


def text_flags(text):
    t = str(text or "").lower()
    return {flag for flag, pattern in WORDS.items() if re.search(pattern, t)}


def clip(review):
    """(level, reasons) for one reviewed source clip. SAFE needs an explicit visual declaration."""
    review = review or {}
    declared = review.get("risk") if isinstance(review.get("risk"), dict) else None
    flags = {k for k, v in (declared or {}).items() if v is True and k in FLAGS}
    flags |= text_flags(" ".join([str(review.get(f"action_{c}", "")) for c in ("fr", "en")]
                                 + [str(h) for c in ("fr", "en") for h in review.get(f"hooks_{c}", [])]))
    reasons = [FLAGS[f][1] for f in FLAGS if f in flags]
    if any(FLAGS[f][0] == HIGH for f in flags):
        return HIGH, reasons
    if flags:
        return REVIEW, reasons
    if declared is None or not set(FLAGS) <= set(declared):
        return REVIEW, ["aucune évaluation visuelle des risques"]
    return SAFE, []


def assess(item, revs=None):
    """(level, reasons) for a whole video."""
    if (item.get("restricted") or {}).get("tiktok"):
        return RESTRICTED, [item["restricted"]["tiktok"]["evidence"]]
    revs = reviews() if revs is None else revs
    level, reasons = SAFE, []
    sources = item.get("sources") or []
    if not sources:
        level, reasons = REVIEW, ["clips sources non enregistrés"]
    for s in sources:
        one, why = clip(revs.get(s.get("content_id")))
        if one == HIGH or (one == REVIEW and level == SAFE):
            level = one
        reasons += [f"{s.get('creator', '?')} : {w}" for w in why]
    extra = text_flags(f"{item.get('title', '')} {item.get('hook', '')}")
    if any(FLAGS[f][0] == HIGH for f in extra):
        level = HIGH
        reasons += [f"titre : {FLAGS[f][1]}" for f in extra]
    elif extra and level == SAFE:
        level = REVIEW
        reasons += [f"titre : {FLAGS[f][1]}" for f in extra]
    return level, list(dict.fromkeys(reasons))


def blockers(item, platform):
    """Why TikTok must not receive this video. Other platforms are not blocked here."""
    if platform != "tiktok":
        return []
    level, reasons = assess(item)
    if level == RESTRICTED:
        return ["restriction signalée par TikTok"]
    if level == HIGH and not item.get("risk_override"):
        return [f"risque TikTok élevé ({'; '.join(reasons)[:160]})"]
    return []


def _edit(issue, change):
    items = P.load(P.MANIFEST, [])
    item = next((i for i in items if str(i.get("issue")) == str(issue)), None)
    if not item:
        raise SystemExit(f"unknown video {issue}")
    change(item)
    P.save(P.MANIFEST, items)
    return item


def override(issue, reason, by="owner"):
    def change(item):
        if assess(item)[0] == RESTRICTED:
            raise SystemExit("refused: TikTok restricted this video; it is not sent again")
        item["risk_override"] = {"by": by, "reason": reason, "at": dt.datetime.now(UTC).isoformat(timespec="seconds"),
                                 "accepted": assess(item)[1]}
    return _edit(issue, change)


def mark_restricted(issue, evidence, platform="tiktok"):
    return _edit(issue, lambda i: i.setdefault("restricted", {}).__setitem__(
        platform, {"evidence": evidence, "at": dt.datetime.now(UTC).isoformat(timespec="seconds")}))


def alternative(issue, count=3):
    import contentdb
    import factory
    item = next(i for i in P.load(P.MANIFEST, []) if str(i.get("issue")) == str(issue))
    db, revs, used = factory.index(contentdb.load()), reviews(), factory.used_sources()
    risky = [s["content_id"] for s in item.get("sources", []) if clip(revs.get(s["content_id"]))[0] == HIGH]
    options = [(clip(rv)[0] != SAFE, -rv.get("strength", 5), cid, clip(rv)[0], rv.get("action_en") or rv.get("action_fr", ""))
               for cid, rv in revs.items() if cid in db and rv.get("verdict") == "keep" and clip(rv)[0] != HIGH
               and not factory.blockers(db[cid], rv, used)]
    return {"replace": risky, "with": [{"id": o[2], "level": o[3], "what": o[4]} for o in sorted(options)[:count]]}


def main():
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else "report"), sys.argv[2:]
    if cmd == "override":
        override(args[0], args[1])
    elif cmd == "restricted":
        mark_restricted(args[0], args[1])
    elif cmd == "alternative":
        print(json.dumps(alternative(args[0]), ensure_ascii=False, indent=1))
    else:
        revs = reviews()
        for i in P.load(P.MANIFEST, []):
            if any(P.kind(i.get(p)) in ("ready", "review", "scheduled") for p in P.PLATFORMS) or i.get("restricted"):
                level, why = assess(i, revs)
                print(i.get("issue"), "TikTok:", str(i.get("tiktok"))[:10], "buffer" if i.get("tiktok_buffer_id") else "", level,
                      "|", "; ".join(why)[:170])


if __name__ == "__main__":
    main()
