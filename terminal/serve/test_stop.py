"""POST /stop over HTTP with a real child process that never reads STOP, like an engine inside one long prompt step.

    python -m unittest serve.test_stop -v
"""
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import serve.server as server
from serve.frontend import ChatTemplate
from serve.server import ByteTokenizer, EngineStopped, Service, SumoServeEngine, serve
from serve.test_parallel import FAKE_BATCH

# The file `mode` says what it does next. "hang" at the start: no READY; at a prompt: one PP line, then nothing.
FAKE = r'''
import sys, time
from pathlib import Path
here = Path(sys.argv[1])
mode = lambda: (here / "mode").read_text()
with open(here / "starts", "a") as f:
    f.write("x")
if mode() == "die":
    sys.exit(3)
while mode() == "hang-start":
    time.sleep(0.02)
print("READY 4096 stop", flush=True)
for line in sys.stdin:
    if line.startswith("QUIT"):
        break
    if line.startswith("GEN"):
        if mode() == "hang":
            print("PP 0 1365", flush=True)
            time.sleep(600)
        n = 0
        while mode() == "slow":
            print("T 97", flush=True)
            n += 1
            time.sleep(0.02)
        print("T 98\nT 257\nDONE %d 1 0 1 stop" % (n + 2), flush=True)
'''


