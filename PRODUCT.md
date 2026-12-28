# Hệ thống trắc nghiệm

<!-- impeccable:product-schema 1 -->

## Platform

web

Giá trị này mô tả ứng dụng học viên. Quản trị và giáo viên sử dụng ứng dụng desktop Python/Tkinter chạy local; không có ứng dụng iOS/Android.

## Users

- Học viên THCS–THPT, lớp6–12: đăng ký/đăng nhập, tự luyện hoặc làm bài được giao, xem kết quả/lịch sử, ôn tập và hỏi AI khi được phép.
- Quản trị: tài khoản, năm học/lớp, phân công, ngân hàng câu hỏi, giao bài và báo cáo trên Tkinter local.
- Giáo viên: cùng ứng dụng local, chỉ thao tác trong môn/khối/lớp được phân công.
- Người dùng xác nhận lại kiến trúc ngày2026-10-31: **học viên trên web, quản trị local**. Yêu cầu sửa này thay thế phần cổng web quản trị đã xây ở lượt nâng cấp trước; giáo viên chuyển theo sang app local để giữ chức năng giao bài và phân quyền. Chưa xác định trường/quy mô triển khai thật.

## Product Purpose

Hỗ trợ làm bài trắc nghiệm và học từ kết quả; quản lý học sinh/học liệu/giao bài tại trường. Web và app local dùng chung MySQL, không chia thành hai nguồn dữ liệu.

## Operating Context

- Web học viên Streamlit: `tracnghiem_python_project/web_app/app.py`; launcher `run_student_web.py` chạy web + worker deadline.
- Desktop quản trị/giáo viên: `tracnghiem_python_project/admin_app/main.py`; kết nối MySQL trực tiếp bằng dịch vụ Python dùng chung, không phụ thuộc Streamlit hoặc cổng HTTP quản trị.
- `shared/school.py`, `repository.py`, `learning_repository.py`, `exam_engine.py`, `ai_tutor.py` giữ nghiệp vụ. Các module tên cũ ở web là import tương thích.
- Database, schema và các snapshot hiện có được giữ; lượt chuyển nền tảng không đòi đổi schema. Migration mới trước đó chưa áp dụng vào database ứng dụng thật.
- AI OpenAI cấu hình tại máy chủ web, mặc định tắt. App local đọc usage/phản ánh trong MySQL; không giữ API key qua biểu mẫu.

## Capabilities and Constraints

- Giao diện học viên tiếng Việt; desktop/mobile quan trọng ngang nhau. Đăng nhập A chia đôi, trang chủ C điều hướng trái/banner xanh, thi B từng câu với Trước/Sau/bảng số câu/đếm ngược/tự nộp, lịch sử A chi tiết trang riêng là lựa chọn người dùng trước đó, được giữ khi đổi kiến trúc quản trị.
- Học viên tự luyện theo môn/độ khó/số câu, hoặc nhận bài theo lớp. Tiến độ, deadline và thứ tự đáp án lưu MySQL; tải lại trang vẫn giữ đăng nhập tối đa 4 giờ. Snapshot giữ bản đã làm, chống nộp trùng; worker nền nộp hết giờ.
- Local có quản lý học sinh (bcrypt, sửa giữ mật khẩu, không xóa lịch sử đã có), giáo viên/năm học/lớp6–12/xếp lớp/phân công. Excel học sinh có xem trước ẩn mật khẩu, kiểm tra dòng và giao dịch nguyên khối.
- Ngân hàng môn/khối/chương/chủ đề, lời giải/nguồn, nháp/duyệt/phiên bản. Câu đã giao giữ snapshot khi sửa ngân hàng. Câu cũ không tự đoán khối; sao chép cần chọn chủ đề và bổ sung lời giải. Local cũng có thêm/sửa/nhập Excel ngân hàng tự luyện cũ.
- Giao bài theo lớp từ nhiều chủ đề/mức độ cùng môn và khối: mở/đóng, gia hạn, đóng sớm, hủy khi chưa ai làm, 1–180 phút, 1–10 lượt, điểm cao nhất/mới nhất, công bố ngay/sau đóng, bật AI theo đề. Mỗi thao tác kiểm tra tài khoản/quyền hiện tại; giáo viên quản lý bài trong phạm vi còn được phân công. Có báo cáo, CSV, nhu cầu giải thích và phản ánh AI.
- Một trường/database, một lớp/học sinh/năm học, giữ ghi danh năm cũ. Chuyển lớp giữa năm giữ điểm cũ trong báo cáo lớp cũ. Chưa có tự động lên lớp.
- Ôn câu sai/bỏ trống, lưu/chưa hiểu/đã hiểu, luyện chủ đề tối đa5 câu từ ngân hàng đã duyệt. Tiến bộ đếm lượt trả lời gồm lặp lại, không diễn giải thành chứng nhận thành thạo.
- Người dùng chọn OpenAI. Bộ kết nối có cache riêng, hạn mức ngày/yêu cầu/token, lỗi/phục hồi lượt treo và phản ánh. Kiểm tra đang làm không mở AI; luyện chủ đề chỉ gợi ý; giải thích sau nộp còn chịu thời điểm công bố. Chưa có API key/model thật hoặc kiểm chứng chất lượng lời giải; chưa chọn môn thí điểm.
- Web quản trị `/Nha_Truong` cũ chỉ còn thông báo sử dụng desktop và quay về học viên. Không có đăng nhập hoặc form quản trị trên web.

## Evidence on Hand

- Mã nguồn và README hiện tại; ROADMAP phân biệt phần đã viết và việc còn lại.
- Kiểm thử cô lập trên MariaDB, native Windows screenshots và biên bản ở `.impeccable/review/desktop/verification.md`. Dữ liệu minh họa và database kiểm thử không phải dữ liệu trường thật.
- Các review/ảnh web quản trị ở `.impeccable/review/school/` là lịch sử trước yêu cầu chuyển sang local, không phải chứng cứ kiến trúc cuối cùng. Các gate lịch sử web giữ nguyên provenance, không suy ra đã duyệt comp mới.
- `Lộ trình code.txt` và tài liệu chức năng ban đầu là tài liệu MVP. Yêu cầu hiển thị toàn bộ câu hỏi đã được thay bằng từng câu theo xác nhận người dùng.

## Product Principles

- Tôn trọng ranh giới: học viên dùng web, quản trị/giáo viên dùng Tkinter local, nghiệp vụ/dữ liệu dùng chung.
- Giữ rõ quyền, snapshot và thời điểm công bố; giúp học viên hoàn thành bài và học lại từ kết quả.
- Dữ liệu mẫu, mã đã triển khai, kết quả kiểm thử và chất lượng AI thật phải được mô tả riêng, trung thực.
- Chưa suy ra production readiness, kết quả sử dụng thật hoặc chất lượng AI từ kiểm thử giả lập.
