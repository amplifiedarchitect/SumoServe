"""GUI-FB3 item 2(b): an Auto start that picked DFlash2 and ended before the engine was ready is started once more with the MTP, in one quiet line. A start the person
named DFlash2 for fails with the engine's own reason. A real process and a real pipe (a fake engine program), like serve/test_fatal_recovery.py."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from serve.server import EngineDied, SumoServeEngine
from sumoserve_control import drafting

FAKE = r'''
import sys
from pathlib import Path
args = sys.argv[1:]
Path(args[args.index('--starts') + 1]).open('a').write(' '.join(args) + '\n')
if '--draft' in args and '--die-on-draft' in args:
    sys.stderr.write('sumoserve generate: --draft dflash2 drafts without the MTP layer and needs --draft-model PACK, --spec 2 or more and --mtp DIR (for DIR/draft_vocab.bin)\n')
    sys.stderr.flush()
    raise SystemExit(2)
if '--die-short' in args and ('--draft' in args or '--mtp' in args):
    sys.stderr.write('ggml_cuda_init: failed to initialize CUDA: no CUDA-capable device is detected'+chr(10))
    sys.stderr.write('sumoserve generate: layer split, CUDA1 expert cache: no room'+chr(10))
    sys.stderr.flush()
    raise SystemExit(1)
if '--die-always' in args:
    sys.stderr.write('sumoserve generate: something else is wrong\n')
    sys.stderr.flush()
    raise SystemExit(2)
if '--room' in args:
    room = [int(x) for x in Path(args[args.index('--room') + 1]).read_text().split()]
    print('INFO expert_slots=1 expert_cache_mib=%d' % room[0 if '--mtp' in args else 1], flush=True)
print('READY 4096 stop', flush=True)
for line in sys.stdin:
    if line.startswith('QUIT'):
        break
'''


class AutoRetriesWithTheMtp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        py = self.root / "native.py"
        if os.name == "nt":
            py.write_text(FAKE)
            self.script = self.root / "native.cmd"
            self.script.write_text(f'@"{sys.executable}" "{py}" %*\r\n')
        else:
            self.script = py
            py.write_text("#!" + sys.executable + "\n" + FAKE)
            py.chmod(0o700)
        self.starts = self.root / "starts.txt"
        self.log = str(self.root / "engine.log")
        self.first = ["--pack", "/d/packs/g", "--starts", str(self.starts), "--die-on-draft", "--draft", "dflash2", "--draft-model", "/p", "--draft-fallback", "none",
                      "--mtp-draft-vocab", "/d/mtp/rt/draft_vocab.bin"]
        self.mtp = ["--pack", "/d/packs/g", "--starts", str(self.starts), "--die-on-draft", "--mtp", "/d/mtp/rt", "--spec", "4"]
        drafting.take_note()
        self.addCleanup(drafting.take_note)

    def started(self):
        return self.starts.read_text().splitlines() if self.starts.exists() else []

    def test_auto_that_picked_dflash2_starts_again_with_the_mtp_and_says_so_quietly(self):
        engine = SumoServeEngine(str(self.script), self.first, log=self.log, retry_args=self.mtp)
        self.addCleanup(engine.close)
        self.assertTrue(engine.alive())
        starts = self.started()
        self.assertEqual(len(starts), 2, "one start with DFlash2, one more with the MTP, never a third")
        self.assertIn("--draft dflash2", starts[0])
        self.assertNotIn("--draft", starts[1])
        self.assertEqual(engine.spawn[1], self.mtp, "a later restart of this engine uses the arguments that worked")
        self.assertEqual(engine.info["drafting"], "mtp")
        self.assertEqual(engine.info["drafting_note"], "Drafting: MTP (DFlash2 didn't start)", "the one quiet line the Models screen shows")
        text = Path(self.log).read_text(encoding="utf-8")
        self.assertIn("starting it again with the MTP", text)
        self.assertIn("needs --draft-model PACK", text, "the engine's own reason stays in the log")

    def test_a_start_with_no_retry_arguments_fails_with_the_engines_reason(self):
        """Named by the person (or nothing to retry with): a real error that says why."""
        with self.assertRaises(EngineDied) as caught:
            SumoServeEngine(str(self.script), self.first, log=self.log)
        self.assertIn("exited before it was ready", str(caught.exception))
        self.assertIn("needs --draft-model PACK", str(caught.exception))
        self.assertEqual(len(self.started()), 1)

    def test_the_retry_is_one_start_only(self):
        both = [*self.first, "--die-always"]
        retry = [*self.mtp, "--die-always"]
        with self.assertRaises(EngineDied) as caught:
            SumoServeEngine(str(self.script), both, log=self.log, retry_args=retry)
        self.assertIn("something else is wrong", str(caught.exception), "the second start's reason, not the first one's")
        self.assertEqual(len(self.started()), 2)

    def test_a_start_that_works_is_not_started_twice(self):
        ok = ["--pack", "/d/packs/g", "--starts", str(self.starts)]
        engine = SumoServeEngine(str(self.script), ok, log=self.log, retry_args=self.mtp)
        self.addCleanup(engine.close)
        self.assertEqual(len(self.started()), 1)
        self.assertEqual(engine.info.get("drafting_note", ""), "")

    def test_a_start_that_ran_out_of_memory_is_repeated_with_no_drafter_never_with_the_mtp(self):
        """2 small cards on a layer split: the engine says a card has no room.  The old retry swapped DFlash2 for the MTP, which takes MORE memory from a card that is short."""
        first = [a for a in self.first if a != "--die-on-draft"] + ["--die-short"]
        mtp = [a for a in self.mtp if a != "--die-on-draft"] + ["--die-short"]
        nodraft = ["--pack", "/d/packs/g", "--starts", str(self.starts), "--die-short"]
        engine = SumoServeEngine(str(self.script), first, log=self.log, retry_args=mtp, retry_vram_args=nodraft)
        self.addCleanup(engine.close)
        self.assertTrue(engine.alive())
        starts = self.started()
        self.assertEqual(len(starts), 2, "one start with DFlash2, one without a drafter, never the MTP in between")
        self.assertIn("--draft dflash2", starts[0])
        self.assertNotIn("--mtp", starts[1])
        self.assertNotIn("--draft", starts[1])
        self.assertEqual(engine.spawn[1], nodraft)
        self.assertEqual(engine.info["drafting"], "off")
        self.assertEqual(engine.info["drafting_note"], "Drafting: off (the cards were short of memory)")
        text = Path(self.log).read_text(encoding="utf-8")
        self.assertIn("short of memory", text)
        self.assertIn("expert cache: no room", text, "the engine's own reason stays in the log")

    def test_a_memory_stop_without_a_no_drafter_retry_fails_with_the_engines_reason_and_does_not_try_the_mtp(self):
        first = [a for a in self.first if a != "--die-on-draft"] + ["--die-short"]
        with self.assertRaises(EngineDied) as caught:
            SumoServeEngine(str(self.script), first, log=self.log, retry_args=[*self.mtp, "--die-short"])
        self.assertIn("expert cache: no room", str(caught.exception))
        self.assertEqual(len(self.started()), 1)

    def card(self, with_layer, without, cache="auto", **kw):
        """An engine whose card holds these MiB of weights with and without the draft layer."""
        room = self.root / "room.txt"
        room.write_text(f"{with_layer} {without}")
        plain = ["--pack", "/p", "--starts", str(self.starts), "--room", str(room), "--expert-cache", cache]
        engine = SumoServeEngine(str(self.script), [*plain, "--mtp", "/rt", "--spec", "3"], log=self.log, retry_vram_args=plain, **{"weights_floor_mib": 768, **kw})
        self.addCleanup(engine.close)
        return engine, room

    def test_a_layer_that_leaves_no_room_for_the_weights_is_left_out(self):
        engine, _ = self.card(100, 900)
        self.assertEqual([("--mtp" in s) for s in self.started()], [True, False])
        self.assertTrue(engine.alive())
        self.assertEqual((engine.info["drafting"], engine.info["expert_cache_mib"]), ("off", 900))
        self.assertEqual(engine.info["drafting_note"], "Drafting: off (the cards were short of memory)")

    def test_nothing_changes_where_the_layer_and_the_weights_fit(self):
        for mib in (768, 1054, 2130, 15000):
            self.starts.unlink(missing_ok=True)
            engine, _ = self.card(mib, mib + 800)
            self.assertEqual((len(self.started()), engine.info["drafting"], engine.info["drafting_note"]), (1, "mtp", ""))

    def test_a_number_of_experts_the_person_set_is_theirs(self):
        self.assertEqual(self.card(100, 100, cache="64")[0].info["drafting"], "mtp")
        self.assertEqual(len(self.started()), 1)

    def test_without_the_rule_the_start_is_as_before(self):
        self.assertEqual(self.card(100, 900, weights_floor_mib=0)[0].info["drafting"], "mtp")
        self.assertEqual(len(self.started()), 1)

    def test_a_model_that_loads_on_its_first_request_has_the_rule_and_tries_the_layer_again_after_an_unload(self):
        engine, room = self.card(100, 900, lazy=True)
        self.assertEqual(self.started(), [])
        engine.restart(tries=1)
        self.assertEqual((len(self.started()), engine.info["drafting"]), (2, "off"))
        engine.restart(tries=1)                                  # the engine died: the start that worked, the reason still shown
        self.assertEqual((len(self.started()), engine.info["drafting"]), (3, "off"))
        self.assertIn("short of memory", engine.info["drafting_note"])
        engine.unload()
        room.write_text("2130 2950")                             # the other program is closed
        engine.restart(tries=1)
        self.assertEqual((len(self.started()), engine.info["drafting"], engine.info["drafting_note"]), (4, "mtp", ""))

    def test_a_first_request_on_a_card_with_no_room_at_all_still_gets_the_model(self):
        plain = ["--pack", "/p", "--starts", str(self.starts), "--die-short"]
        engine = SumoServeEngine(str(self.script), [*plain, "--mtp", "/rt"], log=self.log, retry_vram_args=plain, lazy=True)
        self.addCleanup(engine.close)
        engine.restart(tries=1)
        self.assertTrue(engine.alive())
        self.assertEqual((len(self.started()), engine.info["drafting"]), (2, "off"))

    def test_the_same_arguments_are_not_a_retry(self):
        with self.assertRaises(EngineDied):
            SumoServeEngine(str(self.script), self.first, log=self.log, retry_args=list(self.first))
        self.assertEqual(len(self.started()), 1)


if __name__ == "__main__":
    unittest.main()
