# Kế hoạch sửa lỗi hệ thống trắc nghiệm

> **Cho agent thực hiện:** dùng `superpowers:executing-plans` (hoặc `superpowers:subagent-driven-development`) và làm từng Task theo thứ tự. Mỗi bước có ô `- [ ]` để đánh dấu tiến độ.

> **Trạng thái 2026-12-28: đã làm xong Task 0–22** trên nhánh `sua-loi-2026-12`. Kết quả và việc còn lại nằm trong [BAN_GIAO.md](BAN_GIAO.md).

**Mục tiêu:** sửa 25 mục đã báo cáo ngày 2026-12-28 và lỗi số 26 phát hiện khi lập kế hoạch, không làm mất dữ liệu hay đổi kiến trúc.

**Hướng làm:** sửa ở tầng `shared/` trước vì web và desktop dùng chung, rồi mới nối giao diện. Mỗi lỗi có test thất bại trước khi sửa. Thay đổi schema chỉ bổ sung hoặc nới rộng cột, chạy lại nhiều lần được qua `database/migrate_learning.py`.

**Công nghệ:** Python 3.14, Streamlit 1.57, Tkinter, MySQL/MariaDB (XAMPP 10.4), mysql-connector-python 9.7, bcrypt, openpyxl.

**Mô tả lỗi gốc:** bảng ngay dưới đây. **Cách dựng môi trường kiểm thử:** [BAN_GIAO.md](BAN_GIAO.md).

## Danh sách lỗi và nơi sửa

Trạng thái: **TH** = đã tái hiện, **ĐC** = mới đọc code.

| # | Mức | Lỗi | | Task |
|---|---|---|---|---|
| 1 | Nghiêm trọng | Luyện chủ đề lấy cả câu của bài đang mở, làm lộ đề | TH | 2 |
| 2 | Nghiêm trọng | Công bố ngay + nhiều lượt: xem đáp án lượt 1 rồi lấy 10 ở lượt 2 | TH | 1 |
| 3 | Nghiêm trọng | Câu hỏi/đáp án bị hiểu là Markdown (`2*3*4` thành `234`) | TH | 3 |
| 4 | Nghiêm trọng | Một bài lỗi chặn việc tự nộp của mọi học sinh | TH | 6 |
| 5 | Nghiêm trọng | `admin/123456`, không có chỗ đổi mật khẩu admin | TH | 7 |
| 6 | Cao | Học sinh thấy điểm lượt cuối, không phải điểm chính thức | TH | 4 |
| 7 | Cao | Không giới hạn số lần nhập sai mật khẩu | TH | 8 |
| 8 | Cao | Thiếu: đặt lại mật khẩu giáo viên, gỡ/chuyển lớp, sửa/hủy bài giao, xóa dữ liệu | TH | 7, 14, 15, 16 |
| 9 | Cao | Lăn chuột đổi đáp án đúng trong form | TH | 9 |
| 10 | Cao | Esc làm mất nội dung đang soạn | TH | 9 |
| 11 | Cao | F5 là bị đăng xuất, kể cả đang thi | TH | 20 |
| 12 | Cao | Excel: số `0` bị coi là ô trống, lỗi không nói dòng nào | TH | 13 |
| 13 | Cao | Seed sai đáp án câu cosA; câu "Số chục của 345" mơ hồ | TH | 5 |
| 14 | Trung bình | Bảng số câu vỡ trên desktop và điện thoại, mất chú thích | TH | 10 |
| 15 | Trung bình | "Làm bài thi" mở lại kết quả cũ | TH | 11 |
| 16 | Trung bình | Trang chủ không báo bài được giao; danh sách bài không có trạng thái | TH | 18 |
| 17 | Trung bình | Ôn tập/Lịch sử không phân trang, câu bị lặp (Lịch sử: ĐC) | TH | 19 |
| 18 | Trung bình | Menu "Bài được giao" bị cắt chữ ở khoảng 1200px | TH | 21 |
| 19 | Trung bình | Mỗi bài chỉ giao được một chủ đề và một mức độ | ĐC | 17 |
| 20 | Trung bình | Bố cục kết quả và số chữ số của điểm không thống nhất | ĐC | 11 |
| 21 | Trung bình | Thông báo lỗi sai hoặc bằng tiếng Anh | TH | 13 |
| 22 | Trung bình | Nhận 4 đáp án giống nhau; nhập Excel lại thì câu nhân đôi | TH | 13 |
| 23 | Trung bình | Lựa chọn quá dài bị cắt cụt, cả chủ đề không mở được | TH | 12 |
| 24 | Trung bình | Form phản ánh AI khi đang luyện luôn bị từ chối | TH | 21 |
| 25 | Trung bình | Streamlit hỏi email ở lần chạy đầu | TH | 21 |
| 26 | Nghiêm trọng | **Mới:** giáo viên "Sao chép câu cũ" để ra đề, nhưng câu gốc vẫn nằm trong kho tự luyện nên học sinh có thể gặp trước đáp án | TH | 2 |

## Ràng buộc chung

