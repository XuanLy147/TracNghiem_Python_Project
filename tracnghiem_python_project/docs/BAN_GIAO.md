# Bản bàn giao: sửa lỗi hệ thống trắc nghiệm

Cập nhật: 2026-12-28. **Đọc file này trước**, rồi mở [KE_HOACH_SUA_LOI.md](KE_HOACH_SUA_LOI.md).

## Đang ở đâu

- Đã xong: kiểm thử toàn dự án, báo cáo 25 mục, kế hoạch 23 Task (0–22).
- **Chưa sửa dòng code nào.** Lượt lập kế hoạch chỉ thêm hai file trong `docs/`.
- Việc kế tiếp: **Task 0**, bắt đầu bằng hỏi người dùng có đồng ý commit mốc hiện tại không. Sau đó làm Task 1.
- Người dùng yêu cầu lập kế hoạch và bàn giao rồi sẽ compact. Họ **chưa** ra lệnh sửa code hay commit.

## Tiến độ

| Giai đoạn | Task | Trạng thái |
|---|---|---|
| 0. Giữ an toàn | 0 | Chưa làm |
| 1. Điểm và nội dung đề | 1–5 | Chưa làm |
| 2. Vận hành an toàn | 6–11 | Chưa làm |
| 3. Dữ liệu và quản trị | 12–17 | Chưa làm |
| 4. Trải nghiệm học sinh | 18–22 | Chưa làm |

Xong Task nào thì đánh dấu trong kế hoạch, cập nhật bảng này và thêm một dòng vào Nhật ký.

## Tình trạng kho mã

- Nhánh `main`, commit cuối `d0b6a16` ngày 2026-06-07. Remote là GitHub của người dùng; **không push khi chưa được yêu cầu**.
- Trước khi thêm `docs/`: 12 file đã sửa và 48 mục chưa theo dõi, đều là công sức chưa commit của người dùng. **Không dùng `git reset`, `git checkout --`, `git clean` hay `git stash`.**
- Thư mục code là `tracnghiem_python_project/`; `PRODUCT.md`, `ROADMAP.md`, `DESIGN.md` nằm ở thư mục cha.

## Bản đồ code

| Phần | File |
|---|---|
| Bài giao, lượt làm, công bố điểm, ôn tập, worker | `shared/learning_repository.py` |
| Đăng nhập học sinh, tự luyện, lịch sử | `shared/repository.py` |
| Tài khoản, lớp, phân công, phân quyền | `shared/school.py` |
| Màn thi, bài được giao, ôn tập | `web_app/learning_ui.py` |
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

Mốc trước khi sửa: 70 test, gồm 50 test thường và 20 test MySQL, đều đạt. Làm xong thì tắt MariaDB do mình bật, và chỉ tắt đúng tiến trình đó.

## Điều cần biết

- **Các quyết định QĐ1–QĐ7 trong kế hoạch do tôi chọn mặc định, người dùng chưa duyệt.** Đáng hỏi nhất: QĐ1 (chỉ mở đáp án khi hết lượt) và QĐ3 (khóa 2 phút sau 10 lần sai).
- Lỗi 26 (câu cũ được sao chép làm đề vẫn hiện trong tự luyện) **mới đọc code, chưa tái hiện**. Task 2 có bước xác nhận.
- Đã thử bằng app nháp Streamlit 1.57: thêm `\` trước dấu câu thì nhãn radio hiện đúng nguyên văn; cookie đặt bằng `st.html(..., unsafe_allow_javascript=True)` đọc lại được sau F5; tùy chọn `server.showEmailPrompt` có tồn tại.
- Khi gọi riêng test MySQL, đặt `PYTHONPATH=tests`, vì `tests` không phải package.
- `transaction()` rollback khi có exception. Muốn ghi số lần nhập sai thì phải trả về bình thường.
- `patch("learning_repository.time.time")` đổi giờ cho cả tiến trình; test có sẵn dựa vào điều này.
- XAMPP mặc định không bật chế độ strict, nên MySQL cắt dữ liệu dài mà không báo lỗi.
- Hệ thống đang chạy thật (nếu có) phải chạy `python database/migrate_learning.py` sau Task 8, 12, 17 và 20. Nhắc người dùng sao lưu trước; không tự chạy.

## Cách làm việc với người dùng

- Trả lời tiếng Việt, thân mật, ngắn gọn.
- **Không bật cửa sổ app hay chụp màn hình khi họ đang dùng máy.** Lần trước cửa sổ kiểm thử đã hiện lên lúc họ chơi game. Cần xem desktop thì hỏi trước. Bộ test có 2 test Tk hiện cửa sổ trong chốc lát.
- Kiểm tra web bằng trình duyệt trong app, dùng cổng riêng, xong thì tắt.
- Hỏi trước khi commit lần đầu, push, xóa file không phải mình tạo, hoặc đụng database thật.

## Chưa từng kiểm tra

AI với model thật, nhiều người thi cùng lúc, toàn bộ giao diện desktop bằng mắt, hộp thoại chọn file Excel, trình đọc màn hình, trình duyệt khác.

## Nhật ký

- 2026-12-28: kiểm thử xong, viết kế hoạch và bản bàn giao. Chưa sửa code.
