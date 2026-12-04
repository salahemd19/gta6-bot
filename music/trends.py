"""VICECITY INTEL viral music tracker. Finds songs that are charting right now, ranks them, and recommends five for a video.
The songs are added BY HAND in TikTok's and YouTube's own music pickers; nothing is downloaded or embedded.

  python music/trends.py collect                 fetch every source, update db/songs.json, history, lists and the dashboard
  python music/trends.py recommend chaos [--platform tiktok]    5 songs for a pillar/category (or a video id: reads its category)
  python music/trends.py show LIST [--n 10]      print one of the 10 lists

Real data (never invented): Deezer charts (global + genres), Apple Music most-played (8 countries, with release dates),
Spotify daily streams and rank movement through kworb.net (global + 6 countries), YouTube most-popular music videos with view
counts (official API, needs the channel token), and our own chart history. Not available without a login or a paid API:
TikTok / Reels / Shorts per-sound use counts, BPM (Deezer returns 0 for almost every track). Those fields say "n/a".
Editorial picks (music/curated.py) carry no trend number and are labelled as such.
"""
import argparse
import datetime as dt
import json
import math
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
DB = ROOT / "db" / "songs.json"
HIST = ROOT / "db" / "song_history.jsonl"
LISTS = ROOT / "db" / "music_lists.json"
PAGE = ROOT / "docs" / "music.html"
UA = {"User-Agent": "Mozilla/5.0 (VICECITY INTEL music tracker)"}
TODAY = lambda: dt.datetime.now(dt.timezone.utc).date().isoformat()  # noqa: E731

DEEZER_GENRES = {0: "all", 132: "pop", 116: "rap/hip-hop", 113: "dance", 106: "electro", 152: "rock", 85: "alternative", 197: "latin"}
APPLE_COUNTRIES = ["us", "gb", "fr", "de", "br", "mx", "ca", "au"]
KWORB = {"global": "global", "us": "us", "gb": "gb", "br": "br", "fr": "fr", "de": "de", "mx": "mx"}
YT_REGIONS = ["US", "GB", "BR", "FR", "DE"]

# which video category each tag helps (tags come from chart genres, curated lists and title words)
TAGS_FOR = {
    "racing": {"electro", "dance", "phonk", "rock", "racing", "rap/hip-hop"},
    "mysteries": {"dark", "alternative", "electro", "cinematic"},
    "viral": {"pop", "rap/hip-hop", "funny", "dance", "latin"},
    "challenges": {"dark", "rock", "cinematic", "phonk", "rap/hip-hop"},
    "leonida": {"tropical", "latin", "nostalgic", "pop", "gaming", "electro"},
    "money": {"rap/hip-hop", "gaming", "pop", "phonk"},
}
CATEGORY_OF = {"RACING & VEHICLES": "racing", "MAP & SECRET DISCOVERIES": "mysteries", "VIRAL MOMENTS & CHAOS": "viral",
               "CHALLENGES & EXPERIMENTS": "challenges", "LEONIDA LIFE & DETAILS": "leonida", "CHEATS, TIPS & MONEY": "money",
               "racing": "racing", "mysteries": "mysteries", "chaos": "viral", "viral": "viral", "challenges": "challenges",
               "leonida": "leonida", "money": "money", "tips": "money", "map-secrets": "mysteries"}
WHY = {"racing": "energetic and bass-driven, keeps a cut-every-6-seconds pace",
       "mysteries": "atmospheric and tense, lets the reveal land",
       "viral": "catchy and recognisable, makes a moment feel bigger",
       "challenges": "builds tension toward the attempt",
       "leonida": "warm, retro or tropical, matches the Vice City mood",
       "money": "rhythmic and confident, suits a tip or a score"}
SEASONAL = re.compile(r"christmas|noël|navidad|santa|jingle|sleigh|snow|mistletoe|holiday|merry|winter wonderland", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)|\[.*?\]|feat\.?.*|ft\.?.*|with .*", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def key_of(title, artist):
    return norm(title) + "|" + norm(re.split(r"[,&]| feat| ft| x ", artist, 1)[0])


