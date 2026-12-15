# coding:utf-8
"""Which model names and folders are Cohere Transcribe 2.0 models."""

import json
import os

# Transformers-format repos; the -vllm variants only serve through vLLM.
COHERE_MODEL_NAMES = [
    "CohereLabs/cohere-transcribe-2.0",
    "CohereLabs/cohere-transcribe-2.0-nano",
]

# The model repos change over time, and a frozen release cannot follow a change that needs newer code,
# so cache lookups stay on the revisions this version was tested with.
TESTED_REVISIONS = {
    "CohereLabs/cohere-transcribe-2.0": "e317dfd3fbb332e2478a9d8f6672a5a73731ce6b",
    "CohereLabs/cohere-transcribe-2.0-nano": "bb5db01cc62986c11ea68c7e141ca95a262cc35b",
}

COHERE_REPO_PREFIX = "coherelabs/cohere-transcribe"
COHERE_MODEL_TYPE = "cohere_asr_v2"


def is_cohere_model(model_name_or_path: str) -> bool:
    if os.path.isdir(model_name_or_path):
        return is_cohere_folder(model_name_or_path)
    return model_name_or_path.strip().lower().startswith(COHERE_REPO_PREFIX)


def is_cohere_folder(model_dir: str) -> bool:
    """Check a folder directly, without interpreting a missing path as a repo ID."""
    if not model_dir or not os.fspath(model_dir).strip():
        return False
    config_path = os.path.join(model_dir, "config.json")
    if not os.path.isfile(config_path):
        return False
    try:
        with open(config_path, encoding="utf8") as config_file:
            config = json.load(config_file)
    except (OSError, ValueError):  # unreadable or not JSON: not a model this app can load
        return False
    return isinstance(config, dict) and config.get("model_type") == COHERE_MODEL_TYPE
