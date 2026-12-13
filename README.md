# KhoQR – Quản lý kho bằng mã QR (Desktop + Mobile Web)

**[KhoQR Smart · Mở bản demo, phân quyền và cấu hình Gemini](SMART.md)**

**Bộ dự án Python 3.11+** gồm FastAPI, SQLite, Desktop PySide6, Mobile Web, QR sản phẩm/kiện, nhập – xuất – điều chuyển, kiểm kê, Dashboard, xuất Excel/PDF, phân quyền và sao lưu.

> Đây là **mã nguồn phục vụ đồ án**, không phải sản phẩm thương mại đã kiểm thử trên mọi thiết bị. Cần cấu hình HTTPS và quyền camera trên iPhone trước khi demo thực tế. Không đưa server thử nghiệm trực tiếp ra Internet bằng cách mở cổng router khi chưa cấu hình bảo mật.

## 1. Cài đặt Windows 11

1. Cài **Python 3.11 hoặc mới hơn** và bật `Add Python to PATH` nếu cài từ python.org.
2. Giải nén thư mục `KhoQR_FullProject` vào nơi dễ nhớ, ví dụ `D:\KhoQR_FullProject` (không bắt buộc đường dẫn cố định).
3. Nhấn đúp `setup_windows.bat` để tạo `.venv` và cài thư viện (cần Internet lần đầu).
4. Nhấn đúp `create_admin.bat`, nhập tài khoản và mật khẩu **ít nhất 8 ký tự**. Lệnh này tạo các danh mục, đơn vị và vị trí mẫu nếu chưa có.
5. Mở `start_server.bat`; **giữ cửa sổ này chạy**.
6. Mở `start_desktop.bat` để mở phần mềm Desktop. Hoặc lần sau thử `start_all.bat`.
7. Đăng nhập bằng tài khoản vừa tạo, thêm sản phẩm, tạo kiện, nhập kho.

Kiểm tra API trên laptop:

- Mobile Web: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/health

**Lưu ý:** Khi chạy trong PowerShell, để chuyển thư mục phải dùng `cd "D:\KhoQR_FullProject"`, không gõ đường dẫn trần.

## 2. Dùng điện thoại trong cùng Wi-Fi

1. Laptop chạy `start_server.bat` (FastAPI lắng nghe `0.0.0.0:8000`).
2. Laptop và điện thoại vào **cùng Wi-Fi**, kiểm tra router có chặn giao tiếp giữa các thiết bị (AP/client isolation) hay không.
3. Trên laptop gõ `ipconfig` trong CMD để tìm IPv4 của card Wi-Fi, ví dụ `192.168.1.10`.
4. Mở trên điện thoại: `http://192.168.1.10:8000` (thay bằng IP thật).
5. Nếu không vào được, kiểm tra Windows Firewall và cấu hình tường lửa cho Python/port 8000 trên **mạng Private**. Không tắt toàn bộ firewall.
6. **Camera trong Safari/iPhone yêu cầu secure context**. HTTP qua địa chỉ LAN như trên thường *không* được phép mở camera. Để quét, phải cung cấp HTTPS bằng tunnel đáng tin cậy hoặc một HTTPS nội bộ với chứng chỉ mà điện thoại tin cậy. Nhập mã QR thủ công vẫn dùng được để kiểm tra nghiệp vụ khi chưa cấu hình camera.

### Quét bằng iPhone và chế độ offline

Mobile Web thử tải thư viện `html5-qrcode` phiên bản 2.3.8 từ CDN qua HTTPS để hỗ trợ camera đa trình duyệt, sau đó thử `BarcodeDetector` nếu trình duyệt có hỗ trợ. **Đây là một thành phần còn cần Internet để tải lần đầu** và được thiết kế như giải pháp triển khai demo; trong LAN hoàn toàn không Internet và iPhone không hỗ trợ `BarcodeDetector`, thao tác quét camera có thể không hoạt động. Các API và Web vẫn có thể nhập QR thủ công. Muốn vận hành offline hoàn toàn, cần đóng gói sẵn thư viện quét QR JS tương thích Safari vào `mobile_web/static/` và cấu hình HTTPS nội bộ.

