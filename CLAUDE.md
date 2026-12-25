# gta6-bot - VICECITY INTEL studios

One repo, two studios that must stay separate. Python 3.12 CLI scripts, GitHub Actions cron, JSON/JSONL storage,
ffmpeg. Environment layout and shared rules: `../CLAUDE.md`.

## Which studio are you?

- **Short-Form Studio** (vertical Shorts/TikTok) - checkout `VICECITY-INTEL/gta6-bot`. Code in `bot/`, `cloud/`,
  `tools/`, `.github/workflows/`; data `queue/manifest.json`, `db/*.json(l)`, `config/*.json` (except longform.json).
- **Long-Form Studio** (16:9 investigations) - worktree `VICECITY-INTEL/gta6-longform`, branch `longform`. Code in
  `longform/`; data `config/longform.json`, `queue/longform_manifest.json`, `db/longform/`. CLI:
  `python -m longform.studio --help`. Report: `ops/LONGFORM_STUDIO.md`.

Do not edit the other studio's files. The long-form code may only READ Short-Form data
(`longform/common.py` raises on writes to Short-Form files, and a test checks it). Long-form ideas for Shorts go to
`db/longform/shorts_suggestions.json`, never to `queue/manifest.json`.

## Short-Form: do not change without the owner

`queue/manifest.json` (only through its own pipeline), the approval gate, `cloud/states.py`,
`config/publishing.json`, `cloud/save.py`, `.gitattributes`, the `YT_*` secrets. Shorts go to YouTube through
`cloud/youtube_post.py` (owner, 25 Dec 2026): private with a publish time, only on the VICECITY INTEL channel.

## Long-Form gates

Projects move only through the status machine in `longform/common.py`. Upload needs status APPROVED
(`studio approve`, after the owner watched the final) plus `--i-am-the-owner`; uploads are private. An animatic is
never uploadable. A claim is TESTED only with a filmed result; open `[RESULT]` slots block approval.

## Commands

- Tests: `PYTHONUTF8=1 python -m unittest discover -s tests` - 93 tests; `test_language ... call_to_action` is a
  known pre-existing failure.
- Dashboards: `python cloud/ops.py build` (Shorts, `ops/control_center.html`), `python -m longform.studio dashboard`
  (`ops/longform_studio.html` + hub `ops/studios.html`). Both rewrite a timestamp: revert the HTML if nothing else
  changed.
- Weekly research: `python -m longform.studio collect` (needs `YT_API_KEY`; runs on GitHub every Monday).
- CapClip (`C:\Users\salah\CapClip`) is the owner's click-driven editor for hand polish; automated renders use ffmpeg.
- Set `PYTHONUTF8=1` on Windows. Whisper runs offline (`HF_HUB_OFFLINE=1`); keep project paths short (260-char limit).

## Local-only files (gitignored, copy by hand to a new checkout)

`cloud/fonts/`, `music/files/`, `work/`, and long-form render media under `db/longform/projects/*/r/`.
Credentials sit one folder up; never read, print or commit them.
