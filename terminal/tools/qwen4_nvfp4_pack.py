# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""tools/qwen4_nvfp4_pack.py - the engine's pack for Qwen4-35B-A3B with calibrated NVFP4 experts.

    python tools/qwen4_nvfp4_pack.py --model <RadixArk/Qwen4-35B-A3B-NVFP4 dir> --dense-gguf <dense.gguf> --out <pack dir>
    python tools/qwen4_nvfp4_pack.py --check --model <same dir> --out <pack dir>        (--model takes several folders)

The checkpoint is NVIDIA Model Optimizer's layout: NVFP4 routed experts (E2M1 codes, an E4M3 scale per 16 values, one F32
weight_scale_2 per matrix), BF16 dense layers, the word table as FP8. Only the experts are read, from the shards that hold
them. The dense layers come from a published GGUF of the same model (tools/qwen4_split_gguf.py --without-experts), the word
table and the draft layer from the files every other Qwen4 build uses. The experts are repacked, not re-quantized: the same
bits in ggml's block_nvfp4 order, the matrix scales in each expert's 16-byte tail (tools/iq_pack.py).

--check decodes a sample of experts from the checkpoint and from the finished pack and compares the values bit for bit.
"""
from __future__ import annotations
import sys
if sys.platform == "win32":
    sys.modules["_wmi"] = None            # see tools/qwen4_split_gguf.py

import argparse
import json
from pathlib import Path

import numpy as np

import nvfp4_local_pack as local

LAYERS, EXPERTS, EMBD, FF = 40, 256, 2048, 512
ROLES = (("gate", FF, EMBD), ("up", FF, EMBD), ("down", EMBD, FF))      # role, rows, columns
TAIL = 16
NAME = "model.language_model.layers.%d.mlp.experts.%d.%s_proj."


def shards(model: Path) -> list:
    """The checkpoint's files that hold a routed expert, by its own index."""
    index = json.loads((model / "model.safetensors.index.json").read_text(encoding="utf-8"))["weight_map"]
    return sorted({f for name, f in index.items() if ".mlp.experts." in name and name.startswith("model.language_model.")})


class Checkpoint(local.Checkpoint):
    """The expert shards alone, from one folder or several: the others need not be there."""

    def __init__(self, folders):
        self.folders = [Path(f) for f in ([folders] if isinstance(folders, (str, Path)) else folders)]
        first = self.path("model.safetensors.index.json").parent
        gone = [f for f in shards(first) if not self.path(f).is_file()]
        if gone:
            raise FileNotFoundError("the checkpoint is not complete: " + ", ".join(gone))
        super().__init__(first, partial_ok=True)

    def path(self, name):
        return next((d / name for d in self.folders if (d / name).is_file()), self.folders[0] / name)


def pack(model: list, dense: str, out: str) -> int:
    import iq_pack
    ck, plain = Checkpoint(model), iq_pack.Model

    class M(plain):
        def __init__(self, first):
            super().__init__(first)
            local.experts_from_checkpoint(self, ck, LAYERS, EXPERTS, EMBD, FF)
    iq_pack.Model = M
    sys.argv = ["iq_pack.py", "--gguf", dense, "--out", out, "--experts-bin", "--compat-bf16"]
    return iq_pack.main()


def check(model: list, out: str, every: int = 37) -> int:
    ck, folder, seen = Checkpoint(model), Path(out), 0
    rows = [line.split() for line in (folder / "native_experts.txt").read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
    sizes = [rows_ * (cols // 64) * 36 for _, rows_, cols in ROLES]
    if len(rows) != LAYERS or any(int(r[4]) != sum(sizes) + TAIL for r in rows):
        print("the pack's index does not fit this model")
        return 1
    with open(folder / "experts.bin", "rb") as f:
        for k in range(0, LAYERS * EXPERTS, every):
            layer, e = divmod(k, EXPERTS)
            f.seek(int(rows[layer][3]) + e * int(rows[layer][4]))
            blob = np.frombuffer(f.read(int(rows[layer][4])), np.uint8)
            tail, at = blob[-TAIL:].view(np.float32), 0
            for i, (role, n, cols) in enumerate(ROLES):
                name = NAME % (layer, e, role)
                want = local.nvfp4_dequant(ck.array(name + "weight", np.uint8), ck.array(name + "weight_scale", np.uint8),
                                           float(ck.array(name + "weight_scale_2", np.float32).reshape(-1)[0]))
                block = blob[at:at + sizes[i]].reshape(n, cols // 64, 36)
                at += sizes[i]
                codes = np.concatenate([block[:, :, 4:].reshape(n, cols // 16, 8) & 15, block[:, :, 4:].reshape(n, cols // 16, 8) >> 4], axis=-1)
                table = np.array([0, .5, 1, 1.5, 2, 3, 4, 6, 0, -.5, -1, -1.5, -2, -3, -4, -6], np.float32)
                got = (table[codes] * local.e4m3_table()[block[:, :, :4].reshape(n, cols // 16)][:, :, None] * tail[i]).reshape(n, cols)
                if not np.array_equal(np.asarray(want, np.float32) + 0.0, got.astype(np.float32) + 0.0):
                    print("layer %d expert %d %s: the values differ" % (layer, e, role))
                    return 1
                seen += 1
    print("checked %d expert matrices: every value equals the checkpoint's" % seen)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, nargs="+", help="the checkpoint's folder, or the folders its files are in")
    ap.add_argument("--dense-gguf")
    ap.add_argument("--out", required=True)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    return check(a.model, a.out) if a.check else pack(a.model, a.dense_gguf, a.out)


if __name__ == "__main__":
    raise SystemExit(main())
