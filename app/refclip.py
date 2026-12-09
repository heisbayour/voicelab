"""Reference clip for zero-shot cloning: record or import, trim, check it's clean, save.

A good reference is 15 to 20 seconds of one person (you) reading calmly, close to the mic,
in a quiet room, with no music, no echo and no clipping.
"""

import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000
FRAME = int(0.03 * SR)       # 30 ms analysis frames
MIN_SECS, GOOD_MIN, GOOD_MAX, MAX_RECORD = 10.0, 15.0, 20.0, 30.0


# ---------- getting audio ----------

def record(max_secs: float = MAX_RECORD) -> np.ndarray:
    """Record from the default microphone until Enter is pressed (or max_secs), with a level meter."""
    try:
        import sounddevice as sd
    except Exception as e:  # PortAudio missing or broken
        sys.exit(f"Recording isn't available here ({e}). Record with any app and use: voicelab setup --import FILE")
    try:
        dev = sd.query_devices(kind="input")
    except Exception:
        sys.exit("No microphone found. Plug one in, or record with any app and use: voicelab setup --import FILE")
    print(f"Microphone: {dev['name']}")
    input("Press Enter, then start reading the passage above. Press Enter again when you finish. ")
    blocks, level, stop = [], [0.0], threading.Event()

    def cb(indata, frames, t, status):
        blocks.append(indata[:, 0].copy())
        level[0] = float(np.max(np.abs(indata[:, 0]))) if len(indata) else 0.0

    threading.Thread(target=lambda: (input(), stop.set()), daemon=True).start()
    t0 = time.time()
    with sd.InputStream(samplerate=SR, channels=1, dtype="float32", callback=cb):
        while not stop.is_set() and time.time() - t0 < max_secs:
            db = 20 * np.log10(max(level[0], 1e-6))
            bars = int(max(0, min(40, (db + 50) / 50 * 40)))
            warn = "  TOO LOUD" if db > -1 else ""
            print(f"\r  {time.time() - t0:4.1f}s  [{'#' * bars:<40}] {db:6.1f} dB{warn}   ", end="", flush=True)
            time.sleep(0.1)
    print()
    if not stop.is_set():
        print(f"Stopped at {max_secs:.0f} s.")
    return np.concatenate(blocks) if blocks else np.zeros(0, np.float32)


def load(path: Path) -> np.ndarray:
    """Any audio file -> 48 kHz mono float32. ffmpeg if it's installed, else soundfile."""
    if shutil.which("ffmpeg"):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
                            "-f", "f32le", "-"], capture_output=True)
        if r.returncode:
            sys.exit(f"Couldn't read {path}: {r.stderr.decode(errors='replace')[-300:]}")
        return np.frombuffer(r.stdout, np.float32).copy()
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    data = data.mean(axis=1)
    if sr != SR:
        import scipy.signal as ss
        data = ss.resample_poly(data, SR, sr).astype(np.float32)
    return data


# ---------- checking ----------

def frame_db(x: np.ndarray) -> np.ndarray:
    n = len(x) // FRAME
    if n == 0:
        return np.full(1, -120.0)
    rms = np.sqrt((x[:n * FRAME].reshape(n, FRAME).astype(np.float64) ** 2).mean(axis=1))
    return 20 * np.log10(rms + 1e-9)


