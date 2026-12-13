# lf001 launch kit (7 Dec 2026)

Video: **GTA 6 Has 170 Animals. The Trailers Show 11 Seconds** (5:43, fixed cut) - PUBLIC since 7 Dec 2026: https://youtu.be/gx-kdSre8fg
- Upload: `gx-kdSre8fg`, PRIVATE, thumbnail T4 set, title / description / chapters / tags from `package.json`.
- Old cut: `hWbWixBlzdM` (private, never seen) - delete it in Studio so the channel has one copy.
- Why not public yet: the channel's API login only has upload + read scopes (403 "insufficient scopes"), and
  Google keeps uploads from an unaudited API project locked private. Visibility is the owner's click in Studio.

## 1. Go public (owner, 2 minutes)
1. studio.youtube.com -> Content -> `gx-kdSre8fg` -> Visibility -> **Public** -> Save.
   If Studio says the video is *locked private* (API audit), download `db/longform/projects/lf001/r/lf001_final.mp4`
   and upload it by hand in Studio with the same title, description, tags and `th/thumb_T4.png`.
2. Add to playlist **GTA 6 Experiments** (create it if it does not exist).
3. End screen (last 15 s, the two empty boxes on the "YOUR CLIP?" card): left = best video for viewer,
   right = subscribe.
4. Delete `hWbWixBlzdM`.

## 2. Pinned comment (yt-comment) - paste and pin
> We counted 6 animal shots in 6 min 17 s of Rockstar's own GTA 6 videos - about 11 seconds. If we missed a
> frame, drop the video and timestamp below. Filmed one of these animals in Leonida? Send the clip with the place:
> the best ones get checked frame by frame in the next video, with your name on screen.

Reply rule for the first 48 h: answer every comment that names a timestamp or a clip; label any new claim
(CONFIRMED / COMMUNITY DISCOVERY / UNVERIFIED) in the reply, never agree to a claim we have not seen on video.

## 3. Shorts (yt-shorts) - same day, then every 2 days
Files: `long-form/exports/lf001_shorts/` (9:16, re-cut from the fixed final). Pin a comment on each linking the full
video. These go through the Short-Form Studio's own upload; they are not in `queue/manifest.json`.

| Day | File | Short title | On-screen |
|---|---|---|---|
| Launch day | lf001_s2_hidden_alligators.mp4 | Did you catch the 2 alligators in GTA 6's first trailer? | LOOK CLOSER |
| +2 days | lf001_s1_eleven_seconds.mp4 | GTA 6 has 170 animals. Rockstar showed 11 seconds | WE TIMED IT |
| +4 days | lf001_s3_one_of_three.mp4 | GTA 6's invasive species list: only 1 is on screen | 1 OF 3 |

## 4. Plan (yt-plan)
- Launch day: lf001 public + hidden-alligators Short.
- +2: Short 2. +4: Short 3. +7: lf002 ("GTA 6 vs Real Florida: 8,700 Alligators in One Year", rendered, QC 8/8,
  waiting for the owner's watch + `studio approve lf002`). lf002's description links back to lf001.
- No best weekday is claimed: the Studio export has no views per weekday.

## 5. After 48 h (yt-retention, yt-comment, yt-audit)
- Export the audience-retention CSV for lf001 from Studio -> `python -m longform.studio import-analytics FILE.csv`;
  the first check is the 0:00-0:30 drop (hook scored 73).
- Triage comments; clips people send are leads for the next frame-check video.
- CTR under 4 % after 48 h: swap to thumbnail T2 ("SPOT THEM?", the flamingo frame) and compare.

## Repackage, 7 Dec 2026 (~23:30 UTC)

- Thumbnail T6 ("SPOT THEM?", flamingo marsh, two hidden alligators ringed) set on gx-kdSre8fg through
  `thumbnails.set` (200), checked on i.ytimg.com. Built by `db/longform/projects/lf001/th/build_thumbs_v2.py`.
- Title upgraded again to "GTA 6 Has 170 Animals. Where Are They?" (38 chars, whole title fits the mobile cut,
  the question is answered by the T6 "SPOT THEM?" thumbnail); it is in package.json and the owner changes it in
  Studio by hand (the API login has no `videos.update` scope).
- Compare CTR in Studio after 24 h against the first day under T4.

## Why lf001 is at 8 views (check of 8 Dec 2026)

Data API, Analytics API (lf001 rows not in yet, 48 h lag) and US search for the three target queries.

1. Wrong seed audience: the channel's subscribers and Shorts are French ("LA VOITURE PREND FEU... #Shorts");
   lf001 is an English long video. YouTube tests a new video on the channel's existing viewers first.
2. The channel stopped: no upload 4-7 Dec, daily channel views 2,548 (1 Dec) -> 304 (5 Dec) -> 39 (6 Dec).
   The three lf001 Shorts were never posted.
3. Search: not in the top 50 (US) for "gta 6 animals", "gta 6 alligator" or "gta 6 wildlife". Those results are
   in-game gameplay (animal locations, legendary animals, hunts) posted after the 19 Nov launch; a
   trailer-only video answers a pre-launch question.
4. Normal for day one at 31 subscribers; retention/CTR unknown until Analytics fills (about 10 Dec).
