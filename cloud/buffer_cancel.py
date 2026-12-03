"""Cancel posts still waiting in Buffer, on the owner's explicit decision. Never touches a published post.

  python cloud/buffer_cancel.py tiktok 18 19 23      cancel those videos' scheduled TikTok posts
Env: BUFFER_API_KEY.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import buffer_post as B  # noqa: E402
import publisher as P  # noqa: E402


def status(post_id):
    return B.gql("query { post(input: { id: %s }) { status } }" % json.dumps(post_id))["post"]["status"]


def delete(post_id):
    out = B.gql("mutation Delete($input: DeletePostInput!) { deletePost(input: $input) { __typename "
                "... on MutationError { message } } }", {"input": {"id": post_id}})["deletePost"]
    if "Success" not in out["__typename"]:
        raise RuntimeError(f"{out['__typename']}: {out.get('message')}")


def cancel(platform, issues, again=False):
    """again=True: the video stays approved and goes back to waiting for a new slot (sent again as a notification)."""
    results = {}
    for number in issues:
        items = P.load(P.MANIFEST, [])
        item = next((i for i in items if i.get("issue") == int(number)), None)
        post_id = item and item.get(f"{platform}_buffer_id")
        if not post_id or P.kind(item.get(platform)) != "scheduled":
            results[number] = "nothing waiting in Buffer"
            continue
        try:
            state = str(status(post_id)).lower()
            if state != "scheduled":
                results[number] = f"left alone: Buffer says '{state}'"
                continue
            delete(post_id)
        except RuntimeError as e:
            results[number] = f"FAILED: {str(e)[:150]}"
            continue
        item[platform] = "pending" if again else "rejected by owner: cancelled before publication (high TikTok risk)"
        item.pop(f"{platform}_buffer_id", None)
        item.pop(f"slot_{platform}", None)
        P.save(P.MANIFEST, items)
        results[number] = "taken back, waiting for a new slot" if again else "cancelled"
    P.record()
    return results


def retire(platform, issues):
    """The owner (or Claude in Chrome) already published the video by hand: delete its waiting Buffer post so no phone
    reminder follows. Only items already recorded as posted; a post Buffer has already sent is left alone."""
    results = {}
    for number in issues:
        items = P.load(P.MANIFEST, [])
        item = next((i for i in items if i.get("issue") == int(number)), None)
        post_id = item and item.get(f"{platform}_buffer_id")
        if not post_id:
            results[number] = "nothing waiting in Buffer"
            continue
        if P.kind(item.get(platform)) != "posted":
            results[number] = "left alone: not recorded as posted"
            continue
        try:
            state = str(status(post_id)).lower()
            if state != "scheduled":
                results[number] = f"left alone: Buffer says '{state}'"
                continue
            delete(post_id)
        except RuntimeError as e:
            results[number] = f"FAILED: {str(e)[:150]}"
            continue
        item.pop(f"{platform}_buffer_id", None)
        P.save(P.MANIFEST, items)
        results[number] = "Buffer reminder deleted"
    return results


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a not in ("--again", "--retire")]
    if "--retire" in sys.argv:
        out = retire(args[0], args[1:])
        for k, v in out.items():
            print("video", k, v)
        raise SystemExit(1 if any(v.startswith("FAILED") for v in out.values()) else 0)
    out = cancel(args[0], args[1:], again="--again" in sys.argv)
    for k, v in out.items():
        print("video", k, v)
    if any(v.startswith("FAILED") for v in out.values()):
        raise SystemExit(1)
