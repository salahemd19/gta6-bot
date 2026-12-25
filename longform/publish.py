"""Long-form publishing preparation and the (gated) upload.

prepare(pid) builds db/longform/projects/<id>/package.json: title + alternatives (linted by yt-package/title.py),
description (yt-seo rules: the first two lines carry the search words), chapters (validated against YouTube's rules:
first at 00:00, at least three, each >= 10 s), tags (<= 15, disambiguation only), playlist, thumbnail, spoiler flag,
sources and credits, the three search queries it should win and whether title + first two lines contain them,
and the quota it would cost next to what the Shorts uploader needs.

upload() is separate from the Shorts uploader (bot/yt.py is written for 9:16 Shorts) and refuses unless:
  - the project status is APPROVED (set only by `studio approve`, a human command), and
  - the package passed its checks and the render passed QC, and
  - --i-am-the-owner is passed on the command line.
Videos go up PRIVATE with the thumbnail and playlist; the public time is set by the owner (or publishAt when the API
project is audited - until then Google locks API uploads private, see bot/yt.py). It was NOT run for the prototype.
"""
import os
import re

from . import common as C
from . import script as S
from . import skills


def chapters_ok(chs):
    problems = []
    if not chs or chs[0]["start_s"] != 0:
        problems.append("first chapter must start at 00:00")
    if len(chs) < 3:
        problems.append("YouTube needs at least three chapters")
    for a, b in zip(chs, chs[1:]):
        if b["start_s"] - a["start_s"] < 10:
            problems.append(f"chapter '{a['title']}' is shorter than 10 s")
    return problems


def query_test(title, first_two, queries):
    text = (title + " " + first_two).lower().replace("'s", "")
    out = []
    for q in queries:
        missing = [w for w in q.lower().split() if w not in text]
        out.append({"query": q, "covered": not missing, "missing": missing})
    return out


LABELS = {
    "en": {"labels": "Every claim in this video carries a label: CONFIRMED (Rockstar), TESTED (filmed by us), "
                     "COMMUNITY DISCOVERY (credited), UNVERIFIED.",
           "chapters": "Chapters", "protocol": "Test protocol", "method": "Method",
           "timestamps": "Timestamps in the official videos", "sources": "Sources and credits",
           "music": "Music: ", "music_todo": "[fill from the tracks used - YouTube Audio Library]",
           "own": "Game footage captured by VICECITY INTEL on PS5. ",
           "none": "No footage in this video was captured by us: every game shot is credited on screen. "},
    "fr": {"labels": "Chaque affirmation de cette vidéo porte une étiquette : CONFIRMÉ (Rockstar), TESTÉ (filmé par nous), "
                     "DÉCOUVERTE COMMUNAUTÉ (créditée), NON VÉRIFIÉ.",
           "chapters": "Chapitres", "protocol": "Protocole de test", "method": "Méthode",
           "timestamps": "Repères dans les vidéos officielles", "sources": "Sources et crédits",
           "music": "Musique : ", "music_todo": "[à compléter avec les pistes utilisées - YouTube Audio Library]",
           "own": "Images du jeu capturées par VICECITY INTEL sur PS5. ",
           "none": "Aucune image de cette vidéo n'a été capturée par nous : chaque plan du jeu est crédité à l'écran. "},
}


