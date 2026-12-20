"""Extra footage sources next to Kick: Twitch clips, YouTube Creative Commons videos, Reddit r/GTA6 posts.

  python cloud/sources.py discover [--only twitch|youtube|reddit]   add new clips to db/clips.json (same record shape as Kick)
  python cloud/sources.py grab CLIP_ID OUT.mp4                      download one clip's first 65 s

Rights per source (decided by the owner, 26 Nov policy: credit and remove on request):
  twitch   credited_third_party   (needs TWITCH_CLIENT_ID and TWITCH_CLIENT_SECRET; free developer app, no cost)
  youtube  licensed               only Creative Commons videos that pass a strict copyright screen (youtube_cc_safe): no music, no credit
                                  lines, no re-uploader channels, no Content ID partner content. Doubtful = dropped.
  reddit   unresolved             NOT publishable until the poster's permission is recorded (contentdb edit --rights permission_granted)
Every record keeps the real page URL; yt-dlp resolves the media when it is needed, so no expiring links are stored.
Only clips of 65 s or less are kept (the engine analyses the first 65 s of a clip).
"""
import argparse
import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import contentdb  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
MAX_S = 65
FR_STREAMERS = 40  # French GTA 6 streamers asked for their own clips each run
# what we hunt for on the quieter pillars (Kick's most-viewed list is mostly chaos and driving)
QUERIES = {
    "MAP & SECRET DISCOVERIES": ["GTA 6 secret location", "GTA 6 hidden easter egg", "GTA 6 map secret"],
    "CHEATS, TIPS & MONEY": ["GTA 6 money glitch", "GTA 6 cheat code", "GTA 6 how to make money fast"],
    "LEONIDA LIFE & DETAILS": ["GTA 6 small details", "GTA 6 NPC detail", "GTA 6 wildlife alligator realistic"],
}
PILLAR_RE = {
    "MAP & SECRET DISCOVERIES": r"secret|easter|hidden|found|map|location|discover",
    "CHEATS, TIPS & MONEY": r"cheat|money|tip|glitch|trick|heist|robbery|how to",
    "LEONIDA LIFE & DETAILS": r"detail|npc|animal|alligator|wildlife|realistic|physics|weather",
}


def now():
    return dt.datetime.now(dt.timezone.utc)


def _record(db, cid, source, creator, title, url, thumb, views, duration, created, rights, **extra):
    if cid in db:
        db[cid]["views"] = views
        return 0
    if cid in contentdb.archived_ids():
        return 0
    db[cid] = {"id": cid, "source": source, "creator": creator, "title": title, "url": url, "media_url": url,
               "thumbnail": thumb, "views": views, "duration": duration, "created_at": created,
               "discovered_at": now().isoformat(timespec="seconds"), "status": "discovered",
               "authenticity": "unchecked", "rights": rights, "used_in": [], "duplicate_of": None, **extra}
    return 1


def _pillar(title, hint=None):
    for p, rx in PILLAR_RE.items():
        if re.search(rx, title, re.I):
            return p
    return hint