- Học viên dùng web, quản trị/giáo viên dùng Tkinter local. Không thêm trang quản trị vào web.
- **Không chạy migration, seed hay test vào database thật của người dùng (cổng 3306).** Chỉ dùng MariaDB tạm, cổng 3399.
- Seed chỉ áp dụng cho database mới. Không viết code tự sửa câu hỏi trong database đã có.
- Đổi schema phải bổ sung và chạy lại được. Không xóa bảng, cột hay dòng dữ liệu cũ.
- MariaDB 10.4 không có `FOR SHARE`; dùng `LOCK IN SHARE MODE`.
- Mọi chữ hiển thị bằng tiếng Việt, không lộ lỗi kỹ thuật.
- Mọi thao tác quản trị kiểm tra lại quyền bằng `_live` hoặc `_staff` trong cùng transaction.
- Thứ tự khóa: học sinh trước, rồi bài làm. Không giữ khóa bài giao khi chờ khóa học sinh.
- Không mở cửa sổ Tk hoặc app toàn màn hình khi người dùng đang dùng máy. Test Tk mới phải `withdraw()`; test Tk có sẵn vẫn hiện cửa sổ trong chốc lát, nên báo trước khi chạy cả bộ.
- Commit chỉ khi người dùng đã đồng ý. Không push.

## Quyết định đã chọn

Đây là mặc định để không phải dừng giữa chừng. Người dùng đổi ý thì sửa ở đây trước.

| Mã | Quyết định | Lý do |
|---|---|---|
| QĐ1 | Bài "công bố ngay": còn lượt thì chỉ hiện điểm; đáp án mở khi học sinh **dùng hết lượt** hoặc **đã đóng bài** | Vẫn cho làm nhiều lượt nhưng không chép được đáp án |
| QĐ2 | Câu nằm trong bài chưa đóng không xuất hiện khi luyện, trừ câu học sinh đó đã được xem đáp án | Không lộ thêm gì mới |
| QĐ3 | Sai 10 lần trong 5 phút thì khóa đăng nhập tài khoản đó 2 phút | Chặn dò mật khẩu; khóa ngắn vì bạn học có thể cố tình khóa nhau |
| QĐ4 | Giữ `admin/123456` trong seed nhưng **bắt đổi mật khẩu** ngay lần đăng nhập đầu | Đồ án vẫn dễ cài |
| QĐ5 | Không gia hạn bài đã đóng | Đáp án có thể đã công bố |
| QĐ6 | Giữ đăng nhập qua F5 bằng cookie phiên, tối đa 4 giờ, thu hồi khi đăng xuất hoặc đổi mật khẩu | Đủ cho bài dài nhất (3 giờ), hợp máy dùng chung |
| QĐ7 | Điểm hiện 1–2 chữ số thập phân: `10,0`, `8,5`, `6,67` | Khớp test hiện có |

## Trường hợp dễ bị bỏ sót

Mỗi dòng đã có test trong Task ghi kèm.

1. Học sinh đang làm dở lượt 2 mở lại kết quả lượt 1: vẫn không thấy đáp án (Task 1).
2. Câu vừa có trong bài đã công bố vừa có trong bài đang mở: học sinh đã xem đáp án được luyện, học sinh khác thì không (Task 2).
3. Môn học bị xóa khi học sinh đang tự luyện: vẫn nộp được, giữ điểm (Task 6).
4. Gõ sai nhiều lần rồi nhập đúng trước ngưỡng: đăng nhập được và bộ đếm về 0 (Task 8).
5. Giáo viên đóng bài sớm khi học sinh đang làm: bài được nộp với các đáp án đã lưu (Task 15).

## Lệnh dùng chung

Chạy trong `tracnghiem_python_project`, Git Bash, sau khi bật MariaDB tạm theo bản bàn giao:

```bash
# T-NHANH: không cần database
python -B -X utf8 -m unittest discover -s tests
# T-DB: một test MySQL, thay TEN_TEST
DB_PORT=3399 RUN_MYSQL_TESTS=1 PYTHONPATH=tests python -B -X utf8 -m unittest test_mysql_workflow.MySQLWorkflowTests.TEN_TEST -v
# T-DU: toàn bộ
DB_PORT=3399 RUN_MYSQL_TESTS=1 python -B -X utf8 -m unittest discover -s tests
```

Mỗi Task theo cùng chu trình: viết test → chạy, **phải thất bại đúng lý do** → sửa → chạy lại đạt → T-NHANH đạt → commit. Hết mỗi giai đoạn chạy T-DU. Test MySQL nằm trong lớp `MySQLWorkflowTests`, dùng `learning_fixture()` có sẵn: bài mở 900, đóng 2000, dài 120 giây, 2 câu, đáp án đúng là "Hai".

---

# Giai đoạn 0: Giữ an toàn

### Task 0: Lưu mốc code hiện tại

**File:** `.gitignore`, `shared/__pycache__/db.cpython-314.pyc` (gỡ khỏi git)

- [x] Hỏi người dùng đồng ý commit. Nếu không, bỏ qua mọi bước commit trong kế hoạch.
- [x] `git switch -c sua-loi-2026-12`
- [x] `git rm --cached` các file `.pyc` đang được theo dõi (`git ls-files | grep pyc`). `.gitignore` đã có `*.py[cod]`.
- [x] Xem `git status`, chắc chắn không có `.env`, khóa API hay dữ liệu học sinh thật.
- [x] Commit: `luu moc truoc khi sua loi`. Chạy T-DU. Mong đợi: 70 test đạt.

---

# Giai đoạn 1: Điểm và nội dung đề phải đúng

### Task 1: Không lộ đáp án khi còn lượt (lỗi 2)

**File:** `shared/learning_repository.py` (`_public_run`, `_released_results`), `web_app/learning_ui.py` (`render_run`), `admin_app/ui/desktop.py` (`publish_questions`), test MySQL và `tests/test_school_ui.py`

**Tạo ra:**
- `_is_released(assignment, completed_count: int, now: float) -> bool`: đúng khi `now >= closes_at`, hoặc `release_policy == "immediate"` và `completed_count >= max_attempts`.
- `_public_run(...)` thêm `score: float | None` (có giá trị khi đã nộp và bài là `immediate` hoặc đã công bố) và `attempts_left: int`.

