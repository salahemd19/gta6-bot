"""Run this yourself, once: connect your TikTok account (@vicecity_intel1) to the pipeline for a private test.

  python tools/connect_tiktok.py

1. It asks for the TikTok app's client key and secret (from developers.tiktok.com > your app). Typing is hidden.
2. It opens TikTok's consent page. Sign in as the account and approve.
3. The callback page shows a code: paste it back here.
4. The login token is stored as the GitHub secret TIKTOK_REFRESH_TOKEN. Nothing secret is printed or saved on disk.

The redirect address https://salahemd19.github.io/gta6-bot/callback.html must be registered in the TikTok app.
"""
import re
import secrets
import subprocess
import sys
import urllib.parse
import webbrowser
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from connect_telegram import clear_clipboard, clipboard  # noqa: E402
from renew_youtube_secrets import REPO, github_signed_in  # noqa: E402

REDIRECT = "https://salahemd19.github.io/gta6-bot/callback.html"


def main():
    if not github_signed_in():
        sys.exit("GitHub is not signed in here. In this window run: gh auth login   (then run this again)")
    print("Everything is read from the clipboard: you only copy, then press Enter. Never type or paste anything here.")
    print("Use the SANDBOX keys: developer page > the app > Sandbox tab > Credentials.")
    key = sys.argv[1].strip() if len(sys.argv) > 1 else ""   # the client key is not secret: it is given on the command line
    if not re.fullmatch(r"[A-Za-z0-9]{12,20}", key):
        sys.exit("Give the sandbox client key (short, about 16 characters) after the script name.")
    input("1/2  COPY the sandbox CLIENT SECRET (the long one, 32 characters), then press Enter: ")
    secret = clipboard().strip()
    clear_clipboard()
    if not re.fullmatch(r"[A-Za-z0-9]{28,40}", secret):
        sys.exit(f"The client secret should be about 32 characters, the clipboard held {len(secret)}. Rerun.")
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": key, "scope": "user.info.basic,video.publish,video.upload", "response_type": "code",
        "redirect_uri": REDIRECT, "state": secrets.token_urlsafe(12)})
    print("Opening TikTok's consent page. Sign in as the account, approve, then copy the code the page shows.")
    webbrowser.open(url)
    input("2/2  On the page that opens: sign in, approve, then COPY the code it shows, and press Enter here (fast: codes expire): ")
    code = urllib.parse.unquote(clipboard().strip())
    clear_clipboard()
    if len(code) < 30 or " " in code:
        sys.exit(f"The clipboard does not hold the code ({len(code)} characters). Rerun.")
    r = requests.post("https://open.tiktokapis.com/v2/oauth/token/", timeout=30, data={
        "client_key": key, "client_secret": secret, "code": code, "grant_type": "authorization_code", "redirect_uri": REDIRECT})
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code >= 400 or "refresh_token" not in body:
        sys.exit(f"TikTok refused: {body.get('error')} - {str(body.get('error_description'))[:150]}")
    # The production app is still in review, so this uses the app's SANDBOX keys: stored under their own names so the
    # production secrets are never overwritten.
    for name, value in (("TIKTOK_SANDBOX_CLIENT_KEY", key), ("TIKTOK_SANDBOX_CLIENT_SECRET", secret),
                        ("TIKTOK_SANDBOX_REFRESH_TOKEN", body["refresh_token"])):
        saved = subprocess.run(["gh", "secret", "set", name, "--repo", REPO], input=value, text=True, capture_output=True)
        if saved.returncode:
            sys.exit(f"Could not save {name}: {saved.stderr.strip()[-200:]}")
    print("saved the TikTok sandbox secrets for open_id", body.get("open_id"))
    print("Done. Tell Claude, so the private test can run.")


if __name__ == "__main__":
    main()
