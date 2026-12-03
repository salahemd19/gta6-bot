# VICECITY INTEL - production standard (v1, 3 Dec 2026)

Applies to every render (cloud/factory.py). A video that fails a "must" does not go to approval.

## Opening (first second)
- MUST show the key action or the hook text in frame 1; the clip window starts 1-4 s before the moment (reviewer rule).
- MUST: hook text <= 6 words, <= 40 characters, on screen by 0.15 s (templates already do this). Hook comes from
  packaging.best_hook(), which prefers questions, matchups, named characters (Lucia, Jason only when visible).
- MUST NOT: logo-only, black or loading frames in the first second; menu/map/phone screens (reviewer reject rule).

## Pace and length
- Single moment: 12-20 s, one payoff. Countdown: 2-3 moments of 6-6.5 s, strongest last (factory.countdown).
- A cut every 6-6.5 s at most; hook text changes with each moment (rank number + its own hook).

## Subtitles and type
- Anton, brand cyan/magenta, max 2 lines, <= 28 characters per line, never over faces or the HUD, timing from the clip's speech
  (Whisper) or the hook's own timing.

## Sound
- Keep the clip's own sound first. Music bed is quiet under it; platform music added by hand is <= 15 % (about -16 dB).
- Master -14 LUFS, true peak -1.5 dB (already in the export chain). Voice-over only as a test arm (experiment english-audio).

## Look
- Per-pillar grade and zoom in config/templates.json (6 pillars + 5 sub-series). Logo: the owner's channel logo (docs/logo.jpg).
- 1080x1920, 30 fps, H.264, platform-specific exports (YouTube, TikTok) already separate.

## Ending
- Last 0.5 s holds the payoff frame, CTA text from the template, no abrupt cut mid-action.

## Packaging
- Title/description/tags only through cloud/packaging.py (rules from yt-package and yt-seo). Never hand-written.

## Gate
- QC pass + owner approval (issue label) + selection score (config/scoring.json) before posting. Predicted scores are not
  promises of reach.
