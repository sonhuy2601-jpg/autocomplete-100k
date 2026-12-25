"""One-command live CLI demo comparing Hash Table, Trie, and SQLite B-Tree on 100,000 books."""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

from dataset import generate_books
from engines import HashTableEngine, SQLiteBTreeEngine, SQLiteFTS5Engine, TrieEngine


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Live 100k Vietnamese Book Autocomplete Demo")
    parser.add_argument("query", nargs="?", default="lap trinh", help="Prefix to search (e.g. 'lap trinh')")
    parser.add_argument("--count", type=int, default=100_000, help="Number of books (default: 100000)")
    parser.add_argument("--limit", type=int, default=5, help="Top-K results (default: 5)")
    args = parser.parse_args()

    print(f"Generating {args.count:,} Vietnamese books...")
    books = generate_books(args.count, seed=42)

    with tempfile.TemporaryDirectory() as tmp:
        engines = [
            ("HashTable (Scan)", HashTableEngine(mode="scan")),
            ("HashTable (Prefix-Map)", HashTableEngine(mode="prefix_map", max_prefix_len=10)),
            ("Trie (__slots__)", TrieEngine()),
            ("SQLite B-Tree (Disk)", SQLiteBTreeEngine(db_path=str(Path(tmp) / "demo.db"))),
            ("SQLite FTS5 (Disk)", SQLiteFTS5Engine(db_path=str(Path(tmp) / "demo_fts5.db"))),
        ]
        try:
            for name, eng in engines:
                t0 = time.perf_counter()
                eng.build(books)
                build_ms = (time.perf_counter() - t0) * 1000

                q0 = time.perf_counter()
                results = eng.suggest(args.query, limit=args.limit)
                query_ms = (time.perf_counter() - q0) * 1000

                print(f"\n=== {name} | build={build_ms:.1f} ms | query='{args.query}' -> {query_ms:.3f} ms ===")
                for idx, (bid, title, pop) in enumerate(results, start=1):
                    print(f"  {idx}. {title} (pop={pop}, id={bid})")
        finally:
            engines[-2][1].close()
            engines[-1][1].close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
