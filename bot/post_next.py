"""Post the next due video(s) from queue/manifest.json to YouTube and TikTok (runs in GitHub Actions every 2 hours).

Rules: at most 1 post per platform per run; rolling 24 h caps (YouTube 8, TikTok 12); rights gate (publishable rights only); a platform that errors is
marked 'failed: ...' and retried on the next run (max 3 attempts); nothing is deleted.
"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import approvals
import publisher
import tiktok
import yt

MANIFEST = Path("queue/manifest.json")
CONF = json.loads(Path(__file__).resolve().parent.parent.joinpath("config/publishing.json").read_text(encoding="utf-8"))
CAPS = {p: v[CONF["level"]] for p, v in CONF["levels"].items()}  # rolling 24 h; quality and rights come first
# Rights gate: only these statuses may ever be published. Anything else (unverified, unresolved, refused) stays queued.
# Owner decision (26 Nov 2026): third-party clips are published without asking permission, always with on-screen
# creator credit, and removed within 24 h if the creator asks ("credited_third_party"). "refused" is never published.
PUBLISHABLE_RIGHTS = {"owned", "licensed", "permission_granted", "credited_third_party"}
# Platforms the cloud may post to (repo variable CLOUD_PLATFORMS, e.g. "youtube,tiktok"), switched on once the
# YouTube audit / TikTok app review pass. Until then the laptop task posts the approved clips.
ENABLED = {p.strip() for p in os.environ.get("CLOUD_PLATFORMS", "").split(",") if p.strip()}
# Hot windows (testing hypotheses, Paris time) live in config/publishing.json, one set per platform.


def hot_now(platform="tiktok"):
    from zoneinfo import ZoneInfo
    t = dt.datetime.now(ZoneInfo(CONF["timezone"])).strftime("%H:%M")
    return any(w["from"] <= t < w["to"] for w in CONF["windows"][platform])


def rights_ok(it):
    return it.get("rights", "unverified") in PUBLISHABLE_RIGHTS and not publisher.gate(it)


def sync_approvals(items):
    """Apply the owner's decisions from GitHub Issues: approved -> pending (postable), rejected -> rejected."""
    try:
        dec = approvals.decisions()
    except Exception as e:  # noqa: BLE001
        print("::warning::approvals unavailable:", e)
        return False
    changed = False
    for it in items:
        d = dec.get(it.get("issue"))
        for p in ("youtube", "tiktok"):
            if str(it.get(p, "")).startswith("awaiting approval") and d:
                it[p] = "pending" if d == "approved" else "rejected by owner"
                changed = True
            elif d == "rejected" and it.get(p) == "pending":  # owner, 7 Dec: a later rejection wins over an approval
                it[p] = "rejected by owner"
                changed = True
        if d == "approved" and it.get("slot", "") > now().isoformat():
            it["slot"] = now().isoformat(timespec="seconds")
    return changed


def now():
    return dt.datetime.now(dt.timezone.utc)


def posted_last_24h(items, platform):
    n = 0
    for it in items:
        s = str(it.get(platform, ""))
        if s.startswith("posted "):
            try:
                if now() - dt.datetime.fromisoformat(s[7:]) < dt.timedelta(hours=24):
                    n += 1
            except ValueError:
                pass
    return n


def due(it, platform):
    s = str(it.get(platform, "pending"))
    if not (s.startswith("pending") or s.startswith("failed (retry")):
        return False
    slot = it.get(f"slot_{platform}") or it.get("slot")  # UTC ISO strings; the calendar sets slot_<platform>
    return bool(slot) and dt.datetime.fromisoformat(slot) <= now()


def fetch(it, tmp, platform="youtube"):
    p = Path(tmp) / (it["id"] + ".mp4")
    with requests.get(it.get(f"video_url_{platform}") or it["video_url"], stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(p, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return p


def main():
    if publisher.load(MANIFEST.parent.parent / "config" / "overrides.json", {}).get("paused"):
        print("paused by override; nothing posted")
        return
    items = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ts = now().isoformat(timespec="minutes")
    changed = sync_approvals(items)
    for platform in ("youtube", "tiktok"):
        if platform not in ENABLED:
            continue
        if not hot_now(platform):
            print(platform, "outside the hot windows; nothing posted")
            continue
        if posted_last_24h(items, platform) >= CAPS[platform]:
            print(platform, "cap reached; skipping")
            continue
        blocked = [i["id"] for i in items if due(i, platform) and not rights_ok(i)]
        if blocked:
            print(platform, "held by the rights gate:", blocked[:5])
        cands = sorted((i for i in items if due(i, platform) and rights_ok(i)), key=lambda i: -i.get("score", 0))
        if not cands:
            print(platform, "nothing due")
            continue
        it = cands[0]
        with tempfile.TemporaryDirectory() as tmp:
            try:
                path = fetch(it, tmp, platform)
                if platform == "youtube":
                    vid = yt.upload(path, it["title"], it["youtube_description"], it.get("youtube_privacy", "public"))
                    it["youtube"] = f"scheduled {ts}"  # posted only once the YouTube check sees it public
                    it["youtube_url"] = f"https://youtube.com/shorts/{vid}"
                else:
                    pid, status, new_refresh = tiktok.post(path, it["tiktok_caption"])
                    if status == "FAILED":
                        raise RuntimeError("TikTok reports FAILED")
                    it["tiktok"] = f"scheduled {ts} (TikTok status {status}, public page not confirmed)"
                    if new_refresh and new_refresh != os.environ.get("TIKTOK_REFRESH_TOKEN"):
                        print("::warning::TikTok rotated the refresh token; update the TIKTOK_REFRESH_TOKEN secret")
                print("posted", it["id"], "to", platform)
                if it.get("issue"):
                    approvals.mark_posted(it["issue"], [it.get("youtube_url", "")] if platform == "youtube" else ["TikTok"])
            except Exception as e:  # noqa: BLE001 - one bad post must not stop the other platform
                tries = it.get(platform + "_tries", 0) + 1
                it[platform + "_tries"] = tries
                it[platform] = f"failed (retry {tries}/3): {str(e)[:120]}" if tries < 3 else f"failed: {str(e)[:120]}"
                print("::error::", platform, it["id"], e)
        changed = True
    if changed:
        MANIFEST.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
        publisher.record(items)


if __name__ == "__main__":
    main()