def description(meta, chs, s):
    L = LABELS.get(s.get("language", "en"), LABELS["en"])
    first_two = meta["description_lead"]
    lines = [*first_two, ""]
    lines += [meta.get("labels_line") or L["labels"], ""]  # its own line when the video shows no labels on screen
    lines += [L["chapters"]] + [f"{S.mmss(c['start_s'])} {c['title']}" for c in chs] + [""]
    tested = any(c["label"] == "TESTED" for c in s["claims"])
    lines += [L["protocol"] if tested else L["method"], s["protocol"], ""]
    if meta.get("timestamps"):
        lines += [L["timestamps"]] + [f"- {t}" for t in meta["timestamps"]] + [""]
    lines += [L["sources"]]
    for c in ([] if meta.get("clips_only") else s["claims"]):  # clips_only: the credited clips are the sources
        for src in c["sources"]:
            lines.append(f"- {c['id']}: {src}")
    seen = set()
    for bt in s["beats"]:  # every third-party clip used is credited by name and link (one line per source video)
        for ref in bt.get("library", []):
            from . import footage as FT  # noqa: PLC0415
            e = FT.load()["clips"].get(ref["id"])
            if e and e["url"] not in seen:
                seen.add(e["url"])
                lines.append(f"- Clip: {e['attribution']} - {e['url']}")
    for extra in meta.get("credits", []):
        lines.append(f"- {extra}")
    own = (C.folder(s["id"]) / "footage").exists() and any((C.folder(s["id"]) / "footage").glob("beat_*"))
    lines += ["", L["music"] + (meta.get("music_credit") or L["music_todo"]),
              (L["own"] if own else L["none"])
              + "Grand Theft Auto VI (c) Rockstar Games.",
              "", " ".join(meta["hashtags"][:3])]
    return "\n".join(lines)


def prepare(pid, meta, chs=None):
    """meta: titles, chosen, description_lead (2 lines), queries (3), tags, hashtags, playlist, thumbnail, credits."""
    s = S.load(pid)
    pub = C.cfg()["publishing"]
    chs = chs or S.chapters_estimate(s)
    lint = skills.titles(meta["titles"], meta.get("thumb_words"), pid)
    chosen = meta["chosen"]
    desc = description(meta, chs, s)
    qt = query_test(chosen, " ".join(meta["description_lead"]), meta["queries"])
    report = S.validate(s)
    problems = chapters_ok(chs)
    if len(meta["tags"]) > 15:
        problems.append(f"{len(meta['tags'])} tags: fifteen is plenty (yt-seo)")
    if len(chosen) > 100 or len(desc) > 5000:
        problems.append("title over 100 or description over 5000 characters (YouTube limits)")
    if any(not q["covered"] for q in qt):
        problems.append("query test: the title + first two lines miss words of a target query")
    if s.get("spoilers", "").lower().startswith("heavy") and "spoiler" not in chosen.lower():
        problems.append("spoiler-heavy video must say SPOILERS in the title")
    quota = pub["quota_units"]["videos.insert"] + pub["quota_units"]["thumbnails.set"] + pub["quota_units"]["playlistItems.insert"]
    pkg = {"id": pid, "at": C.now(), "title": chosen, "title_options": lint, "description": desc,
           "chapters": [{"time": S.mmss(c["start_s"]), **c} for c in chs], "chapters_source": meta.get("chapters_source", "planned beat lengths"),
           "tags": meta["tags"], "playlist": meta.get("playlist") or pub["default_playlists"][s["pillar"]],
           "thumbnail": meta.get("thumbnail"), "category_id": pub["category_id"], "privacy_on_upload": pub["privacy_on_upload"],
           "made_for_kids": False, "spoilers": s.get("spoilers"), "queries": qt,
           "quota": {"units": quota, "daily_assumed": pub["daily_quota_assumed"], "shorts_reserved": pub["shorts_reserved_units"],
                     "fits_after_shorts": quota <= pub["daily_quota_assumed"] - pub["shorts_reserved_units"]},
           "script_ready": report["ready_for_approval"], "open_results": len(report["open_results"]),
           "problems": problems, "package_ok": not problems}
    C.save(C.folder(pid) / "package.json", pkg)
    return pkg


def _local_credentials():
    """On the owner's computer the channel authorisation sits in ../yt_token.json, not in environment variables
    (those exist only on GitHub). Load it into this process only; nothing is printed or written."""
    if os.environ.get("YT_CLIENT_ID"):
        return
    import json  # noqa: PLC0415
    token = C.ROOT.parent / "yt_token.json"
    if not token.exists():
        return
    d = json.loads(token.read_text(encoding="utf-8"))
    for env, key in (("YT_CLIENT_ID", "client_id"), ("YT_CLIENT_SECRET", "client_secret"),
                     ("YT_REFRESH_TOKEN", "refresh_token")):
        if d.get(key):
            os.environ.setdefault(env, d[key])