- [x] Viết test:

```python
def test_immediate_release_hides_answers_until_attempts_are_used(self):
    _, _, student_id, _, _, topic, _, assignment = self.learning_fixture(release="immediate", max_attempts=2)
    with patch("learning_repository.time.time", return_value=1000):
        first = learning.start_assignment(student_id, assignment)
        submitted = learning.submit_run(student_id, first["id"])
        self.assertIsNone(submitted["result"])
        self.assertEqual(submitted["score"], 0)
        self.assertEqual(submitted["attempts_left"], 1)
        self.assertEqual(learning.study_items(student_id), [])
        with self.assertRaises(school.AccessDenied):
            learning.start_topic_practice(student_id, topic)
        second = learning.start_assignment(student_id, assignment)
        self.assertIsNone(learning.get_run(student_id, first["id"])["result"])
        learning.submit_run(student_id, second["id"])
        self.assertIsNotNone(learning.get_run(student_id, first["id"])["result"])

def test_after_close_never_exposes_score_early(self):
    _, _, student_id, _, _, _, _, assignment = self.learning_fixture(max_attempts=1)
    with patch("learning_repository.time.time", return_value=1000):
        run = learning.start_assignment(student_id, assignment)
        self.assertIsNone(learning.submit_run(student_id, run["id"])["score"])
```

- [x] Sửa `_public_run` và `_released_results` để cùng dùng `_is_released`. `_released_results` cần lấy thêm `max_attempts` và số bài đã nộp trong một truy vấn, không truy vấn từng dòng.
- [x] `test_learning_attempt_limits_policies_and_concurrent_resume` đang mong lượt 1 trả về `result["score"]`; đổi sang đọc `["score"]` ở cấp ngoài. Không đổi ý nghĩa test.
- [x] Trong `render_run`, khi `result is None` và `score` có giá trị, hiện: `Bạn được 6,67 / 10. Đáp án và lời giải mở khi bạn dùng hết lượt hoặc sau {giờ đóng}.` Thêm test giao diện kiểm tra câu này và không có đáp án trong HTML. Các dict giả trong `test_school_ui.py` cần thêm hai khóa mới.
- [x] Trong form giao bài, đổi nhãn `immediate` thành `Ngay khi học sinh dùng hết lượt` và ghi chú: `Học sinh nộp sớm có thể chia sẻ đáp án. Với bài kiểm tra, nên chọn Sau giờ đóng bài.`
- [x] Commit: `an dap an khi hoc sinh con luot lam`

### Task 2: Câu của bài chưa đóng không xuất hiện khi luyện (lỗi 1, 26)

**File:** `shared/learning_repository.py` (`start_practice`, `start_topic_practice`), `shared/repository.py` (`load_questions`), `web_app/learning_ui.py` (`render_practice`), test

**Tạo ra:**
- `_live_questions(cursor, subject_id: int, now: float) -> tuple[set[int], set[str]]`: ID và nội dung chuẩn hóa của mọi câu trong bài cùng môn có `closes_at > now`, kể cả bài chưa mở và bài của lớp khác. Chuẩn hóa: `" ".join(text.split()).casefold()`.
- `load_questions(subject_id, difficulty, count, exclude_texts=frozenset())`
- `practice_question_count(subject_id: int, difficulty: str) -> int` trong `learning_repository`

- [x] Viết test:

```python
def test_topic_practice_excludes_questions_of_open_assignments(self):
    _, teacher, student_id, _, classroom, topic, seen, first = self.learning_fixture(release="immediate")
    with patch("learning_repository.time.time", return_value=1000):
        secret = learning.create_question(teacher, topic, "Câu bí mật", ["1", "2", "3", "4"], 0, "EASY", "Lời giải")
        learning.approve_question(teacher, secret, 1)
        learning.publish_assignment(teacher, "Đang thi", [classroom], [secret, seen[0]], 900, 3000, 120)
        learning.submit_run(student_id, learning.start_assignment(student_id, first)["id"])
        practice = learning.start_topic_practice(student_id, topic)
        # seen[0] được phép: học sinh này đã xem đáp án của nó.
        self.assertEqual({q["text"] for q in practice["questions"]}, {"Câu kiểm thử 0", "Câu kiểm thử 1"})

def test_self_practice_excludes_copied_questions_of_open_assignments(self):
    _, teacher, student_id, subject, classroom, topic, _, _ = self.learning_fixture()
    with patch("learning_repository.time.time", return_value=1000):
        copied = learning.create_question(teacher, topic, "  câu HỎI 0 ", ["Một", "Hai", "Ba", "Bốn"], 1, "EASY", "Lời giải")
        learning.approve_question(teacher, copied, 1)
        learning.publish_assignment(teacher, "Từ câu cũ", [classroom], [copied], 900, 3000, 120)
        self.assertEqual(learning.practice_question_count(subject, "EASY"), 2)
        run = learning.start_practice(student_id, subject, "EASY", 2, 60)
        self.assertNotIn("Câu hỏi 0", {q["text"] for q in run["questions"]})
    with patch("learning_repository.time.time", return_value=3001):
        self.assertEqual(learning.practice_question_count(subject, "EASY"), 3)
```

