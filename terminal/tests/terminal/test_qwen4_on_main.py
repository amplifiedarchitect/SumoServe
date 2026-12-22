"""Tests for Qwen4-35B-A3B `.sumoserve` builds on the main `sumoserve` engine (SUMOSERVE_QWEN4_ON_MAIN / capability sumoserve_on_main).

Verifies:
1. ONE ENGINE (owner decision 2026-12-14, release 0.2.32): every tier runs on the main `sumoserve` on NVIDIA and Intel Arc whatever the switch or the engine manifest says; AMD (hip) keeps its default (`sumoserve-q4-lite`, unchanged) and the switch still picks either route there; a Mac is its own conversion.
2. On AMD the opt-in switch (`SUMOSERVE_QWEN4_ON_MAIN=1`) routes single-request `.sumoserve` tiers
   on CUDA / HIP / SYCL to `sumoserve` (`main_paths`, `main_engine_args`, `MAIN_ENV`, calibrated hot-expert profile).
3. Parallel > 1 keeps multi-request `.sumoserve` runs on `sumoserve-q4-lite` on AMD only (the main route takes them on NVIDIA and Intel).
4. Disk-space check (`need + 5 GB` headroom) refuses with one plain sentence and stays cleanly on `sumoserve-q4-lite`.
5. `setup.qwen4_main_prepare` and lazy `qwen4_main_prepare_if_needed` invoke the exact conversion chain (`Q4S_ROT=0`,
   `iq_pack --compat-bf16`, `qwen4_sumoserve_pack_fix --q4s --sumoserve`, `write_main_profile`, `qwen4_mtp_sumoserve_rt`,
   `qwen4_vision_sumoserve_to_gguf`) and skip fresh outputs.
6. `serve/qwen4_kind.py` routes converted `.sumoserve` tiers via the `sumoserve` main dialect: `/health` reports `images: true`
   when `vision` (`mmproj`) is present, MTP points at `<D>/mtp/rt` (and degrades if `MTP.sumoserve` is deleted), and Loop
   passes `--loop-adapter ... --loop-passes 2 --loop-coda compact|universal` + `loop_direct_default`.
7. `qwen4_fit.py` `on_main=True` RAM page-cache spill mode and `SUMOSERVE_QWEN4_SPILL_GGUF=1` stopgap rule.
"""
from __future__ import annotations

import os
import sys
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TERMINAL = Path(__file__).resolve().parents[2]
if str(TERMINAL) not in sys.path:
    sys.path.insert(0, str(TERMINAL))

import setup  # noqa: E402
from serve import qwen4_kind as K  # noqa: E402
from serve import server  # noqa: E402
from sumoserve_control import qwen4_family as F  # noqa: E402
from sumoserve_control import qwen4_fit as FIT  # noqa: E402


def _fake_component(version: str = "0.1.79", features=None):
    return [SimpleNamespace(version=version, exe=Path("/eng/sumoserve.exe"), raw={"features": features or []})]


