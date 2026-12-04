# yt-audit - VICECITY INTEL channel (executed 2026-12-04)

Input: YouTube Studio export 5 Nov - 3 Dec 2026 (88 Shorts, 44,250 views, 48,115 impressions, CTR 2.47 %,
30 subscribers gained, 0 long-form videos). Voice profile written to ~/.claude/youtube/voice.md (inferred, see file).

## Steps actually run
1. Last ten titles as a set -> `yt-package/title.py` (output: all ten score 80, the last one 62; every one flagged
   "shouting" with 4-7 all-caps words; nine of ten share one shape: FRENCH CAPS INCIDENT + emoji + "GTA 6 #Shorts").
2. Thumbnails at feed size -> NOT APPLICABLE: all 88 are Shorts (auto frames); there is no long-form thumbnail yet.
3. First 15 s of the three most recent -> NOT RUN: the video files were not available to transcribe in this session.
4. Upload rhythm -> consistent (Shorts every day since 15 Nov). Not the problem.
5. Retention shape -> NOT RUN: the export has no audience-retention curve (yt-retention needs that CSV).

## The single biggest fix
The channel has no identity a long-form viewer could subscribe to. The last ten uploads are French all-caps crash
clips; the numbers say the English analysis titles carry the channel:
- "GTA 6 story explained: the dark side of Leonida" - 1,709 views, 69.8 % viewed, 8,580 impressions (most of any)
- "GTA 6 delayed to 2027? What the proof actually says" - 113.7 % average viewed (rewatched)
- Post-launch (published 20 Nov or later) median views fell to 247.5 against 390 for the whole period.
This week: launch the Long-Form Studio in ENGLISH with one format - the investigation that tests claims and shows
its proof - and stop calling the channel "chaos clips" in long-form. Shorts can keep their own lane.

## Three things already working (do not break them)
1. The "what the proof actually says" framing - highest average-viewed of all 88 (113.7 %).
2. Story/analysis subjects earn impressions: the story explainer got 8,580 thumbnail impressions, 18x the median video.
3. The French theory title "Pourquoi Lucia est en prison ?" had the best CTR of the period (8.82 %), so the French
   audience responds to questions, not caps. Keep French as a separate track later.

## What NOT to do yet
- No daily long-form. One anchor a week (yt-plan) - capacity is the constraint, not ideas.
- No long-form compilations of crash clips: that is exactly what the 0.84-1.06 % CTR titles were.
- No police/wanted-system long-form: eight competitors above 100k views on it in the last 14 days.

Caveat: correlation, not causation - 88 Shorts over 28 days is a small sample, and Shorts behaviour does not
predict long-form behaviour. These are hypotheses to test, not conclusions.

ship it, or change it?
