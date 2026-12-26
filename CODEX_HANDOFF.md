# CODEX_HANDOFF — Tiếp tục phát triển `autocomplete-100k` cùng OpenAI Codex + AGY QC

Tài liệu này ghi nhận trạng thái hiện tại và quy trình giao việc cho **Codex làm Worker**, sau đó nhờ **Antigravity (AGY) chạy QC độc lập**. Bản phát hành đầu tiên ghi nhận OpenAI Worker (`gpt-oss-120b`) thực hiện thuật toán và AGY làm Architect & QC.

## Tính năng đã có

- **Autocomplete theo tiền tố:** 4 cấu hình HashTable (scan/prefix-map), Trie và SQLite B-Tree trong [engines.py](engines.py).
- **SQLite FTS5 (Full-Text Search):** `SQLiteFTS5Engine` đã có trong [engines.py](engines.py), hỗ trợ tìm tiền tố của từ ở giữa tên sách; các bài kiểm thử FTS5 nằm trong [tests/test_engines.py](tests/test_engines.py).
- **Web demo:** [web_demo.py](web_demo.py) và [web_demo.html](web_demo.html) đã có giao diện tìm kiếm trực tiếp dùng Python stdlib `http.server`; endpoint `/api/suggest?q=...&engine=trie|sqlite|hash|fts5` trả kết quả và thời gian xử lý. Kiểm thử API nằm trong [tests/test_web_demo.py](tests/test_web_demo.py).
- **CLI và benchmark:** [demo.py](demo.py), [benchmark.py](benchmark.py). Số liệu ghi nhận ở [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md).

Hai task FTS5 và Web demo trong handoff cũ đã được triển khai từ commit `99fb105`; **không giao lại như tính năng chưa có**.

## Bắt đầu phiên phát triển tiếp theo

1. Đọc [README.md](README.md), [SPEC.md](SPEC.md), mã nguồn và test liên quan.
2. Chạy bộ kiểm thử hiện có để xác nhận trạng thái trước khi thay đổi:

   ```powershell
   python -m unittest discover -s tests -v
   ```

3. Xác định yêu cầu tính năng mới với chủ dự án; chưa có task mới được chốt trong tài liệu này. Nếu sửa hiệu năng, chạy `python benchmark.py` và cập nhật phần mô tả trong README theo kết quả đo được.

## Luật QC khi phối hợp (Cross-House Rule)

- **Worker (Codex / OpenAI):** Viết code tính năng mới theo yêu cầu đã thống nhất.
- **QC (Antigravity / Gemini):** Chạy `python -m unittest discover -s tests -v`, kiểm tra edge case (Unicode tiếng Việt, SQL injection / wildcard, đóng kết nối file trên Windows), và trả lỗi về cho Worker sửa tối đa 2 vòng.
- Giữ bộ test hiện có; bổ sung test cho tính năng hoặc lỗi mới. Chỉ ghi nhận kết quả đã kiểm chứng.
