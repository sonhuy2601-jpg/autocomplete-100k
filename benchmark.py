#!/usr/bin/env python3
"""
Benchmark suite for the four autocomplete engines.

The script:
* builds each engine on a deterministic 100 k Vietnamese book dataset,
* measures build time, peak RAM and (for SQLite) disk size,
* runs 200 realistic prefix queries, reporting p50/p95 latencies,
* validates that every engine returns identical results,
* prints a markdown table and writes it to BENCHMARK_RESULTS.md.
"""

from __future__ import annotations

import gc
import os
import random
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from typing import List, Tuple

from dataset import generate_books, Book
from engines import HashTableEngine, TrieEngine, SQLiteBTreeEngine, SQLiteFTS5Engine

# -------------------------------------------------------------

NUM_BOOKS = 100_000
NUM_QUERIES = 200
LIMIT = 10
SEED = 42

# -------------------------------------------------------------


def _measure_build(engine, books: List[Book]) -> Tuple[float, float, float]:
    """Return (build_seconds, peak_ram_mb, disk_mb)."""
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()
    engine.build(books)
    build_seconds = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    peak_ram_mb = peak_bytes / (1024 * 1024)

    # Disk usage for SQLite, otherwise 0.0
    disk_mb = 0.0
    if isinstance(engine, (SQLiteBTreeEngine, SQLiteFTS5Engine)):
        if engine.db_path != ":memory:":
            try:
                size = os.path.getsize(engine.db_path)
                disk_mb = size / (1024 * 1024)
            except OSError:
                disk_mb = 0.0
    return build_seconds, peak_ram_mb, disk_mb


def _generate_prefixes(books: List[Book]) -> List[str]:
    """Create 200 realistic prefixes (mix of Vietnamese and ASCII)."""
    rng = random.Random(123)
    prefixes: List[str] = []

    # 180 prefixes derived from random titles
    for _ in range(180):
        title = rng.choice(books)[1]
        if not title:
            continue
        max_len = min(len(title), 12)
        cut = rng.randint(1, max_len)
        prefixes.append(title[:cut])

    # Add explicit ASCII / Vietnamese edge prefixes
    extra = [
        "Python",
        "C++",
        "Data",
        "AI",
        "Lập trình",
        "Cấu trúc",
        "Giáo trình",
        "Docker",
        "Git",
        "Thiết kế",
    ]
    prefixes.extend(extra)
    # Ensure we have exactly NUM_QUERIES entries
    while len(prefixes) < NUM_QUERIES:
        prefixes.append(rng.choice(["A", "B", "C", "D"]))
    return prefixes[:NUM_QUERIES]


def _run_queries(engine, prefixes: List[str]) -> List[float]:
    """Execute queries, return list of elapsed milliseconds per query."""
    timings: List[float] = []
    for pref in prefixes:
        t0 = time.perf_counter()
        engine.suggest(pref, limit=LIMIT)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        timings.append(elapsed_ms)
    return timings


def _percentiles(data: List[float]) -> Tuple[float, float]:
    """Return (p50, p95) in ms."""
    if not data:
        return 0.0, 0.0
    p50 = statistics.median(data)
    # 95th percentile – nearest‑rank method
    idx = int(0.95 * len(data)) - 1
    idx = max(0, min(idx, len(data) - 1))
    p95 = sorted(data)[idx]
    return p50, p95


def _verify_consistency(engines, prefixes: List[str]) -> None:
    """Raise AssertionError if any engine deviates in exact ranked order from the reference."""
    ref = engines[0]
    for pref in prefixes[:20]:  # sanity subset
        ref_res = ref.suggest(pref, limit=LIMIT)
        for eng in engines[1:]:
            other = eng.suggest(pref, limit=LIMIT)
            if other != ref_res:
                raise AssertionError(
                    f"Inconsistent results for prefix {pref!r} between engines."
                )


