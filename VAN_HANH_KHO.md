# Vận hành KhoQR

Đóng desktop, dừng FastAPI cũ bằng Ctrl+C trong cửa sổ máy chủ, rồi mở PowerShell tại thư mục dự án và chạy `.\start_all.bat`. Đăng nhập lại. Desktop có mục **Vận hành kho** trong nhóm Vận hành kho. Trên điện thoại mở menu tài khoản và chọn **Vận hành kho**. Nếu đã mở trang trước đó, tải lại trang.

## Trình diễn với kho thử

Chỉ sử dụng dữ liệu thử ở môi trường riêng. Nhân viên cần quyền nhập để nhận đơn mua và quyền xuất để nhận đơn bán. Admin có thể đặt lại mật khẩu nhân viên trong Tài khoản trên desktop.

1. Vào **Giao việc**, thêm nhà cung cấp. Tạo đơn mua hàng rời với một mã, một ô nhận và một nhân viên.
2. Đăng nhập tài khoản nhân viên trên điện thoại. Trong **Công việc**, nhận việc và gửi duyệt sau khi đối chiếu hàng. Không ghi thêm phiếu nhập thủ công cho cùng đơn.
3. Admin kiểm tra, chọn **Duyệt và ghi tồn** hoặc **Làm lại**. Khi duyệt, chỉ một phiếu được ghi. Tài khoản ghi phiếu là người duyệt. Đối chiếu người được giao trong Công việc.
4. Mở **Điều chỉnh** để ghi nhận hàng hỏng, hàng trả, tăng giảm có lý do hoặc đảo một phiếu gần đây. Phiếu đảo tạo biến động ngược và giữ nguyên lịch sử gốc. Không thể đảo khi thiếu tồn tại ô gốc.
5. Trong **Vị trí**, chọn ô và tải tem PNG. Quét sản phẩm hoặc kiện trên điện thoại rồi quét tem ô. Dùng **Thêm vào phiếu nháp** để quét tiếp. Kiểm tra các dòng và gửi một lần. Trong sơ đồ, có thể chọn hàng ở ô đi rồi quét ô nhận khi điều chuyển. Nếu đổi tên khu, kệ hoặc ô, in lại tem.
6. Thử hỏi trợ lý “Nhiệm vụ của tôi”, “Kho còn chứa bao nhiêu DM001?”, “Gợi ý nhập hàng”, “Có gì bất thường?” và “Thống kê theo nhân viên”. Trợ lý chỉ đọc. Nháp nhập bù là đề xuất theo ngưỡng, cần người dùng xem lại đơn đang chờ. Quản trị viên xem tổng hợp câu hỏi được đánh giá trong **Đánh giá**.

## Dữ liệu và giới hạn

- **Kho** nhóm các khu theo tên kho. Các khu cần mã khác nhau trên toàn hệ thống. Quyền và sổ tồn dùng chung. Chuyển giữa các kho dùng điều chuyển ô.
- **Vị trí** cho phép dành ô cho một SKU. Giới hạn bằng số nhỏ hơn giữa mức tối đa và phần nguyên của tải trọng chia khối lượng đơn vị. Kích thước là ghi chú. Ô chưa đặt định mức chưa xác định sức chứa. Trên bản đồ desktop, xanh lam từ 80%, tím khi đầy. Màu kiểm kê được ưu tiên.
- **Lô hàng** lưu lô, hạn dùng và serial theo kiện. Kiện có serial chỉ chứa tối đa một đơn vị. Khi cập nhật, nhập đủ các trường muốn giữ.
- **Nhập Excel** dùng trang đầu XLSX tối đa 1.000 dòng hàng và 5 MB. Hàng tiêu đề theo thứ tự **SKU | Tên | Danh mục | ĐVT | Tồn tối thiểu | Đơn giá**. Danh mục và đơn vị phải có sẵn. Xem trước rồi xác nhận mới tạo sản phẩm và QR.
- Phiếu nháp lưu trên trình duyệt theo tài khoản. Cần mạng để tra QR và ghi phiếu. Sau lỗi mạng, gửi lại nguyên phiếu để giữ mã yêu cầu. Nếu tồn đổi, tra lại dòng bị ảnh hưởng. Khi chưa rõ giao dịch thành công hay chưa, đối chiếu lịch sử trước khi sửa nháp. Không xóa dữ liệu trình duyệt khi còn nháp.
- Trong **Cá nhân**, đổi họ tên, ảnh, mật khẩu và đóng phiên khác. Đăng nhập lại để cập nhật toàn bộ giao diện.
- Máy chủ sao lưu SQLite vào `storage/backups` trước khi thêm bảng còn thiếu vào kho cũ. **Cài đặt → Sao lưu kho và ảnh** tạo cả tệp SQLite và ZIP. Khi khôi phục, dừng máy chủ, giữ riêng bản hiện tại kể cả WAL/SHM, giải nén vào thư mục tạm, kiểm tra SQLite rồi khôi phục `data/quanlykho.db` và `storage/product_images` cùng bộ. Không ghép WAL/SHM của bản cũ vào bản mới.

## Quan hệ dữ liệu bổ sung

```mermaid
erDiagram
    users ||--o{ operator_sessions : opens
    users ||--o{ work_items : receives
    users ||--o{ notices : reads
    users ||--o{ feedback : rates
    partners o|--o{ work_items : supplies
    locations ||--o| capacity : limits
    products ||--o{ capacity : reserves
    packages ||--o| package_tracking : identifies
    receipts o|--o| corrections : reverses
```

Kiểm thử độc lập bằng `python -m pytest -q`, `python tests/workbench_smoke.py`, `python tests/jobs_smoke.py --web`, `python tests/mobile_rights_smoke.py`, `python tests/mobile_bins_smoke.py` và `python tests/mobile_scan_smoke.py` trong môi trường ảo dự án.
