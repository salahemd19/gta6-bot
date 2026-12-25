# Long videos made in the cloud (branch `longform-cloud`)

Nothing here runs on the owner's laptop. Pushing a request file starts the matching workflow:

| Request file | Workflow | What it does |
|---|---|---|
| `cloudrun/scout.json` | `longform-scout` | downloads new Twitch/Kick clips, measures them, makes review sheets and transcripts |
| `cloudrun/build.json` | `longform-build` | voice, rough cut, CapClip edit, checks, 720p preview |

Private things (editor, voice reference, music, review sheets, videos) live in the DRAFT release `longform-private`:
the repository is public, a draft release is not. Never commit them, never publish that release.
YouTube refuses downloads from cloud computers: do not work around it, use Twitch and Kick clips.
Nothing is uploaded or published by these workflows. Each video needs the owner's approval in chat.

The repository is public, so unpublished projects never enter it in clear. `python cloudrun/tools.py send <id>` packs them with the clip
library and the manifest into `cloudrun/box/<id>.enc` (AES-256; the key is only in the private draft release) and asks for a build;
`tools.py open` unlocks them. Build output goes to `<id>_build.log` in the private release, because public repositories have public logs.
`cloudrun/approved.json` lists the ids the owner has decided on.
