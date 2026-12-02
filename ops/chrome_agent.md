# Laptop agent (Claude in Chrome) - runbook

Runs on the owner's laptop at each slot. Fallback: Buffer sends a phone reminder `fallback_minutes` (10) after the
slot (cloud, works with the laptop off); the Telegram kit follows with video, caption and a "Published" button.

For the due item (queue/manifest.json, `slot_<platform>` <= now, status not posted):
1. Fresh Chrome tab. Open TikTok Studio / YouTube Studio (signed in as the owner). Never type passwords or codes.
2. Upload the video (`video_url`), paste caption / title + description from `package()`.
3. Add a platform sound if the editor offers it; otherwise keep the baked music. Publish.
4. Copy the public URL, then run: `python cloud/publisher.py mark <id> <platform> posted --url <url>` and
   `python cloud/save.py "posted <id> <platform>" queue/manifest.json`.
5. Cancel the Buffer reminder so the phone is not alerted: audit workflow `cancel_<platform>` for the issue.
6. Blocked (CAPTCHA, bot check, login, error)? Stop, change nothing. The phone reminder arrives on its own.
