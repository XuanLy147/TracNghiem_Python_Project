# Hệ thống trắc nghiệm — web học viên, quản trị local

Kiến trúc đã được người dùng xác nhận lại ngày 2026-10-31:

| Đối tượng | Ứng dụng | Điểm vào |
| --- | --- | --- |
| Học viên lớp 6–12 | Web Streamlit | `web_app/app.py` |
| Quản trị / giáo viên | Desktop Tkinter chạy local | `admin_app/main.py` |
| Nghiệp vụ và dữ liệu | Python dùng chung, MySQL/MariaDB | `shared/` |

Ứng dụng desktop truy cập MySQL trực tiếp qua dịch vụ dùng chung, không cần mở cổng quản trị web. Web học viên giữ các màn A/C/B/chi tiết kết quả đã chọn. URL quản trị web cũ `/Nha_Truong` chỉ thông báo dùng app local, không còn biểu mẫu đăng nhập hoặc thao tác quản trị.

## Cài đặt và cấu hình

Từ thư mục `tracnghiem_python_project`:

```powershell
python -m pip install -r requirements.txt
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3306'
$env:DB_NAME = 'tracnghiem_python'
$env:DB_USER = 'root'
$env:DB_PASSWORD = ''
```

Đặt cùng cấu hình database cho cả tiến trình desktop và web. MySQL phải đang chạy; local không có nghĩa là dùng được khi database tắt. `.env.example` là mẫu, ứng dụng không tự nạp `.env`. Khi dùng ở các máy khác nhau, cấu hình địa chỉ MySQL phù hợp; web phục vụ học viên vẫn cần máy chủ chạy riêng.

- Database mới: nhập **một trong hai** file rồi chạy migration bên dưới: `database/tracnghiem_python2.sql` (120 câu, 2 môn) hoặc `database/data_1000_questions_test.sql` (999 câu, 9 môn).
- Database đã có: sao lưu rồi chỉ chạy migration, không nhập lại seed.
- **Bắt buộc chạy migration sau mỗi lần cập nhật code**; thiếu bảng mới thì cả web và desktop đều không đăng nhập được.
- Quản trị mẫu là `admin` / `123456`; ứng dụng bắt đổi mật khẩu ngay lần đăng nhập đầu.

```powershell
python database/migrate_learning.py
```

Migration bổ sung gọi các bước web/nhà trường/học tập, không tạo tài khoản đặc quyền hoặc dữ liệu minh họa, có thể chạy lại. Các migration chưa được áp dụng vào database ứng dụng thật trong các lượt phát triển; thử nghiệm dùng database riêng.

## Chạy quản trị local

```powershell
python admin_app/main.py
# Hoặc cập nhật schema trước khi mở:
python admin_app/main.py --migrate
```

Chọn vai trò Quản trị hoặc Giáo viên. Quản trị dùng tài khoản bảng `admins` hiện có; giáo viên do quản trị tạo. Không có đăng ký công khai cho hai vai trò này. Mật khẩu dùng bcrypt, mật khẩu văn bản thuần cũ được nâng cấp khi đăng nhập đúng. Hash placeholder `hashed_hs...` trong seed không có mật khẩu dùng được.

App local có:

