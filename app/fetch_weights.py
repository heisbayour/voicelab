"""Download the Chatterbox weights from Hugging Face into HF_HOME (set by install.ps1).

Weights always come from Hugging Face to this PC, never from the Voice Lab repo.
Retries on network errors. After the first failure it switches off Hugging Face's
xet transfer and uses plain HTTPS downloads, which resume where they stopped.
"""
import os
import sys
import time

FILES = ["ve.safetensors", "t3_cfg.safetensors", "s3gen.safetensors", "tokenizer.json", "conds.pt"]
TRIES = 4


def main() -> int:
    for attempt in range(1, TRIES + 1):
        if attempt > 1:
            os.environ["HF_HUB_DISABLE_XET"] = "1"
        try:
            from huggingface_hub import hf_hub_download
            for f in FILES:
                hf_hub_download("ResembleAI/chatterbox", f)
                print(f"  ok {f}", flush=True)
            return 0
        except Exception as e:  # network drops, CDN errors
            print(f"  download interrupted ({type(e).__name__}: {str(e)[:200]})", flush=True)
            if attempt == TRIES:
                return 1
            wait = 10 * attempt
            print(f"  trying again in {wait} s (attempt {attempt + 1} of {TRIES})...", flush=True)
            time.sleep(wait)
            for mod in [m for m in sys.modules if m.startswith("huggingface_hub")]:
                del sys.modules[mod]  # re-read HF_HUB_DISABLE_XET
    return 1


if __name__ == "__main__":
    sys.exit(main())