Để demo qua HTTPS tunnel, sử dụng một giải pháp tunnel HTTPS có kiểm soát truy cập, trỏ đến `http://localhost:8000`, sử dụng URL HTTPS cung cấp cho điện thoại. Cơ sở dữ liệu SQLite **vẫn nằm trên laptop**; laptop và FastAPI phải bật, Internet cần thiết khi dùng tunnel từ xa.

## 3. Luồng dữ liệu và hai loại QR

```text
Desktop PySide6 ----> FastAPI (trên laptop) <---- Mobile Web (Safari/Chrome)
                            |
                       SQLAlchemy
                            |
                 data/quanlykho.db (SQLite)
```

- **QR loại sản phẩm** có payload `KHOQR:P:SP001`, tra cứu tổng tồn và các vị trí.
- **QR kiện hàng** có payload `KHOQR:K:K001`, tra cứu số lượng/vị trí của kiện cụ thể.
- **Quan trọng:** Số hàng trong kiện đã nằm trong tổng tồn sản phẩm, không cộng thêm lần hai.
- Hàng rời được ghi với `package_id=NULL`, hàng đóng kiện gắn `package_id` để tránh tính trùng.
- Nhập/xuất đều tạo phiếu và biến động tồn kho. Xuất không vượt tồn.
- Kiện hàng có thể nhập nhiều lần tại cùng vị trí, khi điều chuyển phải chuyển **toàn bộ** kiện.
- Mỗi vị trí chỉ được có một phiếu kiểm kê đang mở. Kiểm kê chốt snapshot và Admin duyệt trước khi điều chỉnh; tồn thay đổi trong lúc kiểm kê thì phải tạo lại phiếu để tránh ghi đè sai.

## 4. Tải nhãn QR không cần máy in

Trong Desktop, chọn **Tạo và tải QR** → chọn loại/đối tượng → tải ảnh PNG hoặc nhãn PDF A4. Mang file đến tiệm in rồi dán lên hàng. Bản QR không chứa IP mạng, giá hay tồn kho; dữ liệu được truy vấn khi quét nên không cần in lại mỗi khi tồn đổi.

## 5. Những API nổi bật

| API | Mục đích |
|---|---|
| `POST /api/auth/login` | Đăng nhập và nhận JWT |
| `GET /api/dashboard` | Dữ liệu Dashboard |
| `GET/POST /api/products` | Danh sách, thêm sản phẩm |
| `GET/POST /api/packages` | Quản lý kiện |
| `GET /api/qrs/lookup/{code}` | Tra cứu QR |
| `GET /api/qrs/product/{id}.png` | Tải QR sản phẩm |
| `GET /api/qrs/package/{id}.png` | Tải QR kiện |
| `POST /api/qrs/labels.pdf` | Xuất nhãn A4 |
| `POST /api/receipts/IN` | Nhập kho |
| `POST /api/receipts/OUT` | Xuất kho |
| `POST /api/transfers` | Điều chuyển |
| `POST /api/counts/start/{location_id}` | Tạo kiểm kê |
| `PATCH /api/counts/{id}/lines/{line_id}` | Ghi số thực tế |
| `POST /api/counts/{id}/approve` | Admin duyệt kiểm kê |
| `GET /api/reports/stock.xlsx` | Xuất Excel tồn kho |
| `GET /api/reports/movements.pdf` | Xuất PDF biến động |
| `GET /api/reports/receipts.xlsx` | Báo cáo phiếu nhập/xuất |
| `GET /api/reports/counts.xlsx` | Báo cáo kiểm kê |
| `POST /api/backup` | Sao lưu nhất quán qua SQLite backup API |

Tất cả API nghiệp vụ (trừ `/api/health` và login) yêu cầu `Authorization: Bearer <JWT>`.

## 6. Phân quyền

- **ADMIN:** quản trị sản phẩm, danh mục, vị trí, QR, nhân viên, kiểm kê duyệt, sao lưu, báo cáo.
- **QUAN_LY:** quản lý hàng hóa, giao việc, duyệt, xem nhật ký và báo cáo.
- **KIEM_KE:** tra cứu, quét QR, ghi nhận kiểm kê và cập nhật việc được giao.
- **NHAN_VIEN:** tra cứu, nhập kho, xuất kho, điều chuyển, ghi nhận kiểm kê. Không được duyệt kiểm kê hoặc sửa danh mục/sản phẩm.
- Kiểm soát quyền tại FastAPI, không chỉ ẩn nút trên giao diện.

