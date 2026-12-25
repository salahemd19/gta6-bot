"""Posting from the cloud through Buffer's official API, so the laptop is not needed.

  python cloud/buffer_post.py check      show which channels the key can reach
  python cloud/buffer_post.py run        schedule approved videos and confirm the ones whose time has passed
Env: BUFFER_API_KEY. Posting starts only when config/publishing.json has "poster": "buffer". Only videos with music
mixed into the file are sent (Buffer cannot add platform sounds). Built from developers.buffer.com; not yet run against
a real account.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publisher as P  # noqa: E402

API = "https://api.buffer.com"
CREATE = ("mutation Create($input: CreatePostInput!) { createPost(input: $input) { __typename "
          "... on PostActionSuccess { post { id } } ... on MutationError { message } } }")
UTC = dt.timezone.utc


def configured():
    return bool(os.environ.get("BUFFER_API_KEY"))


def limit_detail(r):
    """Which limit was hit (15 minutes, 24 hours or 30 days) and when it opens again, from Buffer's own answer."""
    try:
        window = ((r.json().get("errors") or [{}])[0].get("extensions") or {}).get("window")
    except (ValueError, AttributeError):
        window = None
    wait = str(r.headers.get("Retry-After") or "")
    hours = f", opens again in {int(wait) / 3600:.1f} h" if wait.isdigit() else ""
    return f" ({window or 'unknown'} window{hours})"


def gql(query, variables=None):
    r = requests.post(API, json={"query": query, "variables": variables or {}}, timeout=90,
                      headers={"Authorization": f"Bearer {os.environ['BUFFER_API_KEY'].strip()}"})
    if r.status_code == 429:
        raise RuntimeError("Buffer rate limit reached" + limit_detail(r))
    try:
        body = r.json()
    except ValueError:
        raise RuntimeError(f"Buffer answered {r.status_code} without JSON") from None
    if body.get("errors") or r.status_code >= 400:
        raise RuntimeError(f"Buffer {r.status_code}: {str((body.get('errors') or [{}])[0].get('message'))[:200]}")
    return body["data"]


CHANNELS = P.ROOT / "db" / "buffer_channels.json"


def channels(now=None):
    """{platform: channel id} for the connected channels. Kept for a day: Buffer counts every request (about 1,000 per
    channel in 30 days) and asking each hour used half of that. A missing platform is asked for again every 6 hours."""
    now = now or dt.datetime.now(UTC)
    kept = P.load(CHANNELS, {})
    age = now - P.when(kept["at"]) if kept.get("at") else dt.timedelta(days=9)
    if kept.get("found") and dt.timedelta(0) <= age < dt.timedelta(hours=24 if set(P.PLATFORMS) <= set(kept["found"]) else 6):
        return kept["found"]
    found = read_channels()
    P.save(CHANNELS, {"at": now.isoformat(timespec="seconds"), "found": found})
    return found


def read_channels():
    found = {}
    for org in gql("query { account { organizations { id } } }")["account"]["organizations"]:
        data = gql("query { channels(input: { organizationId: %s }) { id name service isDisconnected } }" % json.dumps(org["id"]))
        for c in data["channels"]:
            service = str(c.get("service", "")).lower()
            if service in P.PLATFORMS and not c.get("isDisconnected"):
                found.setdefault(service, c["id"])
    return found


def baked(item, platform):
    return (P.music_of(item, platform) or {}).get("mode") == "mixed into file"


def eligible(item, platform, done, now):
    slot = P.when(item.get(f"slot_{platform}"))
    return bool(P.kind(item.get(platform)) == "ready" and not P.gate(item, platform) and not item.get(f"{platform}_uploading") and slot and slot > now + dt.timedelta(minutes=3)
                and baked(item, platform) and not item.get(f"{platform}_buffer_id") and not P.clashes(item, done)
                and P.package(item, platform).get("video_url"))


def post_input(item, platform, channel):
    pack = P.package(item, platform)
    slot = P.when(item[f"slot_{platform}"])
    # owner rule: the platform's own sound is added by hand, which Buffer only allows as a phone notification.
    # Claude in Chrome (laptop) tries first at the slot; the phone reminder is the fallback, fallback_minutes later.
    kind = "notification" if platform in P.cfg().get("platform_sound", []) else "automatic"
    if kind == "notification":
        slot += dt.timedelta(minutes=int(P.cfg().get("fallback_minutes", 0)))
    due = slot.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    data = {"channelId": channel, "schedulingType": kind, "mode": "customScheduled", "dueAt": due,
            "text": pack.get("description") if platform == "youtube" else pack.get("caption"),
            "assets": [{"video": {"url": pack["video_url"]}}]}
    if platform == "youtube":
        data["metadata"] = {"youtube": {"title": pack["title"][:100], "categoryId": "20", "madeForKids": False}}
    if platform == "instagram":  # developers.buffer.com, InstagramPostMetadataInput: both fields are required
        data["metadata"] = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    return data


