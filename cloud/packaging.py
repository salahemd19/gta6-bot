"""Titles, descriptions and tags that follow the yt-package / yt-seo rules, checked before a video is submitted.

Rules (from the owner's yt-* skills): title <= 60 characters, at most 2 all-caps words besides GTA, no vague hype word,
no emoji, a concrete number or name, and the title must not promise anything the footage does not show - a compilation
is named for what it is (a ranking of N moments), never for one of its clips.
"""
import re

VAGUE = {"insane", "crazy", "unbelievable", "epic", "amazing", "wild", "crazy", "shocking", "mind-blowing"}
TAGS = "GTA 6, GTA VI, GTA 6 gameplay, GTA 6 clips, Vice City, Leonida, Kick clips"
EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿]")


def issues(title):
    t = EMOJI.sub("", title).strip()
    out = []
    if len(t) > 60:
        out.append("longer than 60 characters")
    caps = [w for w in re.findall(r"[A-Za-z]{2,}", t) if w.isupper() and w not in ("GTA", "VI", "FPS", "NPC")]
    if len(caps) > 2:
        out.append("more than 2 all-caps words")
    if any(w.lower() in VAGUE for w in re.findall(r"[A-Za-z-]+", t)):
        out.append("vague hype word")
    if not re.search(r"\d", t):
        out.append("no concrete number")
    return out


def hook_score(hook):
    """Cheap gate that mirrors the yt-script rules: short, concrete, a question beats a statement, no hype words, no spoiler
    verbs that give the outcome away. 0-100; only used to pick the best of the reviewer's three hooks."""
    h = EMOJI.sub("", hook).strip()
    words = re.findall(r"[A-Za-z0-9'-]+", h)
    s = 50
    s += 15 if 3 <= len(words) <= 6 else (-10 if len(words) > 8 else 0)
    s += 15 if h.endswith("?") or " OR " in h.upper() or " VS " in h.upper() else 0
    s -= 20 if any(w.lower() in VAGUE for w in words) else 0
    s += 10 if re.search(r"\d", h) or any(w.lower() in ("lucia", "jason") for w in words) else 0
    s -= 10 if len(h) > 40 else 0
    return max(0, min(100, s))


def best_hook(hooks):
    return max(hooks, key=hook_score) if hooks else ""


def sentence(text):
    """HE FLEW OFF THE BIKE -> He flew off the bike (the hook is shouted on screen, spoken softly in the title)."""
    t = EMOJI.sub("", text).strip()
    return t[:1].upper() + t[1:].lower().replace("gta", "GTA") if t.isupper() else t


BRIDGE = ["Wait for it", "Watch the end", "Look closely"]  # second on-screen beat at ~2.3 s, where viewers start to leave

NOUN = {"RACING & VEHICLES": "vehicle", "VIRAL MOMENTS & CHAOS": "chaos", "MAP & SECRET DISCOVERIES": "map",
        "CHEATS, TIPS & MONEY": "cheat", "CHALLENGES & EXPERIMENTS": "challenge", "LEONIDA LIFE & DETAILS": "Leonida"}


def title(hook, n, category=None):
    """Ranking of n clips: named for what it is. A single clip: its own hook, sentence case, with the game name."""
    if n > 1:  # question/matchup pattern (yt-viral); the pillar word keeps two videos from sharing one title
        return f"Which GTA 6 {NOUN.get(category, 'moment')} moment wins? Ranking {n}"
    t = f"{sentence(hook)}: GTA 6"
    if issues(t) and issues(t) != ["no concrete number"]:
        return "GTA 6 moment from a Kick stream"
    return t


def description(action, n, cta, credits, voice_line, hashtags):
    first = (f"{n} GTA 6 moments from Kick streams, ranked #{n} to #1." if n > 1 else action)
    return f"{first}\n{cta} \U0001F447\n\U0001F3A5 Creators (Kick): {credits}{voice_line}\n{hashtags}"
