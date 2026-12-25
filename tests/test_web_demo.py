"""Exercise the real loopback API with a small, deterministic catalogue."""

import json
import unittest
from concurrent.futures import Future
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from web_demo import create_server


class WebDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        ready = Future()

        def serve():
            try:
                with create_server(port=0, count=500) as server:
                    ready.set_result(server)
                    server.serve_forever(poll_interval=0.05)
            except Exception as exc:
                if ready.done():
                    raise
                ready.set_exception(exc)

        worker = Thread(target=serve, daemon=True)
        worker.start()
        server = ready.result(timeout=10)
        cls.addClassCleanup(worker.join, 5)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}"

    def suggest(self, engine, q):
        params = urlencode({"q": q, "engine": engine})
        with urlopen(self.url + "/api/suggest?" + params, timeout=5) as response:
            result = json.load(response)
        self.assertEqual(result["engine"], engine)
        self.assertGreaterEqual(result["latency_ms"], 0)
        self.assertLessEqual(len(result["results"]), 10)
        return result["results"]

    def test_page_and_prefix_parity(self):
        with urlopen(self.url + "/", timeout=5) as response:
            page = response.read().decode()
        self.assertIn("500</b> đầu sách", page)
        self.assertIn("/api/suggest", page)
        baseline = self.suggest("trie", "lap trinh")
        self.assertEqual(baseline[0], {"id": 1, "title": "Lập trình Python nâng cao", "popularity": 995})
        for engine in ("sqlite", "hash"):
            self.assertEqual(self.suggest(engine, "LẬP TRÌNH"), baseline)

    def test_full_text_and_empty_queries(self):
        self.assertEqual(self.suggest("trie", "python"), [])
        self.assertEqual(self.suggest("fts5", "python")[0]["id"], 1)
        self.assertEqual(self.suggest("fts5", "C++")[0]["id"], 2)
        self.assertEqual(self.suggest("sqlite", "   "), [])

    def test_invalid_requests_do_not_break_server(self):
        for path, code in [("/api/suggest?engine=other", 400), ("/api/suggest?q=" + "a" * 161, 400),
                           ("/dataset.py", 404)]:
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                urlopen(self.url + path, timeout=5)
            with error.exception as response:
                self.assertEqual(response.code, code)
                self.assertIn("error", json.load(response))
        self.assertTrue(self.suggest("trie", "Lập"))