def create(data):
    try:
        result = gql(CREATE, {"input": data})["createPost"]
    except RuntimeError as e:
        if "needsApproval" not in str(e):  # the published schema and examples disagree about this field
            raise
        result = gql(CREATE, {"input": {**data, "needsApproval": False}})["createPost"]
    if result.get("__typename") != "PostActionSuccess":
        raise RuntimeError(f"{result.get('__typename')}: {result.get('message')}")
    return result["post"]["id"]


def remember(item_id, platform, post_id):
    items = P.load(P.MANIFEST, [])
    next(i for i in items if i["id"] == item_id)[f"{platform}_buffer_id"] = post_id
    P.save(P.MANIFEST, items)


def flag(item_id, platform, value):
    items = P.load(P.MANIFEST, [])
    row = next(i for i in items if i["id"] == item_id)
    if value:
        row[f"{platform}_uploading"] = value
    else:
        row.pop(f"{platform}_uploading", None)
    P.save(P.MANIFEST, items)


def learn_limit(platform, message):
    """Buffer's LimitReachedError is a PER-DAY cap for the channel ("the maximum number of posts YouTube allows in a
    day (N)"), not a full queue: it was 2 on 30 Nov, 3 on 7 Dec and refused a 2nd YouTube post for 23 Dec. Keep N so the
    planner stops giving that platform more slots per day than Buffer takes (publisher.daily_cap)."""
    m = re.search(r"in a day \((\d+)\)", message)
    rows = P.load(P.LIMITS, {})
    rows[platform] = {"per_day": int(m.group(1)) if m else rows.get(platform, {}).get("per_day"),
                      "at": dt.datetime.now(UTC).isoformat(timespec="seconds"), "message": message[:300]}
    P.save(P.LIMITS, rows)
    return rows[platform]["per_day"]


def day_full(platform, slot):
    """The poster's daily limit, counted on the Paris day, whatever the calendar assigned earlier."""
    limit = P.daily_cap(platform)
    if not limit:
        return False
    day = P.when(slot).astimezone(P.tz()).date()
    taken = sum(1 for i in P.load(P.MANIFEST, []) if P.kind(i.get(platform)) in P.DONE and (t := P.when(i.get(platform)))
                and t.astimezone(P.tz()).date() == day)
    return taken >= limit


def schedule(found, now):
    items = P.load(P.MANIFEST, [])
    done = {p: [i for i in items if P.kind(i.get(p)) in P.DONE] for p in P.PLATFORMS}
    sent, failed, full = [], [], set()
    todo = sorted(((i[f"slot_{p}"], i["id"], p) for i in items for p in found if eligible(i, p, done[p], now)))
    for _, item_id, p in todo[:20]:
        item = next(i for i in P.load(P.MANIFEST, []) if i["id"] == item_id)
        if p in full or P.clashes(item, done[p]):
            continue
        if day_full(p, item[f"slot_{p}"]):
            full.add(p)
            continue
        flag(item_id, p, now.isoformat(timespec="seconds"))  # UPLOADING: if we die now, it is not sent a second time
        try:
            post_id = create(post_input(item, p, found[p]))
        except (RuntimeError, requests.RequestException) as e:
            if not isinstance(e, requests.RequestException):
                flag(item_id, p, None)  # Buffer answered with a refusal, so nothing was created
            if "LimitReachedError" in str(e):  # Buffer's per-day cap for this channel: not a failure; the planner
                full.add(p)                     # moves the video to a day with room on its next run
                learn_limit(p, str(e))
                items = P.load(P.MANIFEST, [])
                next(i for i in items if i["id"] == item_id).pop(f"slot_{p}", None)
                P.save(P.MANIFEST, items)
                continue
            P.mark(item_id, p, "failed", error=str(e))
            failed.append(f"{item_id} {p}: {str(e)[:80]}")
            continue
        remember(item_id, p, post_id)  # first, so a later error can never cause a second upload
        flag(item_id, p, None)
        P.mark(item_id, p, "scheduled", at=item[f"slot_{p}"])
        done[p].append(item)
        sent.append(f"{item_id} {p}")
    return sent, failed, sorted(full)


def post_status(post_id):
    query = "query { post(input: { id: %s }) { id status %s } }"
    try:
        return gql(query % (json.dumps(post_id), "externalLink"))["post"]
    except RuntimeError:
        return gql(query % (json.dumps(post_id), ""))["post"]


