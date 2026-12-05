"""Prepares the Swiss German Orpheus for MLX (ORPHEUS_BACKEND=mlx), once per machine.

Merges the adapter griffing52/orpheus-swiss-german-lora into its base model
canopylabs/3b-de-ft-research_release and converts the result to MLX,
quantized (4-bit by default: fast enough on an Apple-silicon Mac to speak
about in real time; 8-bit is closer to the original but about half as fast).

    cd src/tts
    uv sync --extra orpheus --extra mlx
    uv run python orpheus_mlx_convert.py            # 3-bit
    uv run python orpheus_mlx_convert.py --bits 4

The base model is gated: HF_TOKEN (in .env at the repo root) needs read access
to public gated repos, and its terms must be accepted. Takes a few minutes and
about 8 GB of memory; the result (about 1.5 GB at 3-bit) goes to the folder
orpheus_mlx_tts.model_path() names, outside the repository.
"""

from __future__ import annotations

import argparse
import os
import shutil
import tempfile
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import orpheus_mlx_tts  # noqa: E402

BASE_MODEL = "canopylabs/3b-de-ft-research_release"
ADAPTER = "griffing52/orpheus-swiss-german-lora"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bits", type=int, choices=(3, 4, 6, 8), default=None, help="quantization (default ORPHEUS_MLX_BITS or 3)")
    parser.add_argument("--force", action="store_true", help="convert again even if the folder exists")
    args = parser.parse_args()
    if args.bits:
        os.environ["ORPHEUS_MLX_BITS"] = str(args.bits)
    target = orpheus_mlx_tts.model_path()
    if target.exists() and not args.force:
        print(f"already there: {target} (--force converts again)")
        return

    import torch
    from mlx_lm import convert
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    token = os.environ.get("HF_TOKEN", "").strip() or None
    with tempfile.TemporaryDirectory(prefix="orpheus-merged-") as merged:
        print(f"merging {ADAPTER} into {BASE_MODEL} ...")
        base = AutoModelForCausalLM.from_pretrained(BASE_MODEL, dtype=torch.bfloat16, token=token)
        model = PeftModel.from_pretrained(base, ADAPTER, token=token).merge_and_unload()
        model.save_pretrained(merged)
        AutoTokenizer.from_pretrained(BASE_MODEL, token=token).save_pretrained(merged)
        del model, base

        bits = orpheus_mlx_tts.bits_from_env()
        print(f"converting to MLX, {bits}-bit ...")
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        convert(merged, str(target), quantize=True, q_bits=bits)
    print(f"done: {target}")


if __name__ == "__main__":
    main()