- [x] Lỗi 26 mới đọc code, nên tái hiện trước khi sửa: tạm bỏ dòng gọi `practice_question_count`, gọi `start_practice(…, 3, 60)` và kiểm tra đề có `Câu hỏi 0`. Ghi kết quả vào bản bàn giao. Nếu đề không có câu đó thì xem lại giả thuyết, chưa sửa.
- [x] Trong `start_topic_practice`, loại ID đang mở **trừ** ID có trong kết quả đã công bố cho chính học sinh đó. Lọc rồi mới lấy ngẫu nhiên 5 câu. Hết câu: `Chủ đề này đang được dùng trong bài kiểm tra. Hãy luyện lại sau khi bài đóng.`
- [x] `render_practice` dùng `learning.practice_question_count` thay cho `repository.question_count`; sửa chỗ patch trong `tests/test_ui_standardization.py`.
- [x] Giới hạn chấp nhận: câu cũ đã bị sửa chữ đáng kể sau khi sao chép sẽ không khớp.
- [x] Commit: `khong dua cau dang thi vao phan luyen tap`

### Task 3: Hiện câu hỏi và đáp án đúng nguyên văn (lỗi 3)

**File:** tạo `web_app/plain_text.py`, `tests/test_plain_text.py`; sửa `web_app/learning_ui.py`, `web_app/pages/Lam_Bai_Thi.py`, `web_app/exam/exam.css`

**Tạo ra:**
- `literal_label(text: str) -> str`: dùng cho nhãn radio/expander. Thêm `\` trước mọi dấu câu ASCII, đổi `\n` thành hai dấu cách + `\n`.
- `plain_html(text: str, tag: str = "div", css_class: str = "plain-text") -> str`: `html.escape` rồi bọc thẻ; CSS `.plain-text {white-space:pre-wrap;overflow-wrap:anywhere;}`.

Đã thử cách thêm `\` trên Streamlit 1.57: `2*3*4`, `8*pi*2`, `~~24~~`, `__init__`, `$5 và $10`, `:red[đỏ]`, `:smile:`, `<b>`, `&amp;`, `` `code` `` đều hiện đúng. Địa chỉ web vẫn thành liên kết, chữ không đổi; chấp nhận.

- [x] Viết test:

```python
def test_literal_label_escapes_markdown_and_keeps_newlines(self):
    self.assertEqual(literal_label("2*3*4"), r"2\*3\*4")
    self.assertEqual(literal_label("$5 và $10"), r"\$5 và \$10")
    self.assertEqual(literal_label("a\\b"), r"a\\b")
    self.assertEqual(literal_label("dòng 1\ndòng 2"), "dòng 1  \ndòng 2")

def test_plain_html_escapes_markup(self):
    self.assertEqual(plain_html("<b>2*3</b>", "h2", "plain-text"), '<h2 class="plain-text">&lt;b&gt;2*3&lt;/b&gt;</h2>')