def get(url, **kw):
    for attempt in (1, 2):
        try:
            r = requests.get(url, headers=UA, timeout=25, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 2:
                raise


# ----------------------------------------------------------------------------------------------- sources
def src_deezer():
    out = []
    for gid, gname in DEEZER_GENRES.items():
        try:
            for t in get(f"https://api.deezer.com/chart/{gid}/tracks?limit=100").json().get("data", []):
                out.append({"title": t["title"], "artist": t["artist"]["name"], "src": f"deezer:{gname}", "rank": t["position"],
                            "region": "global", "link": t["link"], "genre": gname if gid else None, "seconds": t.get("duration"),
                            "cover": (t.get("album") or {}).get("cover_medium"), "metric": ("Deezer chart position", t["position"])})
        except Exception as e:  # one chart failing must not stop the others
            print("deezer", gname, "failed:", str(e)[:80])
    return out


def src_apple():
    out = []
    for c in APPLE_COUNTRIES:
        try:
            for i, t in enumerate(get(f"https://rss.applemarketingtools.com/api/v2/{c}/music/most-played/100/songs.json").json()["feed"]["results"], 1):
                out.append({"title": t["name"], "artist": t["artistName"], "src": f"apple:{c}", "rank": i, "region": c.upper(),
                            "link": t["url"], "year": int(t["releaseDate"][:4]) if t.get("releaseDate") else None,
                            "released": t.get("releaseDate"), "genre": next((g["name"].lower() for g in t.get("genres", []) if g["name"] != "Music"), None),
                            "cover": (t.get("artworkUrl100") or "").replace("100x100", "300x300"), "metric": ("Apple Music chart position", i)})
        except Exception as e:
            print("apple", c, "failed:", str(e)[:80])
    return out


def src_kworb():
    out = []
    for name, slug in KWORB.items():
        try:
            html = get(f"https://kworb.net/spotify/country/{slug}_daily.html").text
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S)[1:101]:
                tds = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
                m = re.findall(r">([^<]+)</a>", tds[2])
                if len(m) < 2:
                    continue
                move = tds[1].strip()
                streams = int(re.sub(r"\D", "", tds[6]) or 0)
                out.append({"title": m[1], "artist": m[0], "src": f"spotify:{name}", "rank": int(tds[0]), "region": name.upper(),
                            "move": move, "streams_daily": streams, "days_on_chart": int(re.sub(r"\D", "", tds[3]) or 0),
                            "streams_change": int(re.sub(r"[^\d-]", "", tds[7]) or 0),
                            "metric": ("Spotify daily streams", streams)})
        except Exception as e:
            print("kworb", name, "failed:", str(e)[:80])
    return out


def src_youtube():
    """Most popular music videos per region (official API, YouTube category 10). Uses the channel's OAuth token."""
    out = []
    try:
        sys.path.insert(0, str(ROOT / "cloud"))
        import analytics  # noqa: WPS433
        import os
        import yt
        token = yt.access_token() if os.environ.get("YT_REFRESH_TOKEN") else analytics.laptop_token()
        for rg in YT_REGIONS:
            r = requests.get("https://www.googleapis.com/youtube/v3/videos", headers={"Authorization": "Bearer " + token}, timeout=25,
                             params={"part": "snippet,statistics", "chart": "mostPopular", "videoCategoryId": "10", "regionCode": rg, "maxResults": 50})
            if r.status_code != 200:
                print("youtube", rg, r.status_code)
                continue
            for i, v in enumerate(r.json().get("items", []), 1):
                t = re.sub(r"\s*[\(\[].*?(official|video|audio|lyric|visuali[sz]er|mv).*?[\)\]]", "", v["snippet"]["title"], flags=re.I).strip()
                artist, _, title = t.partition(" - ")
                if not title:
                    artist, title = v["snippet"]["channelTitle"].replace(" - Topic", "").replace("VEVO", "").strip(), t
                out.append({"title": title.strip(), "artist": artist.strip(), "src": f"youtube:{rg}", "rank": i, "region": rg,
                            "link": "https://www.youtube.com/watch?v=" + v["id"], "views": int(v["statistics"].get("viewCount", 0)),
                            "metric": ("YouTube views", int(v["statistics"].get("viewCount", 0)))})
    except Exception as e:
        print("youtube skipped:", str(e)[:100])
    return out