def main() -> None:
    # Ensure stdout can handle Unicode on Windows
    sys.stdout.reconfigure(encoding="utf-8")

    books = generate_books(NUM_BOOKS, seed=SEED)
    prefixes = _generate_prefixes(books)

    results = []

    # -----------------------------------------------------------------
    # 1. HashTableEngine – scan mode
    # -----------------------------------------------------------------
    ht_scan = HashTableEngine(mode="scan")
    build_s, ram_mb, disk_mb = _measure_build(ht_scan, books)
    timings = _run_queries(ht_scan, prefixes)
    p50, p95 = _percentiles(timings)
    results.append(
        ("HashTable (Scan)", build_s, ram_mb, disk_mb, p50, p95, ht_scan)
    )

    # -----------------------------------------------------------------
    # 2. HashTableEngine – prefix_map mode
    # -----------------------------------------------------------------
    ht_prefix = HashTableEngine(mode="prefix_map", max_prefix_len=10)
    build_s, ram_mb, disk_mb = _measure_build(ht_prefix, books)
    timings = _run_queries(ht_prefix, prefixes)
    p50, p95 = _percentiles(timings)
    results.append(
        ("HashTable (Prefix‑Map)", build_s, ram_mb, disk_mb, p50, p95, ht_prefix)
    )

    # -----------------------------------------------------------------
    # 3. TrieEngine
    # -----------------------------------------------------------------
    trie = TrieEngine()
    build_s, ram_mb, disk_mb = _measure_build(trie, books)
    timings = _run_queries(trie, prefixes)
    p50, p95 = _percentiles(timings)
    results.append(
        ("Trie (Slots)", build_s, ram_mb, disk_mb, p50, p95, trie)
    )

    # -----------------------------------------------------------------
    # 4. SQLiteBTreeEngine (disk‑backed)
    # -----------------------------------------------------------------
    tmp_dir = tempfile.mkdtemp()
    db_path = os.path.join(tmp_dir, "autocomplete.db")
    sqlite_engine = SQLiteBTreeEngine(db_path=db_path)
    try:
        build_s, ram_mb, disk_mb = _measure_build(sqlite_engine, books)
        timings = _run_queries(sqlite_engine, prefixes)
        p50, p95 = _percentiles(timings)
        results.append(
            ("SQLite B-Tree (Disk)", build_s, ram_mb, disk_mb, p50, p95, sqlite_engine)
        )
        # Verify exact ranked consistency across all 4 prefix engines BEFORE closing SQLite
        _verify_consistency([r[-1] for r in results], prefixes)
    finally:
        sqlite_engine.close()

    # -----------------------------------------------------------------
    # 5. SQLiteFTS5Engine (disk-backed full-text mid-title search)
    # -----------------------------------------------------------------
    fts_db_path = os.path.join(tmp_dir, "autocomplete_fts5.db")
    fts_engine = SQLiteFTS5Engine(db_path=fts_db_path)
    try:
        build_s, ram_mb, disk_mb = _measure_build(fts_engine, books)
        timings = _run_queries(fts_engine, prefixes)
        p50, p95 = _percentiles(timings)
        assert fts_engine.suggest("python", limit=LIMIT), "FTS5 should match mid-title 'python'"
        results.append(
            ("SQLite FTS5 (Disk)", build_s, ram_mb, disk_mb, p50, p95, fts_engine)
        )
    finally:
        fts_engine.close()

    # -----------------------------------------------------------------
    # Output markdown table
    # -----------------------------------------------------------------
    header = (
        "| Engine | Build (s) | Peak RAM (MiB) | Disk (MiB) | p50 (ms) | p95 (ms) |\n"
        "|--------|----------:|---------------:|----------:|---------:|----------:|\n"
    )
    rows = []
    for name, build_s, ram_mb, disk_mb, p50, p95, _ in results:
        rows.append(
            f"| {name} | {build_s:8.3f} | {ram_mb:13.2f} | {disk_mb:9.2f} | {p50:8.4f} | {p95:8.4f} |"
        )
    table = header + "\n".join(rows) + "\n"

    print(table)

    out_path = Path(__file__).resolve().parent / "BENCHMARK_RESULTS.md"
    out_path.write_text(table, encoding="utf-8")

    # Clean up temporary SQLite file directory
    try:
        for f in os.listdir(tmp_dir):
            os.remove(os.path.join(tmp_dir, f))
        os.rmdir(tmp_dir)
    except Exception:
        pass


if __name__ == "__main__":
    main()
