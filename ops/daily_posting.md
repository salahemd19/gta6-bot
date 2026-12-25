# Daily posting by hand from Chrome

Owner rule (24 Dec 2026, replaces 7 a day): **4 Shorts per day on YouTube, 4 on TikTok, 4 Reels on Instagram.**
Narrated videos count towards the 4; raw clips fill the rest, best ones first. The owner needs no per-Short approval
(23 Dec 2026), but the automatic QC stays a hard block. Never fill the count with a rejected, reused or held clip: post
fewer and say so.

**This is the fallback.** Since 25 Dec 2026 the cloud makes the videos (`narrated.yml` up to 2 narrated, `ops.yml` the rest) and
posts them through Buffer on every platform listed in `db/buffer_channels.json`. Buffer works again since
25 Dec 2026 and reaches YouTube, TikTok and Instagram, but takes only a few YouTube posts per day (`db/poster_limits.json`:
1 on 25 Dec). So each morning: pull, count per platform what the manifest already has `scheduled` or `posted` for today
(Buffer's own posts included), and add by hand only what is missing to reach 4, which is mostly YouTube. Never post an item
that has `<platform>_buffer_id`, `<platform>_uploading`, `scheduled` or `posted` for that platform, and `P.mark` each post at once.
On TikTok and Instagram leave alone a video whose slot is later today: the cloud sends it. Add one there only if the
cloud has nothing planned for the place.
Narrated videos (`"type": "narrated"`) go first, in the evening slots.

**Record Instagram too**, or the cloud will post the same Reel again once Instagram is connected in Buffer:
`P.mark(id, "instagram", "scheduled", at="...+00:00")` right after scheduling it.

## Which clips

1. `git pull --ff-only`. The cloud makes 4 raw Shorts at 06:30 Paris (`ops.yml`). They are the newest entries of
   `queue/manifest.json`: use those with `approved_by`, no hold, and no `youtube` / `tiktok` posted or scheduled state.
2. Count what is already scheduled today on each platform (YouTube Studio Shorts tab, TikTok Studio content list, Meta
   scheduled + published posts). Post only what is missing to reach 4. This count is also the guard against duplicates.
3. Look at each `sheet_url` picture before using a clip. Skip cut subtitles, black frames, Rockstar trailer footage.
4. Download `video_url` (YouTube, Instagram) and `video_url_tiktok` (TikTok) to `work/upload/<day>/`. Chrome accepts
   about 10 MB per file: compress larger ones with two-pass ffmpeg to about 9.7 MB, 1080x1920 60 fps, and check a frame.

## Times (Paris)

Windows 12:00-13:30, 15:30-17:30, 18:30-22:00. At least 40 min apart on YouTube and Instagram, 60 min on TikTok.

25 Dec 2026, already scheduled: YouTube 12:30, 18:00, 21:00; TikTok 12:45, 18:15, 21:15; Instagram 13:00, 18:30, 21:30.
One raw clip to add: YouTube 15:45, TikTok 16:00, Instagram 16:15. Unused raw clips stay ready for the next days.

Usual day: YouTube 12:30, 15:45, 18:00, 21:00; TikTok 15 min later; Instagram 30 min later.

If a time is less than 30 min away, move it to the next free time that respects the gaps.

## Recipes

Use `file_upload` on the page's file input. Always check date, time and credit on screen before the final click. Never
click it while "Maintenant" / "Partager" (publish now) is selected. If the page freezes (CPU at 100 %), wait, then retry;
check the scheduled list before uploading again.

**YouTube** (channel VICECITY INTEL, `UCEomwlv9XMvzft7aEuWUJtQ`; never the personal channel):
`https://studio.youtube.com/channel/UCEomwlv9XMvzft7aEuWUJtQ/videos/upload?d=ud`. Title = `title`, description =
`youtube_description`, `[name=VIDEO_MADE_FOR_KIDS_NOT_MFK]`, `#next-button` three times,
`#second-container-expand-button`, then date and time in `ytcp-datetime-picker`, `#done-button`. If a dialog says checks
are still running, click OK. Wait for "Vidéo programmée" and note the link.

**TikTok**: `https://www.tiktok.com/tiktokstudio/upload?from=webapp`. The file input is hidden: set `display:block`.
Caption = `tiktok_caption`, ending in a space. Click `input[value=schedule]` by script and wait for `.Picker__value`.
Pick the day in the calendar, the time in `.TimePicker__column`. Wait for "Importé" and "Aucun problème constaté", then
Programmer. The content list can lag: reload it before believing a post is missing. Do not accept the terms banner.

**Instagram**: `https://business.facebook.com/latest/reels_composer?asset_id=1569103486281353&business_id=1452729240277190`.
"Ajouter une vidéo" creates a detached file input: patch `HTMLInputElement.prototype.click` first so that it is appended
to the page. Caption = `tiktok_caption`. Suivant twice, Programmer, type hour and minutes, pick the day, wait for
"en toute sécurité", then Programmer. No library song (the music is already in the file at 5 %).

## After posting

- For each clip: `sys.path.insert(0,'cloud'); import publisher as P; P.mark(id, 'youtube'|'tiktok', 'scheduled', url=...,
  at='<UTC>+00:00')`, so that the cloud does not post it twice.
- Add the Reels to the log in `ops/instagram_warmup.md`.
- Save with `GH_TOKEN=$(gh auth token) PYTHONUTF8=1 python cloud/save.py "msg" <paths>`.
