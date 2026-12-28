# Bản bàn giao: sửa lỗi hệ thống trắc nghiệm

Cập nhật: 2026-12-28. **Đọc file này trước**, rồi mở [KE_HOACH_SUA_LOI.md](KE_HOACH_SUA_LOI.md).

## Đang ở đâu

- **Đã xong cả 23 Task (0–22)**, sửa đủ 26 lỗi, trên nhánh `sua-loi-2026-12`. Đã tạo PR vào `main`, chưa gộp.
- 138 test đạt (kể cả test MySQL và chạy với bcrypt thật). Luồng trên database trống đạt: seed → migration hai lần → đổi mật khẩu admin → tạo lớp → giao bài → làm, nộp → báo cáo → chuyển lớp.
- Chưa có người thứ hai review; phần review cuối do chính người sửa làm.

## Đã gộp `main` của nhóm

Nhánh đã gộp 23 commit trên `main` (đến `abf12ea`). Người dùng chọn **lấy bản trên nhánh này ở mọi chỗ hai bên cùng sửa**.

- Giữ của nhóm: ôn tập flashcard (viết lại theo giao diện mới, không lấy câu của bài đang mở), bộ câu hỏi `data_1000_questions_test.sql`, ảnh trong `img/` (hiện chưa dùng), sửa điểm cũ thang 100 về thang 10.
- Không giữ: trang chủ, đăng ký, làm bài, lịch sử kiểu cũ (gồm hình nền, footer, ghim câu khi thi) và desktop kiểu cũ. Hai chức năng của desktop cũ là sửa tên môn và xem lịch sử tự luyện của học sinh đã được làm lại trong bản mới. Vẫn lấy lại được từ lịch sử git.

## Việc người dùng cần làm

1. **Sao lưu database, rồi chạy `python database/migrate_learning.py` trước khi mở app.** Thiếu bước này thì web và desktop đều không đăng nhập được.
2. Cài đúng phiên bản thư viện: `python -m pip install -r requirements.txt`.
3. Database đã có dữ liệu mẫu cũ thì sửa tay hai câu, ở Ngân hàng câu hỏi → Câu hỏi tự luyện / Excel → Sửa câu:
   - Câu cosA (a=5, b=6, c=7): đáp án đúng là **B (5/7)**, không phải C.
   - Câu "Số chục của số 345": đổi thành "Chữ số hàng chục của số 345 là?", đáp án B (4).
4. Đăng nhập admin bằng `123456` sẽ bị bắt đổi mật khẩu.
5. Xem lại QĐ1–QĐ7 trong kế hoạch; đó là mặc định do người sửa chọn.

## Tiến độ

| Giai đoạn | Task | Trạng thái |
|---|---|---|
| 0. Giữ an toàn | 0 | Xong |
| 1. Điểm và nội dung đề | 1–5 | Xong |
| 2. Vận hành an toàn | 6–11 | Xong |
| 3. Dữ liệu và quản trị | 12–17 | Xong |
| 4. Trải nghiệm học sinh | 18–22 | Xong |

## Hạn chế đã biết

- Cookie giữ đăng nhập đặt bằng JavaScript nên không có cờ `HttpOnly`. Đừng hiển thị nội dung người dùng nhập bằng HTML chưa escape.
- Hai tab cùng trình duyệt đăng nhập hai tài khoản: F5 có thể vào tài khoản của tab dùng sau.
- Bảng `login_failures` không tự dọn các tên đăng nhập gõ sai.
- Bài còn lượt nhưng đã nộp một lần hiện trạng thái "Đã nộp" và không nằm trong "Việc cần làm".

## Tình trạng kho mã

- Remote là GitHub của người dùng; **không push khi chưa được yêu cầu**.
- `.impeccable/` và `.runtime/` ở thư mục gốc (rác AI) đã vào Thùng rác theo yêu cầu người dùng. **Không dùng `git reset`, `git checkout --`, `git clean` hay `git stash`.**
- Thư mục code là `tracnghiem_python_project/`; `PRODUCT.md`, `ROADMAP.md`, `DESIGN.md` nằm ở thư mục cha.

## Bản đồ code

