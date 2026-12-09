# Voice Lab guide

Voice Lab speaks any text in your own voice. You give it a short recording of yourself (15 to 20 seconds), and it copies how you sound. Everything runs on your own computer: your recordings and your text never leave it.

It is built on Chatterbox, an open-source voice model by Resemble AI (MIT licence).

## 1. The one rule: your own voice only

- Only use a recording of **your own voice**. Never use anyone else's, even a friend's, even with permission, even as a joke.
- `voicelab setup` asks you to confirm this every time you make a reference, and keeps a record of it next to the clip.
- Everything Voice Lab makes carries Chatterbox's built-in **Perth watermark**, an inaudible mark that shows the audio is AI-made. Don't try to remove it.
- If you publish the audio (YouTube, podcasts, ads), say it's AI-generated where the platform asks. On YouTube, tick "altered or synthetic content" when you upload.

## 2. What you need

- Windows 10 or 11, 64-bit. Any recent CPU works; no graphics card needed. An NVIDIA graphics card makes it much faster, but the installer sets up the CPU version.
- About **6 GB of free disk space**, and about **3.7 GB of download** (most of it is the voice model).
- 8 GB of RAM or more.
- A microphone (a headset or USB mic is better than a laptop's built-in mic), or a recording of yourself made with any app.
- Python 3.10 to 3.13. If you don't have it, the installer offers to install it.
- Git for Windows (https://git-scm.com/download/win) and a GitHub account with access to the Voice Lab repo (the owner invites you). Git is how you get updates.

## 3. Install

1. Accept the GitHub invitation from the owner (it comes by email).
2. Open PowerShell (Start, type `powershell`, Enter) and get the code. The first time, Git asks you to sign in to GitHub in your browser:

```
cd $HOME
git clone https://github.com/heisbayour/voicelab
cd voicelab
```

3. Run the installer:

```
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

4. The installer checks Python and ffmpeg, then **shows how much it will download** and asks before it starts. Type `Y` and press Enter.
5. Wait. On a normal home connection it takes 10 to 30 minutes, mostly for the 3.2 GB voice model, which comes straight from Hugging Face (Resemble AI's official copy). If the download is interrupted, it retries by itself; if it still stops, run the same line again and it carries on where it stopped.
6. When it says "Voice Lab is installed", **close the window and open a new one** (so Windows sees the new `voicelab` command).

Keep the `voicelab` folder you cloned: updates come through it.

Where things go:

| Folder | What's in it |
| --- | --- |
| `%LOCALAPPDATA%\VoiceLab` | The program, its own Python, the voice model, this guide |
| `Documents`-style workspace: `C:\Users\<you>\VoiceLab` | Your reference clips, outputs, settings and pronunciation list |

### Updates

Once a day at most, Voice Lab quietly checks for a new release (it skips the check if you're offline). When there is one, you'll see:

```
Update available: 0.1.0 -> 0.2.0. Run: voicelab update
```

Run `voicelab update`. It shows what's new, then installs the new program files and any changed packages, usually in under a minute. It **never downloads the voice model again** and never touches your workspace. Wait for background jobs to finish first. `voicelab version` shows which version you have.

## 4. First run: `voicelab setup`

In a new terminal window, type `voicelab setup`. It has three steps.

1. **Consent.** It shows the own-voice statement. Type `YES` to confirm.
2. **Your reference clip.** It shows a short passage to read (it's also in `REFERENCE-PASSAGE.txt`). Then choose:
   - **R, record now:** press Enter, read the passage calmly at your normal pace, press Enter when you finish. A level meter shows while you speak.
   - **I, import a file:** give the path to a recording of yourself (WAV, MP3, M4A, FLAC, or even a video). You can also run `voicelab setup --import "C:\path\to\me.wav"`.
3. **The check.** Setup trims the silence at both ends, keeps at most 20 seconds (cut at a pause), and checks the clip:

| Check | Pass | What to do if it fails |
| --- | --- | --- |
| Length | 15 to 20 s (10 s works, less doesn't) | Read the whole passage without stopping |
| Clipping | No samples hit the top | Turn the mic gain down or sit further back |
| Level | Peak above -18 dB | Move closer to the mic or turn the gain up |
| Background | Room noise at least 30 dB under your voice | Quieter room; fans, fridge, TV and music off |
| Pauses | No pause longer than 2 s | Read straight through |

If any line says **FAIL**, nothing is saved: fix it and run `voicelab setup` again. **WARN** lines are saved, but a cleaner clip gives a better voice. `--force` keeps a clip that failed, but expect worse results.

The clip is saved as `references\ref_001.wav` in your workspace and becomes your voice. Run setup again any time to make a new one (`ref_002`, and so on); the newest becomes your voice. To go back: `voicelab set ref ref_001`.

**Recording tips.** The voice copies everything in the clip: your tone, your pace, and the room. Sound the way you want the output to sound. Calm and clear beats dramatic. A small room with soft things (a bedroom, a wardrobe full of clothes) sounds better than a kitchen or bathroom. Keep the mic a hand's width from your mouth, slightly to the side.

## 5. Making audio

| Command | What it does |
| --- | --- |
| `voicelab say "Some text."` | Speaks one line and waits for it. Saved as `<time>_<words>_take1.wav` |
| `voicelab say "Some text." -t 3` | Three takes with different seeds, to pick the best |
| `voicelab file notes.txt` | Reads a text file in the background, as one file |
| `voicelab script myscript.txt` | Reads a script in the background, one file per section plus the whole thing joined |
| `voicelab script myscript.txt --section 3` | Only section 3 (or a range: `--section 2-4`) |
| `voicelab preview myscript.txt` | Shows exactly what will be spoken, section by section, with times. Instant, makes no audio |
| `voicelab status` | Your voice, settings, background jobs and where the files went |
| `voicelab resume` | Restarts jobs that stopped part-way (after a restart or a crash) |
| `voicelab set <key> <value>` | Changes a setting (section 7) |
| `voicelab guide` | Opens this guide |
| `voicelab update` | Installs the newest release (section 3) |
| `voicelab version` | Your version and where it was installed from |
| `voicelab help` | The command list |

Outputs go to `VoiceLab\outputs\<date>\` in your workspace, as 48 kHz, 24-bit WAV files at YouTube loudness (-14 LUFS). A `_log.json` next to each one records the text and settings used.

**How fast is it?** On a CPU without a graphics card, expect roughly **25 to 55 seconds of work per second of audio**: a 1-minute script takes about 30 minutes, a 10-minute script about 5 hours. Loading the model adds 1 to 2 minutes. Times shown before your first job are a guess; after that, Voice Lab measures your PC and uses that. Long jobs run in the background, so you can close the window; `voicelab status` shows progress. If the PC restarts, run `voicelab resume`: finished paragraphs are kept.

## 6. Writing text for it

- **Paragraphs:** leave a blank line between paragraphs. Each paragraph is made separately, with a short pause (0.4 s) between them. Keep paragraphs to a few sentences.
- **Sections (scripts):** a line like `===== INTRO =====` starts a section. Sections get a longer pause (0.7 s) and their own file with `voicelab script`.
- **Markdown scripts:** in a `.md` file, `## Heading` lines are sections, and everything after a `## Sources` heading is skipped. Notes like `(ON SCREEN: ...)` are dropped.
- **Numbers** are turned into words for you: `$18,000` becomes "eighteen thousand dollars", `25%` becomes "twenty-five percent", `2024` becomes "twenty twenty-four", `30th` becomes "thirtieth". Run `voicelab preview` to check.
- **Pronunciations:** if it says a name or word wrong, add a rule to `pronunciations.txt` in your workspace, one per line: `Nguyen -> Win`. Spell it the way it sounds.
- Write the way you talk: short sentences, one idea each.

Example `script.txt`:

```
===== INTRO =====
Most people never check this one number.

It costs them more than they think.

===== THE NUMBER =====
It's the interest rate on their savings account.
```

## 7. Settings

Change with `voicelab set <key> <value>`. See them all with `voicelab help`.

| Key | Default | What it does |
| --- | --- | --- |
| `preset` | default | `calm`, `default` or `lively` |
| `cfg_weight` | 0.3 | Lower = slower and more deliberate. `none` uses the preset's value |
| `exaggeration` | none | Emotion, 0.25 to 2. Higher is more dramatic |
| `temperature` | none | Randomness. Higher varies more between takes |
| `lufs` | -14 | Output loudness. -14 suits YouTube |
| `takes` | 1 | Takes per `say` or `file` job |
| `seed` | 1000 | Take N uses seed + N, so the same text and seed give the same take |
| `pronunciations` | true | Use `pronunciations.txt` |
| `numbers_to_words` | true | Turn numbers into words |
| `gap_paragraph` / `gap_section` | 0.4 / 0.7 | Pauses in seconds |
| `threads` | 0 | CPU threads, 0 = all |

**If it sounds rushed:** `voicelab set cfg 0.3` (or lower). **If it sounds flat:** `voicelab set preset lively`. **If it doesn't sound like you:** make a better reference clip; that matters more than any setting.

## 8. Troubleshooting

| Problem | Fix |
| --- | --- |
| `voicelab` is not recognised | Open a new terminal window after installing. Still not found: run `%LOCALAPPDATA%\VoiceLab\bin\voicelab.cmd` directly |
| "running scripts is disabled" during install | Use the full line in section 3, with `-ExecutionPolicy Bypass` |
| The download stopped | Run the install line again; it continues |
| `voicelab update` says it can't reach the repo | Check your connection, then sign in again: `git -C $HOME\voicelab fetch` in PowerShell |
| "wasn't installed from a git clone" | Follow section 3 from step 2, then run install.ps1 from the clone; your voice and the model are kept |
| "No microphone found" | Check Windows sound settings, or record with any app and use `voicelab setup --import` |
| The clip keeps failing the noise check | Record at night, turn off fans, or use a headset mic |
| It sounds nothing like you | New reference: calmer, closer to the mic, quieter room, 15 to 20 s |
| It mispronounces a word | Add a rule to `pronunciations.txt` and check with `voicelab preview` |
| A job stopped | `voicelab status`, then `voicelab resume` |
| Something else | `voicelab status` and the end of `VoiceLab\jobs\worker.log` show what happened |

## 9. Uninstall

1. Delete the `%LOCALAPPDATA%\VoiceLab` folder (program, Python and model) and the `voicelab` folder you cloned.
2. Remove `%LOCALAPPDATA%\VoiceLab\bin` from your user PATH (Start, type "environment variables", Edit the user `Path`).
3. Your recordings and outputs are in `C:\Users\<you>\VoiceLab`. Keep or delete them.

## 10. Credits and licences

Voice Lab is a private test build. Chatterbox TTS and the Perth watermarker are by Resemble AI under the MIT licence; their licence texts are in `THIRD-PARTY-NOTICES.md` in the install folder. PyTorch, NumPy, SciPy and the other packages keep their own licences.
