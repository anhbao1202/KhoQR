# Trợ lý KhoQR

## Khởi động

Nếu máy chủ cũ đang chạy, dừng nó bằng Ctrl+C trong cửa sổ server trước khi chạy lại start_server.bat. Mở lại start_desktop.bat và tải lại trang KhoQR trên điện thoại. Giữ nguyên địa chỉ HTTPS đang dùng.

## Thử nhanh

- “Tk này lm dc j?” trả lời theo quyền phiên đăng nhập. “Danh sách nhân viên” chỉ dành cho quản trị viên.
- “Kho còn laptop nào không?” → “Con Acer ấy” → “Ai nhập nó vào?” tra lại lịch sử được phép xem. Tài khoản trên phiếu có thể khác người thực sự xếp hàng.
- Chọn một mã trong Sản phẩm, Tồn kho hoặc Mã QR và nhãn rồi hỏi “Lịch sử sản phẩm này”. Trên điện thoại có thể quét sản phẩm trước khi hỏi. “Mã này” ưu tiên mã đang chọn, “nó” dùng nội dung hội thoại gần đây. Hỏi bằng mã kiện để tránh gộp nhiều kiện cùng sản phẩm.
- “Sắp hết hàng” hiện danh sách và tối đa 5 thanh so sánh tồn với ngưỡng. Chọn Mới để xóa ngữ cảnh và lịch sử trong phiên. Đánh giá trên desktop chỉ nằm trong lịch sử phiên, không dùng để tự huấn luyện.
- “Dự báo PKG012” dùng tồn hiện tại nhân 30 chia lượng xuất 30 ngày gần nhất, làm tròn lên. Ước tính giả định nhu cầu đều và chưa bổ sung hàng. Khi thiếu dữ liệu, trợ lý sẽ báo rõ. Cần quyền báo cáo.
- “Hàng chậm luân chuyển” lọc mã đang có tồn và không phát sinh xuất 30 ngày, có thể gồm hàng mới. “Xuất đột biến” so sánh 24 giờ với 29 ngày trước. Cần quyền báo cáo.
- “Phân tích ABC” chỉ dành cho quản trị viên. Mã được xếp theo số lượng xuất nhân đơn giá hiện tại, phân nhóm dựa trên tỷ lệ tích lũy trước khi cộng từng mã. Đây không phải doanh thu thực tế.
- Sơ đồ kho trên desktop có lớp tần suất 30 ngày. Mỗi dòng nhập hoặc xuất được tính một lượt theo quyền. Màu đậm thể hiện nhiều lượt. Chọn ô để xem hàng. Khi xem lịch sử có điều chuyển, có thể phát lại lần chuyển gần nhất nếu có quyền. Đường nối là minh họa, không đo khoảng cách di chuyển.

## Cấu hình AI

KhoQR mặc định dùng truy vấn nội bộ và mô hình cục bộ nếu có. Có thể bật phân loại bổ sung bằng hai biến môi trường trên máy chủ GEMINI_API_KEY và KHOQR_GEMINI_MODEL với khóa mới và tên model Gemini tương thích generateContent. Không ghi khóa vào mã nguồn. Khởi động lại máy chủ sau khi cấu hình. Chỉ một số câu hỏi kho chưa phân loại được mới gửi các từ thuộc danh sách cho phép. Không gửi nguyên lịch sử, kết quả database hay ảnh. Phản hồi chỉ có thể chọn một ý định do hệ thống định sẵn và phải qua kiểm tra quyền. Khi lỗi mạng, thiếu cấu hình hoặc không nhận ra kết quả, trợ lý giữ câu trả lời trợ giúp nội bộ.

## Kiểm thử

Chạy từ thư mục gốc bằng PowerShell

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
```

Các bài kiểm thử dùng SQLite tạm và tài khoản thử. Kiểm thử dịch vụ Gemini sử dụng phản hồi giả lập. Kiểm tra giao diện điện thoại thực tế và việc cấp quyền camera trên thiết bị cần được phân biệt với thử nghiệm Chrome mô phỏng.
