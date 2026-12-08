# French first (owner decision, 8 Dec 2026)

Why: the channel's viewers came from French Shorts (47k views, 31 subscribers). The first English long video
(lf001) got 8 views in its first day: YouTube showed it to French Shorts viewers, who did not click.

## What changed in the studio
- `config/longform.json` "language": "fr" (default for new projects). Each project's `script.json` "language" wins,
  so lf001 stays English.
- Narration: French goes through Chatterbox's multilingual model (`shared/voices/chatterbox_mtl/`), with the same
  synthetic US-male timbre and `cfg_weight` 0 (Resemble's advice when the reference clip is in another language).
  Kokoro, Piper and SAPI are English voices: they are skipped for French, so a French video never gets a robotic
  English fallback. Whisper captions run with the project's language.
- lf002 is French: script (English kept as `narration_en` / `text_en`), boards (`st/build_stills.py`), status
  back to EDITING. The English render is kept as `r/lf002_final_en.mp4`, not for upload.

## Order of work
1. **Voice**: download the multilingual weights (3.21 GB, owner's OK needed), then test French on 3 lines and
   whisper-check them before any render.
2. **lf002 FR**: render, QC, French package (title, description, thumbnail), owner watches, approve, upload.
3. **Shorts in French**: 3 per long video, voiced in French. The English lf001 Shorts become French cuts
   (same clips, French hook and captions) instead of going out in English on a French channel.
4. **lf001 FR**: a French version as a new upload (the English one stays as it is).
5. Then one new French long video a week, each with its 3 Shorts.

## Scaling, honestly
- The Short-Form Studio's daily French Shorts are the channel's engine and have been silent since 4 Dec:
  restarting them matters more than anything here (that is the other session's pipeline, not this one).
- Long-form is the slower lever: it builds watch time and subscribers once Shorts viewers start clicking through.
- The biggest quality jump for post-launch topics is in-game footage. Without a capture, stick to topics where
  real-world sources carry the video (as lf002 does), and credit every clip.
- `title.py` and `hookscore.py` are tuned on English. Length, word count and duplication checks still hold for
  French; the hook score is a guide only.