| Phần | File |
|---|---|
| Bài giao, lượt làm, công bố điểm, ôn tập, worker | `shared/learning_repository.py` |
| Đăng nhập học sinh, tự luyện, lịch sử | `shared/repository.py` |
| Khóa khi nhập sai, giữ đăng nhập qua F5 | `shared/login_guard.py`, `shared/student_sessions.py`, `web_app/auth.py` |
| Tài khoản, lớp, phân công, phân quyền | `shared/school.py` |
| Màn thi, bài được giao, ôn tập | `web_app/learning_ui.py` |
| Phân trang, hiện chữ nguyên văn | `web_app/paging.py`, `web_app/plain_text.py` |
| Trang chủ, menu trái | `web_app/home_ui.py`, `web_app/home.css` |
| CSS màn thi | `web_app/exam/exam.css` |
| Desktop | `admin_app/ui/desktop.py`, `ui/widgets.py`, `services.py` |
| Schema | `database/*.sql`, `migrate_learning.py` (gọi cả migrate web và school) |

`web_app/repository.py`, `learning_repository.py`, `ai_tutor.py` chỉ là import tương thích của file cùng tên trong `shared/`. Sửa ở `shared/`. `pages/Lam_Bai_Thi.py` còn đường làm bài cũ, chạy khi phiên có bài từ trước migration.

## Dựng database kiểm thử

Database thật là XAMPP cổng 3306. **Không đụng vào.** Dùng MariaDB tạm cổng 3399, đặt trong thư mục tạm của phiên, ngoài dự án. Git Bash:

```bash
# Thay bằng thư mục tạm của phiên hiện tại, dạng C:/...
TAM="C:/duong/dan/thu-muc-tam"
"/c/xampp/mysql/bin/mysql_install_db.exe" --datadir="$(cygpath -w "$TAM/dbdata")" --port=3399
# Chạy nền bằng run_in_background:
"/c/xampp/mysql/bin/mysqld.exe" --defaults-file="$TAM/dbdata/my.ini" --bind-address=127.0.0.1 --console
```

Tài khoản `root`, không mật khẩu. Test tự tạo và xóa database `tracnghiem_test_<mã>`. Chạy toàn bộ:

```bash
DB_PORT=3399 RUN_MYSQL_TESTS=1 python -B -X utf8 -m unittest discover -s tests
```

Mốc hiện tại: 138 test đều đạt (trước khi sửa là 70). Làm xong thì tắt MariaDB do mình bật, và chỉ tắt đúng tiến trình đó.

## Điều cần biết

- Thêm bảng mới thì tăng số bảng trong `schema_ready()` của `shared/learning_repository.py`. Đổi cột cũ thì dùng `_upgrade_column` trong `migrate_learning.py`.
- Đã thử bằng app nháp Streamlit 1.57: thêm `\` trước dấu câu thì nhãn radio hiện đúng nguyên văn; cookie đặt bằng `st.html(..., unsafe_allow_javascript=True)` đọc lại được sau F5; tùy chọn `server.showEmailPrompt` có tồn tại.
- Khi gọi riêng test MySQL, đặt `PYTHONPATH=tests`, vì `tests` không phải package.
- `transaction()` rollback khi có exception. Muốn ghi số lần nhập sai thì phải trả về bình thường.
- `patch("learning_repository.time.time")` đổi giờ cho cả tiến trình; test có sẵn dựa vào điều này.
- XAMPP mặc định không bật chế độ strict, nên MySQL cắt dữ liệu dài mà không báo lỗi.
- Hệ thống đang chạy thật (nếu có) phải chạy `python database/migrate_learning.py` sau khi cập nhật code. Nhắc người dùng sao lưu trước; không tự chạy.

## Cách làm việc với người dùng

- Trả lời tiếng Việt, thân mật, ngắn gọn.
- **Không bật cửa sổ app hay chụp màn hình khi họ đang dùng máy.** Cần xem desktop thì hỏi trước. Bộ test có 2 test Tk hiện cửa sổ trong chốc lát.
- Kiểm tra web bằng trình duyệt trong app, dùng cổng riêng, xong thì tắt.
- Hỏi trước khi commit lần đầu, push, xóa file không phải mình tạo, hoặc đụng database thật.

## Chưa từng kiểm tra

AI với model thật, nhiều người thi cùng lúc, hộp thoại chọn file Excel, trình đọc màn hình, trình duyệt khác.

## Nhật ký

- 2026-12-28: kiểm thử xong, viết kế hoạch và bản bàn giao.
- 2026-12-28: làm xong Task 0–22. Lỗi 26 đã tái hiện rồi sửa. Đã xem web ở 375–1536px và các màn chính của desktop ở 1040x680.
- 2026-12-28: gộp `main` của nhóm, viết lại flashcard, dọn rác AI.
- 2026-12-28: thêm sửa tên môn và xem lịch sử tự luyện của học sinh trên desktop.
