# `autocomplete-100k` — So sánh Hash Table, Trie, SQLite B-Tree và FTS5 trên 100.000 bản ghi sách tiếng Việt

Dự án Python 3.12 thuần (**0 thư viện ngoài**, chỉ dùng Python stdlib và SQLite có hỗ trợ FTS5) so sánh thực nghiệm **tốc độ truy vấn (p50/p95)**, **bộ nhớ cấp phát trên Python heap (`tracemalloc`)** và **dung lượng đĩa** của 5 cấu hình tìm kiếm trên **100.000 bản ghi sách tiếng Việt có dấu Unicode**. Dữ liệu được sinh bằng `dataset.py` để benchmark, không phải danh mục sách thực tế. Bốn cấu hình hỗ trợ tìm theo tiền tố đầu tiêu đề; FTS5 hỗ trợ cả tiền tố từ ở giữa tiêu đề.

> Được xây dựng theo mô hình **Cross-House Agent Workflow**: OpenAI Worker (`gpt-oss-120b`) cài đặt các thuật toán theo `SPEC.md`, còn **Antigravity (AGY)** đóng vai Architect & QC độc lập viết bộ test khóa chặt (bao gồm test bẫy wildcard SQL `%`/`_` và kiểm tra `__slots__`).

---

## Kết quả benchmark đã ghi nhận (100.000 bản ghi tổng hợp, 200 truy vấn, Windows Python 3.12)

*(Đo bằng `python benchmark.py` — nguồn số liệu: [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md). p50 là trung vị, p95 là ngưỡng mà 95% truy vấn không vượt quá trong lần đo.)*

| Engine | Build (s, bật tracemalloc) | Peak Python heap (MiB, tracemalloc) | Disk (MiB) | p50 (ms) | p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| **HashTable (Scan)** | 7.542 | 33.10 | 0.00 | 0.0156 | 0.6524 |
| **HashTable (Prefix-Map ≤10 ký tự)** | 12.218 | 33.27 | 0.00 | **0.0024** | 0.2768 |
| **Trie (`__slots__` + top-K cache)** | 5.565 | 100.24 | 0.00 | 0.0045 | **0.0090** |
| **SQLite B-Tree (Disk)** | **3.750** | **19.36** | 18.54 | 0.7909 | 1.5013 |
| **SQLite FTS5 (Disk — tìm từ giữa câu)** | 3.873 | 0.00 (\*) | **12.70** | 10.3123 | 49.5583 |

(\*) `tracemalloc` đo phần cấp phát đỉnh được Python ghi nhận trong lúc dựng chỉ mục, không phải toàn bộ RAM của tiến trình hay bộ nhớ native của SQLite. `0.00 MiB` của FTS5 là giá trị được làm tròn trong lần đo, không có nghĩa FTS5 không dùng RAM.

### Rút ra bài học kỹ thuật thực tế (cực ăn điểm khi vấn đáp / phỏng vấn)
1. **HashTable Prefix-Map có p50 thấp nhất, Trie có p95 thấp nhất:** Trong nhóm 4 cấu hình tìm theo tiền tố, Prefix-Map đạt p50 = `0.0024 ms` (2,4 µs). Trie đạt p50 = `0.0045 ms` (4,5 µs) và p95 = `0.0090 ms` (9,0 µs), nhưng có mức cấp phát đỉnh Python heap `100.24 MiB` (khoảng 5,2 lần SQLite B-Tree). Chỉ mục Trie nằm trong RAM và cần dựng lại khi khởi động lại.
2. **SQLite B-Tree là lựa chọn cân bằng khi cần lưu chỉ mục trên đĩa:** Trong lần đo này, build nhanh nhất (`3.750 s`), mức cấp phát đỉnh Python heap `19.36 MiB`, dung lượng đĩa `18.54 MiB`, p50 = `0.7909 ms`, p95 = `1.5013 ms`. Hiệu năng thực tế phụ thuộc thiết bị và dữ liệu.
3. **Bẫy SQLite `LIKE` kinh điển:** Nếu đưa trực tiếp ký tự `%` và `_` trong truy vấn (ví dụ `"100%"`, `"C_"`) vào mẫu `LIKE`, chúng sẽ bị hiểu là wildcard. Dự án sử dụng phép so sánh khoảng với tham số (`WHERE norm_title >= ? AND norm_title < ?`, cận trên `prefix + "\uffff"`) trên chỉ mục B-Tree để xử lý các ký tự này theo nghĩa đen trong bộ dữ liệu thử nghiệm.
4. **Chuẩn hóa tiếng Việt Unicode (`normalize_vi`):** Tách dấu NFD (`unicodedata`), chuyển `đ -> d`, viết thường — giúp người dùng gõ `"lap trinh"` hay `"LẬP TRÌNH"` đều tìm ra `"Lập trình Python nâng cao"`.
5. **FTS5 có ngữ nghĩa tìm kiếm khác:** FTS5 có thể tìm tiền tố từ ở giữa tiêu đề (ví dụ `"python"` khớp `"Lập trình Python nâng cao"`). Không so độ trễ FTS5 như một phép so sánh hoàn toàn tương đương với 4 cấu hình chỉ tìm tiền tố đầu chuỗi. Benchmark kiểm tra tính nhất quán của 4 cấu hình tiền tố trên 20 truy vấn mẫu; FTS5 được kiểm tra riêng.

