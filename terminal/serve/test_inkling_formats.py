"""Inkling-2-Mini: the tokenizer read from a Hugging Face folder."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from sumoserve_tokenizer import Tokenizer


def test_tokenizer_from_hf_o200k(tmp_path: Path):
    hf_dir = tmp_path / "hf_o200k"
    hf_dir.mkdir()
    tok_json = {
        "version": "1.0",
        "model": {
            "type": "BPE",
            "ignore_merges": True,
            "vocab": {"hello": 0, "Ġworld": 1, "h": 2, "e": 3, "l": 4, "o": 5, "Ġ": 6, "w": 7, "r": 8, "d": 9},
            "merges": [],
        },
        "added_tokens": [
            {"id": 10, "content": "<|endoftext|>", "special": True},
        ],
    }
    (hf_dir / "tokenizer.json").write_text(json.dumps(tok_json), encoding="utf-8")
    (hf_dir / "tokenizer_config.json").write_text(json.dumps({"eos_token": "<|endoftext|>"}), encoding="utf-8")
    (hf_dir / "chat_template.jinja").write_text("{{ messages[0].content }}", encoding="utf-8")

    tok = Tokenizer.from_hf(hf_dir)
    assert tok.special_ids.get("tokenizer.ggml.eos_token_id") == 10
    assert tok.decode(tok.encode("hello")) == "hello"
