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

A project is never committed before its video is public: pack `db/longform/projects/<id>` (script.json, edit.json, package_meta.json,
th/make.py, th/frames.json), `db/longform/library.json` and `queue/longform_manifest.json` as `<id>_project.tgz` in the private release,
then push `cloudrun/build.json` with the id and a new run number.
