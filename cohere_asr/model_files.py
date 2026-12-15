# coding:utf-8
"""Resolve Cohere Transcribe models strictly from local files."""

from pathlib import Path
from typing import Optional

from huggingface_hub import snapshot_download

from .model_ids import TESTED_REVISIONS, is_cohere_folder

# Match the subset stored by earlier releases, excluding images and test audio.
MODEL_FILE_PATTERNS = ["*.json", "*.safetensors", "*.jinja", "alignment_tokenizer/*"]


class LocalModelError(OSError):
    """The chosen folder or cached snapshot cannot supply the model."""


def local_model_dir(model: str, cache_dir: Optional[str]) -> str:
    """Only the two built-in choices can refer to a cached Hub snapshot."""
    if model in TESTED_REVISIONS:
        try:
            model = snapshot_download(
                model, revision=TESTED_REVISIONS[model], cache_dir=cache_dir,
                allow_patterns=MODEL_FILE_PATTERNS, local_files_only=True,
            )
        except (OSError, ValueError) as error:
            raise LocalModelError("Model unavailable in the local cache. Choose a local model folder.") from error

    # Transformers can silently use the main vocabulary for word timing when
    # given a repo ID or a snapshot missing the alignment tokenizer.
    if not is_cohere_folder(model):
        raise LocalModelError("Choose a local Cohere Transcribe 2.0 model folder.")
    folder = Path(model)
    required = ("processor_config.json", "tokenizer.json", "tokenizer_config.json",
                "alignment_tokenizer/tokenizer.json", "alignment_tokenizer/tokenizer_config.json")
    weights = ("model.safetensors", "model.safetensors.index.json")
    has_weights = any((folder / name).is_file() for name in weights)
    if not has_weights or not all((folder / name).is_file() for name in required):
        raise LocalModelError("Choose a complete local model folder including alignment_tokenizer.")
    return model
