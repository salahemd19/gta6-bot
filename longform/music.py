"""Long-form music recommendations, per section of the script.

Reads the Short-Form music library read-only (music/library.json) and keeps its OWN usage log
(db/longform/music_log.json), so long-form picks never change what the Shorts recommender does.

Licensing rule: only tracks whose `platforms.youtube` is APPROVED are recommended (the YouTube Audio Library tracks
"ytal-*" and the channel's own originals). The viral chart database (db/songs.json, the Short-Form trend tracker)
is commercial chart music: it is shown only as a mood reference, flagged DO NOT USE in long-form, because a
10-minute monetised video with a chart song gets claimed. Nothing is downloaded or embedded: the owner adds the
chosen track in YouTube Studio's audio library or in the editor.
"""
import os
from pathlib import Path

from . import common as C

LIB = C.ROOT / "music" / "library.json"
SONGS = Path(os.environ.get("LONGFORM_SONGS_DB", C.ROOT / "db" / "songs.json"))
LOG = C.DB / "music_log.json"

# script music cue -> library categories, energy, and the brief to search YouTube's Audio Library with
CUES = {
    "tension-low": (["suspense", "night"], "low", "dark ambient, slow pulse, no drums for the first 20 s"),
    "swamp-pulse": (["suspense", "leonida", "night"], "medium", "humid synth pulse, sparse percussion, 80-95 bpm"),
    "curious-pluck": (["leonida", "tips", "funny"], "medium", "light plucked synth or marimba, playful but not comic"),
    "tension-rise": (["suspense", "epic", "cinematic"], "high", "rising strings or synth swell, builds for 60-90 s"),
    "mystery-drone": (["night", "suspense", "secrets"], "low", "low drone with distant texture; leave gaps of silence"),
    "resolve": (["cinematic", "epic", "secrets"], "medium", "warm synthwave resolve, steady tempo for a scoreboard"),
    "chase": (["chaos", "racing", "challenges"], "high", "driving phonk or trap, 140+ bpm"),
}


def library():
    return C.read(LIB, {"tracks": []})["tracks"]


def recommend_section(cue, seconds, used=(), n=3):
    cats, energy, brief = CUES.get(cue, (["cinematic"], "medium", "neutral cinematic bed"))
    picks = []
    for t in library():
        if t.get("kind") == "sfx" or t["platforms"].get("youtube") != "APPROVED":
            continue
        s = 2 * len(set(cats) & set(t["categories"])) + (1 if t["energy"] == energy else 0)
        if t.get("duration") and t["duration"] < seconds:
            s -= 1  # would need a loop or a second track
        if t["id"] in used:
            s -= 2  # vary the beds across a long video
        if s > 0:
            picks.append((s, t))
    picks.sort(key=lambda x: -x[0])
    return {"cue": cue, "seconds": seconds, "energy": energy, "audio_library_brief": brief,
            "tracks": [{"id": t["id"], "title": t["title"], "artist": t["artist"], "mood": t["mood"], "energy": t["energy"],
                        "duration": t.get("duration"), "licence": t.get("licence_evidence", "")[:120],
                        "loop_needed": bool(t.get("duration") and t["duration"] < seconds)} for _, t in picks[:n]]}


def chart_reference(n=5):
    """Trending songs from the Short-Form tracker, if present on this machine. Mood reference only."""
    d = C.read(SONGS)
    if not d:
        return {"available": False, "note": "db/songs.json not present on this branch (it lives in the Short-Form dev checkout)"}
    items = list(d.values()) if isinstance(d, dict) else d
    top = [x for x in items if isinstance(x, dict) and x.get("title")][:n]
    return {"available": True, "count": len(items), "use_in_long_form": "DO NOT USE - commercial chart music, Content ID claims",
            "examples": [f"{x['title']} - {x.get('artist', '')}" for x in top]}


def plan(s):
    """Section-by-section plan for a script: merges consecutive beats that share a cue."""
    sections, used = [], []
    for b in s["beats"]:
        if sections and sections[-1]["cue"] == b.get("music"):
            sections[-1]["beats"].append(b["id"])
            sections[-1]["seconds"] += b.get("est_s", 0)
        else:
            sections.append({"cue": b.get("music"), "beats": [b["id"]], "seconds": b.get("est_s", 0)})
    out = []
    for sec in sections:
        r = recommend_section(sec["cue"], sec["seconds"], used)
        if r["tracks"]:
            used.append(r["tracks"][0]["id"])
        out.append({**r, "beats": sec["beats"]})
    return {"sections": out, "mix": {"voice_lufs_target": C.cfg()["render"]["loudness_i"],
                                     "music_under_voice_db": C.cfg()["render"]["music_db_under_voice"]},
            "chart_reference": chart_reference()}


def log_use(pid, track_ids):
    log = C.read(LOG, [])
    log.append({"at": C.now(), "project": pid, "tracks": list(track_ids)})
    C.save(LOG, log)