def src_curated():
    """Look every editorial pick up on iTunes: keep it only when a real track with a similar title and artist exists."""
    try:
        from curated import CURATED
    except Exception:
        sys.path.insert(0, str(HERE))
        from curated import CURATED
    out, seen = [], {}
    for lst, picks in CURATED.items():
        for title, artist in picks:
            k = key_of(title, artist)
            if k not in seen:
                try:
                    res = get("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": f"{artist} {title}", "entity": "song", "limit": 5})).json()["results"]
                except Exception:
                    res = []
                hit = next((x for x in res if norm(x["trackName"])[:14] == norm(title)[:14] and norm(artist)[:5] in norm(x["artistName"])), None)
                seen[k] = hit
            hit = seen[k]
            if not hit:
                continue
            out.append({"title": hit["trackName"], "artist": hit["artistName"], "src": f"editorial:{lst}", "rank": None, "region": "n/a",
                        "link": hit.get("trackViewUrl"), "year": int(hit["releaseDate"][:4]) if hit.get("releaseDate") else None, "released": (hit.get("releaseDate") or "")[:10] or None,
                        "genre": (hit.get("primaryGenreName") or "").lower() or None, "seconds": int((hit.get("trackTimeMillis") or 0) / 1000) or None,
                        "cover": (hit.get("artworkUrl100") or "").replace("100x100", "300x300"), "tag": lst, "metric": None})
    return out


# ----------------------------------------------------------------------------------------------- merge and score
def heat(entry):
    """0-100 popularity from chart presence: sum of (101 - rank) over every chart the song is in, saturating."""
    s = sum((101 - r["rank"]) / 100 for r in entry["charts"] if r.get("rank"))
    return round(100 * (1 - math.exp(-s / 3.0)), 1)


def tags_of(e):
    t = set(e.get("tags", []))
    for c in e["charts"]:
        if c.get("genre"):
            g = c["genre"]
            t.add(g)
            if "hip" in g or "rap" in g:
                t.add("rap/hip-hop")
            if "dance" in g or "electro" in g:
                t.update(("electro", "dance"))
            if "latin" in g or "reggaet" in g or "urbano" in g:
                t.add("latin")
            if "rock" in g or "metal" in g:
                t.add("rock")
            if "alternative" in g:
                t.add("alternative")
            if "pop" in g:
                t.add("pop")
    txt = f"{e['title']} {e['artist']}".lower()
    if re.search(r"phonk|drift|kordhell|interworld|hensonn|dvrst", txt):
        t.add("phonk")
    if SEASONAL.search(txt):
        t.add("seasonal")
    if e.get("year") and e["year"] < 2012:
        t.add("nostalgic")
    return sorted(t)


def build(rows, previous):
    songs = {}
    for r in rows:
        k = key_of(r["title"], r["artist"])
        s = songs.setdefault(k, {"key": k, "title": r["title"], "artist": r["artist"], "charts": [], "tags": set(), "links": {}})
        s["charts"].append({x: r.get(x) for x in ("src", "rank", "region", "metric", "move", "genre", "streams_daily", "streams_change", "views") if x in r})
        for f in ("year", "released", "seconds", "cover", "days_on_chart"):
            if r.get(f) and not s.get(f):
                s[f] = r[f]
        if r.get("tag"):
            s["tags"].add(r["tag"])
        src = r["src"].split(":")[0]
        if r.get("link") and src not in s["links"]:
            s["links"][src] = r["link"]
    now = TODAY()
    for k, s in songs.items():
        s["tags"] = sorted(s["tags"])
        s["tags"] = tags_of(s)
        p = previous.get(k, {})
        s["first_seen"] = p.get("first_seen") or now
        s["last_checked"] = now
        s["heat"] = heat(s)
        live = [c for c in s["charts"] if c.get("rank")]
        s["platforms"] = sorted({c["src"].split(":")[0] for c in live})
        s["regions"] = sorted({c["region"] for c in live if c.get("region")})
        s["best_rank"] = min((c["rank"] for c in live), default=None)
        s["editorial"] = not live
        s["status"], s["momentum"] = status(s, p)
        s["score"] = score(s)
        s["search"] = f"{s['title']} {s['artist']}"
        s["links"]["tiktok_search"] = "https://www.tiktok.com/search?q=" + urllib.parse.quote(s["search"])
        s["links"]["youtube_search"] = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(s["search"] + " music")
        s["history"] = (p.get("history") or [])[-29:] + [{"d": now, "heat": s["heat"], "rank": s["best_rank"]}]
    for k, p in previous.items():  # songs that left every chart stay in the database and age out
        if k not in songs:
            p = dict(p)
            p["editorial"] = p.get("editorial", False)
            days = (dt.date.fromisoformat(now) - dt.date.fromisoformat(p["last_checked"])).days
            if not p["editorial"]:
                p["status"] = "OUTDATED" if days >= 14 else "DECLINING"
                p["heat"] = 0
                p["charts"] = []
                p["platforms"], p["regions"], p["best_rank"] = [], [], None
            songs[k] = p
    return songs


