# Kịch bản demo Đồ án cơ sở 2 KhoQR

## Kho chính đã nạp dữ liệu mẫu

Chạy `start_all.bat` và dùng tài khoản quản trị ban đầu. Cửa sổ hiển thị **KHO CHÍNH**. Từ ngày 13/12/2026, kho chính trên máy phát triển đã có dữ liệu mẫu. Hàng mẫu có mã bắt đầu bằng DM, NET, PC hoặc PKG. Những giao dịch này được tính vào Dashboard, tồn và báo cáo. Không dùng các tổng đó làm số liệu kinh doanh thực tế. Tài khoản có tiền tố `mau_` được khóa, dùng để ghi nhận tác giả phiếu mẫu.

Lệnh `.venv\Scripts\python.exe import_samples.py` chỉ dành cho việc nạp lại trên một bản cài thử khác đã có Admin và kho DEMO. Trình nạp tạo bản sao trong `storage/backups`, giữ nguyên dữ liệu cũ và kiểm tra nhật ký để không nhập trùng. Nếu mã hàng hoặc vị trí xung đột, giao dịch sẽ được hoàn tác. Thư mục `data` chứa thông tin riêng, không chia sẻ kèm mã nguồn.

## Trợ lý KhoQR

Sau khi đăng nhập, bấm **Trợ lý kho** ở thanh trên cùng hoặc biểu tượng hội thoại màu cam trên điện thoại. Khung chat dùng chung máy chủ với kho đang mở, không yêu cầu khóa API.

- Hỏi **DM002 ở đâu?** rồi đối chiếu tổng số lượng và từng vị trí với trang Tồn kho.
- Thử **DK001** để tra kiện, hoặc **SSD** để tìm theo tên.
- Hỏi **Sắp hết hàng** để xem tồn thực tế so với mức tối thiểu.
- Hỏi **Nhập xuất tháng này** để phân biệt số phiếu với số lượt trên biểu đồ. Thử **DM002 tháng trước xuất bao nhiêu?** để lọc theo mã.
- Hỏi **Top xuất kho** để xem tối đa năm mã xuất nhiều nhất theo số lượng. Đơn vị từng mã được ghi kèm.

Bot dùng quy tắc nhận dạng mã và so khớp văn bản tiếng Việt bằng TF-IDF, độ tương đồng cosine. Câu trả lời lấy từ truy vấn có sẵn cho dữ liệu tồn kho và biến động mà nhân viên được phép xem. Bot không viết SQL từ câu hỏi, không thay đổi tồn kho và không lưu hội thoại vào CSDL. Trợ lý gửi lại tối đa 3 lượt gần nhất trong phiên cho máy chủ KhoQR. Qwen 2.5 1.5B chạy cục bộ cho hội thoại tự do. Kiểm tra các gợi ý của AI trước khi áp dụng. Gõ “Phân tích nhập xuất tháng này” để so sánh cùng kỳ hoặc “Phân tích tồn kho” để xem thiếu hụt so với ngưỡng. Các phép tính này do backend thực hiện.

## Dùng ngay kho mẫu riêng

Chạy `start_demo.bat` sau khi đã cài môi trường. Mở `data/demo/tai_khoan.txt` để xem mật khẩu ngẫu nhiên của từng tài khoản. Giữ riêng tệp này, không đưa vào bản nộp. Khi chia sẻ mã nguồn hãy bỏ cả thư mục `data/demo/`. Trên máy mới, trình chạy sẽ tự tạo kho mẫu và mật khẩu mới.

Kho mẫu lưu ở `data/demo/khoqr.db`. Mở lại sẽ giữ các thay đổi. Cửa sổ Desktop có chữ DEMO. Trong lúc Desktop mở, có thể thử Mobile Web tại `http://127.0.0.1:8010` trên cùng máy. Máy chủ demo chỉ lắng nghe trên máy cục bộ và dừng khi đóng Desktop.

| Tên đăng nhập | Quyền ban đầu |
|---|---|
| admin | Quản trị kho, tài khoản, duyệt kiểm kê và sao lưu |
| thukho | Nhập, xuất, điều chuyển, kiểm kê, xuất báo cáo |
| nhapkho | Nhập kho |
| kiemke | Kiểm kê, không được duyệt |
| tracuu | Tra cứu, xem lịch sử và in QR như các nhân viên khác |

1. Đăng nhập Desktop bằng `admin`. Xem 6 tháng trên Dashboard, 4 sản phẩm dưới ngưỡng và phiếu kiểm kê đang mở.
2. Đăng nhập web bằng `tracuu`. Nhập `KHOQR:P:DM002` hoặc `KHOQR:K:DK001`. Có thể xem tồn nhưng không lập phiếu.
3. Trên Desktop, vào **Tài khoản → tracuu → Phân quyền**, chọn **Nhập kho** và lưu. Đăng nhập lại trên web để cập nhật menu. Tra cứu lại, kiểm tra chỉ có lựa chọn nhập. Bỏ quyền sau khi trình diễn. Máy chủ kiểm tra quyền ở từng yêu cầu, kể cả với phiên đăng nhập cũ.
4. Trong kho chính, khởi động lại FastAPI và Desktop để dùng tính năng mới. FastAPI tự tạo bảng `staff_access`. Tài khoản nhân viên tạo mới mặc định chỉ được tra cứu, xem lịch sử và in QR. Nhân viên từ phiên bản cũ chưa có bản ghi quyền sẽ giữ năm quyền nghiệp vụ cũ cho đến khi Admin lưu lựa chọn.

## Chuẩn bị thủ công cho kịch bản SP001 trên kho thử nghiệm trống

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

## Sơ đồ và chuyển động

Trên Desktop, chọn **Sơ đồ kho** để xem các ô theo khu và kệ. Tìm DM002 hoặc hỏi trợ lý “DM002 ở đâu?” rồi chọn **Xem trên sơ đồ kho**. Các ô màu cam là vị trí đang chọn hoặc khớp tìm kiếm. Chọn từng ô để xem hàng hiện có. Khoảng cách trên hình chỉ mang tính minh họa. Sau khi điều chuyển thành công, sơ đồ nối vị trí nguồn và đích.

Mobile Web dùng GSAP và Flip 3.13.0 lưu tại mobile_web/static/vendor. Bật giảm chuyển động của hệ điều hành để bỏ qua các hiệu ứng. Desktop cũng hỗ trợ biến môi trường KHOQR_REDUCED_MOTION=1.
