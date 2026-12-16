"""Isolated local demo. Run with --seed-only to prepare the database without launching."""
import os
from pathlib import Path
import secrets
import sys
from datetime import datetime

DEMO = Path(__file__).resolve().parent / 'data' / 'demo'
DATABASE = DEMO / 'khoqr.db'
ACCOUNTS = DEMO / 'tai_khoan.txt'
CATALOG = {
    'Thiết bị ngoại vi': [('Chuột không dây',190),('Bàn phím cơ',750),('Webcam HD',490),
                         ('Tai nghe USB',320),('Loa máy tính',210),('Bàn di chuột',60)],
    'Lưu trữ': [('SSD 512 GB',950),('SSD 1 TB',1600),('USB 32 GB',110),('USB 64 GB',150),
                ('Thẻ nhớ 128 GB',240),('Hộp ổ cứng',290)],
    'Kết nối': [('Cáp HDMI 2 m',90),('Cáp USB-C',85),('Bộ chia USB',180),
                ('Đầu đọc thẻ',120),('Cáp mạng 5 m',55),('Bộ chuyển USB-C sang HDMI',250)],
    'Thiết bị kho': [('Máy quét QR',1250),('Máy in tem',2300),('Giấy tem 50 × 30 mm',45),
                     ('Mực in mã vạch',95),('Giá đỡ máy quét',135),('Bộ sạc máy kiểm kho',280)]
}


def seed():
    from backend.database import init_db, SessionLocal, DB_PATH, engine
    from backend.models import (Category, Unit, Product, Location, Package, QRCode, User,
                                StaffAccess, Receipt, ReceiptItem, StockMovement, AuditLog, CountSession)
    from backend.security import hash_password
    from backend.qr_utils import payload
    from backend.core import change_stock, transfer_create, start_count, approve_count
    from backend.schemas import TransferIn

    if DB_PATH != DATABASE or ACCOUNTS.exists():
        raise RuntimeError('Chỉ tạo mới CSDL demo trống')
    init_db()
    with engine.connect() as connection:
        from backend.database import Base
        if any(connection.execute(t.select().limit(1)).first() for t in Base.metadata.sorted_tables):
            raise RuntimeError('CSDL demo đã có dữ liệu. Không ghi đè tài khoản.')
    now = datetime.now()
    month = now.year*12 + now.month - 1
    first = datetime((month-5)//12, (month-5)%12+1, 1)
    credentials = ['KhoQR DEMO • Chỉ dùng cục bộ • Không dùng lại mật khẩu này']
    with SessionLocal() as db:
        for name, full, grants in [
            ('admin','Quản trị demo',None), ('thukho','Nguyễn Minh An',['in','out','transfer','count','reports']),
            ('nhapkho','Trần Hải Yến',['in']), ('kiemke','Lê Hoàng Nam',['count']), ('tracuu','Phạm Thanh Hà',[])
        ]:
            password = secrets.token_urlsafe(12)
            credentials.append(f'{name}    {password}')
            account = User(username=name, full_name=full, password_hash=hash_password(password),
                           role='ADMIN' if grants is None else 'NHAN_VIEN', created_at=first)
            if grants is not None:
                account.access=StaffAccess(permissions=grants)
            db.add(account)
            if name=='admin':
                admin=account
            if name=='thukho':
                staff=account
        units=[Unit(name=x) for x in ('Cái','Bộ','Cuộn')]
        locations=[Location(zone=z,shelf='K01',bin=f'{i:02}') for z in 'ABC' for i in range(1,5)]
        db.add_all(units+locations)
        db.flush()
        items=[]
        for group, products in CATALOG.items():
            category=Category(name=group)
            db.add(category)
            for name, price in products:
                i=len(items)
                unit=units[2 if i in (20,21) else 1 if name.startswith('Bộ ') else 0]
                p=Product(sku=f'DM{i+1:03}', name=name, price_vnd=price*1000, min_stock=5,
                          category=category, unit=unit, created_at=first)
                db.add(p)
                db.flush()
                db.add(QRCode(product_id=p.id,code=payload('P',p.sku)))
                pkg=None
                if i%3==0:
                    pkg=Package(code=f'DK{i//3+1:03}',product_id=p.id)
                    db.add(pkg)
                    db.flush()
                    db.add(QRCode(package_id=pkg.id,code=payload('K',pkg.code)))
                items.append((p.id, locations[i%12].id, pkg.id if pkg else None))

        # Historical receipts use the same stock mutation and movement ledger as live operations.
        for m in range(6):
            index=month-5+m
            start=datetime(index//12,index%12+1,1)
            end=now if m==5 else datetime((index+1)//12,(index+1)%12+1,1)
            for n,kind in enumerate(('IN','OUT'),1):
                stamp=start+(end-start)*n/3
                code=f'{kind}-DEMO-{start:%Y%m}'
                receipt=Receipt(kind=kind,code=code,created_by=staff.id,created_at=stamp,note='Dữ liệu mẫu')
                db.add(receipt)
                for i,(pid,loc,pkg) in enumerate(items):
                    if m and i%6 and (i+m*n)%(m+2)==0:
                        continue
                    qty=(50 if not m else 10)+i%6 if kind=='IN' else 3+i%5
                    if i%6==0:
                        qty=4 if kind=='IN' else 3
                        if m and kind=='IN':
                            qty=3
                    receipt.items.append(ReceiptItem(product_id=pid,location_id=loc,package_id=pkg,quantity=qty))
                    change_stock(db,pid,loc,pkg,qty if kind=='IN' else -qty,kind,code,staff)
                    for row in db.new:
                        if isinstance(row,StockMovement):
                            row.created_at=stamp
                    db.flush()
                db.add(AuditLog(user_id=staff.id,action=kind,detail=code,created_at=stamp))
        db.commit()
        transfer_create(db,staff,TransferIn(items=[dict(product_id=items[1][0],
                        from_location_id=locations[1].id,to_location_id=locations[2].id,quantity=2)]))
        for i in (0,1):
            result=start_count(db,staff,locations[i].id)
            session=db.get(CountSession,result['id'])
            for line in session.lines:
                line.actual=line.expected
            if i:
                session.lines[0].actual-=1
            db.commit()
            if not i:
                approve_count(db,admin,session.id)
    engine.dispose()
    ACCOUNTS.write_text('\n'.join(credentials), encoding='utf8')


def main():
    DEMO.mkdir(parents=True,exist_ok=True)
    os.environ.update(KHOQR_DB_PATH=str(DATABASE), KHOQR_STORAGE=str(DEMO/'storage'),
                      KHOQR_SECRET=secrets.token_urlsafe(48), KHOQR_DEMO='1',
                      KHOQR_API_URL='http://127.0.0.1:8010')
    if not DATABASE.exists() or not ACCOUNTS.exists():
        seed()
    print('Demo:', DATABASE, '\nLogin:', ACCOUNTS)
    if '--seed-only' in sys.argv:
        return
    import subprocess
    import threading
    import time
    import uvicorn
    server=uvicorn.Server(uvicorn.Config('backend.main:app',host='127.0.0.1',port=8010))
    thread=threading.Thread(target=server.run,daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise SystemExit('Không khởi động được máy chủ demo cổng 8010')
        time.sleep(0.1)
    try:
        subprocess.run([sys.executable,'-m','desktop.main'],check=True)
    finally:
        server.should_exit=True
        thread.join(timeout=5)


if __name__=='__main__':
    main()
