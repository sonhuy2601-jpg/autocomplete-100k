from __future__ import annotations

import sqlite3
from typing import List, Tuple, Dict, Self

from dataset import Book, normalize_vi

# ----------------------------------------------------------------------
# HashTableEngine
# ----------------------------------------------------------------------


class HashTableEngine:
    """
    Simple hash‑table based autocomplete engine.

    mode:
        "scan"        – build only an exact lookup map; suggestion scans the
                       whole normalized list.
        "prefix_map" – additionally pre‑compute a map from short prefixes
                       (up to `max_prefix_len`) to the top‑k books for that
                       prefix.  The bucket keeps at most `top_k` entries,
                       guaranteeing 100 % exact results while saving RAM.
    """

    def __init__(self, mode: str = "scan", max_prefix_len: int = 10):
        if mode not in ("scan", "prefix_map"):
            raise ValueError(f"mode must be 'scan' or 'prefix_map', got {mode!r}")
        self.mode = mode
        self.max_prefix_len = max_prefix_len
        self.exact_map: Dict[str, List[Book]] = {}
        self.prefix_map: Dict[str, List[Book]] = {}
        self._books_norm: List[Tuple[str, Book]] = []  # (norm_title, book)

    @staticmethod
    def _canonical_sort_key(b: Book):
        # (-popularity, title, book_id)
        return (-b[2], b[1], b[0])

    def build(self, books: List[Book]) -> None:
        # canonical ordering
        books_sorted = sorted(books, key=self._canonical_sort_key)

        # exact map
        exact: Dict[str, List[Book]] = {}
        for book in books_sorted:
            norm = normalize_vi(book[1])
            exact.setdefault(norm, []).append(book)
        self.exact_map = exact

        # store normalized list for scanning
        self._books_norm = [(normalize_vi(b[1]), b) for b in books_sorted]

        # prefix map, if requested
        if self.mode == "prefix_map":
            top_k = 20
            pref_map: Dict[str, List[Book]] = {}
            for book in books_sorted:
                norm = normalize_vi(book[1])
                max_len = min(len(norm), self.max_prefix_len)
                for l in range(1, max_len + 1):
                    p = norm[:l]
                    bucket = pref_map.setdefault(p, [])
                    if len(bucket) < top_k:
                        bucket.append(book)
            self.prefix_map = pref_map
        else:
            self.prefix_map = {}

    def get_exact(self, query: str) -> List[Book]:
        norm = normalize_vi(query)
        return self.exact_map.get(norm, [])

    def suggest(self, prefix: str, limit: int = 10) -> List[Book]:
        if limit <= 0:
            return []
        norm = normalize_vi(prefix)
        if not norm:
            return []

        # fast path – prefix_map
        if (
            self.mode == "prefix_map"
            and len(norm) <= self.max_prefix_len
        ):
            bucket = self.prefix_map.get(norm, [])
            if limit <= 20:
                return bucket[:limit]
            # fall back to full scan for larger limits

        # scan the whole normalized list (already canonically ordered)
        res: List[Book] = []
        for ntitle, book in self._books_norm:
            if ntitle.startswith(norm):
                res.append(book)
                if len(res) >= limit:
                    break
        return res


# ----------------------------------------------------------------------
# TrieEngine
# ----------------------------------------------------------------------


class TrieNode:
    __slots__ = ("children", "top_books", "terminal_books")

    def __init__(self) -> None:
        self.children: Dict[str, "TrieNode"] = {}
        self.top_books: List[Book] = []          # cached up to max_cached_per_node
        self.terminal_books: List[Book] = []    # exact matches at this node


