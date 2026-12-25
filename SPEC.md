# SPEC: `autocomplete-100k` — Vietnamese Book Autocomplete Engines & 100k Benchmark

## Overview
Implement `engines.py` and `benchmark.py` in `C:\Users\DELL\.gemini\antigravity\scratch\autocomplete-100k\` using **Python 3.12 standard library ONLY** (zero third-party pip packages) and `from dataset import Book, normalize_vi`.

## Data Contract (already in `dataset.py`)
- `Book = tuple[int, str, int]` -> `(book_id, title, popularity)`
- `normalize_vi(text: str) -> str`: lowercases, replaces `đ -> d`, strips Vietnamese combining diacritics, collapses whitespace.
- Canonical ranking for all `suggest()` and `get_exact()` results:
  `key=lambda b: (-b[2], b[1], b[0])` (`popularity DESC`, `title ASC`, `book_id ASC`).
- If `normalize_vi(prefix) == ""` or `limit <= 0`, `suggest()` MUST return `[]`.

## Required Classes in `engines.py`

1. **`HashTableEngine(mode: str = "scan", max_prefix_len: int = 10)`**
   - `mode` must be `"scan"` or `"prefix_map"` (raise `ValueError` otherwise).
   - `build(books: list[Book]) -> None`:
     - Always populates `self.exact_map: dict[str, list[Book]]` (keyed by `normalize_vi(title)`, values sorted canonically) for `O(1)` exact lookup.
     - Always stores normalized pairs for fallback/scan.
     - When `mode == "prefix_map"`: pre-populates `self.prefix_map: dict[str, list[Book]]` for prefixes of length `1..min(len(norm), max_prefix_len)`. To keep RAM realistic on 100,000 books without OOM, sort books canonically first and keep at most `top_k = 20` books per prefix bucket during build (and if a caller asks for `limit > 20` or `len(norm_prefix) > max_prefix_len`, fall back cleanly to scanning so results remain 100% exact).
   - `get_exact(query: str) -> list[Book]`: `O(1)` exact normalized title lookup.
   - `suggest(prefix: str, limit: int = 10) -> list[Book]`

2. **`TrieEngine(max_cached_per_node: int = 20)`**
   - Uses a `TrieNode` class defining `__slots__ = ("children", "top_books", "terminal_books")` (exposed as `TrieNode` at module level and `self.root` as an instance of `TrieNode`).
   - `build(books: list[Book]) -> None`: inserts each `normalize_vi(title)` into the Trie. Sorting `books` canonically once before insertion lets each visited node append up to `max_cached_per_node` top books in `O(1)` without re-sorting per node!
   - `suggest(prefix: str, limit: int = 10) -> list[Book]`: navigates to prefix node in `O(L)`. If `limit <= max_cached_per_node`, returns `node.top_books[:limit]` directly in `O(L + k)`. Otherwise traverses subtrie and sorts canonically.

3. **`SQLiteBTreeEngine(db_path: str = ":memory:")`**
   - `build(books: list[Book]) -> None`: creates table `books(id INTEGER PRIMARY KEY, title TEXT NOT NULL, norm_title TEXT NOT NULL, popularity INTEGER NOT NULL)` and composite B-Tree index `CREATE INDEX idx_books_norm_prefix ON books(norm_title, popularity DESC, title ASC, id ASC)`. Bulk-inserts all books in a single transaction.
   - `suggest(prefix: str, limit: int = 10) -> list[Book]`: MUST use B-Tree index range query (`WHERE norm_title >= ? AND norm_title < ?` with upper bound `norm_prefix + "\uffff"`), ordered by `popularity DESC, title ASC, id ASC LIMIT ?`. Never use unescaped `LIKE` (must handle literal `%` and `_` safely).
   - `close() -> None`: closes the SQLite connection cleanly (and supports context manager `__enter__`/`__exit__`).

## Required Script `benchmark.py`
- Uses `generate_books(100_000, seed=42)` from `dataset.py`.
- Measures all 4 engine configs:
  1. `HashTable (Scan)` (`HashTableEngine(mode="scan")`)
  2. `HashTable (Prefix-Map)` (`HashTableEngine(mode="prefix_map", max_prefix_len=10)`)
  3. `Trie (__slots__)` (`TrieEngine()`)
  4. `SQLite B-Tree (Disk)` (`SQLiteBTreeEngine(db_path=str(tmp_db_path))`)
- For each engine, measures using `gc.collect()` + `tracemalloc`:
  - `build_s` (seconds to build index on 100,000 books)
  - `peak_ram_mb` (tracemalloc peak MB allocated by the engine during build, or current MB)
  - `disk_mb` (`0.0` for in-memory engines, actual `.db` file size in MB for SQLite)
  - `p50_ms` and `p95_ms` across `200` realistic Vietnamese & ASCII prefix queries (`limit=10`), plus verifies all 4 engines return identical results on a sanity subset!
- Prints a clean UTF-8 Markdown table to stdout (`sys.stdout.reconfigure(encoding="utf-8")`) AND writes `BENCHMARK_RESULTS.md` (`encoding="utf-8"`). Closes and cleans up temporary `.db` cleanly on Windows.