def is_public(platform, link):
    """Asks the platform itself, without signing in, whether the page can be seen."""
    if not str(link or "").startswith("https://") or platform == "instagram":
        return False
    base = "https://www.youtube.com/oembed" if platform == "youtube" else "https://www.tiktok.com/oembed"
    try:
        return requests.get(base, params={"url": link.split("?")[0], "format": "json"}, timeout=30).status_code == 200
    except requests.RequestException:
        return False


def ask_again(t, now):
    """Buffer allows few requests (free plan: 600 a day, about 1,000 per channel in 30 days). A post is checked every
    hour for the 3 hours after its slot, then once a day for a week; asking hourly forever used up the allowance."""
    age = now - t
    if age <= dt.timedelta(hours=3):
        return True
    return age <= dt.timedelta(days=7) and age.seconds < 3600


def verify_by_hand(now):
    """YouTube videos scheduled by hand in Studio (link known, no Buffer id): 'posted' once the link is public, at no cost
    in Buffer requests. YouTube only: TikTok's oembed also answers 200 for a video that is still scheduled."""
    done = []
    for item in P.load(P.MANIFEST, []):
        t, link = P.when(item.get("youtube")), item.get("youtube_url")
        if (P.kind(item.get("youtube")) == "scheduled" and link and not item.get("youtube_buffer_id")
                and t and now > t and is_public("youtube", link)):
            P.mark(item["id"], "youtube", "posted", url=link, at=t.isoformat(timespec="minutes"))
            done.append(f"{item['id']} youtube posted")
    return done


def verify(now):
    done = []
    for item in P.load(P.MANIFEST, []):
        for p in P.PLATFORMS:
            t = P.when(item.get(p))
            if item.get(f"{p}_url"):  # scheduled by hand on the platform: Buffer knows nothing about it
                continue
            if not (item.get(f"{p}_buffer_id") and P.kind(item.get(p)) == "scheduled" and t and now - t > dt.timedelta(minutes=10)
                    and ask_again(t, now)):
                continue
            post = post_status(item[f"{p}_buffer_id"])
            state = str(post.get("status", "")).lower()
            if state == "sent" and not (is_public(p, post.get("externalLink")) or (
                    p == "instagram" and str(post.get("externalLink") or "").startswith("https://"))):  # Instagram has no public check
                if p in P.cfg().get("platform_sound", []) and not item.get(f"{p}_phone"):
                    items = P.load(P.MANIFEST, [])  # Buffer only reminded the owner's phone: the owner publishes by hand
                    next(i for i in items if i["id"] == item["id"])[f"{p}_phone"] = post.get("sentAt") or now.isoformat(timespec="seconds")
                    P.save(P.MANIFEST, items)
                done.append(f"{item['id']} {p} reminder sent to the phone, waiting for the owner to publish")
            elif state == "sent":
                P.mark(item["id"], p, "posted", url=post.get("externalLink"), at=t.isoformat(timespec="minutes"))
                done.append(f"{item['id']} {p} posted")
            elif state == "error":
                items = P.load(P.MANIFEST, [])
                next(i for i in items if i["id"] == item["id"]).pop(f"{p}_buffer_id", None)
                P.save(P.MANIFEST, items)
                P.mark(item["id"], p, "failed", error="Buffer reports a publishing error")
                done.append(f"{item['id']} {p} failed")
    return done


def run(now=None):
    if not configured():
        return "not connected (add the secret BUFFER_API_KEY)"
    now = now or dt.datetime.now(UTC)
    by_hand = verify_by_hand(now)  # before any Buffer call, so it works while Buffer is blocked
    if by_hand:
        print("confirmed", by_hand)
    found = channels()
    names = ", ".join(sorted(found)) or "none"
    if P.cfg().get("poster") != "buffer":
        return f"key works, channels connected: {names}; set \"poster\": \"buffer\" in config/publishing.json to start"
    checked = verify(now)
    if P.load(P.ROOT / "config" / "overrides.json", {}).get("paused"):
        return f"paused; confirmed: {checked or 'nothing'}"
    direct = P.cfg().get("youtube_direct")  # YouTube is uploaded by youtube_post.py, Buffer takes about 1 a day
    sent, failed, full = schedule({p: c for p, c in found.items() if not (direct and p == "youtube")}, now)
    caps = ", ".join(f"{p} {P.daily_cap(p) or '?'}/day" for p in full)
    if failed:
        raise RuntimeError("; ".join(failed)[:300])
    missing = [p for p in P.PLATFORMS if p not in found]
    return f"scheduled {sent or 'nothing'}; confirmed {checked or 'nothing'}" + (f"; channel missing: {missing}" if missing else "") + (f"; Buffer day cap reached for {full} ({caps}), moved to another day" if full else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "run"])
    a = ap.parse_args()
    print(read_channels() if a.cmd == "check" else run())


if __name__ == "__main__":
    main()