## 7. Kiểm thử

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

Bài kiểm thử tích hợp gồm: tài khoản/phân quyền, nhập xuất hàng rời và kiện, ngăn xuất vượt tồn, điều chuyển, kiểm kê, QR PNG/PDF, Excel/PDF và backup.

## 8. Sao lưu và khôi phục SQLite

Trong Desktop → Cài đặt → Sao lưu. API dùng **SQLite backup API**, phù hợp cả khi đang bật WAL. Bản sao lưu nằm ở `storage/backups/`, có thể tải về ổ khác.

Khôi phục thủ công (chỉ khi chắc chắn):

1. Thoát Desktop, tắt server FastAPI và các tiến trình đang kết nối SQLite.
2. Sao lưu bản gốc `data/quanlykho.db` và các file WAL/SHM nếu có; không thao tác thay thế khi server đang chạy.
3. Thay `data/quanlykho.db` bằng file `.db` đã sao lưu qua chức năng trên.
4. Xóa WAL/SHM cũ **chỉ sau khi đã tắt mọi kết nối và chắc chắn bản sao lưu là một DB hoàn chỉnh**; sau đó mở lại server.
5. Giữ `data/.jwt_secret` (nếu vẫn sử dụng JWT hiện tại), hoặc đăng nhập lại.

## 9. Cấu trúc source

```text
backend/
  database.py     # SQLite engine, foreign keys, WAL
  models.py       # SQLAlchemy ORM
  schemas.py      # Pydantic input validation
  security.py     # PBKDF2, JWT, role validation
  core.py         # Stock transactions + count & transfer
  qr_utils.py     # QR PNG + PDF label sheets
  reports.py      # Excel/PDF exports
  main.py         # API, auth, reporting, mobile hosting

desktop/
  api_client.py   # Desktop-to-API requests
  main.py         # PySide6 Dashboard, side navigation, pages
mobile_web/
  templates/index.html
  static/app.js
  static/style.css
```

## 10. Những giới hạn và việc nên hoàn thiện trước khi bảo vệ

- Mã nguồn là **bản ứng dụng đầy đủ các luồng chính, chưa phải sản phẩm production**. Khả năng chạy giao diện Desktop và camera Safari phải kiểm tra trên máy của bạn; các bài test tự động chỉ xác nhận logic backend.
- Mobile QR camera phụ thuộc HTTPS và thư viện frontend/CDN khi không có `BarcodeDetector`.
- Không tự mở port 8000 ra Internet. Nếu truy cập từ xa, cần HTTPS, khóa truy cập tunnel, backup, giới hạn mạng và bảo vệ tài khoản.
- Dashboard hiện tổng hợp **số lượt/dòng giao dịch** nhập/xuất theo tháng từ lịch sử biến động; không cộng số lượng khác đơn vị. Với kho rất lớn nên tối ưu truy vấn tổng hợp ngay trong SQLite. Tổng số lượng khác đơn vị (cái/kg/hộp) không nên diễn giải là một đại lượng vật lý thống nhất; Dashboard hiển thị tồn theo đơn vị riêng.
- Báo cáo hiện có bốn nhóm: tồn kho, biến động, phiếu nhập/xuất và kiểm kê. Ba loại lịch sử hỗ trợ lọc theo ngày; có thể bổ sung biểu đồ theo vị trí.
- Không có mục khôi phục tự động từ giao diện để tránh thay file DB đang mở.
- **Chưa xây dựng cơ chế migrate DB** giữa các phiên bản; khi đổi schema cần quản lý migration và backup trước.
- Tài khoản lưu mật khẩu dạng hash PBKDF2, không lưu mật khẩu thuần. JWT có hạn 12 giờ; với hệ thống thực tế nên bổ sung rate-limit đăng nhập, refresh/token revoke, cấu hình HTTPS chặt chẽ, chính sách bảo vệ ảnh và logging.

## Tài liệu bổ sung

- `DATABASE_DESIGN.md`: 16 bảng, ràng buộc và ERD logic.
- `DEMO_GUIDE.md`: quy trình demo và câu trả lời khi bảo vệ.