- Học sinh: tìm/thêm/sửa tài khoản, xem lịch sử tự luyện và từng bài làm của mỗi học sinh, giữ mật khẩu nếu để trống khi sửa; chỉ xóa tài khoản chưa có ghi danh/bài làm để bảo toàn lịch sử. Đặt mật khẩu mới cũng mở khóa đăng nhập và kết thúc mọi phiên web của học sinh đó.
- Tài khoản: mọi người tự đổi mật khẩu; quản trị đặt lại mật khẩu giáo viên. Sai mật khẩu nhiều lần thì tài khoản tạm khóa vài phút.
- Năm học, lớp 6–12, danh sách lớp, xếp học sinh và phân công lớp/môn; tạo/khóa/mở khóa giáo viên. Chuyển lớp trong cùng năm học giữ điểm cũ trong báo cáo của lớp cũ; chỉ gỡ khỏi lớp được khi chưa có bài làm. Lớp, môn, chủ đề chỉ xóa được khi chưa dùng.
- Excel học sinh: mẫu `username`, `full_name`, `password`, xem trước từng dòng, ẩn mật khẩu, kiểm tra lại và ghi nguyên giao dịch. Tài khoản hiện có giữ mật khẩu; tên phải khớp. Tối đa100 dòng, file5MB, không dùng công thức.
- Ngân hàng môn/khối/chương/chủ đề: thêm/sửa tên/xóa môn; soạn/sửa/duyệt và phiên bản; chỉ câu đã duyệt được giao. Sao chép câu cũ phải chọn rõ chủ đề và bổ sung lời giải, không tự đoán khối.
- Ngân hàng tự luyện cũ: thêm/sửa và nhập Excel qua **Ngân hàng câu hỏi → Câu hỏi tự luyện / Excel**. Mẫu cũ gồm `subject_id`, `difficulty_level`, `question_content`, `option_a` đến `option_d`, `correct_option`. Tối đa100 câu/lần, ghi toàn bộ hoặc rollback; nhập vào ngân hàng cũ, chưa tự phân loại chương/khối.
- Giao bài: lớp cùng năm/khối, câu đã duyệt từ một hoặc nhiều chủ đề và mức độ của cùng môn/khối, lịch mở/đóng theo giờ Việt Nam, 1–180 phút, 1–10 lượt, điểm cao nhất/mới nhất, công bố ngay/sau đóng đề, quyền AI. Công bố ngay vẫn chờ học sinh dùng hết lượt mới mở đáp án. Có thể gia hạn, đóng sớm (nộp luôn bài đang làm) và hủy bài chưa ai làm.
- Báo cáo: chưa làm/đang làm/đã nộp, xem snapshot bài đã nộp, xuất CSV, học sinh chưa hiểu, phản ánh AI và usage theo ngày UTC.

Giáo viên chỉ thấy Lớp học/Ngân hàng/Bài đã giao, thao tác theo phân công môn/khối/lớp hiện tại. Backend kiểm tra lại quyền ở mỗi thao tác, gồm xuất báo cáo; khóa hoặc thu hồi phân công có hiệu lực khi thao tác tiếp. DB chạy trên luồng nền để cửa sổ tiếp tục phản hồi; chặn gửi trùng khi đang xử lý. Form dài cuộn được, Save/Cancel luôn hiện, hỗ trợ Tab và Ctrl+Enter.

Mỗi database phục vụ một trường; một học sinh thuộc tối đa một lớp/năm học. Ghi danh năm mới giữ năm cũ. Chưa có tự động lên lớp. CLI `manage_school.py` vẫn dùng được; mật khẩu nhập bằng lời nhắc ẩn.

## Chạy web học viên và worker

Trong terminal riêng, đặt cùng `DB_*` rồi chạy:

```powershell
$env:EXAM_DURATION_MINUTES = '45'
python run_student_web.py
# Với database chưa migration, có thể dùng:
python run_student_web.py --migrate
```