def upload(pid, video, i_am_the_owner=False, replace=False, publish_at=None):
    """Gated upload, private. publish_at (UTC, ISO): the owner approved this moment too, YouTube makes it public then."""
    p = C.project(pid)
    pkg = C.read(C.folder(pid) / "package.json")
    qc = C.read(C.folder(pid) / "r" / "qc.json", {})
    blockers = []
    if p["status"] != "APPROVED" and not (replace and p["status"] == "SCHEDULED" and p.get("youtube_id")):
        blockers.append(f"status is {p['status']}, not APPROVED (run `studio approve {pid}` yourself after watching the render)")
    if not i_am_the_owner:
        blockers.append("pass --i-am-the-owner: uploads are never automatic")
    if not pkg or not pkg.get("package_ok") or not pkg.get("script_ready"):
        blockers.append("package not ready (open [RESULT] slots or failed checks)")
    if not qc.get("pass") or qc.get("animatic"):
        blockers.append("render has not passed QC as a final (animatics are never uploadable)")
    if qc.get("draft_voice"):
        blockers.append("narration uses a draft voice (piper/sapi): re-render with a human voice or your own recording")
    if blockers:
        return {"uploaded": False, "blockers": blockers}
    import requests  # noqa: PLC0415
    import sys
    sys.path.insert(0, str(C.ROOT / "bot"))
    import yt  # noqa: PLC0415  (token helper only; the Shorts upload function is not used)
    _local_credentials()
    token = yt.access_token()
    meta = {"snippet": {"title": pkg["title"], "description": pkg["description"], "tags": pkg["tags"],
                        "categoryId": pkg["category_id"], "defaultLanguage": C.language(pid),
                        "defaultAudioLanguage": C.language(pid)},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False, **({"publishAt": publish_at} if publish_at else {})}}
    size = os.path.getsize(video)
    init = requests.post(yt.UPLOAD_URL + "?uploadType=resumable&part=snippet,status", json=meta, timeout=60, headers={
        "Authorization": f"Bearer {token}", "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    init.raise_for_status()
    with open(video, "rb") as f:
        up = requests.put(init.headers["Location"], data=f, headers={"Content-Type": "video/mp4"}, timeout=3600)
    up.raise_for_status()
    vid = up.json()["id"]
    if replace and p.get("youtube_id"):  # a fixed re-render of an approved video; the owner deletes the old one in Studio
        C.upsert({"id": pid, "replaced_youtube_ids": p.get("replaced_youtube_ids", []) + [p["youtube_id"]]})
    C.upsert({"id": pid, "youtube_id": vid})  # saved first: a later failure must not lead to a second upload
    C.move(pid, "SCHEDULED", f"uploaded PRIVATE; public at {publish_at}" if publish_at else "uploaded PRIVATE; owner sets the public time in Studio")
    thumb = None
    if pkg.get("thumbnail"):
        with open(C.ROOT / pkg["thumbnail"], "rb") as f:
            r = requests.post(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}", data=f,
                              timeout=120, headers={"Authorization": f"Bearer {token}", "Content-Type": "image/png"})
        thumb = "set" if r.ok else f"not set ({r.status_code}): upload {pkg['thumbnail']} in Studio"
    return {"uploaded": True, "video_id": vid, "privacy": "private", "thumbnail": thumb}


MAX_SOUND_PCT = 25  # owner raised it from 15% on 10 Dec 2026


def record_sound(pid, track, volume_pct, platform="youtube"):
    """Owner rule: every post gets a sound from the platform's own library at <= 15% volume before it goes public.
    Records which track was added (in Studio / the TikTok app); make_public refuses without it."""
    if not track or volume_pct is None or not 0 < float(volume_pct) <= MAX_SOUND_PCT:
        return {"recorded": False, "why": f"need a track name and a volume between 1 and {MAX_SOUND_PCT}%"}
    f = C.folder(pid) / "platform_sound.json"
    d = C.read(f, {}) or {}
    d[platform] = {"track": track, "volume_pct": float(volume_pct), "at": C.now()}
    C.save(f, d)
    return {"recorded": True, **d[platform]}


def sound_ok(pid, platform="youtube"):
    s = (C.read(C.folder(pid) / "platform_sound.json", {}) or {}).get(platform)
    return bool(s and s.get("track") and 0 < s.get("volume_pct", 0) <= MAX_SOUND_PCT)


def make_public(pid, i_am_the_owner=False):
    """Owner-only: switch the uploaded video to public and read the status back. Google keeps API uploads from an
    unaudited project locked private; that refusal is reported, never worked around."""
    import requests  # noqa: PLC0415
    import sys
    p = C.project(pid)
    if not i_am_the_owner:
        return {"public": False, "why": "pass --i-am-the-owner"}
    if p["status"] not in ("SCHEDULED", "APPROVED") or not p.get("youtube_id"):
        return {"public": False, "why": f"status {p['status']}, youtube_id {p.get('youtube_id')}"}
    if not sound_ok(pid):
        return {"public": False, "why": "no platform sound recorded: add a YouTube library track at <= 15% in Studio, "
                                        "then `studio sound <id> --track NAME --volume N`"}
    sys.path.insert(0, str(C.ROOT / "bot"))
    import yt  # noqa: PLC0415
    _local_credentials()
    h = {"Authorization": f"Bearer {yt.access_token()}"}
    vid = p["youtube_id"]
    r = requests.put("https://www.googleapis.com/youtube/v3/videos?part=status", headers=h, timeout=60,
                     json={"id": vid, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}})
    back = requests.get(f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}", headers=h, timeout=60).json()
    st = (back.get("items") or [{}])[0].get("status", {})
    ok = st.get("privacyStatus") == "public"
    if ok:
        C.move(pid, "PUBLISHED", f"made public by the owner's order ({vid})")
    return {"public": ok, "update_http": r.status_code, "update_error": None if r.ok else r.text[:400], "status": st}


