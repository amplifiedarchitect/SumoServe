# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Context compression: how the model's memory of the conversation (the K/V cache) is stored.

Four levels: None = int8 (the default; it matched full precision in the facts test),
Light = k8t4, Heavy = q4_0, Max = turbo4.

SOURCE of every number below: SumoServe's K/V measurement named in MEASURED (the TurboQuant test: Qwen4-35B-A3B
UD-IQ4_XS on an RTX 3090 Ti 24 GB with 64 GB RAM, all four formats on one build on one day at a 1,048,576-token
context with 32,768 tokens of it on the card): "Phase 1 results" (cache size, drift from full precision, prompt
reading speed, writing speed at 1M) and "Facts test results" (12 questions over a 1M-token document; 84 answers per
setting across 32K, 130K, 260K and 1M). Change a number only with a new measurement, and update MEASURED.
A Mac's engine has None and Max.
"""
import sys

MEASURED = "2026-12-15, Qwen4-35B-A3B on an RTX 3090 Ti"
ONE_M = 1_048_576

# GiB of K/V cache in RAM at a 1,048,576-token context. The engine allocates it at load for the whole context
# length, so it scales with the context the user picks (Phase 0: int8 2.58 GiB at 256K, 10.31 GiB at 1M).
LEVELS = [
    {
        "id": "none", "label": "None", "kv": "int8",
        "summary": "Best quality. The default.",
        "kv_gib_1m": 10.31,
        "same_top_token": 96.97,      # % of positions with the same top token as full precision (fp16)
        "kl_mean": 0.0067,
        "read_tps_512k": 3662,        # prompt reading 512K deep, tokens/s
        "write_tps_1m": 154,          # writing at a 1M-token prompt, tokens/s
        "facts_1m": "10 of 12", "facts_total": "80 of 84",
        "note": "Matched full precision in the facts test.",
    },
    {
        "id": "light", "label": "Light", "kv": "k8t4",
        "summary": "25% less context memory, close to None.",
        "kv_gib_1m": 7.73, "same_top_token": 96.21, "kl_mean": 0.0089,
        "read_tps_512k": 2850, "write_tps_1m": 147,
        "facts_1m": "9 of 12", "facts_total": "81 of 84",
        "note": "Reads long prompts about 22% slower than None.",
    },
    {
        "id": "heavy", "label": "Heavy", "kv": "q4_0",
        "summary": "Half the context memory of None.",
        "kv_gib_1m": 5.63, "same_top_token": 95.83, "kl_mean": 0.0108,
        "read_tps_512k": 3479, "write_tps_1m": 110,
        "facts_1m": "9 of 12", "facts_total": "80 of 84",
        "note": "Writes about 29% slower at very long contexts.",
    },
    {
        "id": "max", "label": "Max", "kv": "turbo4",
        "summary": "The least context memory (TurboQuant).",
        "kv_gib_1m": 5.16, "same_top_token": 95.64, "kl_mean": 0.0121,
        "read_tps_512k": 2334, "write_tps_1m": 108,
        "facts_1m": "9 of 12", "facts_total": "81 of 84",
        "note": "Reads long prompts about 36% slower; produced the test's only fabricated answer (at 1M).",
    },
]
if sys.platform == "darwin":
    LEVELS = [lv for lv in LEVELS if lv["kv"] in ("int8", "turbo4")]
BY_ID = {lv["id"]: lv for lv in LEVELS}
OTHERS = ("none", "heavy")         # the formats the Intel and AMD engines have
DEFAULT = "none"

INFO = ("Keeps the model's memory of the conversation in fewer bits, so long contexts take less RAM. "
        "Higher levels save more memory and cost a little quality and speed. Up to 260K tokens every level "
        "answered the facts test like full precision; the differences show at 1M.")


def offered(kind: str) -> list:
    """The levels an engine (hardware.engine_for) has."""
    return [lv for lv in LEVELS if kind not in ("sycl", "hip") or lv["id"] in OTHERS]


def kv(level_id: str, kind: str) -> str:
    """The engine's word for a level; on an Intel or AMD card Light and Max are Heavy."""
    return BY_ID[level_id if level_id in [lv["id"] for lv in offered(kind)] else "heavy"]["kv"]


def kv_gib(level_id: str, context: int) -> float:
    """GiB of RAM the context cache takes at this context length."""
    return BY_ID[level_id]["kv_gib_1m"] * context / ONE_M


def table(context: int) -> list[dict]:
    """The levels with their cost at the user's own context length, for the page."""
    base = BY_ID["none"]
    out = []
    for lv in LEVELS:
        out.append({**lv,
                    "kv_gib": round(kv_gib(lv["id"], context), 2),
                    "read_vs_none": round(100 * lv["read_tps_512k"] / base["read_tps_512k"] - 100),
                    "write_vs_none": round(100 * lv["write_tps_1m"] / base["write_tps_1m"] - 100)})
    return out
