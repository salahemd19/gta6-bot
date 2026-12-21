# VICECITY INTEL - Long-Form Studio: technical implementation report (2026-12-04)

Branch `longform-studio` (a separate git worktree off `origin/main` 8424977). Nothing in the Short-Form Studio was
modified: every change is a new file. The Short-Form `dev` checkout and its uncommitted music-tracker work were not
touched.

## 1. Architecture

| Piece | Where | Shared with Short-Form? |
|---|---|---|
| Package | `longform/` (common, skills, research, scoring, script, music, thumbs, narrate, render, publish, analytics, bridge, dashboard, studio) | no |
| Settings | `config/longform.json` | no |
| Queue + status machine | `queue/longform_manifest.json`, `longform/common.py` (17 statuses, legal transitions only) | no (`queue/manifest.json`, `cloud/states.py` untouched) |
| Data | `db/longform/` (research, ideas, backlog, projects, skill_runs, metrics, music_log, shorts_suggestions) | no |
| Dashboards | `ops/longform_studio.html`, hub `ops/studios.html` (links the existing `ops/control_center.html`) | hub only links |
| Tests | `tests/test_longform.py` (20 tests) | runs with the existing suite |
| Read-only reuse | `music/library.json`, `db/topics.json`, `db/reviews.json`, `db/clips.json`, `bot/yt.py` token helper, `cloud/analytics.py` read helper, `docs/logo.jpg` | read only |

`longform/common.py` refuses to write any Short-Form file (manifest, publishing slots, templates, states, metrics,
productions, publish history, music usage log); a test proves it.

Pipeline: RESEARCH -> OPPORTUNITY -> IDEA SCORING -> SCRIPT -> SEO -> THUMBNAIL -> PRODUCTION -> QC -> PUBLISHING PREP ->
owner approval -> ANALYTICS -> OPTIMIZATION. CLI: `python -m longform.studio --help`.

## 2. The 11 installed YouTube skills

All 11 SKILL.md files and their 6 tools were read. Six ship a runnable tool and are called by the pipeline itself
(`longform/skills.py`, every call logged in `db/longform/skill_runs.jsonl`); five are judgement skills run by Claude
in a session, their outputs kept in `db/longform/skill_runs/`.

| Skill | Stage | Executed for the prototype? | What it contributed |
|---|---|---|---|
| yt-audit | opportunity | YES (titles via title.py, metrics). Thumbnail/first-15 s/retention parts NOT run: no long-form thumbnails, video files or retention curve | The one fix: launch long-form in English with one investigation format; the last ten Shorts titles are one French all-caps shape |
| yt-viral | research | YES, `swipe.py` on 37 public videos / 3 channels | Outliers 14.8x, 9.7x, 6.5x...; shared structure = "a game you own hides something"; tool classed 7/8 titles Unclassified (limit reported) |
| yt-plan | publishing | YES, as a DRAFT: its two questions (hours, best day) are unanswered | Fortnight: 1 anchor + 1 cheap follow-up + 3 Shorts from the anchor; cost estimate |
| yt-script | script | YES, `hookscore.py` on 3 rounds of hooks (13 hooks) | Round 1 all WEAK (38-52); final A=67, B=64 WORKABLE (The Warning) |
| yt-package | seo / thumbnail | YES, `title.py` on 10 titles + 5 title/thumbnail pairs | Kept 5 titles (all 100 after the we/I fix); dropped "PANTHER REAL?" (duplicate) and two titles that promised unfilmed results |
| yt-seo | seo | YES (rules applied in `publish.prepare`) | 2-line lead, 12 tags, query test: "gta 6 animals / alligator / black panther" all covered |
| yt-chapters | seo / publishing | YES, `chapters.py` on the whisper transcript of the render | 10 valid boundaries matching the script chapters within ~1 s |
| yt-edit | production | YES, `deadair.py` on the same transcript | Flags the 1.2 s beat gaps and TTS pauses; floor raised to 0.6 s for long-form |
| yt-shorts | publishing | YES (picks + `hookscore.py` x2 rounds) | 4 Shorts suggested; hooks 59/57/55 WORKABLE, 54 WEAK |
| yt-retention | analytics | Integration only: `retention.py` ran in a test on a SYNTHETIC curve. Not executed on real data: no long-form video exists yet | Wired to `longform.analytics.retention()` |
| yt-comment | analytics | NOT EXECUTED: no long-form comments exist | Planned for the lf001 follow-up ("your claims, tested") |