def trim(x: np.ndarray) -> tuple[np.ndarray, list[str]]:
    """Trim silence at both ends, then cut to at most 20 s at a pause."""
    notes = []
    db = frame_db(x)
    floor, speech = np.percentile(db, 10), np.percentile(db, 95)
    thr = floor + max(10.0, (speech - floor) * 0.35)
    loud = np.where(db > thr)[0]
    if len(loud) == 0:
        return x[:0], notes
    pad = int(0.15 * SR)
    a, b = max(0, loud[0] * FRAME - pad), min(len(x), (loud[-1] + 1) * FRAME + pad)
    x = x[a:b]
    if len(x) > GOOD_MAX * SR:
        db = frame_db(x)
        quiet = db < thr
        best = None
        for i in range(int(GOOD_MIN * SR / FRAME), min(len(db), int(GOOD_MAX * SR / FRAME))):
            if quiet[i:i + 5].all():   # 150 ms of pause
                best = i
        cut = (best + 2) * FRAME if best else int(GOOD_MAX * SR)
        notes.append(f"Kept the first {cut / SR:.1f} s (cut at a pause)" if best else
                     f"Kept the first {GOOD_MAX:.0f} s (no pause found to cut at)")
        x = x[:cut].copy()
        f = int(0.03 * SR)
        x[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    return x, notes


def clipped_runs(x: np.ndarray) -> int:
    """Samples in flat tops: 3 or more samples in a row stuck at the loudest level.
    (Decoded MP3s can overshoot 0 dB without clipping; those peaks aren't flat.)"""
    a = np.abs(x.astype(np.float64))
    top = a.max(initial=0.0)
    if top < 0.5:
        return 0
    flat = (a >= top * 0.999) & (np.abs(np.diff(a, prepend=0.0)) < 1e-4 * max(top, 1e-9) + 1e-7)
    hits = flat[1:] & flat[:-1]
    run = np.convolve(hits.astype(int), [1, 1], "valid") == 2  # three in a row
    return int(run.sum())


def check(x: np.ndarray) -> list[tuple[str, str]]:
    """[(level, message)], level is ok, warn or fail."""
    out = []
    secs = len(x) / SR
    if secs < MIN_SECS:
        out.append(("fail", f"Length {secs:.1f} s: too short. Read the whole passage (15 to 20 s)."))
    elif secs < GOOD_MIN:
        out.append(("warn", f"Length {secs:.1f} s: usable, but 15 to 20 s works better."))
    else:
        out.append(("ok", f"Length {secs:.1f} s"))
    if secs == 0:
        return out
    clipped = clipped_runs(x)
    if clipped > 20:
        out.append(("fail", f"Clipping: {clipped} samples hit the top. Turn the mic gain down or sit further back."))
    elif clipped:
        out.append(("warn", f"Clipping: {clipped} samples hit the top (minor)."))
    else:
        out.append(("ok", "No clipping"))
    peak = 20 * np.log10(np.max(np.abs(x)) + 1e-9)
    if peak < -30:
        out.append(("fail", f"Very quiet (peak {peak:.0f} dB). Move closer to the mic or turn the gain up."))
    elif peak < -18:
        out.append(("warn", f"Quiet (peak {peak:.0f} dB). It will be raised, but closer to the mic is better."))
    else:
        out.append(("ok", f"Level fine (peak {peak:.1f} dB)"))
    db = frame_db(x)
    floor, speech = np.percentile(db, 10), np.percentile(db, 90)
    snr = speech - floor
    if floor > -35 or snr < 20:
        out.append(("fail", f"Noisy: background {floor:.0f} dB, only {snr:.0f} dB under your voice. "
                            "Find a quieter room, turn off fans and music."))
    elif floor > -45 or snr < 30:
        out.append(("warn", f"Some background noise ({floor:.0f} dB, {snr:.0f} dB under your voice)."))
    else:
        out.append(("ok", f"Quiet background ({snr:.0f} dB under your voice)"))
    quiet = db < floor + max(10.0, snr * 0.35)
    longest, run = 0, 0
    for q in quiet:
        run = run + 1 if q else 0
        longest = max(longest, run)
    gap = longest * FRAME / SR
    if gap > 2.0:
        out.append(("warn", f"A {gap:.1f} s pause in the middle. Read straight through."))
    speaking = 1 - quiet.mean()
    if speaking < 0.6:
        out.append(("warn", f"Only {speaking:.0%} of the clip is speech. Read without long stops."))
    return out


def finish(x: np.ndarray) -> np.ndarray:
    """Peak to -3 dBFS so every reference starts at the same level."""
    peak = float(np.max(np.abs(x))) or 1.0
    return (x * (10 ** (-3 / 20) / peak)).astype(np.float32)


def save(x: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), x, SR, subtype="PCM_24")
