"""Competitor tracker: dated snapshots of what is winning on public GTA 6 Shorts pages (no scraping of accounts, no copying).

  python cloud/competitors.py add SNAPSHOT.json   [{"title","views","source"}...] read from a public hashtag / channel page
  python cloud/competitors.py report              median, outliers (multiple of the snapshot median) and title patterns

A snapshot is a list collected by hand or with the browser pane. Outliers are measured against the snapshot's own median,
because the public pages carry no channel data. Patterns are a judgement about titles, not a claim about why a video worked.
"""
import datetime as dt
import json
import re
import statistics
import sys
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "db" / "competitors.json"
PATTERNS = {
    "matchup/question": r"\?| vs | or |who |which ",
    "named character": r"lucia|jason",
    "challenge/prank": r"challenge|prank|method|save|escape",
    "fail/funny": r"fail|funny|he thought",
    "hashtags only": r"^[#\s\w]*$",
}


def load():
    return json.loads(DB.read_text(encoding="utf-8-sig")) if DB.exists() else {"snapshots": []}


def add(rows, source="public page"):
    data = load()
    data["snapshots"].append({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "source": source,
                              "videos": [{"title": r["title"], "views": int(r["views"])} for r in rows]})
    DB.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(rows)


def report():
    snap = load()["snapshots"][-1]
    v = snap["videos"]
    med = statistics.median(x["views"] for x in v)
    out = {"at": snap["at"], "n": len(v), "median_views": med,
           "outliers": sorted(({"title": x["title"][:70], "multiple": round(x["views"] / med, 1)} for x in v
                               if x["views"] >= 2 * med), key=lambda o: -o["multiple"])[:8], "patterns": {}}
    for name, rx in PATTERNS.items():
        hit = [x["views"] for x in v if re.search(rx, x["title"].lower())]
        if len(hit) >= 3:
            out["patterns"][name] = {"n": len(hit), "median_vs_snapshot": round(statistics.median(hit) / med, 2)}
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["add"]:
        print(add(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig"))), "videos stored")
    else:
        print(json.dumps(report(), ensure_ascii=False, indent=1))
