# Voice Lab

Speak any text in your own voice, on your own Windows PC. Built on Chatterbox TTS (Resemble AI, MIT licence). Private test build, stage 2 of the roadmap: friends install and run it themselves.

## Install

Clone the repo (`git clone https://github.com/heisbayour/voicelab`), open PowerShell in it, then:

```
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

It checks Python (3.10 to 3.13) and ffmpeg, shows the download size (about 3.7 GB, mostly the voice model) and asks before downloading. Then open a new terminal and run `voicelab setup`.

Full instructions: **GUIDE.pdf** (same as GUIDE.md). Own voice only: see section 1 of the guide.

## Commands

`voicelab setup | say | file | script | preview | status | resume | set | guide | update | version | help`

## What's in this folder

| Path | What it is |
| --- | --- |
| `install.ps1` | Installer and updater |
| `app/` | The program: `voicelab.py` (commands and job queue), `engine.py` (Chatterbox), `refclip.py` (record, import and check the reference), `textprep.py` (numbers and pronunciations) |
| `GUIDE.md`, `GUIDE.pdf` | User guide. Rebuild the PDF with `python dev/build_guide.py` (needs `markdown` and Edge) |
| `REFERENCE-PASSAGE.txt` | The passage people read for their reference clip |
| `requirements.txt` | Packages installed after CPU PyTorch 2.6.0 |
| `THIRD-PARTY-NOTICES.md` | MIT licences for Chatterbox and Perth |
| `VERSION`, `CHANGELOG.md` | Release number (must match the git tag) and what changed |
| `RELEASING.md` | For the owner: how to bump, tag and push a release, and what users see |
| `app/fetch_weights.py` | Downloads the weights from Hugging Face with retries (never from this repo) |

No audio, weights or personal paths belong in this repo (see `.gitignore`).
