"""Colab-ready 4-bit QLoRA DPO fine-tuning script for Tier 1 (8B) fraud investigator."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import typer

app = typer.Typer(name="aegis-dpo-train", help="QLoRA DPO fine-tuning for Tier 1 8B model.")


@dataclass(frozen=True)
class DPOTrainConfig:
    """Hyperparameters and paths for 4-bit QLoRA DPO training."""

    base_model: str = "Qwen/Qwen2.5-7B-Instruct"
    preferences_path: Path = Path("data/dpo_feedback/preferences.jsonl")
    output_dir: Path = Path("checkpoints/aegis-8b-dpo")
    lora_r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    learning_rate: float = 5e-5
    beta: float = 0.1
    num_train_epochs: int = 1
    per_device_batch_size: int = 2
    max_length: int = 1024


def load_dpo_dataset(preferences_path: Path | str) -> list[dict[str, str]]:
    """Load and validate {prompt, chosen, rejected} rows from preferences.jsonl."""
    path = Path(preferences_path)
    if not path.exists():
        raise FileNotFoundError(f"DPO preferences file not found: {path}")

    rows: list[dict[str, str]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        raw: dict[str, Any] = json.loads(line)
        for key in ("prompt", "chosen", "rejected"):
            if key not in raw or not isinstance(raw[key], str):
                raise ValueError(f"Line {line_no} missing required string field '{key}'.")
        rows.append(
            {
                "prompt": raw["prompt"],
                "chosen": raw["chosen"],
                "rejected": raw["rejected"],
            }
        )
    if not rows:
        raise ValueError(f"No DPO preference records found in {path}")
    return rows


def run_dpo_training(config: DPOTrainConfig, *, dry_run: bool = False) -> dict[str, Any]:
    """Run 4-bit QLoRA DPO training (or validate dataset/config in dry_run mode)."""
    records = load_dpo_dataset(config.preferences_path)
    if dry_run:
        return {
            "status": "dry_run_ok",
            "num_records": len(records),
            "base_model": config.base_model,
            "output_dir": str(config.output_dir),
            "lora_r": config.lora_r,
            "beta": config.beta,
        }

    # Lazy imports so offline CI/tests never require GPU/transformers/trl
    import torch  # type: ignore[import-not-found]
    from datasets import Dataset  # type: ignore[import-not-found]
    from peft import LoraConfig  # type: ignore[import-not-found]
    from transformers import (  # type: ignore[import-not-found]
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
    )
    from trl import DPOConfig, DPOTrainer  # type: ignore[import-not-found]

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )
    tokenizer = AutoTokenizer.from_pretrained(config.base_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        config.base_model,
        quantization_config=bnb_config,
        device_map="auto",
    )
    peft_config = LoraConfig(
        r=config.lora_r,
        lora_alpha=config.lora_alpha,
        lora_dropout=config.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
    )
    train_dataset = Dataset.from_list(records)
    training_args = DPOConfig(
        output_dir=str(config.output_dir),
        per_device_train_batch_size=config.per_device_batch_size,
        learning_rate=config.learning_rate,
        num_train_epochs=config.num_train_epochs,
        beta=config.beta,
        max_length=config.max_length,
        logging_steps=5,
        save_strategy="epoch",
        remove_unused_columns=False,
    )
    trainer = DPOTrainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        processing_class=tokenizer,
        peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(str(config.output_dir))
    return {
        "status": "trained",
        "num_records": len(records),
        "output_dir": str(config.output_dir),
    }


@app.command()
def main(
    preferences_path: Path = typer.Option(
        Path("data/dpo_feedback/preferences.jsonl"), "--preferences-path"
    ),
    base_model: str = typer.Option("Qwen/Qwen2.5-7B-Instruct", "--base-model"),
    output_dir: Path = typer.Option(Path("checkpoints/aegis-8b-dpo"), "--output-dir"),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Validate dataset without GPU training."
    ),
) -> None:
    """CLI entry point for QLoRA DPO fine-tuning."""
    cfg = DPOTrainConfig(
        base_model=base_model,
        preferences_path=preferences_path,
        output_dir=output_dir,
    )
    summary = run_dpo_training(cfg, dry_run=dry_run)
    typer.echo(json.dumps(summary, indent=2))


if __name__ == "__main__":
    app()
