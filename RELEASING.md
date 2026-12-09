# Releasing a new version (for the owner)

Friends get updates from git tags on the private repo `heisbayour/voicelab`. A release is a commit with a matching `VERSION` file and a `vX.Y.Z` tag, pushed to GitHub. Nothing else is needed: there is no build step and no download server.

## Who can update

Friends install from a **git clone** of this repo, so they need:

- read access: add them as collaborators (GitHub, repo **Settings**, **Collaborators**, **Add people**, role **Read**),
- Git for Windows, signed in to GitHub (Git Credential Manager asks once, the first time they clone).

Someone who installed from a ZIP can't update themselves. They clone the repo and run `install.ps1` from the clone once; their voice and outputs are kept and the model isn't downloaded again.

## Version numbers

`MAJOR.MINOR.PATCH`, starting at 0.1.0:

- **PATCH** (0.1.0 to 0.1.1): bug fixes, wording, guide fixes.
- **MINOR** (0.1.1 to 0.2.0): new commands or features, changed defaults, new packages in `requirements.txt`.
- **MAJOR** (0.x to 1.0.0): the first public release, or a change that breaks existing workspaces.

## Release checklist

1. Make and test the change. Run the commands you touched from the repo with the installed Python, for example
   `& "$env:LOCALAPPDATA\VoiceLab\venv\Scripts\python.exe" app\voicelab.py preview some.txt`.
2. If anything users see changed, update `GUIDE.md` and rebuild the PDF: `python dev\build_guide.py`.
3. Add a section at the top of `CHANGELOG.md` for the new version: date and what changed, in plain words. Friends see the commit subjects when they update, so write those plainly too.
4. Set the new number in `VERSION` (just the number, e.g. `0.2.0`).
5. Commit, tag and push:

```
git add -A
git commit -m "Voice Lab 0.2.0: <one line on what changed>"
git tag -a v0.2.0 -m "Voice Lab 0.2.0"
git push origin main --tags
```

6. Check: `git ls-remote --tags origin` lists `v0.2.0`, and `voicelab update` on your own install moves you to it.

Rules:

- The tag must match `VERSION` exactly (`v` + the number). The update check compares the two.
- Never move or delete a tag after pushing it. If a release is broken, fix it and release the next PATCH.
- Never commit audio, model weights or anything from a workspace. `.gitignore` blocks the usual files; check `git status` before committing anyway.
- Model weights always come from Hugging Face to each user's PC. Never upload them to this repo or a release.

## What users see

- **Within a day of the push:** the first `voicelab` command they run that day (any command except `update` and `version`) checks the repo's tags, at most once every 24 hours, in a few seconds at most. It skips quietly if they're offline or not signed in. If a newer tag exists, every command prints this line first, until they update:

```
Update available: 0.1.0 -> 0.2.0. Run: voicelab update
```

- **`voicelab update`:** fetches the tags, lists the commits since their version ("What's new"), checks out the newest tag in their clone, then runs `install.ps1 -Update`. That copies the new program files and guide, and lets pip install only the packages that changed in `requirements.txt` (usually none). It never asks for consent again, never touches their workspace, and never downloads the model weights. It refuses while a background job is running, or if they edited files in their clone.
- `voicelab version` shows the installed version and the clone it came from.

## Changing the model or PyTorch

If a release changes the Chatterbox version, the PyTorch pin in `install.ps1` or the weight files in `app/fetch_weights.py`, `-Update` won't download new weights. Make it a MINOR release and tell friends in the changelog to run `install.ps1` from their clone (without `-Update`). It shows the download size and asks first.
