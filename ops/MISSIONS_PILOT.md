# Mission clips pilot: report (17 Dec 2026)

Owner's brief: "posting clips of the best missions on gta 6, with real clips", "never record", "the best clips and not
trash". On 17 Dec the owner chose to accept the copyright risk of short, credited excerpts of no-commentary
walkthroughs.

## What was tried

| Source | Looked at | Kept (strength >= 7) | Why most failed |
|---|---|---|---|
| Twitch/Kick streamer clips (mission-titled) | ~130 | 5 (one is a free-roam brawl); none has a confirmed mission name | facecams and chat over the game, sexual scenes, menus, dark, low bitrate |
| YouTube no-commentary per-mission walkthroughs (GTA Series Videos, 84 missions) | 33 excerpts from 17 missions | 9 excerpts from 8 missions | dark cutscenes, dialogue only, sexual scenes, a burned-in guide caption |

## How "best" is decided (sourced, not our taste)

1. **Which missions:** in GTA Series Videos' one-video-per-mission series, views fall with story position (people stop
   playing). We fit `log(views) = a + b * log(mission number)` over all 84 videos and rank each mission by how far its
   views beat that trend. File: `db/longform/mission_rank_yt.json`.
2. **Which moment:** YouTube's own "most replayed" heatmap for each mission video. We cut 28 s around the top peaks
   (`footage.heat_peaks`), then reviewed every frame sheet by eye.

**This is not "the 8 most watched missions"** (an earlier version of this report said so; that was wrong). Missions with
a higher multiple than some of the eight were left out because their best scene could not be shown: Pipework (5.56x,
sexual content), Cartel Heist (3.93x, guide captions burned in), Day Release (3.37x) and Bricked Up (1.87x)
(age-restricted, not fetched), Home Sweet Home (2.75x, dark, assault), Coffee Break (1.76x), Don Gone (1.68x) and
Feng Shui (1.67x) (weak or failed excerpts). Others above 1.13x were not kept either. The video must say the list is
ours, limited to scenes we can show. lf003 does.

## Top 8 outline (long video, French)

Built as project lf003 ("GTA 6 : 8 missions classées par les vues (SPOILERS)"). The order follows the multiple.

| # | Mission (chapter) | Multiple | Excerpt kept | What is on screen | Spoiler |
|---|---|---|---|---|---|
| 1 | Tourist Trap #20 (ch. 1) | 4.6x | yt-K24cuLXKr5c-732 [9-28 s] | Lucia shoots through a dark office, then kneels by a bleeding Jason | heavy: chapter 1 finale |
| 2 | Swamped #17 (ch. 1) | 2.0x | yt-EEtt8Zrwb6k-1010, -637 [11-28 s] | airboat escape at sunset under a helicopter; swamp camp shootout | mild |
| 3 | Discharge Time #22 (ch. 1) | 1.9x | yt-dckQ56Ro5_0-674 [8-28 s] | Jason fires from a stolen ambulance at police cars at night | mild |
| 4 | Checking Out #35 (ch. 2) | 1.6x | yt-ALuzezVU_JQ-321 | motel ambush on Lucia, shootout in the parking lot | medium |
| 5 | Breakfast Run #30 (ch. 2) | 1.5x | yt-yamjaUBNw_w-384 | masked diner robbery against a countdown | mild |
| 6 | Island Dreams #9 (ch. 1) | 1.2x | yt-Sv1_DptbiYE-417 [0-20 s] | scuba dive along a reef toward a wreck | none |
| 7 | Unwanted Attention #6 (ch. 1) | 1.2x | yt-m2APlrqUlqY-348 | hotwire, crash through the impound lot gate, police | none |
| 8 | Clear Skies #15 (ch. 1) | 1.1x | yt-HKvWN48ln8A-699 [4-28 s] | hangar shootout with bikers on an airstrip | mild |

Every excerpt credits "GTA Series Videos (YouTube)" on screen and in the description with the timestamped link.
Mission names are CONFIRMED only in the sense that the uploader's title names them; the multiples are our
calculation from public view counts (label them as such in the script).

## Shorts (suggestions only, `db/longform/shorts_suggestions.json`, ranks M1-M3)

Breakfast Run, Unwanted Attention and Discharge Time. French hooks score 39-43 on `hookscore.py`, which is tuned for
English and caps French lines in the 40s; read them aloud before trusting the number.

## Before anything goes public

- Run YouTube's copyright check on the private upload; if GTA Series Videos files a claim, take it down.
- Each excerpt stays at or under 28 s and carries our own ranking and narration.
- Platform library sound at 25% or less, a CapClip pro edit, French first: the standing rules still apply.
