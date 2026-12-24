# Shorts: automatic daily pipeline (no approval)

Owner decision, 23 Dec 2026: "No approval at all". The cloud makes and posts 7 Shorts a day on YouTube and TikTok
through Buffer; the owner's laptop can stay off. Instagram is out of scope (see the end).

## Flow

| When (UTC) | What | Code |
|---|---|---|
| 05:30 daily | `ops.yml` second cron runs `ops.py run --job daily` (170 min timeout) | `cloud/ops.py job_daily` |
| | picks the best reviewed clips (strength 8+, unused, not HIGH TikTok risk, not failed QC before), least-used pillar first | `ops.candidates`, `job_produce(keep_going=True)` |
| | renders each one in the raw style plus the creative edits | `cloud/raw.py render` |
| | runs `factory.qc` + `autoqc.run`; a fail is written to `db/autoqc_rejects.json` and the next clip is tried | `cloud/autoqc.py` |
| | a pass is submitted already approved: release upload, queue entry `pending`, issue labelled `approved` + `auto` | `factory.submit`, `approvals.open_issue(auto=True)` |
| | plans the slots (cap 7 per platform per day, lower if Buffer reported a lower day cap) | `publisher.plan` |
| every hour :20 | `post_buffer` sends the planned posts to Buffer, then confirms them public | `cloud/buffer_post.py` |

The hourly `produce` job does nothing while `approval` is `auto` (the daily job makes the videos).

## Switches (owner)

- `config/publishing.json` `"approval": "auto"` -> back to the GitHub issue gate with `"manual"` (or remove the key).
- `production.daily_videos` (7), `production.max_waiting_per_pillar` (4), `production.creative` (true).
- Stop one video before it goes out: add the label `rejected` on its issue (a later rejection wins).
- Stop everything: `python cloud/ops.py pause`.
- Local check of a day without posting anything: `python cloud/ops.py dry-daily`.

## Automatic QC (hard gate)

On top of `factory.qc` (format, -14 LUFS, black frames, music licence and presence, duplicate footage):

| Check | Fails when | Limits (honest) |
|---|---|---|
| credit | creator name missing from the YouTube description or TikTok caption, or the clip link from the description | |
| reuse | the source clip is in another production or queued video | |
| real_gameplay | creator is Rockstar, or "trailer / official / officiel / bande-annonce / Rockstar Games" in the source, or the reviewer said not GTA VI / official | reads metadata, does not look at the picture |
| edge_text | OCR (2 frames/s) finds text of 5+ letters touching the left or right edge in 2+ frames at the same height on screen | a sign the camera follows stays put and fails (one clip lost); a caption on screen under 1 s can slip through |
| radio_song | reviewer flag `"radio": true`, or 50%+ of the source cut has a steady beat with mostly pitched sound | calibrated on 15 clips and 2 tracks; a song 14 dB under the game sound was NOT caught |
| letterbox | black bars of equal height on both sides (top+bottom or left+right), 5%+ of the picture, held 0.75 s without a break | a dark night frame can look like bars for an instant; only an unbroken stretch fails |
| tiktok_safety | `safety.clip` says HIGH_RISK | blocks TikTok only; YouTube still goes out |

Calibration on the renders of 20-23 Dec (edge_text), looked at by eye: `vci-20261223-trains` (streamer chat overlay
cut on the right) and `vci-20261223-pont` (game subtitle cut on both sides) are real and fail; `vci-20261223-jetski`
(a yacht's name drifting past) passes; `vci-20261222-tremplin` (a "KEROSENE" truck sign the camera follows) fails: a
known false positive. pneu, corvette, voiture, motard pass.

Letterbox, checked by eye on 24 Dec: some sources switch to a cinematic letterbox at the crash (11% of the height).
It fails 2 of the 7 dry-run Shorts (214537, 220105) and the already-made rails, pneu and rampe; night scenes
(220753, police) pass. With it, the daily job just tries the next clip.

Dry run with every rule, 24 Dec (TESTED, laptop, 22 min): 7 Shorts made (vci-20261224-105356 to -111134), each
passing every hard check, after 20 clips were rejected (edge text or letterbox) out of 51 ready. Most rejections are
real: game dialogue subtitles ("Jason: ...", "Vicki: ...") or streamer captions cut by the 9:16 crop. So the daily job
may try 5 clips per video (`limit * 5 + 3`); the first try with `limit * 2 + 3` stopped at 5 of 7.
Follow-up idea, not built: re-place the crop (or redraw game subtitles) instead of dropping those clips.

## Creative edits (raw renderer)

Around the impact second (reviewer's `impact_s`, else the loudest jump in the game sound): 12% zoom punch-in, a white
flash, a 0.6 s stretch at half speed with the game sound slowed, a riser then a hit (our own sounds, `music/make_sfx.py`),
and the hook (reviewer's first, or the shortest when over 34 characters) popping in for 1.8 s. Music stays at 5%
(`MUSIC_MAX_DB = -26`). The mix is brought back to -14 LUFS after rendering (picture copied).

## Buffer "queue full" for YouTube (investigated 23 Dec 2026)

`LimitReachedError` is not a full queue. Buffer's text is "You have already scheduled the maximum number of posts
YouTube allows in a day (N)": a per-day cap for the channel. Evidence in `db/publish_history.jsonl` and `db/ops_log.jsonl`:
N was 2 on 30 Nov and 3 on 7 Dec; on 22 Dec 21:41 UTC Buffer took the first YouTube post for 23 Dec (vci-20261223-motard)
and refused the 2nd; the code then logged "queue full" every hour until the owner scheduled the other six by hand in
YouTube Studio. The old code hid the message and retried the same slot every hour.

Fixed: the cap N is now read from the message into `db/poster_limits.json` (kept 7 days, as Buffer may raise it), the
planner gives that platform no more than N slots a day, and the refused video loses its slot so it moves to a day with
room. What the code cannot fix: if Buffer keeps YouTube at 1-3 a day, YouTube gets 1-3 automatic Shorts a day, not 7.
The YouTube API route stays private until Google's audit passes, so it is no way around this. To check with Buffer
(UNVERIFIED): whether the cap depends on the plan or on the YouTube channel's verification.

## Instagram (not built)

Options to check, all UNVERIFIED for this account: (1) Buffer can post Instagram Reels; because our music is baked into
the file, scheduled posts do not lose it (the library-song problem only concerns Instagram's own music picker); adding
`instagram` to `publisher.PLATFORMS` and the Buffer channel map would reuse this whole pipeline. (2) Instagram's Graph
API (content publishing, media type REELS) for a professional account, with a Meta app review. Both need the owner.
