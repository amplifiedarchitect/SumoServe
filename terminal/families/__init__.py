# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The model families SumoServe runs, one module each. A family's module holds everything the app needs to know about it:

    ID, INFO                            its name in the lists; INFO: title, maker, size, good_at, license, engine, about
    build(name)                         a build's pinned files: build_title, repo, revision, files, prepared_gb,
                                        bits_per_weight, and page / fits_card_gib where they differ from the repo / the card
    pack_dir(quant, prep)               the folder of the prepared tokenizer (and index)
    prepared(quant, prep)               the prepared files are there
    prepare(run, quant, files, prep)    make them; run.step(words, percent), run.tool(args, words), run.server, run.log
    ready(prep, files)                  what the engine reads is on the disk (prep: what prepare() returned)
    launch(c)                           the engine's start: args, tokenizer, model_name, config, vision_model
                                        (c: vals, hw, files, prep, ctx, kv, server, vision_exe)

API is raised when these parts change: the app runs only a server folder made for its own number.
"""
import importlib

API = 1
NAMES = ("qwen4", "flash_next", "inkling_2_mini", "nemochonk", "muse_glimmer")          # in the order the lists show them


def load() -> dict:
    """{ID: module}. A file that is not named here (left by an earlier version) is not read."""
    return {m.ID: m for m in (importlib.import_module(f"{__name__}.{n}") for n in NAMES)}
