"""Merge the trained Qwen3 CV adapter into its base checkpoint."""

from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

BASE_MODEL = "Qwen/Qwen3-0.6B"
BASE_REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"
ADAPTER_PATH = Path.home() / "models/qwen3-cv-4task/adapter"
OUTPUT_PATH = Path.home() / "models/qwen3-cv-4task/merged"

base = AutoModelForCausalLM.from_pretrained(
    BASE_MODEL,
    revision=BASE_REVISION,
    dtype=torch.float16,
    device_map="cpu",
)
model = PeftModel.from_pretrained(base, ADAPTER_PATH).merge_and_unload()
model.save_pretrained(OUTPUT_PATH, safe_serialization=True)
AutoTokenizer.from_pretrained(
    BASE_MODEL,
    revision=BASE_REVISION,
).save_pretrained(OUTPUT_PATH)
print(f"Merged model saved to {OUTPUT_PATH}")