```

- [x] Thêm test AppTest với câu `Tính 2*3*4` và đáp án `8*pi*2`: HTML chứa nguyên văn câu hỏi, `app.radio[0].options` chứa `A 8\*pi\*2`.
- [x] Thay ở `learning_ui.py`: tiêu đề câu (`st.markdown("## " + …)`), nhãn radio, lời giải (`st.write`), nguồn, câu chú thích ký hiệu đề gốc, nhãn expander trang Ôn tập. Thay tương tự ở `pages/Lam_Bai_Thi.py:216,224`. Giữ chữ cái A–D ở đầu nhãn vì CSS `::first-letter` dựa vào nó.
- [x] Mở trình duyệt, so màn làm bài với màn xem lại cho 5 chuỗi ở trên.
- [x] Commit: `hien thi dung nguyen van cau hoi va dap an`

### Task 4: Học sinh thấy điểm chính thức và mọi lượt (lỗi 6)

**File:** `shared/learning_repository.py`, `web_app/learning_ui.py` (`render_assignments`), test

**Dùng:** `_is_released` (Task 1). **Tạo ra:**
- `_official(completed: list[dict], policy: str) -> dict | None`: `best` lấy điểm cao nhất, bằng điểm thì lượt sớm hơn; `latest` lấy lượt cuối. `assignment_report` cũng dùng hàm này.
- `assignment_attempts(student_id: int, assignment_id: int) -> dict` với `score_policy`, `official_run_id`, `official_score`, `attempts: [{run_id, number, status, submitted_at, score}]`. Điểm là `None` khi học sinh chưa được xem điểm.

- [x] Viết test: `max_attempts=2`, `best`, `immediate`; lượt 1 đúng hết, lượt 2 bỏ trống. Kiểm tra `official_score == 10`, `[a["score"] for a in attempts] == [10, 0]`, bằng điểm trong `assignment_report`. Lặp với `latest`, mong `0`. Với `after_close` trước giờ đóng, mọi điểm là `None`.
- [x] Giao diện: hiện `Điểm chính thức: 10,0 / 10 · lấy điểm cao nhất`, thêm hộp chọn `Xem lượt` mặc định là lượt chính thức. Một lượt thì không hiện hộp chọn.
- [x] Commit: `hien diem chinh thuc va tung luot lam`

### Task 5: Sửa đáp án trong dữ liệu mẫu (lỗi 13)

**File:** `database/tracnghiem_python2.sql:103,155`, `tests/test_exam.py`

- [x] Viết test đọc file SQL: dòng `Tính cosA?` kết thúc bằng `'B'),`; có `Chữ số hàng chục của số 345 là?`; không còn `Số chục của số 345`.
- [x] Sửa khóa câu cosA từ `C` thành `B` vì (36+49−25)/(2·6·7) = 5/7. Đổi lời câu 345, giữ khóa `B` (`4`).
- [x] Báo người dùng: database đã nhập seed phải sửa tay hai câu này tại **Ngân hàng câu hỏi → Câu hỏi tự luyện → Sửa câu**.
- [x] Commit: `sua dap an sai trong du lieu mau`. Chạy T-DU hết giai đoạn 1.

---

# Giai đoạn 2: Vận hành an toàn

### Task 6: Một bài lỗi không được chặn các bài khác (lỗi 4)

**File:** `shared/learning_repository.py` (`_finish`, `expire_due_sessions`), `shared/repository.py` (`save_submission_in_transaction`), test

**Tạo ra:** `save_submission_in_transaction(cursor, result, student_id, allow_missing=False)`. Khi `True`: chỉ ghi `attempt_details` cho câu còn tồn tại; nếu môn đã bị xóa thì không ghi `quiz_attempts` và trả nguyên `result`. Chỉ `_finish` truyền `True`.

- [x] Viết test: hai học sinh tự luyện 3 câu; `DELETE` một câu của học sinh 1; tới hạn thì `expire_due_sessions() == 2`, cả hai có điểm và lịch sử. Test thứ hai: xóa môn học khi đang làm, `submit_run` vẫn trả `result`. Test thứ ba: patch `_finish` ném `ValueError` cho một bài, bài còn lại vẫn được nộp.
- [x] `expire_due_sessions` bắt `IntegrityError, DataError, ValueError, KeyError, TypeError, school.AccessDenied` theo từng bài, ghi log `run_id` rồi đi tiếp. Lỗi mất kết nối vẫn ném ra để worker báo.
- [x] `test_failed_detail_insert_rolls_back_whole_attempt` phải giữ nguyên và vẫn đạt.
- [x] Commit: `mot bai loi khong chan viec tu nop`

### Task 7: Đổi và đặt lại mật khẩu (lỗi 5, 8)

**File:** `shared/school.py`, `shared/repository.py`, `admin_app/ui/desktop.py`, `web_app/home_ui.py`, tạo `web_app/pages/Doi_Mat_Khau.py`, test

**Tạo ra:**
- `school.change_own_password(actor, current: str, new: str) -> None` cho admin và giáo viên
- `school.reset_teacher_password(actor, teacher_id: int, new: str) -> None`, chỉ admin
- `repository.change_student_password(student_id: int, current: str, new: str) -> None`

Cả ba dùng `hash_password` (tối thiểu 6 ký tự). Sai mật khẩu hiện tại: `ValueError("Mật khẩu hiện tại không đúng.")`. Mới trùng cũ: `ValueError("Mật khẩu mới cần khác mật khẩu hiện tại.")`.

- [x] Viết test: đổi xong thì mật khẩu cũ trả `None`, mật khẩu mới đăng nhập được; sai mật khẩu hiện tại thì không đổi gì; giáo viên gọi `reset_teacher_password` bị `AccessDenied`.
- [x] Desktop: nút **Đổi mật khẩu** cạnh Đăng xuất cho cả hai vai trò; nút **Đặt lại mật khẩu** ở màn Giáo viên. Form có ô nhập lại mật khẩu.
- [x] Desktop: nếu vừa đăng nhập admin bằng `123456`, mở form đổi mật khẩu và chưa cho vào chức năng khác cho tới khi đổi xong. Hủy form thì đăng xuất.
- [x] Web: thêm liên kết **Đổi mật khẩu** ở khu tài khoản trong menu trái. Không đặt trong `home_nav`, vì CSS tô mục đang chọn theo vị trí.
- [x] Commit: `them doi va dat lai mat khau`

### Task 8: Giới hạn nhập sai mật khẩu (lỗi 7)

**File:** tạo `shared/login_guard.py`; sửa `database/learning_schema.sql`, `shared/repository.py` (`authenticate`), `shared/school.py` (`authenticate_account`), `shared/learning_repository.py` (`schema_ready`: thêm tên bảng, 9 thành 10), `web_app/app.py`, test

**Bảng** `login_failures(role VARCHAR(10), username VARCHAR(50), failures INT, window_start DOUBLE, locked_until DOUBLE, PRIMARY KEY(role, username))`

**Tạo ra:** `LoginLocked(ValueError)`; hằng `MAX_FAILURES=10`, `WINDOW_SECONDS=300`, `LOCK_SECONDS=120`; `check(cursor, role, username)`, `record_failure(cursor, role, username)`, `clear(cursor, role, username)`. Tên đăng nhập được `strip().lower()[:50]`.

- [x] Viết test với `patch("shared.login_guard.time.time")`: sai 10 lần thì lần 11 ném `LoginLocked` dù đúng mật khẩu; sau 121 giây đăng nhập được; sai 9 lần rồi đúng thì bộ đếm về 0; tài khoản khác không bị ảnh hưởng; tên không tồn tại cũng bị khóa giống hệt.
- [x] `authenticate` trả `None` theo đường bình thường để lần sai được commit. Đừng ném lỗi sau khi ghi, vì `transaction()` sẽ rollback.
- [x] Thông báo: `Bạn đã nhập sai quá nhiều lần. Thử lại sau 2 phút.` `app.py` phải bắt `ValueError`. Đặt lại mật khẩu (Task 7 và `save_student`) cũng gọi `clear`.
- [x] Ghi vào README: bản này **bắt buộc chạy migration** trước khi đăng nhập.
- [x] Commit: `gioi han so lan nhap sai mat khau`

### Task 9: Form desktop không tự đổi hay mất dữ liệu (lỗi 9, 10)

**File:** `admin_app/ui/widgets.py`, `tests/test_desktop.py`

**Tạo ra:** `Form.dirty() -> bool`, `Form.request_close() -> None`

- [x] Viết test trong tiến trình con, cửa sổ `withdraw()`, dùng `event_generate`: `<MouseWheel>` trên `Choice` không đổi `value()`; form mới có `dirty() is False`, sửa một ô thành `True`; với `messagebox.askyesno` patch trả `False` thì `request_close()` giữ form, trả `True` thì đóng.
- [x] `Choice` bind `<MouseWheel>`: cuộn `canvas` của Form cha nếu có rồi trả `'break'`. Danh sách đang xổ xuống vẫn cuộn bình thường.
- [x] `Form.field` lưu giá trị ban đầu từng ô. `dirty()` so sánh, và coi `Choice` trống là một giá trị chứ không để ném lỗi. Esc, nút Hủy và nút X đều gọi `request_close()`. Câu hỏi: `Bỏ nội dung đang soạn?`
- [x] Lưu thành công vẫn gọi `destroy()` trực tiếp, không hỏi.
- [x] Commit: `form khong tu doi dap an va khong mat noi dung`

### Task 10: Sửa bảng số câu (lỗi 14)

**File:** `web_app/learning_ui.py` (`matrix`), `web_app/exam/exam.css`, `tests/test_school_ui.py`

- [x] Viết test: HTML có `class="legend"`; nút câu 7 có nhãn `7` cả khi đã trả lời.
- [x] Bọc nội dung `matrix()` trong `st.container(key=f"matrix_{prefix}")` để CSS `st-key-matrix_` áp dụng. Bỏ biểu tượng ✓ khỏi nút; câu đã trả lời dùng nền xanh, câu đang xem có viền, trạng thái đọc được qua `help`. Dùng lại chú thích ở `pages/Lam_Bai_Thi.py:50`.
- [x] Mở trình duyệt với đề 100 câu ở 375, 768 và 1366px: 5 ô mỗi hàng, số `100` không xuống dòng, không cuộn ngang.
- [x] Commit: `sua bang so cau hoi`

### Task 11: Luồng và trang kết quả tự luyện (lỗi 15, 20)

**File:** `web_app/learning_ui.py` (`render_practice`, `result_answers`), `web_app/home_ui.py` (`score_text`), test

- [x] Viết test: `practice_run_id` trỏ bài đã nộp, URL không có `run` thì hiện màn chọn đề; URL có `run` thì hiện kết quả; `score_text(6.67) == "6,67 / 10"`, ba kết quả cũ giữ nguyên.
- [x] Khi đang làm bài, ghi `st.query_params["run"]` để sau khi nộp vẫn ở trang kết quả. Chỉ mở bài đã nộp khi ID đến từ URL.
- [x] Trang kết quả dùng `school_layout(active="exam")` và `heading("Kết quả tự luyện", …)` thay cho `navigation` + `st.title`. Sửa `test_resumed_practice_keeps_result_destination_after_submit_rerun` theo bố cục mới, giữ ý kiểm tra "vẫn ở trang kết quả sau khi nộp".
- [x] `score_text` hiện 1–2 chữ số thập phân; `result_answers` dùng hàm này thay cho `str(score)`.
- [x] Commit: `sua luong ket qua tu luyen va dinh dang diem`. Chạy T-DU hết giai đoạn 2.

---

# Giai đoạn 3: Dữ liệu và quản trị

### Task 12: Không để MySQL cắt cụt dữ liệu (lỗi 23)

**File:** `shared/db.py`, `database/learning_schema.sql`, `database/migrate_learning.py`, test

- [x] Viết test: tạo câu có 4 lựa chọn khác nhau, mỗi lựa chọn khoảng 4990 emoji; `bank_questions` đọc lại đúng nguyên văn.
- [x] `options_json` thành `LONGTEXT NOT NULL`. Với bảng đã có, migration kiểm tra `information_schema.columns` rồi mới `ALTER`.
- [x] `DB_CONFIG` thêm `"sql_mode": "STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION"`. Chạy T-DU để tìm chỗ đang dựa vào chế độ lỏng.
- [x] Commit: `chan mysql cat cut noi dung`

### Task 13: Nhập liệu và thông báo lỗi (lỗi 12, 21, 22)

**File:** `admin_app/services.py`, `shared/learning_repository.py` (`_question_values`), `admin_app/ui/desktop.py`, test

**Tạo ra:** `DesktopService.import_legacy(data: bytes) -> dict` với `created: int`, `skipped: int`, `subjects: dict[str, int]`. Trước đây trả `int`; sửa test cũ và nơi gọi.

- [x] Viết test: đáp án `0` được nhận; ô trống báo `Dòng 3: …`; `easy` được nhận; mã môn không tồn tại báo `Dòng 2: không có môn học mã 999.`; tệp rỗng báo `Tệp chưa có dữ liệu.`; ô ngày tháng hoặc đúng/sai báo cần định dạng Text; nhập lại cùng tệp cho `created == 0`; 4 đáp án giống nhau bị từ chối; lựa chọn lưu xuống đã bỏ khoảng trắng thừa.
- [x] Câu trùng khi giống hệt môn, mức độ, nội dung và 4 lựa chọn. Bỏ qua và báo số lượng.
- [x] `_question_values` từ chối lựa chọn trùng nhau (so nguyên văn sau `strip`, vẫn cho `A` và `a`): `Bốn lựa chọn cần khác nhau.`
- [x] `test_desktop_legacy_excel_is_atomic…` đang mong `IntegrityError` cho mã môn sai; đổi thành `ValueError`, vẫn kiểm tra không ghi dòng nào.
- [x] Desktop: năm học không phải số báo `Năm bắt đầu cần là số, ví dụ 2026.`; `LookupError` hiện đúng nội dung. Sau khi nhập: `Đã nhập 12 câu (Toán học: 12), bỏ qua 3 câu trùng.`
- [x] Commit: `sua nhap excel va thong bao loi`

### Task 14: Gỡ và chuyển lớp (lỗi 8)

**File:** `shared/school.py`, `shared/learning_repository.py` (`assignment_report`), `admin_app/ui/desktop.py` (`class_render`), test

**Tạo ra:**
- `unenroll_student(actor, class_id: int, student_id: int) -> None`: từ chối bằng `SchoolConflict` nếu học sinh đã có bài làm của lớp.
- `transfer_student(actor, student_id: int, from_class_id: int, to_class_id: int) -> None`: cùng năm học; từ chối nếu đang làm dở bài được giao.

- [x] Viết test cho hai hàm, gồm sai quyền, khác năm học và đang làm dở.
- [x] `assignment_report` thêm học sinh đã có bài làm nhưng không còn trong lớp, `class_name = "Đã chuyển lớp"`, để giáo viên không mất điểm.
- [x] Desktop: nút **Gỡ khỏi lớp** và **Chuyển lớp** (chỉ admin). Hộp xác nhận nói rõ học sinh sẽ không còn thấy bài của lớp cũ.
- [x] Commit: `them go va chuyen lop`

### Task 15: Gia hạn, đóng sớm, hủy bài giao (lỗi 8)

**File:** `shared/learning_repository.py`, `admin_app/ui/desktop.py` (`assignments`), test

**Tạo ra:**
- `extend_assignment(actor, assignment_id: int, closes_at: float) -> None`: chỉ khi bài chưa đóng, giờ mới phải muộn hơn giờ cũ.
- `close_assignment(actor, assignment_id: int) -> int`: trả số bài đang làm được nộp. Chỉ khi bài đã mở và chưa đóng.
- `cancel_assignment(actor, assignment_id: int) -> None`: chỉ khi chưa có bài làm nào.

- [x] Viết test cho từng quy tắc. Với đóng sớm: học sinh đã lưu 1/2 câu đúng nhận 5.0 và không bắt đầu lượt mới được. Giáo viên khác bị `AccessDenied`.
- [x] `close_assignment` làm hai bước như `expire_due_sessions`: transaction 1 khóa bài giao và đặt `closes_at = now`; sau đó mỗi bài làm một transaction, khóa học sinh rồi `_finish`. `start_assignment` đọc bài giao bằng `LOCK IN SHARE MODE` để không lọt lượt mới.
- [x] Lượt đang làm dở giữ hạn nộp cũ khi gia hạn. Ghi điều này trong hộp xác nhận.
- [x] Desktop: ba nút ở màn Bài đã giao, đều có xác nhận. Đóng sớm phải cảnh báo đáp án sẽ được công bố.
- [x] Commit: `them gia han dong som va huy bai giao`

### Task 16: Xóa dữ liệu chưa dùng (lỗi 8)

**File:** `shared/school.py`, `shared/learning_repository.py`, `admin_app/services.py`, `admin_app/ui/desktop.py`, test

**Tạo ra:** `learning.delete_question(actor, question_id, expected_revision)`, `learning.delete_topic(actor, topic_id)`, `school.delete_class(actor, class_id)`, `school.delete_subject(actor, subject_id)`, `DesktopService.delete_legacy_question(question_id)`

| Đối tượng | Chỉ xóa được khi |
|---|---|
| Câu theo chủ đề | Người soạn hoặc admin; bài đã giao có bản lưu riêng nên không ảnh hưởng |
| Câu tự luyện cũ | Chưa có trong `attempt_details` |
| Chủ đề | Không còn câu hỏi |
| Lớp | Không có học sinh, phân công hay bài giao |
| Môn | Không có câu hỏi (cả hai kho), chủ đề, phân công, bài giao, bài làm |

- [x] Viết test: mỗi hàm xóa được khi trống và báo `SchoolConflict` khi còn dữ liệu, dữ liệu liên quan còn nguyên.
- [x] **Phải tự đếm trước khi xóa môn hoặc câu cũ.** Khóa ngoại của `questions`, `quiz_attempts` và `attempt_details` là `ON DELETE CASCADE`, nên MySQL sẽ âm thầm xóa cả lịch sử.
- [x] Commit: `them xoa du lieu chua dung`

### Task 17: Giao bài nhiều chủ đề và mức độ (lỗi 19)

**File:** `shared/learning_repository.py` (`publish_assignment`), schema và migration, `admin_app/ui/desktop.py`, test

- [x] Viết test: giao 2 chủ đề, có dễ và khó, thành công và lưu `difficulty = 'MIXED'`; khác môn hoặc khác khối vẫn bị từ chối.
- [x] Mở rộng `school_assignments.difficulty` thêm `'MIXED'`, kiểm tra trước khi `ALTER`. Đề một mức độ vẫn lưu mức độ đó. Web đã hiện `Tổng hợp` cho giá trị lạ.
- [x] Desktop: chọn nhiều chủ đề, thêm `Tất cả mức độ`; dòng câu hỏi ghi `#12 · Khó · Tên chủ đề · Nội dung`.
- [x] Commit: `giao bai nhieu chu de va muc do`. Chạy T-DU hết giai đoạn 3.

