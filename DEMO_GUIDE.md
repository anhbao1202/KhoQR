# Kịch bản demo Đồ án cơ sở 2 KhoQR

## Chuẩn bị

1. Chạy `setup_windows.bat` → `create_admin.bat` → `start_server.bat` → `start_desktop.bat`.
2. Mở Mobile Web trên máy tính để xác nhận login và nhập mã thủ công. Khi demo iPhone thật, dùng HTTPS đáng tin cậy.
3. Trong Desktop tạo: danh mục `Thiết bị điện tử`, ĐVT `Cái`, sản phẩm `SP001` – `Bàn phím Logitech K120`; vị trí `Khu A/Kệ A01/Ô 01` và `Khu B/Kệ B01/Ô 01`.
4. Tạo kiện `K001` cho `SP001` và tải `SP001.png`, `K001.png` hoặc PDF nhãn A4. Có thể dùng ảnh QR được in sẵn từ tiệm in.

## Trình tự thuyết trình (khoảng 10 phút)

1. **Login + Dashboard:** Admin đăng nhập, giới thiệu các thẻ số liệu, biểu đồ, cảnh báo.
2. **Sản phẩm và QR:** Tạo sản phẩm, tạo kiện và tải PNG/PDF; giải thích 2 cấp QR.
3. **Nhập kho:** Tạo phiếu 20 cái cho kiện K001 và 10 cái hàng rời ở Khu A; tổng tồn `SP001 = 30`, kiện `K001 = 20`.
4. **Web điện thoại:** Quét `KHOQR:K:K001`, hiển thị 20 chiếc ở Khu A. Nếu camera chưa sẵn sàng, nhập chuỗi QR để kiểm chứng luồng API.
5. **Xuất kho:** Trên Mobile xuất 5 chiếc từ kiện K001; Desktop F5/refresh nhìn thấy tổng 25, kiện 15.
6. **Điều chuyển:** Chuyển 10 chiếc hàng rời từ Khu A sang Khu B; tổng vẫn 25.
7. **Kiểm kê:** Mở phiếu ở Khu B, ghi thực tế 9 (máy ghi 10), Admin phê duyệt → tổng 24.
8. **Báo cáo:** Xuất Excel tồn kho, PDF biến động; cho thấy các cột mã SP, vị trí, số lượng.
9. **Phân quyền:** Đăng nhập nhân viên, minh họa không được chỉnh sửa sản phẩm hoặc duyệt kiểm kê.
10. **Sao lưu:** Admin tạo file `.db` backup qua SQLite backup API.

## Câu hỏi giảng viên có thể hỏi

**Vì sao SQLite local nhưng điện thoại vẫn xem được?** FastAPI trên laptop làm cầu nối; điện thoại gọi HTTP API, backend đọc/ghi SQLite; điện thoại không truy cập `.db` trực tiếp.

**Vì sao QR không lưu giá/tồn?** Dữ liệu đổi liên tục; QR chỉ giữ định danh, API trả dữ liệu mới nhất sau khi quét.

**Vì sao không cần máy in?** QR sinh thành PNG hoặc PDF A4 có thể mang đến tiệm in dán lên hàng.

**Làm sao chống xuất âm?** API dùng transaction và điều kiện `quantity + delta >= 0` trên lệnh update; nếu sai thì rollback.

**Tại sao iPhone không quét camera được khi truy cập IP LAN HTTP?** Trình duyệt chỉ cho camera trong ngữ cảnh an toàn, thông thường phải có HTTPS; dùng tunnel HTTPS hoặc TLS nội bộ có chứng chỉ được tin cậy.

**SQLite hạn chế gì?** Cho nhiều lượt đọc đồng thời, nhưng chỉ một tiến trình ghi tại thời điểm, phù hợp quy mô học tập/kho nhỏ hơn là hệ thống phân tán khối lượng lớn.