# ------------------------------------------------------------------------------------------------ Twitch
def discover_twitch(db, days=6, limit=600):  # engine expires clips after 7 days (contentdb.EXPIRE_DAYS)
    cid, sec = os.environ.get("TWITCH_CLIENT_ID", "").strip(), os.environ.get("TWITCH_CLIENT_SECRET", "").strip()
    if not (cid and sec):
        print("twitch: skipped (TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET not set)")
        return 0
    tr = requests.post("https://id.twitch.tv/oauth2/token", data={"client_id": cid, "client_secret": sec,
                       "grant_type": "client_credentials"}, timeout=20)
    if tr.status_code != 200:  # never print the secret; Twitch's own message says which part is wrong
        print(f"twitch: sign-in refused ({tr.status_code}): {tr.json().get('message', '?')} (id length {len(cid)}, secret length {len(sec)})")
        return 0
    tok = tr.json()["access_token"]
    h = {"Client-Id": cid, "Authorization": "Bearer " + tok}
    g = requests.get("https://api.twitch.tv/helix/games", headers=h, params={"name": "Grand Theft Auto VI"}, timeout=20).json().get("data")
    if not g:
        print("twitch: category 'Grand Theft Auto VI' not found")
        return 0
    new, seen, french = 0, 0, {}
    # Twitch returns a window's clips by views and stops after a few hundred, so ask day by day: otherwise the newest
    # (least viewed) clips never appear and everything we fetch is older than the engine's 7-day limit.
    for d in range(days):
        end = now() - dt.timedelta(days=d)
        start = end - dt.timedelta(days=1)
        cur = None
        for _ in range(3):
            p = {"game_id": g[0]["id"], "first": 100, "started_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "ended_at": end.strftime("%Y-%m-%dT%H:%M:%SZ")}
            if cur:
                p["after"] = cur
            r = requests.get("https://api.twitch.tv/helix/clips", headers=h, params=p, timeout=30).json()
            for c in r.get("data", []):
                seen += 1
                if c["duration"] > MAX_S:
                    continue
                new += _record(db, "tw-" + c["id"], "twitch", c["broadcaster_name"].lower(), c["title"], c["url"], c["thumbnail_url"],
                               c["view_count"], c["duration"], c["created_at"], "credited_third_party",
                               pillar=_pillar(c["title"]), pillar_method="keyword" if _pillar(c["title"]) else None,
                               language=c.get("language"))
                if c.get("language") == "fr":
                    french[c["broadcaster_id"]] = c["broadcaster_name"]
            cur = (r.get("pagination") or {}).get("cursor")
            if not cur or not r.get("data"):
                break
    # owner, 8 Dec: French channel again. The game-wide list is led by English streams, so also ask each French GTA 6
    # streamer (live now, or seen in the list above) for their own clips of the last days.
    live = requests.get("https://api.twitch.tv/helix/streams", headers=h, timeout=20,
                        params={"game_id": g[0]["id"], "language": "fr", "first": 50}).json().get("data", [])
    french.update({x["user_id"]: x["user_name"] for x in live})
    fr_new = 0
    for bid in list(french)[:FR_STREAMERS]:
        p = {"broadcaster_id": bid, "first": 50, "started_at": (now() - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")}
        for c in requests.get("https://api.twitch.tv/helix/clips", headers=h, params=p, timeout=30).json().get("data", []):
            if c["duration"] > MAX_S or c.get("game_id") != g[0]["id"]:
                continue
            fr_new += _record(db, "tw-" + c["id"], "twitch", c["broadcaster_name"].lower(), c["title"], c["url"], c["thumbnail_url"],
                              c["view_count"], c["duration"], c["created_at"], "credited_third_party",
                              pillar=_pillar(c["title"]), pillar_method="keyword" if _pillar(c["title"]) else None,
                              language=c.get("language") or "fr")
    print(f"twitch: {new} new clips ({seen} seen), {fr_new} more from {min(len(french), FR_STREAMERS)} French streamers")
    return new + fr_new


# ------------------------------------------------------------------------------------------------ YouTube Creative Commons
def _yt_token():
    import analytics
    import yt
    return yt.access_token() if os.environ.get("YT_REFRESH_TOKEN") else analytics.laptop_token()


def _iso_seconds(d):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    return int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0) if m else 10 ** 6


# Creative Commons on YouTube only says the uploader allows reuse; it does not prove the footage or its music is theirs.
# So a video is kept only when nothing hints at someone else's material. Doubtful ones are dropped, never "maybe".
RISKY_TEXT = re.compile(r"trailer|rockstar|leak|re-?upload|compilation|highlights?|clips? (from|of)|credit|\bvia\b|source:|stream|twitch|kick\.com|"
                        r"music|song|soundtrack|ost\b|lyrics|copyright|not mine|full credit|news|reaction|react|tiktok|reel", re.I)
RISKY_CHANNEL = re.compile(r"clips?|highlights?|news|leaks?|compilation|trailers?|reaction|tv\b|media|entertainment|network|records|music", re.I)


def youtube_cc_safe(v):
    """(ok, why not). Strict on purpose."""
    s, cd = v["snippet"], v["contentDetails"]
    if v["status"].get("license") != "creativeCommon":
        return False, "not Creative Commons"
    if cd.get("licensedContent"):
        return False, "licensed content (a rights holder or Content ID partner)"
    if (cd.get("contentRating") or {}):
        return False, "age rated"
    if RISKY_CHANNEL.search(s["channelTitle"]):
        return False, "channel looks like a re-uploader or media outlet"
    if RISKY_TEXT.search(s["title"] + " " + s.get("description", "")[:1500]):
        return False, "title or description mentions someone else's material, music or a credit line"
    if s.get("categoryId") not in ("20", "24", "22", "23", "1", "17"):  # gaming, entertainment, people, comedy, film, sports: not music (10)
        return False, "category"
    return True, ""


def discover_youtube(db, days=60):
    try:
        h = {"Authorization": "Bearer " + _yt_token()}
    except Exception as e:  # noqa: BLE001
        print("youtube cc: skipped (no YouTube authorisation here):", str(e)[:80])
        return 0
    since = (now() - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids, hint = {}, {}
    for pillar, qs in QUERIES.items():
        for q in qs:
            r = requests.get("https://www.googleapis.com/youtube/v3/search", headers=h, timeout=30, params={
                "part": "id", "q": q, "type": "video", "videoLicense": "creativeCommon", "videoDuration": "short",
                "order": "viewCount", "publishedAfter": since, "maxResults": 25})
            if r.status_code != 200:
                print("youtube cc search:", r.status_code, r.text[:120])
                continue
            for i in r.json().get("items", []):
                ids.setdefault(i["id"]["videoId"], pillar)
    new, vids, dropped = 0, list(ids), {}
    for k in range(0, len(vids), 50):
        r = requests.get("https://www.googleapis.com/youtube/v3/videos", headers=h, timeout=30, params={
            "part": "snippet,contentDetails,statistics,status", "id": ",".join(vids[k:k + 50])})
        for v in r.json().get("items", []):
            dur = _iso_seconds(v["contentDetails"]["duration"])
            ok, why = youtube_cc_safe(v)
            if dur > MAX_S or not ok:
                dropped[why or "too long"] = dropped.get(why or "too long", 0) + 1
                continue
            s = v["snippet"]
            new += _record(db, "yt-" + v["id"], "youtube", re.sub(r"\W+", "", s["channelTitle"]).lower() or "unknown", s["title"],
                           "https://www.youtube.com/watch?v=" + v["id"], (s.get("thumbnails", {}).get("high") or {}).get("url"),
                           int(v["statistics"].get("viewCount", 0)), dur, s["publishedAt"], "licensed",
                           licence="CC BY (YouTube Creative Commons, credit the channel " + s["channelTitle"] + ")",
                           channel_title=s["channelTitle"], pillar=ids[v["id"]], pillar_method="keyword")
    print(f"youtube cc: {new} new videos ({len(vids)} found, dropped: {dropped})")
    return new


# ------------------------------------------------------------------------------------------------ Reddit
def discover_reddit(db):
    new = 0
    for q in ["secret", "hidden", "easter egg", "cheat", "money", "detail", "npc", "glitch"]:
        try:
            r = requests.get("https://www.reddit.com/r/GTA6/search.json", headers=UA, timeout=25,
                             params={"q": q, "restrict_sr": 1, "sort": "top", "t": "month", "limit": 50})
            if r.status_code != 200:
                print("reddit:", r.status_code, "(Reddit often refuses cloud servers)")
                break
            for c in r.json()["data"]["children"]:
                d = c["data"]
                rv = (d.get("secure_media") or {}).get("reddit_video")
                if not rv or rv.get("duration", 999) > MAX_S:
                    continue
                new += _record(db, "rd-" + d["id"], "reddit", d["author"].lower(), d["title"], "https://www.reddit.com" + d["permalink"],
                               d.get("thumbnail") if str(d.get("thumbnail", "")).startswith("http") else None, d.get("score", 0),
                               rv["duration"], dt.datetime.fromtimestamp(d["created_utc"], dt.timezone.utc).isoformat(), "unresolved",
                               pillar=_pillar(d["title"]), pillar_method="keyword" if _pillar(d["title"]) else None)
        except Exception as e:  # noqa: BLE001
            print("reddit skipped:", str(e)[:80])
            break
    print(f"reddit: {new} new posts (not publishable until the poster's permission is recorded)")
    return new


SOURCES = {"twitch": discover_twitch, "youtube": discover_youtube, "reddit": discover_reddit}


def discover_all(db, only=None):
    """Called by the engine after Kick. One failing source never stops the others."""
    total = 0
    for name, fn in SOURCES.items():
        if only and name != only:
            continue
        try:
            total += fn(db)
        except Exception as e:  # noqa: BLE001
            print(f"{name}: failed - {type(e).__name__}: {str(e)[:100]}")
    return total


# ------------------------------------------------------------------------------------------------ download
def grab(rec, out):
    """Put the first 65 s of a clip at `out`. Kick: ffmpeg on the clip link. Others: yt-dlp on the page. Returns True on success."""
    out = Path(out)
    if rec.get("source", "kick") == "kick":
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", rec["media_url"], "-t", str(MAX_S), "-c", "copy", str(out)], timeout=240)
        return r.returncode == 0 and out.exists()
    tmp = out.with_suffix(".dl.mp4")
    r = subprocess.run(["yt-dlp", "--no-playlist", "-q", "-f", "bv*[height<=1080]+ba/b[height<=1080]/b", "--merge-output-format", "mp4",
                        "-o", str(tmp), rec["url"]], timeout=300)
    if r.returncode != 0 or not tmp.exists():
        return False
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-t", str(MAX_S), "-c", "copy", str(out)], timeout=240)
    tmp.unlink(missing_ok=True)
    return r.returncode == 0 and out.exists()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["discover", "grab"])
    ap.add_argument("a", nargs="?")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--only", choices=list(SOURCES))
    a = ap.parse_args()
    import engine
    db = engine.load_db()
    if a.cmd == "discover":
        n = discover_all(db, a.only)
        engine.save_db(db)
        print(f"{n} new clips, {len(db)} in database")
    else:
        print("ok" if grab(db[a.a], a.b) else "failed")


if __name__ == "__main__":
    main()