---

# Giai đoạn 4: Trải nghiệm học sinh

### Task 18: Trang chủ và danh sách bài được giao (lỗi 16)

**File:** `shared/learning_repository.py`, `web_app/home_ui.py`, `web_app/learning_ui.py`, `web_app/home.css`, test

**Tạo ra:** `student_assignments` trả thêm `state`: `active`, `todo`, `upcoming`, `done`, `missed`. `home_work(student_id: int) -> dict` với `active_practice: bool`, `active: list`, `todo: list`, sắp theo giờ đóng gần nhất.

- [x] Viết test cho 5 trạng thái, và test trang chủ: có bài thì hiện tên, hạn, nút vào bài; schema chưa có thì trang chủ vẫn chạy và ẩn khu này.
- [x] Nhãn: Đang làm, Chưa làm, Sắp mở, Đã nộp, Đã quá hạn. Đặt trạng thái ở đầu dòng trong hộp chọn bài.
- [x] Đổi câu trống thành `Bạn chưa hoàn thành bài tự luyện nào.`
- [x] Commit: `bao bai duoc giao tren trang chu`

### Task 19: Phân trang Ôn tập và Lịch sử (lỗi 17)

**File:** `web_app/learning_ui.py` (`render_study`), `web_app/history_ui.py` (`render_history`), `shared/learning_repository.py` (`study_items`), test

