# Lộ trình nâng cấp THCS–THPT

Người dùng xác nhận lớp 6–12, ba vai trò học sinh/giáo viên/quản trị và chọn OpenAI ngày 2026-10-31. Sau đó xác nhận lại: học viên trên web, quản trị local. Phần giáo viên/quản trị đã chuyển sang Tkinter local; web quản trị cũ ngừng phục vụ đăng nhập/thao tác. Trạng thái dưới đây mô tả mã và kiểm thử cục bộ, chưa phải triển khai tại trường thật.

## 1. Giáo viên, lớp học và giao bài — đã triển khai chức năng trên app local

- Ứng dụng quản trị/giáo viên Tkinter local có đăng nhập riêng, tài khoản giáo viên do quản trị tạo/khóa, năm học, lớp 6–12, xếp lớp và phân công theo lớp/môn. Mỗi thao tác kiểm tra lại tài khoản và quyền hiện tại.
- Nhập danh sách học sinh Excel có mẫu, xem trước, lỗi từng dòng và ghi toàn bộ trong một giao dịch. Mật khẩu không hiện trong bản xem trước; học sinh đã tồn tại giữ mật khẩu cũ.
- Giao bài cho các lớp được phân công: lịch mở/đóng, thời lượng, số lượt, điểm tốt nhất hoặc mới nhất, công bố ngay hoặc sau đóng đề, bật/tắt AI.
- Học sinh nhận bài theo lớp, lưu câu trả lời và vị trí đang làm trong MySQL, tải lại trang để tiếp tục với cùng thứ tự đáp án/deadline. Worker tự nộp bài hết giờ. Giáo viên xem chưa làm/đang làm/đã nộp và xuất CSV theo quyền.
- Một trường trên một database; một lớp cho mỗi học sinh/năm học, giữ lịch sử năm cũ. Chuyển lớp giữa năm giữ điểm cũ trong báo cáo lớp cũ. Chưa có tự động lên lớp.

Lượt cổng web trước đây đã kiểm tra luồng trình duyệt giao bài/làm/khôi phục/nộp/xem điểm bằng tài khoản minh họa; đó là bằng chứng lịch sử trước khi sửa kiến trúc. Lượt hiện tại kiểm tra dịch vụ app local giao bài → học viên web lưu/nộp → app local xem báo cáo trên MySQL riêng, cùng ảnh native Windows của các màn quản trị. Bộ 64 kiểm thử đạt gồm 20 ca MySQL; sau điểm sửa bàn phím cuối cùng, 9 ca desktop liên quan được chạy lại và đạt. Quyền chéo, thu hồi phân công, nộp trùng, ghi đồng thời, deadline, giới hạn lượt, khóa công bố, CRUD bảo toàn lịch sử và Excel rollback được kiểm tra. Migration ứng dụng thật vẫn chưa chạy.

## 2. Ngân hàng theo chương trình — đã triển khai chức năng

Môn → khối → chương → chủ đề → mức độ; câu có lời giải, nguồn, người soạn, nháp/đã duyệt và phiên bản. Giáo viên thao tác theo môn/khối được phân công. Chỉ câu đã duyệt được đưa vào đề; đề và kết quả giữ snapshot khi sửa ngân hàng.

Ngân hàng cũ không tự gán khối/chương. Có luồng sao chép câu cũ vào chủ đề do giáo viên chọn, bổ sung lời giải rồi duyệt. Việc phân loại toàn bộ học liệu và kiểm tra chuyên môn thực tế vẫn cần nhà trường thực hiện.

## 3. AI giải thích — đã tích hợp OpenAI, chờ cấu hình và đánh giá thật

- Responses API dùng câu hỏi và thứ tự lựa chọn của bài đã lưu, đáp án, lời giải/nguồn được duyệt, khối/chủ đề và câu hỏi thêm. Không tự thêm tên hoặc mã tài khoản vào prompt.
- Kiểm tra đang làm không mở AI; luyện chủ đề cho gợi ý. Giải thích sau nộp tuân thủ thời điểm công bố và quyền bật AI của giáo viên, cả khi đọc cache.
- Có cache riêng theo chủ sở hữu, hạn mức ngày theo học sinh/toàn trường và token, xử lý lỗi/khôi phục lượt treo, phản ánh lời giải và màn tổng hợp sử dụng cho quản trị.
- Mặc định tắt. Cần `OPENAI_API_KEY`, `OPENAI_MODEL`, `AI_TUTOR_ENABLED=1`. Khóa chỉ cấu hình trên máy chủ, không gửi trong chat hay đưa vào repository.

**Chưa hoàn tất chặng AI:** kiểm thử hiện dùng transport giả lập; chưa gọi model thật hoặc đánh giá độ đúng/sư phạm. Chọn môn thí điểm và dùng `tracnghiem_python_project/AI_EVALUATION.md` để đánh giá trước khi mở cho học sinh. Chưa cam kết chất lượng đồng đều mọi môn/khối hoặc chi phí tiền cụ thể.

## 4. Ôn tập cá nhân và báo cáo — đã triển khai chức năng cơ bản

Sổ câu sai/bỏ trống, lưu để ôn, “Em chưa hiểu”, đánh dấu đã hiểu; luyện ngắn tối đa 5 câu theo chủ đề từ ngân hàng đã duyệt. Tiến bộ thể hiện số lượt trả lời đúng/tổng lượt trong bài đã công bố, gồm cả luyện lại; không phải chứng nhận thành thạo. Giáo viên xem câu lớp đang vướng và phản ánh AI theo bài được phép quản lý.

## Trước khi dùng ở trường thật

1. Sao lưu database thật, cấu hình môi trường, chạy migration bổ sung và kiểm tra dữ liệu/quyền bằng tài khoản của trường. Không nhập lại seed vào database đã có.
2. Cấu hình vận hành, giám sát/khởi động lại web và worker, HTTPS/proxy, sao lưu/khôi phục và tải đồng thời theo quy mô dự kiến; launcher hiện phục vụ localhost.
3. Nhà trường duyệt học liệu, chọn môn thí điểm, đánh giá model thật và xác lập cách xử lý phản ánh/lưu trữ dữ liệu trước khi bật AI.

Mở rộng sau: báo cáo tổng hợp toàn trường, nhật ký chỉnh sửa đề/đáp án/điểm, quy trình duyệt nhiều bước, nhiều trường. Phụ huynh, học phí, camera và tự động ra đề bằng AI chưa thuộc phần đã triển khai.
