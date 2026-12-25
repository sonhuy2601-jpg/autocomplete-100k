"""Locked Antigravity (AGY) Independent QC Test Suite for autocomplete-100k."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dataset import generate_books, normalize_vi
from engines import HashTableEngine, SQLiteBTreeEngine, TrieEngine, TrieNode


class AutocompleteQCTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.books = generate_books(2_500, seed=42)
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp_dir.name) / "qc_books.db")

        cls.hash_scan = HashTableEngine(mode="scan")
        cls.hash_scan.build(cls.books)

        cls.hash_prefix = HashTableEngine(mode="prefix_map", max_prefix_len=10)
        cls.hash_prefix.build(cls.books)

        cls.trie = TrieEngine()
        cls.trie.build(cls.books)

        cls.sqlite_btree = SQLiteBTreeEngine(db_path=cls.db_path)
        cls.sqlite_btree.build(cls.books)

        cls.all_engines = [
            ("HashTable(scan)", cls.hash_scan),
            ("HashTable(prefix_map)", cls.hash_prefix),
            ("Trie", cls.trie),
            ("SQLiteBTree", cls.sqlite_btree),
        ]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.sqlite_btree.close()
        cls.tmp_dir.cleanup()

    def test_exact_lookup_hash_table(self) -> None:
        res = self.hash_scan.get_exact("lập trình python nâng cao")
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0][1], "Lập trình Python nâng cao")
        # Diacritic-insensitive exact match
        res_ascii = self.hash_scan.get_exact("lap trinh python nang cao")
        self.assertEqual(res_ascii, res)

    def test_vietnamese_diacritic_and_case_insensitive_prefix(self) -> None:
        for name, eng in self.all_engines:
            r1 = eng.suggest("lap trinh", limit=10)
            r2 = eng.suggest("LẬP TRÌNH", limit=10)
            self.assertEqual(r1, r2, f"{name} differs on diacritics/case")
            titles = [b[1] for b in r1]
            self.assertIn("Lập trình Python nâng cao", titles, name)
            self.assertIn("Lập trình C++ thực chiến", titles, name)
            # Đ/đ normalization check
            r_d = eng.suggest("dac nhan", limit=5)
            self.assertTrue(any(b[1].startswith("Đắc nhân tâm") for b in r_d), f"{name} failed đ->d normalization")

    def test_parity_and_ranking_across_all_engines(self) -> None:
        queries = [
            "l",
            "la",
            "lap",
            "lap trinh",
            "lap trinh python",
            "c",
            "cau truc",
            "co so du lieu",
            "giao trinh",
            "cam nang",
            "he dieu hanh",
            "mang may tinh",
            "tri tue nhan tao",
            "thiet ke",
            "bai tap",
            "do an",
            "hoc nhanh",
            "lam chu",
            "so tay",
            "tuyen tap",
            "lap trinh python nang cao",
            "100",
            "c_",
            "d",
            "z",
        ]
        for q in queries:
            baseline = self.hash_scan.suggest(q, limit=10)
            # Verify canonical sort order: (-popularity, title, book_id)
            self.assertEqual(baseline, sorted(baseline, key=lambda b: (-b[2], b[1], b[0])))
            for name, eng in self.all_engines[1:]:
                got = eng.suggest(q, limit=10)
                self.assertEqual(got, baseline, f"Parity mismatch on query={q!r} for {name}")

    def test_adversarial_sql_wildcards_percent_and_underscore(self) -> None:
        # '%' MUST be literal, NOT a SQL wildcard matching "1000 Bài tập..."
        for name, eng in self.all_engines:
            res_pct = eng.suggest("100%", limit=10)
            titles_pct = [b[1] for b in res_pct]
            self.assertIn("100% Thực hành SQL từ cơ bản đến nâng cao", titles_pct, name)
            self.assertFalse(
                any("1000" in t for t in titles_pct),
                f"{name} leaked SQL '%' wildcard match: {titles_pct}",
            )

            # '_' MUST be literal, NOT a SQL single-char wildcard matching "Cẩm nang..."
            res_under = eng.suggest("c_", limit=10)
            titles_under = [b[1] for b in res_under]
            self.assertIn("C_Sharp cho người mới bắt đầu", titles_under, name)
            self.assertFalse(
                any(normalize_vi(t).startswith("cam") for t in titles_under),
                f"{name} leaked SQL '_' wildcard match: {titles_under}",
            )

    def test_empty_and_no_match_queries(self) -> None:
        for name, eng in self.all_engines:
            self.assertEqual(eng.suggest("", limit=10), [], name)
            self.assertEqual(eng.suggest("   ", limit=10), [], name)
            self.assertEqual(eng.suggest("khong_ton_tai_xyz", limit=10), [], name)
            self.assertEqual(eng.suggest("lap", limit=0), [], name)

    def test_trie_uses_slots(self) -> None:
        self.assertTrue(hasattr(TrieNode, "__slots__"), "TrieNode must define __slots__ to save RAM")
        self.assertFalse(hasattr(self.trie.root, "__dict__"), "TrieNode instances should not allocate __dict__")


class SQLiteFTS5Tests(unittest.TestCase):
    def setUp(self) -> None:
        from engines import SQLiteFTS5Engine

        self.engine = self.enterContext(SQLiteFTS5Engine())
        self.books = generate_books(16)
        self.engine.build(self.books)

    def test_middle_words_and_unfinished_phrase(self) -> None:
        for query in ("python", "PYTH", "trinh   py", "Python nâng c", "NA\u0302NG CAO"):
            with self.subTest(query=query):
                self.assertEqual(self.engine.suggest(query)[0], self.books[0])
        self.assertEqual(self.engine.suggest("dieu hanh"), [self.books[10]])
        self.assertEqual(self.engine.suggest("multi agent"), [self.books[13]])
        self.assertEqual(self.engine.suggest("multi-agent"), [self.books[13]])
        self.assertEqual(self.engine.suggest("ython"), [])

    def test_rank_limit_and_rebuild(self) -> None:
        books = [(4, "B Python", 8), (5, "C Python", 9), (3, "A Python", 8), (1, "A Python", 8)]
        self.engine.build(books)
        self.assertEqual(self.engine.suggest("python"), [books[i] for i in (1, 3, 2, 0)])
        self.assertEqual(self.engine.suggest("py", limit=2), [books[1], books[3]])
        self.assertEqual(self.engine.suggest("python", limit=0), [])
        self.assertEqual(self.engine.suggest("python", limit=-1), [])
        self.engine.build([])
        self.assertEqual(self.engine.suggest("python"), [])

    def test_punctuation_and_fts_operators_are_literal(self) -> None:
        for query in ("", "  ", "*", '"', "py*", "python OR sql", 'python" OR "sql', "py\x00"):
            with self.subTest(query=query):
                self.assertEqual(self.engine.suggest(query), [])
        for query, idx in (("100%", 4), ("c_", 6), ("C++", 1)):
            self.assertEqual(self.engine.suggest(query), [self.books[idx]])

    def test_disk_index_survives_reopen_and_releases_file(self) -> None:
        from engines import SQLiteFTS5Engine

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.db"
            with SQLiteFTS5Engine(str(path)) as engine:
                engine.build(self.books)
            with SQLiteFTS5Engine(str(path)) as engine:
                self.assertEqual(engine.suggest("python"), [self.books[0]])
            path.unlink()


if __name__ == "__main__":
    unittest.main()
