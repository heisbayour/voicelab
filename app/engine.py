"""Speech engine: Chatterbox TTS (Resemble AI, MIT licence) on the CPU or an NVIDIA GPU.

Heavy imports (torch, Chatterbox) live here, so `voicelab help` and `preview` stay fast.
The weights live in the install folder (models/), set by the voicelab command.
Chatterbox adds Resemble AI's Perth watermark to everything it makes. Leave it on.
"""

import os
import re
import time
import warnings
from pathlib import Path

INSTALL = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(INSTALL / "models"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")   # the weights are on disk: no network, no HF warnings
os.environ.setdefault("TQDM_DISABLE", "1")     # Chatterbox's per-step progress bar; we print per part

# pyloudnorm warns about peaks before the limiter runs; the limiter handles them.
warnings.filterwarnings("ignore", message="Possible clipped samples")
# Library deprecation notices mean nothing to users.
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)

import numpy as np  # noqa: E402
import pyloudnorm as pyln  # noqa: E402
import torch  # noqa: E402
import torchaudio.functional as AF  # noqa: E402

REPO_ID = "ResembleAI/chatterbox"
WEIGHTS = ["ve.safetensors", "t3_cfg.safetensors", "s3gen.safetensors", "tokenizer.json", "conds.pt"]
OUT_SR = 48000

# Calm, natural narration. Chatterbox defaults are exaggeration 0.5, cfg 0.5.
PRESETS = {
    "calm": dict(exaggeration=0.4, cfg_weight=0.5, temperature=0.7),
    "default": dict(exaggeration=0.5, cfg_weight=0.5, temperature=0.8),
    "lively": dict(exaggeration=0.7, cfg_weight=0.3, temperature=0.8),
}


def split_text(text: str, max_chars: int) -> list[str]:
    """Split long text at sentence ends so each chunk stays under max_chars."""
    text = " ".join(text.split())
    if len(text) <= max_chars:
        return [text]
    chunks, cur = [], ""
    for s in re.split(r"(?<=[.!?])\s+", text):
        if cur and len(cur) + 1 + len(s) > max_chars:
            chunks.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def download_weights() -> None:
    from huggingface_hub import hf_hub_download
    for f in WEIGHTS:
        hf_hub_download(repo_id=REPO_ID, filename=f)


def load_model(threads: int | None = None):
    """Load Chatterbox once (about 1 to 3 minutes on a CPU). Returns (model, device, seconds)."""
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.set_num_threads(threads or os.cpu_count() or 4)
    try:
        from transformers.utils import logging as hf_logging
        hf_logging.set_verbosity_error()
    except Exception:
        pass
    from chatterbox.tts import ChatterboxTTS
    t0 = time.perf_counter()
    model = ChatterboxTTS.from_pretrained(device=device)
    return model, device, time.perf_counter() - t0


def synth(model, text: str, ref: str, settings: dict, seed: int,
          max_chars: int = 300, gap: float = 0.25) -> torch.Tensor:
    """Speak prepared text; long text is split at sentence ends. 1-D tensor at model.sr."""
    torch.manual_seed(seed)
    chunks = split_text(text, max_chars)
    parts = []
    for i, chunk in enumerate(chunks):
        wav = model.generate(chunk, audio_prompt_path=str(ref), **settings)
        parts.append(wav.squeeze(0).cpu())
        if i < len(chunks) - 1:
            parts.append(torch.zeros(int(model.sr * gap)))
    return torch.cat(parts)


def to_out_sr(audio: torch.Tensor, sr: int) -> np.ndarray:
    return AF.resample(audio, sr, OUT_SR).numpy().astype(np.float64)


def limit(x: np.ndarray, sr: int, ceiling_db: float = -1.0,
          lookahead_ms: float = 5.0, release_ms: float = 80.0) -> np.ndarray:
    """Look-ahead peak limiter: only the loud peaks are turned down."""
    from scipy.ndimage import minimum_filter1d
    from scipy.signal import lfilter

    ceiling = 10 ** (ceiling_db / 20)
    need = np.minimum(1.0, ceiling / np.maximum(np.abs(x), 1e-9))
    win = max(1, int(sr * lookahead_ms / 1000))
    need = minimum_filter1d(need, size=2 * win + 1, mode="nearest")
    a = np.exp(-1.0 / (sr * release_ms / 1000))
    smooth = lfilter([1 - a], [1, -a], need - 1.0) + 1.0
    return x * np.minimum(need, smooth)


def loudness_match(wav: np.ndarray, sr: int, lufs: float) -> tuple[np.ndarray, float, float]:
    """Bring audio to the target LUFS, limiting peaks to -1 dBFS."""
    meter = pyln.Meter(sr)
    before = float(meter.integrated_loudness(wav))
    out = wav
    for _ in range(4):  # limiting lowers loudness a little, so repeat
        cur = float(meter.integrated_loudness(out))
        if abs(cur - lufs) < 0.1:
            break
        out = limit(pyln.normalize.loudness(out, cur, lufs), sr)
    return out, before, float(meter.integrated_loudness(out))