Voice profile `~/.claude/youtube/voice.md` did not exist; it was inferred from the channel's published titles,
captions and CTA lines and written there (marked inferred - correct it).

Known skill-tool issues found: `title.py`/`hookscore.py` read files with the system codec (mojibake on Windows) -
the bridge sets PYTHONUTF8=1. `title.py` counts "6" in "GTA 6" as a concrete figure in every title.

## 3. Prototype lf001 - "We Tested 7 Claims About GTA 6's Animals"

Why: idea score 81/100 (PRIORITY). Wildlife demand is proven (2.5M, 425k, 236k, 210k views in 2 weeks) while
behaviour TESTS are almost absent (83 and 190 views). Police/wanted system (saturated: 8 videos >100k in 14 days),
secrets lists, patch rundowns, the Tommy Vercetti egg and NPC-following were rejected or deprioritised.

Deliverables in `db/longform/projects/lf001/`: `script.json` / `script.md` (3 hooks, 7 claims with labels, sources and
protocols, 12 beats with ON SCREEN direction, overlay text, music cues), `th/` (3 concepts, feed-size sheet),
`edit_plan.json`, `package.json` + `package_meta.json`, `r/` (animatic, captions, QC), Shorts suggestions.

The tests have NOT been filmed: no claim is labelled TESTED, and the 8 `[RESULT ...]` slots keep the project at
FOOTAGE_NEEDED; `studio approve` refuses it. The render is an ANIMATIC (cards + draft Windows voice + whisper captions
+ the channel's own music bed), stamped NOT FOR UPLOAD.

## 4. Status classification

**WORKING AND TESTED**
- Separate queue and status machine; refusal to write Short-Form files; approval cannot be skipped
- Research store (facts with status + sources, saturation evidence), yt-viral outliers
- Idea scoring /100 with saturation override and hard rejects; prioritised backlog (8 ideas, 2 rejected)
- Script engine: label/source rules, TESTED-needs-result, open results block approval, banned words, no padding
- Hook scoring and title linting through the installed skill tools
- Thumbnail generator (3 concepts, contrast check, feed-size preview) - mockups until capture frames exist
- Long-form music plan per section (YouTube-approved tracks only, separate usage log)
- 16:9 render: cards or footage per beat, centred push-in, captions, ducked bed, chapter sfx, -14 LUFS; QC (8 checks)
- Whisper captions with a script glossary; yt-chapters and yt-edit on the real transcript
- Publishing package: chapters rules, query test, tags, quota vs Shorts reserve
- Long-form analytics import from a Studio export: on the real channel export, 88/88 Shorts were skipped
- Dashboards (served over HTTP and checked in a browser: images and video load)

**IMPLEMENTED BUT NOT FULLY TESTED**
- Render with real gameplay footage end to end (footage mapping and frame handling are tested on synthetic clips)
- Piper narration path (Piper is not installed on this PC; the Windows voice was used for the draft)
- YouTube Analytics API collection, traffic sources, publication confirmation (no long-form video exists yet)
- The gated private upload (deliberately never executed)

**FOOTAGE LIBRARY (2026-12-05)** - `longform/footage.py`, bar in `ops/FOOTAGE_REVIEW.md`
- The owner has no console and no captures: every frame comes from online footage, measured (resolution, bitrate,
  black/frozen/static share, streamer-camera crop >= 66 % width) and then reviewed on a 12-frame sheet
- 87 candidates: 21 usable (strength >= 7), 8 weak, 58 rejected. All 21 usable clips are Rockstar's official trailer
  footage (credited "Rockstar Games"): flamingos over a swamp, an alligator walking into a store, an alligator pulled
  from a pool, an iguana on a road, a wing-walker biplane, a dirt-bike jump off a train track, a vault heist...
- 0 of 33 streamer clips from the Shorts pool passed review: most were nudity, strip clubs or story cutscenes, and 7
  streamer cameras were not detected by the face finder (the review caught them). Their creators now score lower
- Consequence for lf001: "We Tested 7 Claims" cannot be filmed. With library footage only, claims can be CONFIRMED
  (official footage, primary source) or COMMUNITY DISCOVERY (credited clip), never TESTED
- lf001 REWRITTEN (2026-12-05): "GTA 6 Has 170 Animals. The Trailers Show 11 Seconds". A frame count of Rockstar's
  four main videos (376.7 s, 2 fps + scene cuts, checked by eye): six animal shots, about 11 s. The flamingo shot hides
  at least two alligators in the grass (the "Did you catch it?" beat). The seven community claims stay labelled
  (2 COMMUNITY DISCOVERY, 5 UNVERIFIED); no TESTED claim, no [RESULT] slot. 14 beats, 783 words, hook 73 STRONG,
  title 100/100 with thumb "WE COUNTED" (real CCTV frame, contrast 14.3). Render: Rockstar clips each cut to their
  reviewed window and credited, then the beat card; `"graphic": true` beats are finished cards, not missing footage;
  `"atmosphere": true` clips are credited "atmosphere, not the claim". The description no longer says "captured on
  PS5" unless the project has its own capture
- Render 2026-12-05: `lf001_final.mp4`, 5:01, Piper voice (same as the Shorts), -14.4 LUFS, QC 8/8, status
  QC_PASSED. Annotated stills (`st/`, rebuilt by `st/build_stills.py`) hold each animal beat after its clip: circles
  on the alligators in the grass, the pool post lifted above the caption band, both seagulls, the iguana checklist and
  a tally timeline. Captions now take the script's words with whisper's timings (0 words outside the script, was 51)
- 2026-12-06: every beat has a finished visual. Boards for the method (a wall of 12 real trailer frames), the four
  unverified claims with their sources, the Mesocosm credit, the Skunk Ape checklist, the scoreboard and the end screen
  (left and right kept empty for YouTube's end-screen elements). No plain title card is left
- Render speed: beat segments, Piper voices and the whisper transcript are cached on their inputs, so a re-render only
  rebuilds what changed; the final encode uses preset "faster" (CRF 18, SSIM 0.997 against "medium"). A full studio
  render with QC went from about 4-5 minutes to 53 s
- 2026-12-07 narration voice: the owner wants a human voice on every video. Engines in order (config
  `narration`): own recording > Chatterbox (Resemble AI, MIT; US-male timbre from a synthetic Kokoro reference clip, its
  audio watermark kept) > Kokoro > Piper/Windows. Piper and Windows renders are marked draft and cannot be approved or
  uploaded. Chatterbox runs in its own venv (`shared/voices/.venv-chatterbox`, outside git) so PyTorch never touches
  the Shorts environment; about 5x slower than real time on this CPU, cached per beat
- 2026-12-07 shared Python: the Short-Form raw format added RapidOCR, which pulled `opencv-python` 5.1; OpenCV 5
  dropped `CascadeClassifier`, which the footage library's facecam gate uses. `opencv-python` is now 4.14.0.94 (the same
  version as the headless package); RapidOCR needs only >= 4.5 and was checked to still read text. Keep OpenCV below 5
- Left for the owner: watch the final, then `studio approve lf001`; the upload stays private and needs
  `--i-am-the-owner`. Music is the channel's own bed

**AVAILABLE BUT NOT CONNECTED**
- Weekly research job `.github/workflows/longform-research.yml` (Mondays 05:15 UTC, `longform/collect.py`, YouTube
  Data API with the existing `YT_API_KEY` secret, capped at 1,400 units): topic saturation, competitor outliers,
  re-scored backlog, dashboard. Tested against a fake API; its first live run happens on GitHub
- CapClip montage (required before any long upload), for a script with `"montage": true`: write the edit in
  `projects/<id>/edit.json`, run `python longform/capclip_project.py <id>`, start `longform/capclip_server.py <id>`, then in
  the editor page `m = await import('/loader.js')`, `await m.load()` (a normal editable CapClip project) and
  `await m.exportTo('<id>_capclip.mp4')`; finally `studio finish <id> --export ../long-form/exports/<id>_capclip.mp4`

**REQUIRES EXTERNAL SERVICE**
- YouTube Data API upload (existing OAuth; Google locks API uploads private until the project audit passes)
- YouTube Analytics API (scope already authorised); impressions/CTR/returning viewers need the Studio export

**REQUIRES MANUAL ACTION**
- ~~Capture the 7 protocols on PS5~~ - not possible (no console, 2026-12-05); lf001 was rewritten around official
  footage instead (see FOOTAGE LIBRARY)
- Record the narration yourself (`vo/beat_<n>.wav`) or install Piper; the Windows voice is draft only
- Real thumbnail frames from capture; final music pick in YouTube's Audio Library
- Set each Short's Related video in Studio; review `~/.claude/youtube/voice.md` (still inferred)
- Done 2026-12-04: primary source for "170+ species" linked (Game Informer exclusive, 28 Sep 2026; the script now says
  "more than 60 birds", as the source does); yt-plan answered (0 owner hours, Thursday from the channel's own export)

**REQUIRES HUMAN APPROVAL**
- `studio approve <id>` after watching the final; `studio upload <id> --i-am-the-owner`; the Short-Form reviewer
  decides whether any suggested Short is made

**NOT CURRENTLY POSSIBLE (from here)**
- Producing TESTED results: no console or gameplay capture is available to Claude
- yt-dlp channel listing on this PC (SSL failure, as already known); public pages read in a browser instead

## 5. Verification run

- Existing suite on `origin/main` before any change: 73 tests, 1 failure (`test_language` police-intel CTA wording:
  the template's cta_en does not start with "Could you"), pre-existing and unrelated - not touched
- After the change: 93 tests (73 + 20 new), the same single pre-existing failure, everything else passes
- `tests/test_longform.py`: 20/20
- `python cloud/ops.py build` still builds the Short-Form control centre (its regenerated timestamp was reverted)
- `git status`: no tracked file modified; 8 new paths only
- Final render: `lf001_animatic.mp4`, 4:28, 1920x1080 30 fps, -14.4 LUFS, -1.5 dBTP, whisper captions, QC 8/8,
  uploadable = false (animatic)

## French narrator since 21 Dec 2026: VoxCPM2 "grave"

- Chosen by the owner from five samples. VoxCPM2 (OpenBMB, Apache 2.0), a voice made from a written description, no real
  person cloned. Model, venv and reference clip in `shared/voices` (outside git); worker `longform/tts_voxcpm.py`.
- Each line is read, checked by whisper against the script and read again if unclear (up to 4 takes); the scores are in
  `r/vo/voxcpm_takes.json`. Rushed takes are slowed to 3.9 words a second at the same pitch.
- Write English mission names normally (phonetic spelling reads worse). Write lines as people speak.
- About 7x slower than real time on this CPU: 10 to 20 minutes for a video, cached per line.

## 6. Limits found during the build

- Windows 260-character paths: the worktree is deep, so project folders use short ids (`lf001`, `th/`, `r/`)
- Hugging Face hub check fails on this PC's SSL; whisper runs offline from the cached model (HF_HUB_OFFLINE=1)
- faster-whisper's own decoder breaks on the installed PyAV; audio is decoded with ffmpeg instead
- The viral song database is commercial chart music: shown only as a reference, never recommended for long-form

## lf001 launch pass with the 11 yt-* skills (7 Dec 2026)

- Uploaded PRIVATE as hWbWixBlzdM. Thumbnail swapped to T4 (store alligator zoomed so it survives at feed size; T1's
  alligator vanished at 246 px). `publish.set_thumbnail(pid)` replaces a thumbnail without touching privacy.
- yt-script: five 11-seconds-first hooks scored 37-41 vs the current 73, so the video was not re-cut.
- yt-package: title kept ("GTA 6 Has 170 Animals. The Trailers Show 11 Seconds"); "You've Seen 6 of Them" and
  "Rockstar Hid 2 Alligators" were rejected as inaccurate.
- yt-edit: narration pauses max 2.0 s, all at beat cuts over footage; nothing to cut.
- yt-chapters / yt-seo: chapters match the final's pauses; package_ok, all three queries covered.
- yt-shorts: five new suggestions from the final (db/longform/shorts_suggestions.json); the old ones promised
  tests that were never filmed and were removed.
- yt-plan: the Studio export has no views per weekday, so no "best day" is claimed.
- yt-retention / yt-comment: run 48 h after the video is public (retention export, first comments).
