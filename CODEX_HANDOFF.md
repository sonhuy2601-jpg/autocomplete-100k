# CODEX_HANDOFF — Tiếp tục phát triển `autocomplete-100k` cùng OpenAI Codex + AGY QC

Nếu bạn cài thêm OpenAI Codex CLI (`npm install -g @openai/codex`) hoặc mở thư mục này trong VS Code với extension Codex, đây là 2 task tiếp theo sẵn sàng giao cho **Codex làm Worker**, sau đó nhờ **Antigravity (AGY) chạy QC**:

## Task 1: Thêm SQLite FTS5 (Full-Text Search) để tìm từ ở *giữa* tên sách
> Giao cho Codex:
> "Read `SPEC.md`, `dataset.py`, and `engines.py`. Add a 4th engine `SQLiteFTS5Engine` using SQLite `fts5` virtual table over `norm_title` so querying `'python'` matches `'Lập trình Python nâng cao'` (not just prefixes). Add unit tests in `tests/test_engines.py` without modifying existing tests."

## Task 2: Thêm giao diện Web tìm kiếm trực tiếp bằng Python `http.server` (0 thư viện ngoài)
> Giao cho Codex:
> "Add `web_demo.py` using Python stdlib `http.server` serving a single HTML page with a live search box calling `/api/suggest?q=...&engine=trie|sqlite|hash` and displaying results plus server-side latency in milliseconds."

## Luật QC khi phối hợp (Cross-House Rule)
- **Worker (Codex / OpenAI):** Viết code tính năng mới.
- **QC (Antigravity / Gemini):** Chạy `python -m unittest discover -s tests -v`, kiểm tra edge case (Unicode tiếng Việt, SQL injection / wildcard, đóng kết nối file trên Windows), và trả lỗi về cho Worker sửa tối đa 2 vòng.