def status(s, prev):
    """RISING / VIRAL / PEAKING / DECLINING / OUTDATED from our own history; the first snapshot falls back to Spotify's rank move."""
    if s["editorial"]:
        return "EDITORIAL", None
    h = prev.get("history") or []
    old = next((x for x in reversed(h) if x["d"] < TODAY()), None)
    if old:
        delta = s["heat"] - old["heat"]
        mom = round(delta, 1)
        if delta >= 12:
            return "RISING", mom
        if delta <= -12:
            return "DECLINING", mom
        if s["heat"] >= 70:
            return "PEAKING" if abs(delta) < 4 and old["heat"] >= 70 else "VIRAL", mom
        return ("VIRAL" if s["heat"] >= 45 else "RISING" if delta > 3 else "PEAKING" if s["heat"] >= 30 else "DECLINING" if delta < -3 else "PEAKING"), mom
    moves = [c.get("move") for c in s["charts"] if c.get("move") not in (None, "", "=", "NEW")]
    ups = [int(m[1:]) for m in moves if m.startswith("+") and m[1:].isdigit()]
    downs = [int(m[1:]) for m in moves if m.startswith("-") and m[1:].isdigit()]
    if any(c.get("move") == "NEW" for c in s["charts"]) or (ups and max(ups) >= 10):
        return "RISING", max(ups) if ups else None
    if downs and max(downs) >= 10:
        return "DECLINING", -max(downs)
    if s["heat"] >= 60:
        return "VIRAL", None
    return "UNRATED", None


def score(s):
    """Transparent 100-point viral-potential score. Each part says whether it is measured or estimated."""
    parts = []
    mom = s.get("momentum")
    g = 12.5 if mom is None else max(0, min(25, 12.5 + mom))
    parts.append(("Recent growth", round(g, 1), 25, "measured" if mom is not None else "estimated (no history yet)"))
    cross = min(25, 8 * len(s["platforms"]) + 2 * min(len(s["regions"]), 4))
    parts.append(("Cross-platform presence", cross, 25, "measured"))
    tg = set(s["tags"])
    gaming = 15 if tg & {"gaming", "phonk", "racing"} else 9 if tg & {"rap/hip-hop", "electro", "dark", "nostalgic", "tropical"} else 4
    parts.append(("Gaming relevance", gaming, 15, "estimated (tags)"))
    dur = s.get("seconds")
    short = 15 if (dur and dur <= 200) else 10 if dur else 8
    parts.append(("Suitability for short videos", short, 15, "estimated" + ("" if dur else " (length unknown)")))
    fresh = 10 if not s.get("year") else 10 if s["year"] >= 2025 else 7 if s["year"] >= 2022 else 5 if "nostalgic" in tg and s["heat"] > 30 else 3
    parts.append(("Trend freshness", fresh, 10, "measured (release year)" if s.get("year") else "estimated"))
    sat = 10 - min(10, round(s["heat"] / 12))
    parts.append(("Low saturation", sat, 10, "estimated (use counts are not public)"))
    s["score_parts"] = [{"name": n, "points": p, "max": m, "basis": b} for n, p, m, b in parts]
    total = round(sum(p for _, p, _, _ in parts))
    return total if not s["editorial"] else round(total * 0.6)  # an editorial pick has no live trend, so it is capped