Mở [web học viên](http://localhost:8501). Launcher chạy Streamlit và worker tự nộp khi hết giờ, mặc định chỉ lắng nghe localhost. `run_school_web.py` là tên lệnh tương thích cũ và cũng chỉ chạy web học viên. Nếu chạy Streamlit riêng, phải chạy thêm `python web_app/deadline_worker.py`; `--once` xử lý một lượt deadline.

Đăng ký/đăng nhập học viên, tự luyện, Bài được giao, Ôn tập và lịch sử giữ nguyên. Bài mới lưu câu trả lời/vị trí/deadline trong MySQL; tải lại trang vẫn giữ đăng nhập (tối đa 4 giờ, đăng xuất hoặc đổi mật khẩu thì hết hiệu lực) và tiếp tục bài đã lưu. Bài tự luyện khôi phục giữ đúng trang kết quả sau khi nộp. Worker xử lý hết giờ độc lập trình duyệt; đáp án muộn bị từ chối. Bài cũ trong session trước migration có đường hoàn thành cũ.

Bài theo lớp tuân thủ lớp/lịch/lượt thi; trước giờ công bố không lộ điểm/đáp án/lời giải. Câu và thứ tự lựa chọn giữ snapshot độc lập với sửa ngân hàng. Trang chủ báo bài được giao và bài đang làm dở; phần thống kê và Lịch sử chỉ tính tự luyện, bài theo lớp có kết quả riêng ở Bài được giao. Câu của bài đang mở không xuất hiện trong tự luyện. Ôn tập có flashcard lật thẻ, câu sai/bỏ trống, đánh dấu chưa hiểu/đã hiểu, luyện chủ đề từ câu đã duyệt và thống kê lượt trả lời (gồm luyện lại, không phải mức độ thành thạo).

## OpenAI

AI tiếp tục chạy ở **máy chủ web học viên**, mặc định tắt. App local chỉ đọc usage và phản ánh từ MySQL, không cấu hình hoặc giữ khóa OpenAI trong giao diện.

Cấu hình trên máy chủ web: `OPENAI_API_KEY` bằng cơ chế bí mật của môi trường, `OPENAI_MODEL` là model tương thích Responses có quyền sử dụng, `AI_TUTOR_ENABLED=1`. Không gửi khóa qua chat hoặc commit vào repository. Giáo viên còn phải bật AI theo đề; giải thích tuân thủ công bố. Kiểm tra đang làm không mở AI, luyện chủ đề chỉ gợi ý.

Giữ cache theo chủ sở hữu, hạn mức yêu cầu/token và phản ánh. Prompt không tự thêm tên/mã học sinh; nội dung tự nhập vẫn được gửi tới OpenAI như giao diện thông báo. `store=False` không đồng nghĩa mọi hình thức lưu giữ đều bằng không: xem [tài liệu Responses](https://developers.openai.com/api/docs/guides/conversation-state).

**Chưa gọi model thật hoặc đánh giá chất lượng lời giải.** Transport trong kiểm thử được giả lập. Cần chọn môn thí điểm và thực hiện [AI_EVALUATION.md](AI_EVALUATION.md) trước khi mở cho học sinh. Các giới hạn token/yêu cầu không phải hạn mức hóa đơn tiền.

## Mã nguồn và kiểm tra

- `shared/repository.py`, `learning_repository.py`, `exam_engine.py`, `ai_tutor.py`: nghiệp vụ chung, không phụ thuộc Streamlit. Các module cùng tên cũ ở `web_app` là import tương thích.
- `admin_app/services.py`, `ui/desktop.py`, `ui/widgets.py`: dịch vụ local và cửa sổ Tkinter; `admin_app/main.py` là entrypoint.
- `web_app/school_ui.py` chỉ còn bố cục học viên; trang quản trị cũ là thông báo chuyển sang local.

```powershell
python -B -X utf8 -m unittest discover -s tests -v
$env:RUN_MYSQL_TESTS = '1'
python -B -X utf8 -m unittest discover -s tests -v
```

MySQL tests tạo/xóa đúng database `tracnghiem_test_<token>` riêng; cần tài khoản kiểm thử có quyền tạo/xóa database. Bộ kiểm thử gồm xác thực/phân quyền, local giao bài → web nộp → local báo cáo, CRUD bảo toàn lịch sử, Excel rollback, snapshot/công bố/deadline, AI giả lập và hồi quy web. Tk tests chạy subprocess riêng để giữ Tcl trên đúng luồng, không dùng chung interpreter với Streamlit.

Chưa có triển khai production hoặc migration dữ liệu ứng dụng thật. Cấu hình vận hành, sao lưu/khôi phục, HTTPS và kiểm tra tải theo quy mô trường là phần triển khai sau.
