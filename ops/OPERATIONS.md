# VICECITY INTEL — operations (Phases 5 to 8, 27 Nov 2026)

## Flow
radar (hourly) → engine: ingest and analysis (3 h) → **footage review** → factory (production) → **owner approval** (GitHub issue) → calendar → posting → analytics → reports. `operations` (hourly, and on every approval) supervises it all.

| Part | File | Runs |
|---|---|---|
| Factory | `cloud/factory.py`, `config/templates.json` | `operations` job `produce`, or by hand |
| Narration test render | `.github/workflows/factory.yml` | by hand |
| Calendar and publishing records | `cloud/publisher.py`, `config/publishing.json`, `queue/calendar.json` | every `operations` run |
| Analytics and reports | `cloud/analytics.py`, `db/metrics.jsonl`, `ops/reports/` | hourly / twice a day |
| Orchestrator and control centre | `cloud/ops.py`, `ops/control_center.html` | hourly |

## Running without the laptop (built 27 Nov)
| Piece | Cloud part | One-time setup by the owner | State |
|---|---|---|---|
| Approval on Telegram | `telegram.yml` every 10 min (GitHub may delay it) | Create a bot with @BotFather, copy its token, run `python tools/connect_telegram.py` | **Live** (27 Nov) |
| Footage review | `engine.yml` publishes sheets to branch `review-queue`; `operations` records verdicts from `claude/review-verdicts` | Connect GitHub at claude.ai/connect-github; then create the routine from `ops/cloud_review_prompt.md` | **Live** (27 Nov 22:33, routine VCI footage review, every 3 h; laptop review task disabled) |
| Posting | `cloud/buffer_post.py` in `operations` | Buffer account, connect YouTube and TikTok, API key as secret `BUFFER_API_KEY`; then set `"poster": "buffer"` | Never run against Buffer |
| Music in cloud posts | Original tracks `music/original/` (`music/make_beats.py`), used only when poster is `buffer` | Listen and accept them | Generated |
| YouTube post check | job `verify_youtube` | none | Live |

Videos produced before the switch have no mixed music and are still posted by the laptop task. LinkedIn cannot do approvals (messaging API is partner-only).

## Footage review (added 27 Nov)
`cloud/review.py queue` builds frame sheets (2 clips per image, 16 frames each); the cloud routine judges them every 3 hours (the laptop task `gta6-footage-review` is disabled) and records verdicts with `review.py apply`. It stops while 18 approved clips are waiting. Frames only: sound is not judged. Production then runs in the cloud (`operations`, with French narration); YouTube music is added in the Studio editor at scheduling time unless the file is on the producing machine.

## Production rules
Exported only if: reviewed and kept (`db/reviews.json`), publishable rights, authenticity verified, footage never used. At least 3 clips from 3 different creators. A quality-check failure blocks submission. The YouTube export must contain a licensed music file (`music/files/<track id>.mp3`, not in the repository); TikTok sound is added in TikTok's own picker.

`credited_third_party` counts as publishable by owner decision (26 Nov). It is **not** permission from the creator.

Quality checks: resolution, 9:16, codec and frame rate, duration, audio, decode errors, loudness, true peak, silence, black and frozen frames, subtitle timing and speed, narration present, header branding, source resolution, duplicate footage, music licence and presence, attribution.

## Publishing
Windows (Paris, CET/CEST automatic) differ by platform. Daily caps start at 6 YouTube and 8 TikTok; targets 8 and 12. Raise `level` in `config/publishing.json` when slots are being filled with good videos. Time windows are experiments.
```
python cloud/publisher.py status
python cloud/publisher.py mark <id> youtube posted --url <link>
python cloud/publisher.py hold <id> "reason"      (release <id> to undo)
```
Publishing is blocked for: no approval, unpublishable rights, unresolved authenticity, `factual_issue`, hold, same footage or title. Failed uploads retry 3 times; missed slots are logged and re-assigned. History: `db/publish_history.jsonl`. Errors: `db/publish_errors.jsonl`.

**Temporary (owner, 31 Dec 2026): YouTube Shorts at 2 a day until reach returns.** `daily_limit.youtube: 2` in `config/publishing.json`; narrated videos get the YouTube slots first. TikTok and Instagram stay at 4. To end it, set `daily_limit` back to `{}`.

**Temporary (owner, 31 Dec 2026): raw clips are stopped, both production and posting, on all platforms.** YouTube gets 2 narrated Shorts a day until reach returns. Undo: `release <id>` for held items, `production.enabled: true`.

