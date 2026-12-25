"""Live book search on localhost. Run python web_demo.py and open the printed URL."""

from __future__ import annotations

import argparse
import json
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from dataset import generate_books
from engines import HashTableEngine, SQLiteBTreeEngine, SQLiteFTS5Engine, TrieEngine


class SearchHandler(BaseHTTPRequestHandler):
    # Bound idle browser connections on this single-threaded local server.
    timeout = 2

    def send_body(self, status: int, mime: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # The browser already moved on to another query.

    def send_json(self, data: dict, status: int = 200) -> None:
        self.send_body(status, "application/json", json.dumps(data, ensure_ascii=False).encode())

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/":
            self.send_body(200, "text/html", self.server.page)
            return
        if url.path != "/api/suggest":
            self.send_json({"error": "Không tìm thấy đường dẫn."}, 404)
            return

        params = parse_qs(url.query, keep_blank_values=True)
        name = params.get("engine", ["trie"])[0]
        query = params.get("q", [""])[0].strip()
        engine = self.server.engines.get(name)
        if engine is None:
            self.send_json({"error": "Bộ tìm kiếm không hợp lệ."}, 400)
            return
        if len(query) > 160:
            self.send_json({"error": "Từ khóa quá dài (tối đa 160 ký tự)."}, 400)
            return

        start = time.perf_counter_ns()
        books = engine.suggest(query, limit=10)
        latency_ms = (time.perf_counter_ns() - start) / 1_000_000
        self.send_json({
            "query": query,
            "engine": name,
            "latency_ms": round(latency_ms, 4),
            "results": [
                {"id": bid, "title": title, "popularity": pop} for bid, title, pop in books
            ],
        })


@contextmanager
def create_server(port: int = 8765, count: int = 100_000):
    # Build and query both SQLite connections on the same thread.
    with HTTPServer(("127.0.0.1", port), SearchHandler) as server, \
            SQLiteBTreeEngine() as btree, SQLiteFTS5Engine() as fts:
        html = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
        server.page = html.replace("__BOOK_COUNT__", f"{count:,}".replace(",", ".")).encode()
        server.engines = {
            "trie": TrieEngine(),
            "sqlite": btree,
            "hash": HashTableEngine(mode="prefix_map"),
            "fts5": fts,
        }
        books = generate_books(count, seed=42)
        for engine in server.engines.values():
            engine.build(books)
        yield server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="Local TCP port, or 0 for a free port")
    parser.add_argument("--count", type=int, default=100_000, help="Number of sample books")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535 or args.count <= 0:
        parser.error("Use a port between 0 and 65535 and a positive book count.")

    print(f"Indexing {args.count:,} books...", flush=True)
    try:
        with create_server(args.port, args.count) as server:
            print(f"Open http://127.0.0.1:{server.server_port}/  (Ctrl+C to stop)", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