- [x] Viết test: cùng một câu sai ở 3 bài chỉ hiện một lần, lấy lần gần nhất, kèm `times: 3`; 45 câu thành 3 trang; đổi bộ lọc thì về trang 1.
- [x] Gộp theo `(topic_id, question_id)`; câu tự luyện cũ có `topic_id` là `None`. Mỗi trang 20 mục.
- [x] Thử 1.200 câu trong trình duyệt: trang đầu chỉ có 20 khung.
- [x] Commit: `phan trang on tap va lich su`

### Task 20: F5 không đăng xuất (lỗi 11)

**File:** tạo `shared/student_sessions.py`; sửa schema, `schema_ready` (10 thành 11), `web_app/auth.py`, `web_app/app.py`, test

**Bảng** `student_sessions(token_hash CHAR(64) PRIMARY KEY, student_id INT, expires_at DOUBLE, FOREIGN KEY(student_id) REFERENCES students(student_id) ON DELETE CASCADE)`

**Tạo ra:** `create(student_id) -> str`, `restore(token) -> dict | None`, `revoke(token)`, `revoke_all(cursor, student_id)`

Đã thử trên Streamlit 1.57: `st.html(..., unsafe_allow_javascript=True)` đặt được cookie và `st.context.cookies` đọc lại được sau F5.

