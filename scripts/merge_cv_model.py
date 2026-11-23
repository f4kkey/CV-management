"""Merge a trained CV adapter into its matching Qwen base checkpoint."""

import argparse
import json
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

PROFILES = {
    "qwen25": {
        "base_model": "Qwen/Qwen2.5-1.5B-Instruct",
        "revision": "989aa7980e4cf806f80c7fef2b1adb7bc71aa306",
        "adapter": Path.home() / "models/qwen25-cv-4task/adapter",
        "output": Path.home() / "models/qwen25-cv-4task/merged",
    },
    "qwen3": {
        "base_model": "Qwen/Qwen3-0.6B",
        "revision": "c1899de289a04d12100db370d81485cdf75e47ca",
        "adapter": Path.home() / "models/qwen3-cv-4task/adapter",
        "output": Path.home() / "models/qwen3-cv-4task/merged",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=PROFILES)
    args = parser.parse_args()
    profile = PROFILES[args.profile]

    adapter = profile["adapter"]
    output = profile["output"]
    adapter_config = json.loads(
        (adapter / "adapter_config.json").read_text(encoding="utf-8")
    )
    if adapter_config["base_model_name_or_path"] != profile["base_model"]:
        raise ValueError("Adapter does not match the selected base model")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing model: {output}")

    base = AutoModelForCausalLM.from_pretrained(
        profile["base_model"],
        revision=profile["revision"],
        dtype=torch.float16,
        device_map="cpu",
    )
    model = PeftModel.from_pretrained(base, adapter).merge_and_unload()
    model.save_pretrained(output, safe_serialization=True)
    AutoTokenizer.from_pretrained(
        profile["base_model"],
        revision=profile["revision"],
    ).save_pretrained(output)
    print(f"Merged {args.profile} model saved to {output}")


if __name__ == "__main__":
    main()
