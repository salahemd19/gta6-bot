# Long videos made in the cloud (branch `longform-cloud`)

Nothing here runs on the owner's laptop. Pushing a request file starts the matching workflow:

| Request file | Workflow | What it does |
|---|---|---|
| `cloudrun/scout.json` | `longform-scout` | downloads new Twitch/Kick clips, measures them, makes review sheets and transcripts |
| `cloudrun/build.json` | `longform-build` | voice, rough cut, CapClip edit, checks, 720p preview |
| `cloudrun/preview.json` | `longform-preview` | sends the checked preview to the owner's Telegram, records which version was shown |
| `cloudrun/upload.json` | `longform-upload` | after the owner's yes: uploads exactly that version to YouTube, private until the slot shown to the owner (12:00 or 20:00 Paris), never twice |

Private things (editor, voice reference, music, review sheets, videos) live in the DRAFT release `longform-private`:
the repository is public, a draft release is not. Never commit them, never publish that release.
YouTube refuses downloads from cloud computers: do not work around it, use Twitch and Kick clips.
Nothing becomes public without a yes. Each upload needs the owner's approval of that video, in chat or with the
button under its Telegram preview (read by `cloud/longform_answers.py` and `longform-answer.yml` on `main`).

The repository is public, so unpublished projects never enter it in clear. `python cloudrun/tools.py send <id>` packs them with the clip
library and the manifest into `cloudrun/box/<id>.enc` (AES-256; the key is only in the private draft release) and asks for a build;
`tools.py open` unlocks them. Build output goes to `<id>_build.log` in the private release, because public repositories have public logs.
`cloudrun/approved.json` lists the ids the owner has decided on.
