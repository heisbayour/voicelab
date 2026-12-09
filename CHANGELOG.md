# Changelog

## Unreleased

- `voicelab update` prints its own lines before the installer's (output order).
- Installer: disk space estimate for the Python environment measured at 2.3 GB (was 1.9).

## 0.1.0 (9 Dec 2026)

First build for friends (roadmap stage 2).

- `install.ps1`: checks Python 3.10 to 3.13 and ffmpeg (offers winget installs), shows the download size and asks first, makes its own Python environment with CPU PyTorch 2.6.0 and Chatterbox 0.1.7, downloads the weights from Hugging Face (retries, resumes), adds the `voicelab` command.
- `voicelab setup`: own-voice consent, record or import a 15 to 20 s reference clip, automatic trim and clean check.
- `voicelab say`, `file`, `script`, `preview`, `status`, `resume`, `set`, `guide`, `help`.
- Daily update check and `voicelab update` (code and changed packages only, never the weights), `voicelab version`.