class StopCase(unittest.TestCase):
    PARALLEL = 0

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.mode("ok")
        script = self.dir / "engine.py"
        script.write_text(FAKE_BATCH if self.PARALLEL else FAKE, encoding="utf-8")
        real, first = subprocess.Popen, [] if self.PARALLEL else [str(self.dir)]

        def popen(cmd, **kw):
            return real([sys.executable, str(script), *first, *cmd[1:]] if cmd[0] == "sumoserve" else cmd, **kw)
        patch = mock.patch.object(server.subprocess, "Popen", popen)
        patch.start()
        self.addCleanup(patch.stop)
        args = ["--batch", str(self.PARALLEL)] if self.PARALLEL else []
        self.engine = SumoServeEngine("sumoserve", args, lazy=True)
        self.addCleanup(self.engine.unload)
        tok = ByteTokenizer()
        self.svc = Service(self.engine, tok, ChatTemplate(Path(__file__).parent / "chat_template.jinja"))
        httpd = serve(self.svc, port=0)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        self.base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def mode(self, word):
        (self.dir / "mode").write_text(word)

    def starts(self):
        f = self.dir / "starts"
        return len(f.read_text()) if f.exists() else 0

    def post(self, path, body=None, headers=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode(),
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            r = urllib.request.urlopen(req, timeout=60)
        except urllib.error.HTTPError as e:
            r = e
        with r:
            return r.status, r.read().decode(), r.headers

    def live(self):
        with urllib.request.urlopen(self.base + "/metrics", timeout=10) as r:
            return json.loads(r.read())["live"]

    def ask(self, stream=False, path="/v1/chat/completions", text="hi"):
        """A question on its own thread; .answer is (status, text, headers) when it ends."""
        body = {"messages": [{"role": "user", "content": text}], "max_tokens": 4000, "stream": stream, "reasoning_effort": "none"}
        if path == "/v1/responses":
            body = {"input": text, "stream": stream, "reasoning": {"effort": "none"}}

        def go():
            t.answer = self.post(path, body)
        t = threading.Thread(target=go, daemon=True)
        t.answer = None
        t.start()
        return t

    def until(self, what, seconds=10.0):
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end, "waited too long")
            time.sleep(0.01)

    def stop_and_check(self, *asked):
        """Stop: quick, every question of `asked` ends with its error, the process is gone and stays gone."""
        proc = self.engine.proc
        t0 = time.monotonic()
        code, text, _ = self.post("/stop")
        self.assertEqual((code, json.loads(text)), (200, {"status": "stopped"}))
        for t in asked:
            t.join(3)
            self.assertIsNotNone(t.answer, "a request still runs")
            code, text, headers = t.answer
            self.assertIn('"code": "stopped"', text)
            self.assertIn("Stopped. The next question loads the model again.", text)
            if code != 200:                                # 200: a stream that had begun
                self.assertEqual((code, headers["x-should-retry"]), (499, "false"))
        self.assertLess(time.monotonic() - t0, 3)
        self.assertIsNotNone(proc.poll())
        self.assertFalse(self.engine.running())
        starts = self.starts()
        time.sleep(0.5)
        live = self.live()
        self.assertEqual((live["state"], live["stopped"], live["can_stop"], live["queued"]), ("unloaded", True, False, 0))
        self.assertEqual(self.starts(), starts, "something loaded the model again")

    def next_question_works(self):
        self.mode("ok")
        code, text, _ = self.post("/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}], "reasoning_effort": "none"})
        self.assertEqual(code, 200, text)
        self.assertTrue(json.loads(text)["choices"][0]["message"]["content"])
        self.assertFalse(self.live()["stopped"])


class Stop(StopCase):
    def test_while_loading_with_a_question_waiting(self):
        self.mode("hang-start")
        load = threading.Thread(target=lambda: setattr(load, "answer", self.post("/load")), daemon=True)
        load.start()
        self.until(lambda: self.starts() == 1)
        self.assertTrue(self.live()["can_stop"])
        asked = self.ask()
        self.until(lambda: self.live()["queued"] == 1)
        self.stop_and_check(load, asked)
        self.next_question_works()

    def test_while_reading_with_questions_waiting(self):
        for path in ("/v1/chat/completions", "/v1/messages", "/v1/responses"):
            for stream in (False, True):
                with self.subTest(path=path, stream=stream):
                    self.mode("hang")
                    first = self.ask(stream, path)
                    self.until(lambda: self.live()["prompt_total"] == 1365)
                    waiting = [self.ask(), self.ask(True)]
                    self.until(lambda: self.live()["queued"] == 2)
                    if path == "/v1/chat/completions":
                        self.stop_and_check(first, *waiting)
                    else:
                        self.stop_and_check(*waiting)
                        first.join(3)
                        self.assertIn("Stopped. The next question loads the model again.", first.answer[1])
                    self.next_question_works()

    def test_mid_answer(self):
        for stream in (False, True):
            with self.subTest(stream=stream):
                self.mode("slow")
                first = self.ask(stream)
                self.until(lambda: (self.live()["generated"] or 0) > 3)
                waiting = self.ask()
                self.until(lambda: self.live()["queued"] == 1)
                self.stop_and_check(first, waiting)
                self.assertEqual(self.svc.history[-1]["finish"], "cancel")
                self.next_question_works()

    def test_after_the_client_left_a_stuck_prompt(self):
        self.mode("hang")
        import http.client
        c = http.client.HTTPConnection(self.base[7:], timeout=10)
        c.request("POST", "/v1/chat/completions", json.dumps({"messages": [{"role": "user", "content": "hi"}], "stream": True}),
                  {"Content-Type": "application/json"})
        self.until(lambda: self.live()["prompt_total"] == 1365)
        c.sock.close()
        c.close()
        self.until(lambda: self.svc.client_disconnect_cancels or self.live()["state"] != "reading", 20)
        self.assertEqual(json.loads(self.post("/unload")[1]), {"status": "busy"})
        self.stop_and_check()
        self.next_question_works()

    def test_idle_and_nothing_loaded(self):
        self.assertEqual(json.loads(self.post("/stop")[1]), {"status": "not loaded"})
        self.assertFalse(self.live()["stopped"])
        self.next_question_works()
        self.assertTrue(self.live()["can_stop"])
        self.stop_and_check()

    def test_many_stops_are_not_a_crash_loop(self):
        for _ in range(Service.CRASH_LOOP_MAX + 2):
            self.mode("hang")
            asked = self.ask()
            self.until(lambda: self.live()["prompt_total"] == 1365)
            self.stop_and_check(asked)
        self.next_question_works()
        self.assertFalse(self.svc.__dict__.get("_crash_times"))

    def test_between_two_tries_of_a_start(self):
        self.mode("die")
        asked = self.ask()
        self.until(lambda: self.starts() == 1 and not self.engine.running())
        time.sleep(0.3)
        self.post("/stop")
        asked.join(3)
        self.assertEqual(asked.answer[0], 499)
        self.assertEqual(self.starts(), 1)
        self.next_question_works()

    def test_only_from_its_own_page(self):
        self.next_question_works()
        self.assertEqual(self.post("/stop", headers={"Origin": "https://other.example"})[0], 403)
        self.assertEqual(self.post("/stop", headers={"Content-Type": "text/plain"})[0], 415)
        self.svc.api_key = "local-secret"
        self.assertEqual(self.post("/stop")[0], 401)
        self.assertTrue(self.engine.alive())
        self.assertEqual(self.post("/stop", headers={"Authorization": "Bearer local-secret"})[0], 200)

    def test_a_question_asked_after_stop_is_not_ended_by_it(self):
        self.mode("hang")
        first = self.ask()
        self.until(lambda: self.live()["prompt_total"] == 1365)
        stop = threading.Thread(target=self.post, args=("/stop",), daemon=True)
        stop.start()
        self.until(lambda: self.svc.stops == 1)
        self.next_question_works()
        first.join(3)
        self.assertEqual(first.answer[0], 499)
        stop.join(5)
        self.assertTrue(self.engine.alive())

    def test_the_picture_encoder_goes_too(self):
        class Encoder:
            proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
            unloads = 0
            running = server.Vision.running
            kill_now = server.Vision.kill_now

            def alive(self):
                return self.running()

            def unload(self):
                self.unloads += 1
        self.next_question_works()
        self.svc.vision = Encoder()
        self.post("/stop")
        self.assertIsNotNone(Encoder.proc.poll())
        self.assertEqual(self.svc.vision.unloads, 1)
        self.svc.vision = None

    def test_a_request_marked_before_the_stop_never_loads(self):
        self.svc.mark_request()
        self.svc.stops += 1
        with self.assertRaises(EngineStopped):
            self.svc.load()
        self.assertEqual(self.starts(), 0)


class StopParallel(StopCase):
    PARALLEL = 2

    def test_two_running_and_one_waiting(self):
        self.assertEqual(self.post("/load")[0], 200)
        asked = [self.ask(True, text="LONGREPLY one"), self.ask(text="LONGREPLY two"), self.ask(text="LONGREPLY three")]
        self.until(lambda: self.live()["running"] + self.live()["queued"] >= 2)
        proc = self.engine.proc
        self.assertEqual(json.loads(self.post("/stop")[1]), {"status": "stopped"})
        self.assertIsNotNone(proc.poll())
        for t in asked:
            t.join(5)
            self.assertIsNotNone(t.answer, "a request still runs")
        self.assertTrue(any('"code": "stopped"' in t.answer[1] for t in asked))
        self.assertFalse(self.engine.running())
        self.next_question_works()


if __name__ == "__main__":
    unittest.main()