def set_thumbnail(pid):
    """Replace the thumbnail of an already uploaded video with the package's current one (privacy unchanged)."""
    import requests  # noqa: PLC0415
    import sys
    p = C.project(pid)
    pkg = C.read(C.folder(pid) / "package.json")
    if not p.get("youtube_id") or not pkg.get("thumbnail"):
        return {"set": False, "why": "no youtube_id or no thumbnail"}
    sys.path.insert(0, str(C.ROOT / "bot"))
    import yt  # noqa: PLC0415
    _local_credentials()
    with open(C.ROOT / pkg["thumbnail"], "rb") as f:
        r = requests.post(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={p['youtube_id']}",
                          data=f, timeout=120,
                          headers={"Authorization": f"Bearer {yt.access_token()}", "Content-Type": "image/png"})
    return {"set": r.ok, "status": r.status_code, "thumbnail": pkg["thumbnail"]}


def confirm(pid):
    """Publication confirmation: reads the video's status through the existing read helper (no write)."""
    p = C.project(pid)
    if not p.get("youtube_id"):
        return {"confirmed": False, "why": "no youtube_id yet"}
    import sys
    sys.path.insert(0, str(C.ROOT / "cloud"))
    import analytics as A  # noqa: PLC0415  read-only helper from the Short-Form side
    d = A.youtube_get("videos", part="status,snippet", id=p["youtube_id"])
    items = d.get("items", [])
    public = bool(items) and items[0]["status"]["privacyStatus"] == "public"
    if public and p["status"] == "SCHEDULED":
        C.move(pid, "PUBLISHED", "confirmed public through the Data API")
    return {"confirmed": public, "status": items[0]["status"] if items else None,
            "platform_sound": "ok" if sound_ok(pid) else "MISSING - owner rule broken, add it in Studio now"}


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
