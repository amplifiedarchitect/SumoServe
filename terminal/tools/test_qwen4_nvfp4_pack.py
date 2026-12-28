"""The NVFP4 pack of Qwen4: the experts in it hold the checkpoint's values, and --check sees one wrong byte."""
import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nvfp4_local_pack as local  # noqa: E402
import qwen4_nvfp4_pack as tool  # noqa: E402

LAYERS, EXPERTS, EMBD, FF = 2, 3, 128, 64


@pytest.fixture
def checkpoint(tmp_path, monkeypatch):
    """A ModelOpt NVFP4 checkpoint of a tiny model in two shards; a third, the word table's, is missing on purpose."""
    monkeypatch.setattr(tool, "LAYERS", LAYERS)
    monkeypatch.setattr(tool, "EXPERTS", EXPERTS)
    monkeypatch.setattr(tool, "ROLES", (("gate", FF, EMBD), ("up", FF, EMBD), ("down", EMBD, FF)))
    rng, index = np.random.default_rng(7), {"model.language_model.layers.1.ple.weight": "model-00003.safetensors"}
    for layer in range(LAYERS):
        tensors, head, at = [], {}, 0
        for e in range(EXPERTS):
            for role, rows, cols in tool.ROLES:
                name = tool.NAME % (layer, e, role)
                for key, dtype, a in (("weight", "U8", rng.integers(0, 256, (rows, cols // 2), np.uint8)),
                                      ("weight_scale", "F8_E4M3", rng.integers(1, 0x7F, (rows, cols // 16), np.uint8)),
                                      ("weight_scale_2", "F32", np.array([rng.uniform(1e-3, 1e-1)], np.float32)),
                                      ("input_scale", "F32", np.array([1.0], np.float32))):
                    raw = a.tobytes()
                    head[name + key] = {"dtype": dtype, "shape": list(a.shape), "data_offsets": [at, at + len(raw)]}
                    index[name + key] = f"model-0000{layer + 1}.safetensors"
                    tensors.append(raw)
                    at += len(raw)
        h = json.dumps(head).encode()
        (tmp_path / f"model-0000{layer + 1}.safetensors").write_bytes(struct.pack("<Q", len(h)) + h + b"".join(tensors))
    (tmp_path / "model.safetensors.index.json").write_text(json.dumps({"weight_map": index}))
    return tmp_path


class Dense:
    """What iq_pack.Model is to experts_from_checkpoint: names, and a tensor's bytes."""

    def __init__(self):
        self.where = {"token_embd.weight": (None, None, None, "dense.gguf")}

    def bytes(self, name):
        raise KeyError(name)


def test_the_pack_holds_the_checkpoints_values(checkpoint, tmp_path):
    model = local.experts_from_checkpoint(Dense(), tool.Checkpoint(checkpoint), LAYERS, EXPERTS, EMBD, FF)
    out, lines, at = tmp_path / "pack", [], 0
    out.mkdir()
    with open(out / "experts.bin", "wb") as f:
        for layer in range(LAYERS):
            parts = [model.bytes(f"blk.{layer}.ffn_{role}_exps.weight").reshape(EXPERTS, -1) for role, _, _ in tool.ROLES]
            tail = np.zeros((EXPERTS, 4), np.float32)
            for i, (role, _, _) in enumerate(tool.ROLES):
                tail[:, i] = model.bytes(f"blk.{layer}.ffn_{role}_exps.scale").view(np.float32)
            blob = np.concatenate([*parts, tail.view(np.uint8)], axis=1)
            lines.append(f"{layer} 40 40 {at} {blob.shape[1]}")
            at += blob.size
            f.write(blob.tobytes())
    (out / "native_experts.txt").write_text("# test\n" + "\n".join(lines) + "\n")
    assert tool.check(checkpoint, out, every=1) == 0
    b = bytearray((out / "experts.bin").read_bytes())
    b[at // 2] ^= 0x03
    (out / "experts.bin").write_bytes(b)
    assert tool.check(checkpoint, out, every=1) == 1


def test_the_files_can_be_in_two_folders(checkpoint, tmp_path):
    whole = {n: bytes(tool.Checkpoint(checkpoint).raw(n)) for n in (tool.NAME % (1, 0, "up") + "weight", tool.NAME % (0, 1, "down") + "weight")}
    other = tmp_path / "other"
    other.mkdir()
    (checkpoint / "model-00002.safetensors").rename(other / "model-00002.safetensors")
    ck = tool.Checkpoint([other, checkpoint])
    assert {n: bytes(ck.raw(n)) for n in whole} == whole


def test_a_missing_expert_shard_is_named(checkpoint):
    (checkpoint / "model-00002.safetensors").unlink()
    with pytest.raises(FileNotFoundError, match="model-00002"):
        tool.Checkpoint(checkpoint)