class TestQwen4OnMainSwitchAndRouting(unittest.TestCase):
    def test_default_behavior_is_the_main_route_on_nvidia_and_intel_and_unchanged_on_amd_and_mac(self):
        env = {}
        with mock.patch("sumoserve_control.shape_engine.installed", return_value=_fake_component("0.1.78", [])):
            self.assertFalse(F.qwen4_on_main_enabled(env=env))                    # no build named: nothing to judge
            for b in F.BUILDS:
                for be in ("cuda", "sycl"):                                       # one engine (owner 2026-12-14): the main route, whatever the engine manifest declares
                    self.assertTrue(F.uses_main_converter(b, be, env=env))
                    self.assertEqual(F.program_for(b, be, env=env), F.GGUF_PROGRAM)
                    self.assertFalse(F.uses_standalone_host(b, be, env=env))
                    self.assertEqual(F.exe_reference(b, be, env=env), "component:sumoserve-q4-lite")
                self.assertFalse(F.uses_main_converter(b, "hip", env=env))        # AMD: unchanged
                self.assertEqual(F.program_for(b, "hip", env=env), F.SUMOSERVE_PROGRAM)
                self.assertTrue(F.uses_standalone_host(b, "hip", env=env))
                self.assertEqual(F.exe_reference(b, "hip", env=env), "component:sumoserve-q4-lite/sumoserve-q4-lite")
                # Mac Metal unchanged
                self.assertTrue(F.uses_metal_converter(b, "metal"))
                self.assertEqual(F.program_for(b, "metal", env=env), F.GGUF_PROGRAM)
        self.assertEqual(FIT.recommend(16, 32), {"build": "Compact", "ple": "Q4"})          # (the v3 Compact file is bigger than v2: the Q8_0 table no longer fits beside it on 32 GB of RAM)
        self.assertEqual(FIT.recommend_build(16, 32, env={}), {"build": "Compact", "ple": "Q4"})

    def test_env_switch_and_engine_capability_flag(self):
        with mock.patch("sumoserve_control.shape_engine.installed", return_value=_fake_component("0.1.78", [])):
            for truthy in ("1", "true", "ON", "yes"):
                self.assertTrue(F.qwen4_on_main_enabled(env={F.QWEN4_ON_MAIN_ENV: truthy}), truthy)
            for falsy in ("0", "false", "off", "no", ""):
                self.assertFalse(F.qwen4_on_main_enabled(env={F.QWEN4_ON_MAIN_ENV: falsy}), repr(falsy))

        # One engine (owner 2026-12-14): the capability word, the card and the RAM no longer decide the route on NVIDIA / Intel (tests/terminal/test_qwen4_route_default.py); the word says whether the engine can run it (tier_engine_ready)
        with mock.patch("sumoserve_control.shape_engine.installed", return_value=_fake_component("0.1.79", ["sumoserve_on_main"])):
            self.assertFalse(F.qwen4_on_main_enabled(env={}))                                       # nothing named: nothing to judge
            self.assertTrue(F.uses_main_converter("Compact", "cuda", env={}, vram_gib=48.0, ram_gib=64.0))      # fits a 48 GB card: the main route as well
            self.assertTrue(F.uses_main_converter("Compact", "cuda", env={}, vram_gib=12.0, ram_gib=64.0))
            self.assertEqual(F.program_for("Compact", "cuda", env={}, vram_gib=48.0, ram_gib=64.0), F.GGUF_PROGRAM)
            self.assertFalse(F.uses_main_converter("Compact", "hip", env={}, vram_gib=12.0, ram_gib=64.0))      # AMD keeps its default
            # SUMOSERVE_QWEN4_ON_MAIN=0 cannot pick sumoserve-q4-lite where the package has none; on AMD it keeps it
            for falsy in ("0", "false", "off", "no"):
                self.assertTrue(F.qwen4_on_main_enabled(env={F.QWEN4_ON_MAIN_ENV: falsy}, build="Compact", backend="cuda"), falsy)
                self.assertEqual(F.program_for("Compact", "cuda", env={F.QWEN4_ON_MAIN_ENV: falsy}), F.GGUF_PROGRAM)
                self.assertEqual(F.program_for("Compact", "hip", env={F.QWEN4_ON_MAIN_ENV: falsy}), F.SUMOSERVE_PROGRAM)

    def test_parallel_greater_than_1_follows_the_backend_list(self):
        on = {F.QWEN4_ON_MAIN_ENV: "1"}
        for b in F.BUILDS:
            for be in ("cuda", "hip", "sycl"):
                self.assertTrue(F.uses_main_converter(b, be, env=on, parallel=1))
                self.assertEqual(F.program_for(b, be, env=on, parallel=1), F.GGUF_PROGRAM)
                main_ok = F.has_q4lite(be) is False or be in F.MAIN_PARALLEL_BACKENDS           # NVIDIA and Intel: always main (no q4-lite there; Intel withholds the slot flags); AMD keeps sumoserve-q4-lite for N > 1
                self.assertEqual(F.uses_main_converter(b, be, env=on, parallel=4), main_ok, (b, be))
                self.assertEqual(F.program_for(b, be, env=on, parallel=4), F.GGUF_PROGRAM if main_ok else F.SUMOSERVE_PROGRAM, (b, be))
                self.assertEqual(F.uses_standalone_host(b, be, env=on, parallel=4), not main_ok, (b, be))
        # GGUF builds and Metal are never routed through main_converter
        self.assertFalse(F.uses_main_converter(F.GGUF_BUILD, "cuda", env=on))
        self.assertFalse(F.uses_main_converter("Compact", "metal", env=on))

    def test_main_paths_args_profile_and_disk_check(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = F.main_paths(root / "models", "Compact")
            self.assertEqual(mp["dir"], root / "models" / "main" / "compact")
            self.assertEqual(mp["gguf"], root / "models" / "main" / "compact" / "Compact.gguf")
            self.assertEqual(mp["pack"], root / "models" / "main" / "compact" / "pack")
            self.assertEqual(mp["profile"], root / "models" / "main" / "compact" / "profile.bin")
            self.assertEqual(mp["mtp_rt"], root / "models" / "main" / "compact" / "mtp" / "rt")
            self.assertEqual(mp["mmproj"], root / "models" / "main" / "compact" / "vision" / F.METAL_VISION_GGUF)
            self.assertEqual(F.MAIN_ENV, {"SUMOSERVE_PREFILL_CPU_SHARE": "auto"})

            # Disk check: need + 5 GB headroom
            need = F.main_disk_need_bytes("Compact", mtp=True, vision=True)
            ok_low, msg_low = F.main_disk_check(root, "Compact", mtp=True, vision=True, free_bytes=need + 4_999_999_999)
            self.assertFalse(ok_low)
            self.assertIsNone(__import__("re").search(r"q4.?lite", msg_low or "", __import__("re").I))   # NVIDIA: no engine to stay on (the default backend is cuda); AMD keeps its text (test_qwen4_display_names)
            self.assertIn("5 GB headroom", msg_low)
            ok_hi, msg_hi = F.main_disk_check(root, "Compact", mtp=True, vision=True, free_bytes=need + 5_000_000_000)
            self.assertTrue(ok_hi)
            self.assertIsNone(msg_hi)

            # main_engine_args
            args = F.main_engine_args(mp, "/m/PLE.gguf", ctx=131072, kv="int8", vision=True, build="Compact", backend="cuda")
            for pair in (
                ("--pack", str(mp["pack"])),
                ("--native", str(mp["gguf"])),
                ("--native-dense-gguf", str(mp["gguf"])),
                ("--ple-gguf", "/m/PLE.gguf"),
                ("--ple-io", "direct"),
                ("--expert-profile", str(mp["profile"])),
                ("--expert-cache", "auto"),
                ("--prefill", "4096"),
                ("--kv", "int8"),
                ("--spec", "2"),
                ("--max-context", "131072"),
            ):
                i = args.index(pair[0])
                self.assertEqual(args[i + 1], pair[1], pair)
            self.assertIn("--kv-grow", args)
            self.assertIn("--vision", args)

            # With Loop on Compact -> compact coda; on Balanced -> universal coda
            args_loop = F.main_engine_args(mp, "/m/PLE.gguf", loop="/m/Loop.safetensors", build="Compact", backend="cuda")
            i = args_loop.index("--loop-adapter")
            self.assertEqual(args_loop[i:i + 6], ["--loop-adapter", "/m/Loop.safetensors", "--loop-passes", "2", "--loop-coda", "compact"])
            args_loop_b = F.main_engine_args(mp, "/m/PLE.gguf", loop="/m/Loop.safetensors", build="Balanced", backend="cuda")
            j = args_loop_b.index("--loop-adapter")
            self.assertEqual(args_loop_b[j:j + 6], ["--loop-adapter", "/m/Loop.safetensors", "--loop-passes", "2", "--loop-coda", "universal"])

            # write_main_profile prefers calibrated profile (81,944 B) and falls back to uniform when absent
            prof_cal = root / "prof_cal.bin"
            src_kind = F.write_main_profile(prof_cal)
            self.assertEqual(src_kind, "calibrated")
            self.assertEqual(prof_cal.read_bytes(), F.CALIBRATED_PROFILE_FILE.read_bytes())

            prof_uni = root / "prof_uni.bin"
            src_kind_u = F.write_main_profile(prof_uni, calibrated_path=root / "missing.bin")
            self.assertEqual(src_kind_u, "uniform")
            self.assertEqual(prof_uni.stat().st_size, 81944)


class TestSetupMainPrepare(unittest.TestCase):
    def _tok_files(self, root: Path) -> dict:
        td = root / "tok"
        td.mkdir(parents=True, exist_ok=True)
        out = {}
        for name in F.TOKENIZER_FILES:
            p = td / name
            p.write_text("{}", encoding="utf-8")
            out[name] = p
        return out

    def test_disk_refusal_falls_back_cleanly_without_running_converters(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sumoserve = root / "Qwen4-35B-A3B-Compact.sumoserve"
            ple = root / "Qwen4-35B-A3B-PLE-Q4.gguf"
            mtp = root / "Qwen4-35B-A3B-MTP.sumoserve"
            vis = root / "Qwen4-35B-A3B-Vision.sumoserve"
            for p in (sumoserve, ple, mtp, vis):
                p.write_bytes(b"x")
            mp = F.main_paths(root, "Compact")
            with mock.patch.object(setup, "run") as m_run, mock.patch.object(setup, "warn") as m_warn:
                res = setup.qwen4_main_prepare(mp, sumoserve, ple, self._tok_files(root), mtp, vis, free_bytes=1_000_000_000)
            self.assertFalse(res["ok"])
            self.assertEqual(res["reason"], "disk")
            self.assertIn("free some disk space", res["message"])          # (no backend named: NVIDIA, which has no other engine to stay on)
            m_run.assert_not_called()
            m_warn.assert_called_once()

    def test_main_prepare_chain_and_lazy_first_start(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sumoserve = root / "Qwen4-35B-A3B-Compact.sumoserve"
            ple = root / "Qwen4-35B-A3B-PLE-Q4.gguf"
            mtp = root / "Qwen4-35B-A3B-MTP.sumoserve"
            vis = root / "Qwen4-35B-A3B-Vision.sumoserve"
            reader = root / "sumoserve-vision.exe"
            for p in (sumoserve, ple, mtp, vis, reader):
                p.write_bytes(b"x")
            tok = self._tok_files(root)

            ran = []
            envs = []

            def fake_run(cmd, cwd=None, env=None, check=True, quiet=False):
                tool = Path(cmd[1]).name
                ran.append((tool, list(cmd)))
                envs.append(env)
                if tool == "qwen4_sumoserve_to_gguf.py":
                    out = Path(cmd[cmd.index("--out") + 1])
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(b"GGUF")
                elif tool == "iq_pack.py":
                    out = Path(cmd[cmd.index("--out") + 1])
                    (out / "tokenizer").mkdir(parents=True, exist_ok=True)
                    (out / "tokenizer" / "vocab.json").write_text("{}", encoding="utf-8")
                    (out / "native_experts.txt").write_text("# v4\n", encoding="utf-8")
                elif tool == "qwen4_sumoserve_pack_fix.py":
                    pack = Path(cmd[2])
                    (pack / "native_experts.txt").write_text("# sumoserve native experts v6 (n_expert 256)\n", encoding="utf-8")
                elif tool == "qwen4_mtp_sumoserve_rt.py":
                    out = Path(cmd[cmd.index("--out") + 1])
                    out.mkdir(parents=True, exist_ok=True)
                    (out / "dense.bin").write_bytes(b"d")
                    (out / "dense.txt").write_text("t f32 1 1 0 4\n", encoding="utf-8")
                    (out / "experts.txt").write_text(f"format q4s\nsumoserve_file {mtp}\n", encoding="utf-8")
                elif tool == "qwen4_vision_sumoserve_to_gguf.py":
                    out = Path(cmd[cmd.index("--out") + 1])
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(b"MMPROJ")

            old_cfg = {
                "exe": "component:sumoserve-q4-lite/sumoserve-q4-lite",
                "arch": F.ARCH,
                "model_name": "qwen4-35b-a3b-compact",
                "backend": "hip",          # AMD: the one backend where the switch still picks the route (owner 2026-12-14, one engine)
                "args": ["--model", str(sumoserve), "--ple-gguf", str(ple), "--max-ctx", "131072", "--kv", "int8", "--vision", str(vis)],
                F.MTP_CONFIG_KEY: str(mtp),
                F.MTP_MODE_KEY: "auto",
            }

            with mock.patch.object(setup, "run", side_effect=fake_run), mock.patch.object(setup, "qwen4_ensure_zstd"):
                # With switch OFF (AMD): returns original sumoserve-q4-lite config unchanged
                unchanged = setup.qwen4_main_prepare_if_needed(old_cfg, tok=tok, reader=reader, free_bytes=50_000_000_000, env={})
                self.assertEqual(unchanged, old_cfg)
                self.assertEqual(ran, [])

                # With switch ON + low disk: returns original config unchanged
                low_disk = setup.qwen4_main_prepare_if_needed(old_cfg, tok=tok, reader=reader, free_bytes=1_000_000_000, env={F.QWEN4_ON_MAIN_ENV: "1"})
                self.assertEqual(low_disk, old_cfg)
                self.assertEqual(ran, [])

                # With switch ON + ample disk: converts and returns main `sumoserve` config
                converted = setup.qwen4_main_prepare_if_needed(old_cfg, tok=tok, reader=reader, free_bytes=50_000_000_000, env={F.QWEN4_ON_MAIN_ENV: "1"})

            self.assertEqual(
                [t for t, _ in ran],
                ["qwen4_sumoserve_to_gguf.py", "iq_pack.py", "qwen4_sumoserve_pack_fix.py", "qwen4_mtp_sumoserve_rt.py", "qwen4_vision_sumoserve_to_gguf.py"],
            )
            # Q4S_ROT=0 explicitly set for dense GGUF conversion
            self.assertEqual(envs[0]["Q4S_ROT"], "0")
            # pack_fix invoked with --q4s --sumoserve <sumoserve>
            pf_cmd = ran[2][1]
            self.assertIn("--q4s", pf_cmd)
            self.assertEqual(pf_cmd[pf_cmd.index("--sumoserve") + 1], str(sumoserve))

            self.assertEqual(converted["exe"], "component:sumoserve-q4-lite")
            self.assertEqual(converted["env"]["SUMOSERVE_PREFILL_CPU_SHARE"], "auto")
            self.assertTrue(F.is_main_converted_config(converted))
            self.assertEqual(converted["vision"]["mmproj"], str(F.main_paths(root, "Compact")["mmproj"]))
            self.assertEqual(converted[F.MTP_CONFIG_KEY], str(F.main_paths(root, "Compact")["mtp_rt"]))


class TestPictureBudgetIsKept(unittest.TestCase):
    """W1-15: a `.sumoserve` tier's picture budget (vision.max_tokens) survives a setup run again and the v3 conversion; it became the 1024 default because only the GGUF builds (#9362) read the earlier config."""

    def convert(self, old_vision):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sumoserve, ple, mtp, vis, reader = (root / n for n in ("Qwen4-35B-A3B-Compact.sumoserve", "Qwen4-35B-A3B-PLE-Q4.gguf", "Qwen4-35B-A3B-MTP.sumoserve", "Qwen4-35B-A3B-Vision.sumoserve", "sumoserve-vision.exe"))
            for p in (sumoserve, ple, mtp, vis, reader):
                p.write_bytes(b"x")
            tok = TestSetupMainPrepare._tok_files(None, root)

            def fake_run(cmd, cwd=None, env=None, check=True, quiet=False):
                tool = Path(cmd[1]).name
                out = Path(cmd[cmd.index("--out") + 1]) if "--out" in cmd else None
                if tool == "qwen4_sumoserve_to_gguf.py":
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(b"GGUF")
                elif tool == "iq_pack.py":
                    (out / "tokenizer").mkdir(parents=True, exist_ok=True)
                    (out / "tokenizer" / "vocab.json").write_text("{}", encoding="utf-8")
                    (out / "native_experts.txt").write_text("# v4\n", encoding="utf-8")
                elif tool == "qwen4_sumoserve_pack_fix.py":
                    (Path(cmd[2]) / "native_experts.txt").write_text("# sumoserve native experts v6 (n_expert 256)\n", encoding="utf-8")
                elif tool == "qwen4_mtp_sumoserve_rt.py":
                    out.mkdir(parents=True, exist_ok=True)
                    (out / "dense.bin").write_bytes(b"d")
                    (out / "dense.txt").write_text("t f32 1 1 0 4\n", encoding="utf-8")
                    (out / "experts.txt").write_text(f"format q4s\nsumoserve_file {mtp}\n", encoding="utf-8")
                elif tool == "qwen4_vision_sumoserve_to_gguf.py":
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(b"MMPROJ")
            old = {"exe": "component:sumoserve-q4-lite/sumoserve-q4-lite", "arch": F.ARCH, "model_name": "qwen4-35b-a3b-compact", "backend": "cuda",
                   "args": ["--model", str(sumoserve), "--ple-gguf", str(ple), "--max-ctx", "131072", "--kv", "int8", "--vision", str(vis)], F.MTP_CONFIG_KEY: str(mtp), F.MTP_MODE_KEY: "auto"}
            if old_vision is not None:
                old["vision"] = old_vision
            with mock.patch.object(setup, "run", side_effect=fake_run), mock.patch.object(setup, "qwen4_ensure_zstd"):
                return setup.qwen4_main_prepare_if_needed(old, tok=tok, reader=reader, free_bytes=50_000_000_000, env={F.QWEN4_ON_MAIN_ENV: "1"})

    def test_a_saved_budget_stays_through_the_conversion_again(self):
        got = self.convert({"gpu": True, "max_tokens": 700, "exe": "x", "mmproj": "y", "model": "z"})
        self.assertEqual(got["vision"]["max_tokens"], 700)
        self.assertIs(got["vision"]["gpu"], True)

    def test_no_saved_budget_is_the_default_as_before(self):
        self.assertEqual(self.convert(None)["vision"]["max_tokens"], setup.VISION["gpu"]["max_tokens"])
        self.assertEqual(self.convert({"gpu": True, "max_tokens": 1024})["vision"]["max_tokens"], 1024)

    def test_the_install_reads_the_earlier_config_of_the_model_or_the_adopted_one(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "install"
            adopted_dir = Path(td) / "adopted"
            home.mkdir()
            adopted_dir.mkdir()
            tag = "qwen4-35b-a3b-compact"
            with mock.patch.object(setup, "home", return_value=home):
                self.assertIsNone(setup.qwen4_saved_vision(tag, None))
                adopted = adopted_dir / f"sumoserve-{tag}.json"
                adopted.write_text(json.dumps({"vision": {"gpu": True, "max_tokens": 700}}), encoding="utf-8")
                self.assertEqual(setup.qwen4_saved_vision(tag, adopted)["max_tokens"], 700)
                self.assertIsNone(setup.qwen4_saved_vision(tag, adopted_dir / "sumoserve-another-model.json"), "an adopted config of another model is not this one's")
                (home / f"sumoserve-{tag}.json").write_text(json.dumps({"vision": {"gpu": True, "max_tokens": 512}}), encoding="utf-8")
                self.assertEqual(setup.qwen4_saved_vision(tag, adopted)["max_tokens"], 512, "the model's own config comes first")
                self.assertEqual(setup.vision_tokens(None, "gpu", setup.qwen4_saved_vision(tag, adopted)), 512)
                self.assertEqual(setup.vision_tokens(2048, "gpu", setup.qwen4_saved_vision(tag, adopted)), 2048, "an explicit --vision-tokens wins")
                self.assertEqual(setup.vision_tokens(None, "cpu", setup.qwen4_saved_vision(tag, adopted)), 300, "another reader device does not take a GPU budget")


class TestServeMainDialectAndHealth(unittest.TestCase):
    def test_converted_sumoserve_tier_uses_main_dialect_vision_mtp_and_loop(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = F.main_paths(root, "Compact")
            mp["pack"].mkdir(parents=True)
            mp["mtp_rt"].mkdir(parents=True)
            mp["vision_dir"].mkdir(parents=True)
            mp["gguf"].write_bytes(b"g")
            mp["profile"].write_bytes(b"p")
            mp["mmproj"].write_bytes(b"m")
            ple = root / "PLE.gguf"
            ple.write_bytes(b"p")
            mtp_sumoserve = root / "Qwen4-35B-A3B-MTP.sumoserve"
            mtp_sumoserve.write_bytes(b"s")
            (mp["mtp_rt"] / "dense.bin").write_bytes(b"d")
            (mp["mtp_rt"] / "dense.txt").write_text("x\n", encoding="utf-8")
            (mp["mtp_rt"] / "experts.txt").write_text(f"format q4s\nsumoserve_file {mtp_sumoserve}\n", encoding="utf-8")
            loop_file = root / F.LOOP_FILE
            loop_file.write_bytes(b"l")

            cfg = {
                "exe": "component:sumoserve-q4-lite",
                "arch": F.ARCH,
                "model_name": "qwen4-35b-a3b-compact",
                "backend": "cuda",
                "drafting": "off",
                "args": F.main_engine_args(mp, ple, ctx=131072, kv="int8", vision=True, build="Compact", backend="cuda"),
                F.MTP_CONFIG_KEY: str(mp["mtp_rt"]),
                F.MTP_MODE_KEY: "auto",
                "vision": F.main_vision_section(root / "sumoserve-vision.exe", mp, 2048),
            }
            self.assertFalse(K.is_sumoserve_build(cfg))
            self.assertTrue(K.engine_serves(cfg))

            with mock.patch.object(K, "probe", return_value=None), mock.patch.object(F, "main_spec_deep_backend", return_value=None):   # an engine without --spec-long-ctx
                args = server.engine_args(cfg, "C:/eng/sumoserve.exe", announce=False)
            self.assertIn("--vision", args)
            self.assertEqual(args[args.index("--mtp") + 1], str(mp["mtp_rt"]))
            self.assertEqual(args.count("--spec"), 1)
            self.assertEqual(args[args.index("--spec") + 1], "2")
            with mock.patch.object(K, "probe", return_value=None), mock.patch.object(F, "main_spec_deep_backend", return_value="cuda"):  # ONE-ENG: an engine that takes it
                args = server.engine_args(cfg, "C:/eng/sumoserve.exe", announce=False)
            self.assertEqual((args.count("--spec"), args[args.index("--spec") + 1], args[args.index("--spec-long-ctx") + 1]), (1, "3", "3072"))

            # Verify /health images=True when vision section creates svc.vision
            fake_svc = SimpleNamespace(vision=object(), hy4=False, inkling=False, ling32=False, engine=SimpleNamespace(info={}))
            self.assertTrue(server.Service.has_vision(fake_svc))

            # Loop on Compact main-route drops MTP cleanly and passes --loop-coda compact + loop_direct_default
            cfg_loop = {**cfg, F.LOOP_CONFIG_KEY: str(loop_file)}
            with mock.patch.object(K, "probe", return_value=None):
                args_loop = server.engine_args(cfg_loop, "C:/eng/sumoserve.exe", announce=False)
            self.assertNotIn("--mtp", args_loop)
            i = args_loop.index("--loop-adapter")
            self.assertEqual(args_loop[i:i + 6], ["--loop-adapter", str(loop_file), "--loop-passes", "2", "--loop-coda", "compact"])
            self.assertTrue(K.loop_direct_default(cfg_loop))

            # If MTP.sumoserve referenced by experts.txt is deleted, MTP degrades cleanly without blocking start
            mtp_sumoserve.unlink()
            with mock.patch.object(K, "probe", return_value=None):
                args_no_mtp = server.engine_args(cfg, "C:/eng/sumoserve.exe", announce=False)
            self.assertNotIn("--mtp", args_no_mtp)
            self.assertIn("--vision", args_no_mtp)


class TestFitOnMainAndStopgap(unittest.TestCase):
    def test_on_main_ram_page_cache_spill_mode(self):
        # 12 GB card + 32 GB RAM: Compact spills ~3-4 GiB into RAM page cache -> hybrid
        self.assertEqual(FIT.mode_of("Compact", 12.0, 32.0, "Q4", backend="cuda", on_main=True), "hybrid")
        # 12 GB card + 8 GB RAM: not enough RAM for spill + OS_RESERVE_GIB -> drive
        self.assertEqual(FIT.mode_of("Compact", 12.0, 8.0, "Q4", backend="cuda", on_main=True), "drive")
        # 24 GB card: Compact fits resident
        self.assertEqual(FIT.mode_of("Compact", 24.0, 32.0, "Q4", backend="cuda", on_main=True), "resident")

        rec = FIT.recommend_build(16.0, 32.0, backend="cuda", on_main=True)
        self.assertTrue(rec["on_main"])
        self.assertEqual(rec["build"], "Compact")
        self.assertIn(rec["mode"], ("resident", "hybrid"))

        adv_main = FIT.advise(16.0, 32.0, backend="cuda", on_main=True)
        adv_def = FIT.advise(16.0, 32.0, backend="hip")          # AMD keeps the q4-lite numbers; cuda and sycl follow the main route by default (owner 2026-12-14)
        self.assertEqual(FIT.advise(16.0, 32.0, backend="cuda")["download_gb"], adv_main["download_gb"])
        self.assertGreater(adv_main["download_gb"], adv_def["download_gb"])

    def test_stopgap_spill_gguf_flag(self):
        # Unset -> unchanged (.sumoserve)
        self.assertEqual(FIT.recommend_build(12.0, 32.0, backend="cuda", env={})["build"], "Compact")
        # Enabled -> 12-16 GB cards spilling .sumoserve recommend UD-Q4_K_XL (RAM >= 32) or GSQ-RCO-IQ3_S (tighter RAM)
        stop_env = {FIT.SUMOSERVE_SPILL_GGUF_ENV: "1"}
        r12_32 = FIT.recommend_build(12.0, 32.0, backend="cuda", env=stop_env)
        self.assertEqual(r12_32["build"], "UD-Q4_K_XL")
        self.assertTrue(r12_32.get("stopgap"))
        r12_24 = FIT.recommend_build(12.0, 24.0, backend="cuda", env=stop_env)
        self.assertEqual(r12_24["build"], "GSQ-RCO-IQ3_S")
        self.assertTrue(r12_24.get("stopgap"))
        # 16 GB card at 512K where Compact spills triggers stopgap; with the v3 Compact file (14.2 GiB) a 16 GB card spills at 128K too
        r16_512k = FIT.recommend_build(16.0, 24.0, ctx=524288, backend="cuda", env=stop_env)
        self.assertEqual(r16_512k["build"], "GSQ-RCO-IQ3_S")
        self.assertTrue(r16_512k.get("stopgap"))
        self.assertEqual(FIT.recommend_build(16.0, 24.0, ctx=131072, backend="cuda", env=stop_env)["build"], "GSQ-RCO-IQ3_S")
        self.assertEqual(FIT.recommend_build(24.0, 24.0, ctx=131072, backend="cuda", env=stop_env)["build"], "Balanced")
        # 24 GB / 32 GB cards where .sumoserve fits keep .sumoserve!
        self.assertEqual(FIT.recommend_build(24.0, 32.0, backend="cuda", env=stop_env)["build"], "Balanced")
        self.assertEqual(FIT.recommend_build(32.0, 64.0, backend="cuda", env=stop_env)["build"], "Ultra")


if __name__ == "__main__":
    unittest.main()