- [x] Viết test: khôi phục đúng học sinh; hết hạn, đã thu hồi hoặc token lạ trả `None`; database chỉ chứa SHA-256; đổi mật khẩu thì mọi phiên mất hiệu lực.
- [x] Token: `secrets.token_urlsafe(32)`. Cookie `tn_session`, `path=/; SameSite=Strict`, không đặt hạn, thêm `Secure` khi chạy HTTPS. Không ghi token vào URL hay log.
- [x] `require_student()` và `app.py` khôi phục khi `session_state` trống. Đăng xuất thu hồi token trong database trước, vì `st.context.cookies` còn giữ giá trị cũ tới lần tải trang sau.
- [x] Giới hạn chấp nhận: cookie đặt bằng JavaScript nên không phải `HttpOnly`. Không được đưa HTML chưa escape lên trang.
- [x] Trình duyệt: F5 giữa bài thi quay lại đúng câu; đăng xuất rồi F5 vẫn ở màn đăng nhập.
- [x] Commit: `giu dang nhap khi tai lai trang`

### Task 21: Các lỗi nhỏ còn lại (lỗi 18, 24, 25)

**File:** `web_app/home.css`, `web_app/learning_ui.py` (`ai_controls`), `.streamlit/config.toml` ở cả hai thư mục, test

- [x] CSS: từ 768px trở lên, chữ menu không bị cắt. Kiểm tra ở 768, 1024, 1211, 1366 và 1536px.
- [x] Ẩn form phản ánh khi `mode == "hint"`. Bắt lỗi khi gửi phản ánh rỗng hoặc mất kết nối và báo ngay tại form.
- [x] Thêm `[server] showEmailPrompt = false` và `[browser] gatherUsageStats = false`. Giữ tự mở trình duyệt, không dùng `headless`.
- [x] Commit: `sua menu phan anh ai va cau hinh streamlit`

### Task 22: Dọn code và nghiệm thu

**File:** `admin_app/utils/excel_handler.py`, `admin_app/ui/question_ui.py`, `requirements.txt`, `README.md`, `../PRODUCT.md`, `../ROADMAP.md`

- [x] Xem nội dung và tìm nơi dùng trước khi xóa `excel_handler.py`, `question_ui.py`, `fetch_data`, `execute_query`. Bỏ `pandas` nếu không còn ai dùng. Hỏi người dùng nếu file có gì chưa rõ.
- [x] Ghim phiên bản đã kiểm thử: streamlit 1.57.0, openpyxl 3.1.5, mysql-connector-python 9.7.0, bcrypt 5.0.0, openai 2.54.0.
- [x] Cập nhật README, PRODUCT, ROADMAP theo hành vi mới, nhất là bước migration bắt buộc.
- [x] Chạy T-DU. Chạy thử trên database trống: nhập seed → migration hai lần → admin bị bắt đổi mật khẩu → tạo lớp, giáo viên, học sinh → giao bài → làm bài, F5, nộp → xem báo cáo.
- [x] Commit: `don code va cap nhat tai lieu`

## Chưa làm trong kế hoạch này

- Cấm giáo viên tự duyệt câu của mình: đây là quy trình của trường, cần người dùng quyết định.
- Ngày giờ ở Lịch sử theo múi giờ của máy: đúng khi máy đặt giờ Việt Nam.
- Gọi AI thật, kiểm tra tải nhiều người, HTTPS, sao lưu tự động.
- Tự động lên lớp, quên mật khẩu qua email.
