# Laptop agent (Claude in Chrome) - runbook

Runs on the owner's laptop at each slot. Fallback: Buffer sends a phone reminder `fallback_minutes` (10) after the
slot (cloud, works with the laptop off); the Telegram kit follows with video, caption and a "Published" button.

For the due item (queue/manifest.json, `slot_<platform>` <= now, status not posted):
1. Fresh Chrome tab. Open TikTok Studio / YouTube Studio (signed in as the owner). Never type passwords or codes.
2. Upload the video (`video_url`), paste caption / title + description from `package()`.
3. MANDATORY, never skip (owner, 8 Dec: "why you always forget"): add a platform sound on EVERY platform before
   publishing. TikTok Studio: "Sons" button next to the preview -> pick a sound -> lower its volume. YouTube: add a
   track the same way where the upload or Studio editor offers it. If a platform offers no way to add a sound, say so
   to the owner BEFORE publishing and let the owner decide; never publish silently without it. Then publish.
   **VOLUME RULE (owner):** a platform sound is added at 15% volume at most, so the clips' own sound stays clearly
   audible (TikTok editor: Audio panel on the sound track, set Volume down before saving; 15% is about -16 dB).
   Only when the clips carry no sound of their own may the platform sound be louder (up to 100%).
4. Copy the public URL, then run: `python cloud/publisher.py mark <id> <platform> posted --url <url>` and
   `python cloud/save.py "posted <id> <platform>" queue/manifest.json`.
5. Cancel the Buffer reminder so the phone is not alerted: audit workflow `cancel_<platform>` for the issue.
6. Blocked (CAPTCHA, bot check, login, error)? Stop, change nothing. The phone reminder arrives on its own.