# ----------------------------------------------------------------------------------------------- lists
def lists(songs):
    allv = [s for s in songs.values()]
    live = [s for s in allv if not s["editorial"] and s["status"] != "OUTDATED"]
    nots = lambda s: "seasonal" not in s["tags"]  # noqa: E731
    by = lambda xs, f, n: [s["key"] for s in sorted(xs, key=f)[:n]]  # noqa: E731
    pool_curated = lambda tag: [s for s in allv if tag in s["tags"] and (s["editorial"] or s["heat"] > 0)]  # noqa: E731
    best = lambda tag, n: by(pool_curated(tag), lambda s: (-(s["heat"] > 0), -s["heat"], -s["score"]), n)  # noqa: E731
    out = {
        "viral": by(live, lambda s: (-s["heat"], -s["score"]), 50),
        "fast_growing": by([s for s in live if s["status"] == "RISING"] or live, lambda s: (-(s.get("momentum") or 0), -s["heat"]), 50),
        "gaming": best("gaming", 30), "phonk": best("phonk", 30), "racing": best("racing", 30), "dark": best("dark", 30),
        "funny": best("funny", 30), "tropical": best("tropical", 30),
        "nostalgic": by([s for s in allv if "nostalgic" in s["tags"] and (s["editorial"] or s["heat"] > 0) and nots(s)],
                        lambda s: (-(s["heat"] > 0), -s["heat"], -s["score"]), 30),
        "shorts": by([s for s in live if "youtube" in s["platforms"] and nots(s)] or live, lambda s: (-s["heat"], -s["score"]), 30),
    }
    return out


LIST_TITLES = {"viral": "TOP 50 CURRENT VIRAL SONGS", "fast_growing": "TOP 50 FAST-GROWING SONGS", "gaming": "TOP 30 GAMING / GTA-STYLE SONGS",
               "phonk": "TOP 30 PHONK / EDIT SONGS", "racing": "TOP 30 RACING / CAR EDIT SONGS", "dark": "TOP 30 DARK / CINEMATIC SONGS",
               "funny": "TOP 30 FUNNY / CHAOTIC SONGS", "tropical": "TOP 30 TROPICAL / VICE CITY VIBE SONGS",
               "nostalgic": "TOP 30 NOSTALGIC VIRAL SONGS", "shorts": "TOP 30 SONGS SUITABLE FOR YOUTUBE SHORTS"}


def recommend_for(songs, category, platform=None, n=5, avoid=()):
    cat = CATEGORY_OF.get(category, category)
    want = TAGS_FOR.get(cat, set())
    cand = []
    for s in songs.values():
        if s["status"] == "OUTDATED" or "seasonal" in s["tags"] or s["key"] in avoid:
            continue
        # chart sources are global, not per app: the platform argument only picks which search link to open
            continue
        aff = len(want & set(s["tags"]))
        if not aff:
            continue
        fit = 40 * min(1, aff / 2)
        cand.append((fit + 0.6 * s["score"], s, sorted(want & set(s["tags"]))))
    cand.sort(key=lambda x: -x[0])
    out = []
    for sc, s, hit in cand[:n]:
        where = ", ".join(s["platforms"]) or "editorial pick (no live chart)"
        out.append({"title": s["title"], "artist": s["artist"], "search_name": s["search"], "fit_score": round(sc),
                    "viral_score": s["score"], "status": s["status"], "popular_on": where, "regions": s["regions"][:5],
                    "why": f"{WHY.get(cat, '')}; matches tags: {', '.join(hit)}", "tiktok_search": s["links"]["tiktok_search"],
                    "youtube_search": s["links"]["youtube_search"], "link": next(iter(s["links"].values()), None)})
    return out


def picks_text(item, platform=None, n=5):
    """Five songs for one video, as plain lines for the approval message. Empty string when nothing is known."""
    try:
        songs = json.loads(DB.read_text(encoding="utf-8-sig"))["songs"]
        cat = item.get("category") or item.get("pillar") or ""
        recs = recommend_for(songs, cat, platform, n)
    except Exception:  # noqa: BLE001 - music is a bonus, never block an approval
        return ""
    if not recs:
        return ""
    lines = [f"{i}. {r['title']} - {r['artist']} (score {r['viral_score']}, {r['status']})" for i, r in enumerate(recs, 1)]
    return "\U0001F3B5 Music to add by hand (search this name, volume 15% max):\n" + "\n".join(lines)