class TrieEngine:
    """
    Trie based autocomplete engine with per‑node caching.
    """

    def __init__(self, max_cached_per_node: int = 20):
        self.max_cached_per_node = max_cached_per_node
        self.root = TrieNode()

    @staticmethod
    def _canonical_sort_key(b: Book):
        return (-b[2], b[1], b[0])

    def build(self, books: List[Book]) -> None:
        # Reset root to avoid duplicate entries on repeated builds
        self.root = TrieNode()

        # sort once – insertion respects canonical order
        books_sorted = sorted(books, key=self._canonical_sort_key)

        for book in books_sorted:
            norm = normalize_vi(book[1])
            node = self.root
            for ch in norm:
                if ch not in node.children:
                    node.children[ch] = TrieNode()
                node = node.children[ch]
                # cache top books
                if len(node.top_books) < self.max_cached_per_node:
                    node.top_books.append(book)
            node.terminal_books.append(book)

    def suggest(self, prefix: str, limit: int = 10) -> List[Book]:
        if limit <= 0:
            return []
        norm = normalize_vi(prefix)
        if not norm:
            return []

        node = self.root
        for ch in norm:
            if ch not in node.children:
                return []
            node = node.children[ch]

        if limit <= self.max_cached_per_node:
            return node.top_books[:limit]

        # Need full collection – gather all terminal books under this node
        collected: List[Book] = []

        stack = [node]
        while stack:
            cur = stack.pop()
            collected.extend(cur.terminal_books)
            for child in cur.children.values():
                stack.append(child)

        # canonical sort (might already be sorted but ensure correctness)
        collected.sort(key=self._canonical_sort_key)
        return collected[:limit]


# ----------------------------------------------------------------------
# SQLite engines
# ----------------------------------------------------------------------


class _SQLiteEngine:
    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=NORMAL;")

    def close(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None

    # Context manager support
    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


class SQLiteBTreeEngine(_SQLiteEngine):
    """
    SQLite engine that relies on a B‑Tree index over the normalized title.
    """

    @staticmethod
    def _canonical_sort_key():
        # Sorting is delegated to SQLite ORDER BY clause; kept for reference.
        return None

    def build(self, books: List[Book]) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                norm_title TEXT NOT NULL,
                popularity INTEGER NOT NULL
            )
            """
        )
        # Bulk insert in a single transaction
        cur.execute("BEGIN")
        insert_sql = "INSERT INTO books (id, title, norm_title, popularity) VALUES (?, ?, ?, ?)"
        data = [(b[0], b[1], normalize_vi(b[1]), b[2]) for b in books]
        cur.executemany(insert_sql, data)
        cur.execute("COMMIT")
        # Index for prefix search
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_books_norm_prefix
            ON books (norm_title, popularity DESC, title ASC, id ASC)
            """
        )
        self.conn.commit()

    def suggest(self, prefix: str, limit: int = 10) -> List[Book]:
        if limit <= 0:
            return []
        norm = normalize_vi(prefix)
        if not norm:
            return []

        upper = norm + "\uffff"
        sql = """
            SELECT id, title, popularity
            FROM books
            WHERE norm_title >= ? AND norm_title < ?
            ORDER BY popularity DESC, title ASC, id ASC
            LIMIT ?
        """
        cur = self.conn.cursor()
        cur.execute(sql, (norm, upper, limit))
        rows = cur.fetchall()
        return [(row[0], row[1], row[2]) for row in rows]


class SQLiteFTS5Engine(_SQLiteEngine):
    """Match a phrase at any word in a title, allowing an unfinished final word."""

    def build(self, books: list[Book]) -> None:
        with self.conn:
            self.conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS books_fts USING fts5(
                    norm_title, title UNINDEXED, popularity UNINDEXED,
                    tokenize = "unicode61 tokenchars '+_%#'"
                )
            """)
            self.conn.execute("DELETE FROM books_fts")
            self.conn.executemany(
                "INSERT INTO books_fts(rowid, norm_title, title, popularity) VALUES (?, ?, ?, ?)",
                ((bid, normalize_vi(title), title, pop) for bid, title, pop in books),
            )

    def suggest(self, prefix: str, limit: int = 10) -> list[Book]:
        norm = normalize_vi(prefix)
        if not norm or limit <= 0 or "\x00" in norm:
            return []

        # Quote the entire MATCH phrase so only our final * acts as FTS syntax.
        # instr keeps non-token punctuation literal, while letting space match '-' in titles like 'Multi-Agent'.
        phrase = '"' + norm.replace('"', '""') + '"*'
        haystack = "norm_title" if "-" in norm else "replace(norm_title, '-', ' ')"
        return self.conn.execute(f"""
            SELECT rowid, title, popularity
            FROM books_fts
            WHERE books_fts MATCH ? AND instr({haystack}, ?) > 0
            ORDER BY popularity DESC, title ASC, rowid ASC
            LIMIT ?
        """, (phrase, norm, limit)).fetchall()
