"""Create an isolated, repeatable demo. Never write to the working database."""

import os
import random
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

root = Path(__file__).resolve().parent
target = root / "data/demo.db"
os.environ["KHOQR_DB_PATH"] = str(target)
from backend.database import SessionLocal, init_db
from backend.models import (
    AuditLog,
    Category,
    Location,
    Notice,
    Package,
    Product,
    QRCode,
    Receipt,
    ReceiptItem,
    Stock,
    StockMovement,
    Task,
    Unit,
    User,
)
from backend.security import hash_password


def seed(db):
    if db.query(User).count():
        print("Đã có dữ liệu demo. Giữ nguyên.")
        return
    original = root / "data/quanlykho.db"
    admin = None
    if original.exists():
        with sqlite3.connect(original.as_uri() + "?mode=ro", uri=True) as src:
            admin = src.execute(
                "select username,full_name,password_hash from users where active=1 and role='ADMIN' order by username='anhbao' desc limit 1"
            ).fetchone()
    if not admin:
        raise SystemExit("Hãy tạo quản trị viên trước bằng create_admin.py")
    db.add(
        User(
            id=1,
            username=admin[0],
            full_name=admin[1],
            password_hash=admin[2],
            role="ADMIN",
        )
    )
    rng = random.Random(2026)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    for i, name in enumerate(
        [
            "Minh Anh",
            "Thùy Linh",
            "Ngọc Hân",
            "Quang Minh",
            "Đức Huy",
            "Hải Yến",
            "Gia Bảo",
            "Vân An",
            "Quốc Trung",
            "Mai Chi",
            "Văn Nam",
            "Hồng Nhung",
        ],
        2,
    ):
        db.add(
            User(
                id=i,
                username=f"nv{i:03}",
                full_name=name,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                role="QUAN_LY" if i < 4 else "KIEM_KE" if i > 11 else "NHAN_VIEN",
            )
        )
    db.add(Unit(id=1, name="Cái"))
    for i in range(24):
        db.add(
            Location(
                id=i + 1,
                zone="ABCD"[i // 6],
                shelf=f"K{i % 6 // 2 + 1}",
                bin=str(i % 2 + 1),
            )
        )
    kinds = [
        "Chuột",
        "Bàn phím",
        "Màn hình",
        "Tai nghe",
        "Ổ SSD",
        "Webcam",
        "Bộ sạc",
        "Cáp USB",
        "Loa",
        "Giá đỡ",
    ]
    for i, name in enumerate(kinds, 1):
        db.add(Category(id=i, name=name))
    db.flush()
    for i in range(1, 121):
        sku = f"SP{i:03}"
        db.add(
            Product(
                id=i,
                name=f"{kinds[i % 10]} Nova {100 + i}",
                sku=sku,
                category_id=i % 10 + 1,
                min_stock=15,
                price_vnd=rng.randint(4, 240) * 10000,
                unit_id=1,
                created_at=now - timedelta(days=181),
            )
        )
    db.flush()
    for i in range(1, 121):
        db.add(QRCode(code=f"KHOQR:P:SP{i:03}", product_id=i))
        if i <= 24:
            db.add(Package(id=i, product_id=i, code=f"K{i:03}"))
    db.flush()
    stock = {i: 0 for i in range(1, 121)}
    rid = 0
    for day in range(180, -1, -1):
        for i in range(1, 121):
            if day != 180 and (rng.random() > 0.14 or (day < 31 and i % 10 == 0)):
                continue
            rid += 1
            at = now - timedelta(days=day, minutes=i)
            uid = rng.randint(4, 11)
            loc = (i - 1) % 24 + 1
            pkg = i if i <= 24 else None
            delta = (
                rng.randint(35, 85)
                if stock[i] < 10
                else -rng.randint(1, min(stock[i], 14))
            )
            stock[i] += delta
            kind = "IN" if delta > 0 else "OUT"
            code = f"{kind}-{rid:05}"
            db.add(Receipt(id=rid, kind=kind, code=code, created_by=uid, created_at=at))
            db.add(
                ReceiptItem(
                    receipt_id=rid,
                    product_id=i,
                    location_id=loc,
                    quantity=abs(delta),
                    package_id=pkg,
                )
            )
            db.add(
                StockMovement(
                    action=kind,
                    product_id=i,
                    location_id=loc,
                    package_id=pkg,
                    delta=delta,
                    reference=code,
                    user_id=uid,
                    created_at=at,
                )
            )
            db.add(AuditLog(user_id=uid, action=kind, detail=code, created_at=at))
        db.flush()
    for i, qty in stock.items():
        db.add(
            Stock(
                product_id=i,
                location_id=(i - 1) % 24 + 1,
                quantity=qty,
                package_id=i if i <= 24 else None,
            )
        )
        if i <= 24:
            db.add(QRCode(code=f"KHOQR:K:K{i:03}", package_id=i))
    for i in range(48):
        owner = i % 12 + 2
        title = ["Kiểm kê", "Đối chiếu tem QR", "Rà soát tồn", "Kiểm tra nhãn"][
            i // 12
        ] + f" • Khu {'ABCD'[i % 4]} / K{i % 3 + 1}"
        db.add(
            Task(
                author=1,
                owner=owner,
                title=title,
                due=now + timedelta(hours=i - 5),
                state=["NEW", "DOING", "REVIEW", "DONE"][i // 12],
            )
        )
        db.add(Notice(recipient=owner, message=title))
    db.commit()
    print("120 SKU, 24 kiện, 13 tài khoản, 48 việc,", rid, "phiếu")


if __name__ == "__main__":
    init_db()
    with SessionLocal() as db:
        seed(db)
