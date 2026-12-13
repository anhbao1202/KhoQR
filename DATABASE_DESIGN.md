# Thiết kế CSDL SQLite – KhoQR

Phiên bản triển khai này có **16 bảng** (gọn hơn đề xuất sơ bộ 19 bảng). Vẫn quản lý cả hàng rời, kiện hàng, khu/kệ/ô và nhật ký biến động. Không tạo bảng `HinhAnhSanPham` riêng vì bản này dùng một đường dẫn `Product.image_path`.

| Bảng | Khóa chính | Khóa ngoại / vai trò |
|---|---|---|
| `users` | id | username duy nhất; role ADMIN/NHAN_VIEN, password_hash |
| `categories` | id | tên danh mục duy nhất |
| `units` | id | đơn vị cái, hộp, kg... |
| `products` | id | category_id → categories; unit_id → units; SKU duy nhất |
| `locations` | id | (zone,shelf,bin) duy nhất |
| `packages` | id | product_id → products; code duy nhất |
| `qr_codes` | id | product_id **hoặc** package_id; code duy nhất; XOR target |
| `stocks` | id | product_id → products, location_id → locations, package_id → packages (tùy chọn) |
| `receipts` | id | created_by → users, kind IN/OUT, code duy nhất |
| `receipt_items` | id | receipt_id → receipts, product_id, location_id, package_id |
| `transfers` | id | created_by → users |
| `transfer_items` | id | transfer_id, product_id, from_location_id, to_location_id, package_id |
| `stock_movements` | id | product_id, location_id, package_id, user_id; delta có dấu |
| `count_sessions` | id | location_id, created_by, approved_by, status |
| `count_lines` | id | count_id → count_sessions, product_id, location_id, package_id; expected/actual |
| `audit_logs` | id | user_id → users; action, detail, timestamp |

## Quan hệ lõi

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : contains
    UNITS ||--o{ PRODUCTS : measures
    PRODUCTS ||--o{ PACKAGES : packed_as
    PRODUCTS ||--o{ STOCKS : stored_as
    LOCATIONS ||--o{ STOCKS : holds
    PACKAGES o|--o| STOCKS : has_one_location
    PRODUCTS o|--o| QR_CODES : product_qr
    PACKAGES o|--o| QR_CODES : package_qr
    USERS ||--o{ RECEIPTS : creates
    RECEIPTS ||--|{ RECEIPT_ITEMS : contains
    PRODUCTS ||--o{ RECEIPT_ITEMS : changes
    USERS ||--o{ TRANSFERS : creates
    TRANSFERS ||--|{ TRANSFER_ITEMS : contains
    USERS ||--o{ COUNT_SESSIONS : starts
    COUNT_SESSIONS ||--o{ COUNT_LINES : contains
    PRODUCTS ||--o{ STOCK_MOVEMENTS : tracked_as
    USERS ||--o{ AUDIT_LOGS : performs
```

## Quy tắc nhất quán quan trọng

1. **Tồn kho hàng rời:** một dòng `stocks` theo `(product_id,location_id,package_id=NULL)`.
2. **Tồn kho kiện:** một dòng `stocks` theo `package_id`; kiện không được hiện diện tại hai vị trí cùng lúc.
3. `quantity >= 0`; nhập cộng, xuất trừ; mọi thao tác đều cần transaction.
4. `stock_movements.delta` ghi biến động (+ nhập, - xuất). Điều chuyển ghi một biến động âm ở vị trí nguồn và một biến động dương ở vị trí đích.
5. Tồn theo sản phẩm = `SUM(stocks.quantity)` trên tất cả vị trí, bao gồm hàng rời và hàng đóng kiện; không cộng lại `packages`.
6. `qr_codes.code` chứa `KHOQR:P:<sku>` hoặc `KHOQR:K:<code>`, không chứa dữ liệu tồn, IP hay giá.
7. Kiểm kê lưu số snapshot `expected` tại thời điểm mở; nếu có giao dịch mới làm thay đổi dữ liệu snapshot, không duyệt phiếu cũ.
8. `products.active=false` nghĩa là ngừng sử dụng, không xóa lịch sử.
9. Phân quyền kiểm tra tại API. Đừng bao giờ cấp kết nối trực tiếp file `.db` cho điện thoại.

## Những nâng cấp phù hợp nếu mở rộng

- Thêm `warehouses` khi quản lý nhiều địa điểm độc lập.
- Thêm `product_images` nếu muốn nhiều hình mỗi sản phẩm.
- Thêm Alembic migration khi schema thay đổi thường xuyên.
- Thêm batch/lot hoặc serial ID nếu quản lý hàng hóa theo hạn sử dụng/số sê-ri.
- Sử dụng tiền dạng số nguyên VND, không lưu float.
