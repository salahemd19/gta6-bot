"""The owner's Telegram answer about a long video, passed on to the Long-Form Studio (branch longform-cloud).

The preview is sent there with buttons "lf:ok:<id>:<version>" and "lf:no:<id>:<version>". telegram_bot.handle has already checked that the
answer comes from the owner's own chat. Yes = the version shown is uploaded and scheduled for the slot written in that preview."""
import os
import re

import requests


def parse(data):
    """'ok:lf012:1a2b3c4d' -> ("lf012", True, "1a2b3c4d"); None when it is not a valid answer."""
    m = re.fullmatch(r"(ok|no):(lf\d{3,4}):([0-9a-f]{12})?", data)
    return (m[2], m[1] == "ok", m[3] or "") if m else None


def dispatch(payload):
    repo = os.environ.get("GITHUB_REPOSITORY", "salahemd19/gta6-bot")
    requests.post(f"https://api.github.com/repos/{repo}/dispatches", timeout=30,
                  headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json"},
                  json={"event_type": "longform-answer", "client_payload": payload}).raise_for_status()


def answer(data):
    got = parse(data)
    if not got:
        return None
    pid, yes, version = got
    dispatch({"id": pid, "yes": yes, "version": version})
    return (f"✅ {pid} : oui reçu. Je la programme sur YouTube, confirmation avec l'heure dans quelques minutes." if yes
            else f"❌ {pid} : non reçu. Elle ne sera pas mise en ligne.")
