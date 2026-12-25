"""YouTube Shorts straight from the cloud with YouTube's own Data API: no Buffer, no laptop.

  python cloud/youtube_post.py check     which channel the authorisation belongs to (uploads nothing)
  python cloud/youtube_post.py run       upload the approved Shorts; YouTube makes each one public at its slot

Since 2 Nov 2026 uploads from unverified API projects are no longer locked to private (YouTube Data API revision history),
and Buffer's free plan takes about 1 YouTube post a day. A Short is uploaded private with publishAt = its slot.
Stops by itself when the authorisation is not for config "youtube_channel_id", or when an earlier upload did not go public.
Env: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN. Switch: config/publishing.json "youtube_direct".
"""
import argparse
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "bot"))
import buffer_post as B  # noqa: E402
import publisher as P  # noqa: E402
import yt  # noqa: E402

UTC = dt.timezone.utc
API = "https://www.googleapis.com/youtube/v3"
LATE = dt.timedelta(minutes=45)


def configured():
    return all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def answer(r):
    """JSON of a good answer; otherwise an error with YouTube's own reason (never the request, which holds the token)."""
    if r.status_code >= 400:
        try:
            e = r.json()["error"]
            why = f"{(e.get('errors') or [{}])[0].get('reason')}: {e.get('message')}"
        except (ValueError, KeyError, TypeError, AttributeError):
            why = "no details"
        raise RuntimeError(f"YouTube {r.status_code} {why}"[:300])
    return r.json() if r.content else {}


def channel(token):
    r = answer(requests.get(f"{API}/channels", params={"part": "id,snippet", "mine": "true"}, timeout=60,
                            headers={"Authorization": f"Bearer {token}"}))
    return [(c["id"], c["snippet"]["title"]) for c in r.get("items", [])]


def body(item, slot):
    pack = P.package(item, "youtube")
    return {"snippet": {"title": pack["title"][:100], "description": pack["description"], "categoryId": "20",
                        "defaultLanguage": "fr", "defaultAudioLanguage": "fr"},
            "status": {"privacyStatus": "private", "publishAt": slot.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "selfDeclaredMadeForKids": False}}


def overdue(items, now):
    """Uploads whose slot has passed and that the public still cannot see: a sign of a new lock or a block."""
    out = []
    for i in items:
        t = P.when(i.get("youtube"))
        if i.get("youtube_api_id") and P.kind(i.get("youtube")) == "scheduled" and t and now - t > LATE \
                and not B.is_public("youtube", i.get("youtube_url")):
            out.append(i["id"])
    return out


def store(item_id, **fields):
    items = P.load(P.MANIFEST, [])
    row = next(i for i in items if i["id"] == item_id)
    for k, v in fields.items():
        row.pop(k, None) if v is None else row.__setitem__(k, v)
    P.save(P.MANIFEST, items)


def send(item, slot, token):
    """Upload one video; returns its id. An error before the last request means that nothing exists on YouTube."""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "short.mp4"
        with requests.get(P.package(item, "youtube")["video_url"], stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(f, "wb") as out:
                for part in r.iter_content(1 << 20):
                    out.write(part)
        size = f.stat().st_size
        if size < 200_000:
            raise RuntimeError("the video file is too small")
        init = requests.post(yt.UPLOAD_URL + "?uploadType=resumable&part=snippet,status", json=body(item, slot), timeout=60,
                             headers={"Authorization": f"Bearer {token}", "X-Upload-Content-Length": str(size),
                                      "X-Upload-Content-Type": "video/mp4"})
        answer(init)
        store(item["id"], youtube_uploading=dt.datetime.now(UTC).isoformat(timespec="seconds"))  # never sent twice
        with open(f, "rb") as data:
            r = requests.put(init.headers["Location"], data=data, headers={"Content-Type": "video/mp4"}, timeout=900)
        if r.status_code >= 400:  # a clear refusal: nothing was created. A lost connection keeps the mark, for a look by hand
            store(item["id"], youtube_uploading=None)
        done = answer(r)
    return done["id"]


def run(now=None):
    conf = P.cfg()
    if not conf.get("youtube_direct"):
        return "off (config youtube_direct)"
    if not configured():
        return "skipped: no YouTube authorisation here"
    now = now or dt.datetime.now(UTC)
    if P.load(P.ROOT / "config" / "overrides.json", {}).get("paused"):
        return "paused"
    B.verify_by_hand(now)
    items = P.load(P.MANIFEST, [])
    late = overdue(items, now)
    if late:
        raise RuntimeError(f"not public {LATE.seconds // 60} min after the slot: {late}; no further uploads until this is solved")
    done = [i for i in items if P.kind(i.get("youtube")) in P.DONE]
    todo = sorted((i for i in items if B.eligible(i, "youtube", done, now)), key=lambda i: i["slot_youtube"])
    if not todo:
        return "nothing to upload"
    token = yt.access_token()
    mine = channel(token)
    if [c for c, _ in mine] != [conf["youtube_channel_id"]]:
        raise RuntimeError(f"the YouTube authorisation is for {mine}, not for the channel of this project: nothing uploaded")
    sent = []
    for item in todo[:6]:
        if P.clashes(item, done) or B.day_full("youtube", item["slot_youtube"]):
            continue
        slot = P.when(item["slot_youtube"])
        vid = send(item, slot, token)
        store(item["id"], youtube_api_id=vid, youtube_uploading=None)
        P.mark(item["id"], "youtube", "scheduled", url=f"https://www.youtube.com/shorts/{vid}", at=item["slot_youtube"])
        done.append(item)
        sent.append(f"{item['id']} {item['slot_youtube'][:16]} {vid}")
    return f"uploaded {sent or 'nothing'}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "run"])
    if ap.parse_args().cmd == "run":
        print(run())
    else:
        print(channel(yt.access_token()))


if __name__ == "__main__":
    main()