---

## Cách chạy (Python 3.12)

Mở terminal có Git và Python 3.12 (SQLite phải hỗ trợ FTS5). Nếu đã clone repo, chỉ cần mở terminal trong thư mục dự án.

```powershell
git clone https://github.com/sonhuy2601-jpg/autocomplete-100k.git
cd autocomplete-100k

# 1. Chạy bộ test QC (parity, Unicode, wildcard SQL, __slots__, FTS5, Web API)
python -m unittest discover -s tests -v

# 2. Chạy thử giao diện Web với 1.000 bản ghi để khởi động nhanh
python web_demo.py --count 1000
# Mở http://127.0.0.1:8765/ (hoặc URL được in trên terminal); Ctrl+C để dừng.
```

Các lệnh tùy chọn khi muốn thử đủ 100.000 bản ghi (dùng terminal khác hoặc dừng Web demo trước):

```powershell
python web_demo.py
python demo.py "lap trinh"
python demo.py "100%"
python benchmark.py  # Cập nhật BENCHMARK_RESULTS.md bằng kết quả đo mới
```

---

## 5 câu hỏi vấn đáp / phỏng vấn Intern hay bị hỏi nhất
1. **Tại sao truy vấn Trie có thể là `O(L + k)` nhưng mức cấp phát đỉnh vẫn cao?**
   Với `k` không vượt cache top-K, Trie đi qua `L` ký tự rồi lấy `k` kết quả. Nếu `k` vượt cache, cần thu thập và sắp xếp thêm. Mỗi `TrieNode` chứa 1 Python `dict` (`children`) và 2 `list`; dù `__slots__` bỏ `__dict__` của object, nhiều node vẫn làm tăng chi phí bộ nhớ.
2. **Tại sao `SQLiteBTreeEngine` dùng `>= prefix AND < prefix + '\uffff'` thay vì `LIKE`?**
   `LIKE` coi `%` và `_` là ký tự đại diện (gõ `"100%"` sẽ khớp nhầm `"1000 Bài tập..."`), còn phép so sánh khoảng `>= / <` đi thẳng trên B-Tree Index và khớp chính xác ký tự đặc biệt.
3. **Tại sao `HashTable (Prefix-Map)` nhanh ở `p50` (`0.0024 ms`) nhưng vọt lên `0.2768 ms` ở `p95`?**
   Vì chỉ lập bảng tiền tố đến `max_prefix_len = 10` để tránh tràn RAM; khi người dùng gõ dài hơn 10 ký tự nó phải fallback sang quét tuyến tính (`O(N)` cho bước tìm ứng viên) rồi xếp hạng kết quả.
4. **Làm sao xếp hạng kết quả nhất quán giữa cả 4 engine?**
   Bốn cấu hình tiền tố dùng cùng khóa sắp xếp chuẩn `(-popularity, title, book_id)`, và bộ test `test_parity_and_ranking_across_all_engines` kiểm tra kết quả khớp nhau từng phần tử trên 25 truy vấn. FTS5 có bài kiểm thử riêng vì phạm vi tìm kiếm khác.
5. **Nếu muốn tìm từ ở *giữa* tên sách (ví dụ gõ `"python"` ra `"Lập trình Python"`) thì sao?**
   Trie và B-Tree prefix chỉ hỗ trợ tiền tố đầu chuỗi; engine `SQLiteFTS5Engine` đã có trong dự án dùng chỉ mục toàn văn để tìm tiền tố từ ở giữa tiêu đề. Đây không phải tìm chuỗi con tùy ý (ví dụ `"ython"` không khớp từ `"python"`).
