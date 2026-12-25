"""Deterministic 100,000 Vietnamese & IT book dataset generator + Vietnamese Unicode normalizer."""

from __future__ import annotations

import random
import re
import unicodedata

Book = tuple[int, str, int]  # (book_id, title, popularity)

_WHITESPACE_RE = re.compile(r"\s+")

SEED_EDGE_BOOKS: list[tuple[str, int]] = [
    ("Lập trình Python nâng cao", 995),
    ("Lập trình C++ thực chiến", 980),
    ("Lập trình Web với FastAPI và SQLite", 965),
    ("Laptop và phần cứng máy tính cơ bản", 910),
    ("100% Thực hành SQL từ cơ bản đến nâng cao", 940),
    ("1000 Bài tập Cấu trúc dữ liệu và Giải thuật", 935),
    ("C_Sharp cho người mới bắt đầu", 920),
    ("Cẩm nang Git và GitHub cho sinh viên IT", 950),
    ("Cấu trúc dữ liệu và Giải thuật kinh điển", 990),
    ("Cơ sở dữ liệu quan hệ và B-Tree Index", 975),
    ("Hệ điều hành Linux và Windows PowerShell", 890),
    ("Mạng máy tính và bảo mật ứng dụng Web", 930),
    ("Thiết kế hệ thống phân tán thực tế", 960),
    ("Trí tuệ nhân tạo và Multi-Agent Systems", 985),
    ("Đắc nhân tâm phiên bản đặc biệt", 970),
    ("Đọc vị bất kỳ ai trong giao tiếp", 880),
]

_PREFIXES = [
    "Lập trình",
    "Giáo trình",
    "Cẩm nang",
    "Thực hành",
    "Nhập môn",
    "Kỹ thuật",
    "Thiết kế",
    "Tối ưu hóa",
    "Kiến trúc",
    "Phân tích",
    "Nghệ thuật",
    "Sổ tay",
    "Học nhanh",
    "Làm chủ",
    "Giải mã",
    "Tuyển tập",
    "Cấu trúc",
    "Hệ thống",
    "Đồ án",
    "Bài tập",
]

_TOPICS = [
    "Python",
    "C++",
    "Java",
    "JavaScript",
    "TypeScript",
    "SQLite",
    "PostgreSQL",
    "DuckDB",
    "Cấu trúc dữ liệu",
    "Giải thuật đồ thị",
    "Mạng máy tính",
    "Hệ điều hành",
    "An toàn thông tin",
    "Học máy",
    "AI Agent",
    "FastAPI",
    "Docker",
    "Linux",
    "Git",
    "Toán rời rạc",
    "Xác suất thống kê",
    "Kinh tế học",
    "Quản trị dự án",
    "Tư duy phản biện",
    "Tiếng Anh chuyên ngành",
]

_SUFFIXES = [
    "cơ bản",
    "nâng cao",
    "thực chiến",
    "cho sinh viên IT",
    "từ A đến Z",
    "qua ví dụ thực tế",
    "và ứng dụng",
    "phiên bản 2026",
    "hiệu năng cao",
    "toàn tập",
    "cho người mới",
    "tập 1",
    "tập 2",
    "chuyên sâu",
    "ôn thi và phỏng vấn",
]


def normalize_vi(text: str) -> str:
    """Normalize Vietnamese text: lowercase, đ->d, strip diacritics, collapse spaces."""
    if not text:
        return ""
    s = text.strip().lower().replace("đ", "d")
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return _WHITESPACE_RE.sub(" ", s).strip()


def generate_books(n: int = 100_000, seed: int = 42) -> list[Book]:
    """Generate `n` deterministic realistic Vietnamese book records `(book_id, title, popularity)`."""
    rng = random.Random(seed)
    books: list[Book] = []

    for idx, (title, pop) in enumerate(SEED_EDGE_BOOKS[:n], start=1):
        books.append((idx, title, pop))

    for book_id in range(len(books) + 1, n + 1):
        p = _PREFIXES[rng.randrange(len(_PREFIXES))]
        t = _TOPICS[rng.randrange(len(_TOPICS))]
        s = _SUFFIXES[rng.randrange(len(_SUFFIXES))]
        edition = rng.randint(1, 200)
        title = f"{p} {t} {s} #{edition}"
        popularity = rng.randint(1, 950)
        books.append((book_id, title, popularity))

    return books
