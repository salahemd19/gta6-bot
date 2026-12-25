"""Publishing slots of the long videos: 12:00 and 20:00, Paris time. YouTube itself is the calendar: a slot is taken when a video of the
channel is already scheduled for that moment."""
import datetime as dt
from zoneinfo import ZoneInfo

import requests

API, PARIS, HOURS = "https://www.googleapis.com/youtube/v3/", ZoneInfo("Europe/Paris"), (12, 20)
LEAD = dt.timedelta(minutes=60)  # YouTube needs time to prepare the HD version
DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")


def _get(path, token, **params):
    r = requests.get(API + path, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=60)
    r.raise_for_status()
    return r.json()


def moment(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def taken(token):
    """Moments at which the channel already has something scheduled (its 100 newest uploads)."""
    ch = _get("channels", token, part="contentDetails", mine="true")["items"][0]
    ids, page = [], {}
    for _ in range(2):
        r = _get("playlistItems", token, part="contentDetails", maxResults=50, playlistId=ch["contentDetails"]["relatedPlaylists"]["uploads"], **page)
        ids.append([i["contentDetails"]["videoId"] for i in r["items"]])
        if not r.get("nextPageToken"):
            break
        page = {"pageToken": r["nextPageToken"]}
    return {moment(v["status"]["publishAt"]) for b in ids if b for v in _get("videos", token, part="status", id=",".join(b))["items"]
            if v["status"].get("publishAt")}


def next_free(busy, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    day = now.astimezone(PARIS).date()
    for n in range(60):
        for h in HOURS:
            s = dt.datetime.combine(day + dt.timedelta(days=n), dt.time(h), PARIS).astimezone(dt.timezone.utc)
            if s >= now + LEAD and s not in busy:
                return s
    raise RuntimeError("no free slot in the next 60 days")


def choose(token, wanted=None, now=None, promised=()):
    """The slot promised in the preview if it is still possible, else the next free one."""
    busy, now = taken(token) | set(promised), now or dt.datetime.now(dt.timezone.utc)
    if wanted and moment(wanted) >= now + LEAD and moment(wanted) not in busy:
        return moment(wanted)
    return next_free(busy, now)


def say(when):
    p = when.astimezone(PARIS)
    return f"{DAYS[p.weekday()]} {p.day} {MONTHS[p.month - 1]} à {p:%H:%M}"


def check(token, video, when):
    """The schedule goes in with the upload (our access may not change a video afterwards); this reads it back."""
    st = _get("videos", token, part="status", id=video)["items"][0]["status"]
    return st["privacyStatus"] == "private" and bool(st.get("publishAt")) and moment(st["publishAt"]) == when