**Owner, 31 Dec 2026: narrated only.** 4 narrated Shorts a day; raw clips are off (`production.enabled: false`). Line 1 of every script carries a big on-screen stamp. A day can have fewer than 4 when scripts fail the checks.

## Analytics
YouTube readings come from the channel's own API token. TikTok views come from the public profile page (hourly) and Instagram views from Buffer (twice a day), both in `cloud/social_stats.py`; a public video still at 0 to 2 views after 6 h (Instagram 36 h) raises an alert on Telegram. TikTok watch time needs an export: `python cloud/analytics.py import file.csv --platform tiktok`. Checkpoints 1 h, 3 h, 24 h, 7 d. Recommendations need 20 videos with a 24 h reading and 5 per group; medians only; correlations, not causes. Score weights are not changed automatically. Not built: automatic discovery of new creators or topics from results, hook rewriting, pacing changes.

## Backup clock
GitHub starts scheduled runs late (gaps of 6 h on 25 Dec 2026). `clock.yml` (`cloud/clock.py`) runs three times an hour, after
other workflows and on every push of a Claude cloud task, and starts `operations`, the daily job or `narrated` when overdue.

## Manual control
```
python cloud/ops.py pause            stop everything, including cloud posting (commit and push config/overrides.json)
python cloud/ops.py resume
python cloud/ops.py disable produce
python cloud/ops.py run --job calendar
```

## Recovery
- Failed or stale workflow: restarted once automatically, then listed in the `ops-alert` issue.
- Damaged database: `python cloud/contentdb.py restore <backup.zip> --into <folder>`; backups are in the release `backups`.
- Bad state file: delete `db/ops_state.json`; it is rebuilt.

## Tested on 27 Nov
- Factory: local top 3 with music, and a cloud top 3 with French narration (test renders, not published). Both pass with warnings (music or attribution).
- Calendar, gates, retries, CET/CEST, analytics checkpoints, factory gate: unit tests.
- Cloud runs: `operations`, `factory-test`, `backup` succeeded.
- **Not working: YouTube analytics and API posting in the cloud.** The stored refresh token is refused (401).
- Not yet exercised for real: factory submission to an approval issue, a calendar-assigned post, automatic recovery, the alert issue.

## Later on 27 Nov
- First videos produced by the pipeline itself: approval issues 13 and 14 (cloud, French narration; music is added when scheduling).
- YouTube secrets: run `python tools/renew_youtube_secrets.py` from the Claude app terminal (owner only).
- If the laptop sleeps, posting and footage review stop until it wakes.

## Remaining manual work
1. **Renew the Buffer key** every 30 days (alert 5 days before; `buffer_key_expires` in `config/ops.json`).
2. **Approve long videos.** Shorts need nothing: footage review, narration, music, QC and posting run in the cloud.
3. The laptop posting task `gta6-daily-7-posts` is off since 25 Dec 2026; `ops/daily_posting.md` is the emergency runbook.
4. **Writer network access**: its cloud environment blocks guide websites, so scripts only say what the footage shows.
5. **Instagram warm-up** (follows, likes, comments): by hand from Chrome, no cloud route.
6. TikTok watch time and retention (views, likes and comments are automatic, job `social_stats`).
7. Speech in other languages is not translated into French subtitles.
8. The control centre page in Claude is a snapshot; it updates when republished.

## Narrated Shorts in the cloud (25 Dec 2026)

| When (UTC) | Where | What |
|---|---|---|
| 20:40 | `narrated.yml` job `queue` | `cloud/narrated.py publish`: 24 clips and their frame sheets on the branch `narration-queue` |
| 22:30 | Claude cloud task "VCI narration writer" | follows `ops/cloud_narration_prompt.md`, pushes `scripts/latest.json` on `claude/narration-scripts` |
| 02:10 | `narrated.yml` job `make` | checks every field, VoxCPM2 voice, edit, automatic QC, queue (`production.narrated_daily`, 4) |
| hourly | `ops.yml` | `cloud/youtube_post.py` uploads to YouTube directly (publish time = slot); Buffer posts TikTok and Instagram |

Try it without publishing: `gh workflow run narrated.yml -f job=make -f dry=true`, then watch the artifact `narrated-dry`.
Stop it: `production.narrated_daily: 0`, or pause everything (`/pause` on Telegram).