# ----------------------------------------------------------------------------------------------- run
def load_db():
    return json.loads(DB.read_text(encoding="utf-8-sig")) if DB.exists() else {"songs": {}}


def collect():
    rows = []
    for name, fn in (("deezer", src_deezer), ("apple", src_apple), ("spotify (kworb)", src_kworb), ("youtube", src_youtube), ("editorial", src_curated)):
        got = fn()
        print(f"{name}: {len(got)} rows")
        rows += got
    if not any(r["src"].split(":")[0] in ("deezer", "apple", "spotify") for r in rows):
        raise SystemExit("no chart source answered; nothing changed")
    db = load_db()
    songs = build(rows, db["songs"])
    ls = lists(songs)
    try:  # BPM from free iTunes previews (music/bpm.py); a bonus, never blocks the run
        import bpm
        listed = [k for v in ls.values() for k in v]
        cache = bpm.update(songs, limit=60, wanted=listed)
        for k, s_ in songs.items():
            s_["bpm"] = (cache.get(k) or {}).get("bpm")
    except Exception as e:  # noqa: BLE001
        print("bpm skipped:", type(e).__name__)
    DB.write_text(json.dumps({"updated": TODAY(), "sources": sorted({r["src"] for r in rows}), "songs": songs}, ensure_ascii=False, indent=0), encoding="utf-8")
    LISTS.write_text(json.dumps({"updated": TODAY(), "titles": LIST_TITLES, "lists": ls}, ensure_ascii=False), encoding="utf-8")
    with HIST.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"d": TODAY(), "songs": len(songs), "live": sum(1 for s in songs.values() if not s["editorial"] and s["heat"] > 0)}) + "\n")
    build_page(songs, ls)
    print(f"{len(songs)} songs; lists: " + ", ".join(f"{k}={len(v)}" for k, v in ls.items()))
    return songs


def build_page(songs, ls):
    keep = ("title", "artist", "tags", "heat", "score", "score_parts", "status", "momentum", "platforms", "regions", "best_rank", "editorial",
            "first_seen", "last_checked", "year", "seconds", "cover", "links", "search", "charts", "key", "bpm")
    slim = {k: {f: s.get(f) for f in keep} for k, s in songs.items()}
    cats = {c: [x["title"] + "|" + x["artist"] for x in recommend_for(songs, c)] for c in TAGS_FOR}
    cat_full = {c: recommend_for(songs, c) for c in TAGS_FOR}
    tpl = (HERE / "music_template.html").read_text(encoding="utf-8")
    data = json.dumps({"updated": TODAY(), "songs": slim, "lists": ls, "titles": LIST_TITLES, "categories": cat_full}, ensure_ascii=False).replace("</", "<\\/")
    PAGE.write_text(tpl.replace("/*DATA*/null", data), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["collect", "recommend", "show"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--platform")
    ap.add_argument("--n", type=int, default=10)
    a = ap.parse_args()
    if a.cmd == "collect":
        collect()
        return
    songs = load_db()["songs"]
    if a.cmd == "show":
        ls = json.loads(LISTS.read_text(encoding="utf-8"))["lists"][a.arg]
        for i, k in enumerate(ls[:a.n], 1):
            s = songs[k]
            print(f"{i:>2}. {s['title']} - {s['artist']}  [{s['status']}, score {s['score']}, heat {s['heat']}, {', '.join(s['platforms']) or 'editorial'}]")
        return
    for i, r in enumerate(recommend_for(songs, a.arg, a.platform), 1):
        print(f"{i}. {r['title']} - {r['artist']}  fit {r['fit_score']}  viral score {r['viral_score']} ({r['status']})  popular on: {r['popular_on']}")
        print(f"   search in TikTok/YouTube: \"{r['search_name']}\"  why: {r['why']}")


if __name__ == "__main__":
    main()
