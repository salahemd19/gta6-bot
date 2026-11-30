"""Read-only: what Buffer really holds for each post (status, dates, public link, error). Runs where BUFFER_API_KEY is."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import buffer_post as B  # noqa: E402

WANTED = ("id", "status", "dueAt", "sentAt", "createdAt", "channelId", "channelService", "externalLink", "error", "schedulingType",
          "shareMode", "isCustomScheduled", "via")


def type_fields(name):
    t = B.gql('query { __type(name: %s) { fields { name type { kind name ofType { name kind } } } } }' % json.dumps(name))["__type"]
    return t["fields"] if t else []


def selection():
    parts = []
    for f in type_fields("Post"):
        if f["name"] not in WANTED:
            continue
        kind = f["type"]["kind"] if f["type"]["kind"] != "NON_NULL" else f["type"]["ofType"]["kind"]
        if kind == "OBJECT":
            sub = f["type"].get("name") or f["type"]["ofType"]["name"]
            inner = [x["name"] for x in type_fields(sub) if x["type"]["kind"] in ("SCALAR", "NON_NULL", "ENUM")][:6]
            parts.append(f"{f['name']} {{ {' '.join(inner)} }}")
        else:
            parts.append(f["name"])
    return " ".join(parts)


def main():
    fields = selection()
    print("post fields:", fields)
    print("channels:", sorted(B.channels()))
    for org in B.gql("query { account { organizations { id } } }")["account"]["organizations"]:
        for c in B.gql("query { channels(input: { organizationId: %s }) { id name service isDisconnected } }"
                       % json.dumps(org["id"]))["channels"]:
            print("CHANNEL", c["service"], c["name"], "disconnected" if c["isDisconnected"] else "connected")
        data = B.gql("query { posts(first: 60, input: { organizationId: %s }) { edges { node { %s } } } }"
                     % (json.dumps(org["id"]), fields))
        for e in data["posts"]["edges"]:
            n = e["node"]
            n.pop("channelId", None)
            print("POST", json.dumps(n, ensure_ascii=False))


if __name__ == "__main__":
    main()
