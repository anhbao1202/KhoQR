# KhoQR Smart

## Mở bản demo

Chạy ở thư mục gốc chứa `backend` và `desktop`. Trên Windows, sau khi chạy `setup_windows.bat` và tạo quản trị viên lần đầu bằng `create_admin.bat`, mở `start_demo.bat`. Cửa sổ API cần tiếp tục chạy. Web dùng cổng 8011 trên máy này. Nếu mở Desktop quá sớm, chờ API khởi động rồi đăng nhập lại.

Trên Linux, dùng Python 3.11 trở lên trong môi trường ảo đã cài `requirements-desktop.txt` và `requirements-dev.txt`.

```bash
python seed_demo.py
KHOQR_DB_PATH=data/demo.db python -m uvicorn backend.main:app --port 8011
```

Trong terminal thứ hai có giao diện đồ họa, chạy

```bash
KHOQR_API_URL=http://127.0.0.1:8011 python -m desktop.main
```

- Lần nạp đầu sao chép tên, tài khoản và bản băm mật khẩu của một quản trị viên đang hoạt động từ `data/quanlykho.db`, ưu tiên `anhbao`. Hai cơ sở dữ liệu độc lập sau bước này. Đổi mật khẩu ở từng bản nếu cần. Phiên cũ cần đăng nhập lại.
- Bản demo gồm 120 SKU, 24 vị trí, 24 kiện, 12 nhân viên mẫu, 48 nhiệm vụ và khoảng 3.000 phiếu trong 181 ngày. Chạy lại giữ nguyên dữ liệu. Tệp SQLite và khóa cục bộ được loại khỏi Git. Không chia sẻ bản sao DB.
- Dùng **Desktop → Tài khoản → Sửa / Đổi mật khẩu** để đặt mật khẩu riêng cho `nv002` (quản lý), `nv004` (kho) hoặc `nv012` (kiểm kê). Không có mật khẩu mặc định cho nhân viên. Quyền được gán theo bốn vai trò cố định. Admin quản lý tài khoản, vai trò, sao lưu. Quản lý có thể sửa tên nhân viên qua web, điều phối việc, duyệt, xem báo cáo và nhật ký. Nhân viên kho lập phiếu, điều chuyển, kiểm kê. Nhân viên kiểm kê không lập phiếu hay điều chuyển. Hai nhóm nhân viên không xem giá, báo cáo tổng hợp hay việc người khác.
- Mở **Công việc**, giao việc cho nhân viên. Dùng một phiên đăng nhập khác để nhận việc và gửi kết quả kèm ảnh. Quản lý khác người nhận duyệt. Thông báo web được kiểm tra mỗi 30 giây khi tab đang mở. Xem thông báo trong Tổng quan. Mã QR vị trí có thể tải từ cuối trang này.
- Lệnh chạy thông thường dùng cơ sở dữ liệu chính. Trong Cloud cổng chính là 8010. Mặc định trên Windows là 8000. Dùng HTTPS nếu triển khai quét camera trên điện thoại. Không công khai máy chủ demo.

## Gemini

Đặt biến môi trường `GEMINI_API_KEY` riêng cho tiến trình backend qua trình quản lý bí mật, rồi khởi động lại máy chủ. Không đặt khóa trong JavaScript, mã nguồn hoặc tin nhắn. Tệp `.env.example` chỉ liệt kê biến, ứng dụng không tự nạp tệp này. Nếu cần, đặt `GEMINI_MODEL` thành model hỗ trợ JSON và ảnh mà dự án Google của bạn được dùng. Mặc định là `gemini-2.5-flash`.

Kiểm tra hạn mức miễn phí của model và dự án trước khi dùng. Chỉ dùng dự án không bật thanh toán nếu muốn tránh chi phí. Ứng dụng giới hạn 5 yêu cầu mỗi người và 12 yêu cầu tổng mỗi phút trên từng tiến trình. Đây không phải hạn mức tính phí của Google.

Trong **Trợ lý AI**, thử “SP001 ở đâu?” hoặc “Giao cho NV004 kiểm kê khu B trước 17 giờ ngày mai”. Quản lý có thể tải ảnh hóa đơn trên web, kiểm tra SKU, số lượng, vị trí và xác nhận trước khi ghi phiếu hàng rời. Giá đọc được chỉ để đối chiếu. Bản nháp chưa xác nhận không thay đổi tồn kho. Hỏi đáp được lưu trong SQLite theo tài khoản và vai trò. Xóa qua mục lịch sử trên web.

Khi gửi, Google nhận câu hỏi, ảnh đính kèm và số liệu theo quyền gồm tối đa 150 SKU, 100 công việc, dữ liệu nhóm và cảnh báo. Tên nhân viên được thay bằng mã trong câu hỏi và tiêu đề việc khi khớp tên hồ sơ. Nội dung tự nhập và ảnh vẫn có thể chứa dữ liệu riêng tư. Chỉ dùng dữ liệu mẫu đã kiểm tra. Ảnh minh chứng công việc và mật khẩu không nằm trong dữ liệu tổng hợp.

## Đọc số liệu

- Đề xuất nhập bằng lượng xuất 30 ngày chia 30, nhân 7, làm tròn lên, cộng tồn tối thiểu rồi trừ tồn thực tế. Giá trị âm được đưa về 0. Chưa có lượt xuất thì không dự báo ngày hết. Đây là ước tính thống kê.
- Cảnh báo theo quy tắc gồm tồn thấp, chênh kiểm kê mở, hạn việc, xuất từ 100 đơn vị một dòng, phiếu tương tự trong 2 phút, 5 lần đăng nhập sai trong 15 phút. Có thể đặt `KHOQR_SHIFT=8-18` theo UTC+7 cho ca ngày chung. Mặc định 0–24. Cần kiểm tra chứng từ trước khi kết luận.
- Khi chưa có khóa hoặc hết hạn mức, kho, phân quyền, dự báo, nhiệm vụ và xuất báo cáo vẫn hoạt động.

## Kiểm kê khi có giao dịch mới

Nếu tồn kho thay đổi sau lúc tạo phiếu, hệ thống chặn duyệt để tránh ghi đè giao dịch mới. Trong **Kiểm kê**, quản lý hoặc Admin mở phiếu cũ, chọn **Hủy phiếu** và xác nhận. Phiếu vẫn nằm trong lịch sử với trạng thái `CANCELLED`. Tạo lại phiếu ở cùng vị trí để lấy số tồn mới và đếm lại trước khi duyệt.
