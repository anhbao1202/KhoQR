"""Merge the KhoQR demo into the main warehouse once, with a pre-import SQLite backup."""
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from random import Random
from backend.security import hash_password
from backend.models import StaffAccess
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import sqlite

ROOT = Path(__file__).resolve().parent
MAIN = ROOT/'data/quanlykho.db'
DEMO = ROOT/'data/demo/khoqr.db'
BATCH = 'SAMPLE_IMPORT_V1'
TABLES = ('users','staff_access','categories','units','locations','products','packages',
          'qr_codes','stocks','receipts','receipt_items','transfers','transfer_items',
          'count_sessions','count_lines','stock_movements','audit_logs')


def insert(db, table, **values):
    names=','.join(values)
    marks=','.join('?' for _ in values)
    return db.execute(f'INSERT INTO {table} ({names}) VALUES ({marks})',tuple(values.values())).lastrowid


def copy_demo(db, source):
    mapped={}
    for table in TABLES:
        mapped[table]={}
        keys={col:parent for _,_,parent,col,*_ in source.execute(f'pragma foreign_key_list({table})')}
        for row in source.execute(f'select * from {table}'):
            data=dict(row)
            old=data.pop('id',None)
            for field,parent in keys.items():
                if data[field] is not None:
                    data[field]=mapped[parent][data[field]]
            if table in ('units','categories'):
                existing=db.execute(f'select id from {table} where name=?',(data['name'],)).fetchone()
                if existing:
                    mapped[table][old]=existing[0]
                    continue
            if table=='users':
                # Keep attribution without granting access or importing demo credentials.
                data.update(username='mau_'+data['username'],active=0,
                            password_hash=hash_password(secrets.token_urlsafe(32)))
            if table=='locations':
                data.update(zone='Khu '+data['zone'],shelf='Kệ '+data['zone']+'02',bin='Ô '+data['bin'])
            if table=='products':
                data.update(description='Hàng mẫu • '+data['name'])
            if table=='packages':
                data.update(description='Kiện mẫu '+data['code'])
            mapped[table][old]=insert(db,table,**data)
    return mapped


# Wholesale prices in thousands of VND, for demonstration only.
GOODS={
 'Mạng và hạ tầng': [('Router Wi-Fi 6 AX1800',980),('Switch 8 cổng Gigabit',420),
 ('Bộ phát Wi-Fi Mesh AX3000',1490),('Đầu bấm RJ45 Cat6',3),('Cáp mạng Cat6 305 m',2150),
 ('Kìm bấm mạng đa năng',210),('Card mạng PCIe 2.5G',450),('USB thu Wi-Fi AC650',180),
 ('Thanh quản lý cáp 1U',145),('Ổ cắm tủ rack 6 cổng',390),('Bộ kiểm tra cáp LAN',195),('Hộp nối cáp mạng',24)],
 'Linh kiện máy tính': [('RAM DDR4 8 GB 3200',420),('RAM DDR5 16 GB 5600',990),
 ('Nguồn máy tính 550 W',890),('Nguồn máy tính 750 W',1490),('Quạt tản nhiệt 120 mm',125),
 ('Keo tản nhiệt 4 g',95),('Bo mạch chủ B760M',2900),('CPU Core i5-12400',3050),
 ('Vỏ máy tính Micro ATX',650),('Ổ cứng HDD 2 TB',1580),('Pin CMOS CR2032',12),('Tản nhiệt khí 4 ống đồng',390)],
 'Đóng gói và vận chuyển': [('Thùng carton 20 × 15 × 10 cm',6),('Thùng carton 40 × 30 × 20 cm',15),
 ('Túi chống tĩnh điện 20 × 30 cm',2),('Băng keo trong 48 mm',22),('Băng keo hàng dễ vỡ',32),
 ('Màng xốp hơi 50 cm',190),('Màng PE quấn pallet',155),('Tem niêm phong 30 mm',48),
 ('Túi khí chèn hàng',4),('Dây rút nhựa 20 cm',1),('Khay nhựa đựng linh kiện',65),('Cân điện tử 30 kg',620)]
}


def extend(db):
    rng=Random(821)
    now=datetime.utcnow()
    start=(now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)-timedelta(days=145)).replace(day=1)
    units=dict(db.execute('select name,id from units'))
    employees=dict(db.execute("select username,id from users where username like 'mau_%'"))
    lines=[]
    for (category,goods),zone,prefix in zip(GOODS.items(),'DEF',('NET','PC','PKG')):
        cat=insert(db,'categories',name=category)
        for n,(name,price) in enumerate(goods):
            sku=f'{prefix}{n+1:03}'
            loc=insert(db,'locations',zone='Khu '+zone,shelf=f'Kệ {zone}{n//4+1:02}',bin=f'Ô {n%4+1:02}')
            unit='Cuộn' if sku in ('NET005','PKG004','PKG005','PKG006','PKG007','PKG008') else 'Cái'
            qty=5 if price>900 else 25 if price<40 else 12
            product=insert(db,'products',sku=sku,name=name,unit_id=units[unit],category_id=cat,
                           min_stock=qty,price_vnd=price*1000,active=1,created_at=str(start),
                           description='Hàng mẫu • '+category)
            insert(db,'qr_codes',code='KHOQR:P:'+sku,product_id=product)
            package=None
            if n%2==0:
                code='K-'+sku
                package=insert(db,'packages',product_id=product,code=code,description='Kiện '+name,active=1)
                insert(db,'qr_codes',code='KHOQR:K:'+code,package_id=package)
            lines.append((product,loc,package,qty))
    balances=[0]*len(lines)
    for day in range((now-start).days):
        date=start+timedelta(days=day)
        if day and date.weekday()==6:
            continue
        incoming=[i for i,(*_,floor) in enumerate(lines) if balances[i]<=floor]
        outgoing=rng.sample(range(len(lines)),rng.randint(1,5))
        for kind,indices,hour in [('IN',incoming,2),('OUT',outgoing,8)]:
            if not indices:
                continue
            code=f'{kind}-M-{date:%Y%m%d}'
            stamp=str(date.replace(hour=hour,minute=rng.randrange(60)))
            uid=employees['mau_nhapkho' if kind=='IN' else 'mau_thukho']
            note=rng.choice(['Nhập hàng theo đơn mua','Bổ sung tồn định kỳ'] if kind=='IN' else
                            ['Giao đơn bán lẻ','Cấp cho bộ phận kỹ thuật','Giao đại lý'])
            rid=insert(db,'receipts',code=code,kind=kind,created_at=stamp,created_by=uid,note='[Mẫu] '+note)
            for i in indices:
                p,loc,pkg,floor=lines[i]
                delta=rng.randint(2,5)*floor if kind=='IN' else -rng.randint(1,floor)
                balances[i]+=delta
                insert(db,'receipt_items',receipt_id=rid,product_id=p,location_id=loc,package_id=pkg,quantity=abs(delta))
                insert(db,'stock_movements',action=kind,product_id=p,location_id=loc,package_id=pkg,
                       delta=delta,reference=code,user_id=uid,created_at=stamp)
            insert(db,'audit_logs',action=kind,user_id=uid,detail=f'{code} • {len(indices)} dòng',created_at=stamp)
    for (pid,loc,pkg,_),qty in zip(lines,balances):
        insert(db,'stocks',product_id=pid,location_id=loc,package_id=pkg,quantity=qty)


def validate(db):
    if db.execute('pragma integrity_check').fetchone()[0]!='ok' or db.execute('pragma foreign_key_check').fetchone():
        raise ValueError('SQLite integrity error')
    if db.execute("""SELECT product_id FROM (
        SELECT product_id,location_id,package_id,quantity q FROM stocks
        UNION ALL SELECT product_id,location_id,package_id,-delta FROM stock_movements)
        GROUP BY product_id,location_id,package_id HAVING sum(q)<>0""").fetchone():
        raise ValueError('Tồn không khớp với lịch sử')
    if db.execute('select 1 from stocks where quantity<0').fetchone():
        raise ValueError('Tồn âm')


def run(main=MAIN, demo=DEMO):
    from contextlib import closing
    with closing(sqlite3.connect(main.as_uri()+'?mode=rw',uri=True)) as db, \
         closing(sqlite3.connect(demo.as_uri()+'?mode=ro',uri=True)) as source:
        source.row_factory=sqlite3.Row
        db.execute('pragma foreign_keys=on')
        with db:
            db.execute('begin immediate')
            if db.execute('select 1 from audit_logs where action=?',(BATCH,)).fetchone():
                print('Đã nạp dữ liệu mẫu. Không nạp trùng.')
                return
            backup=ROOT/'storage'/'backups'/f'KhoQR_before_samples_{datetime.now():%Y%m%d_%H%M%S_%f}.db'
            backup.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(main.as_uri()+'?mode=ro',uri=True)) as original, \
                 closing(sqlite3.connect(backup)) as saved:
                original.backup(saved)
                validate(saved)
            print('Backup:',backup)
            db.execute(str(CreateTable(StaffAccess.__table__,if_not_exists=True).compile(dialect=sqlite.dialect())))
            copy_demo(db,source)
            extend(db)
            owner=db.execute("select id from users where active=1 and role='ADMIN' order by id").fetchone()[0]
            insert(db,'audit_logs',user_id=owner,action=BATCH,detail='Nạp bộ mẫu thiết bị và đóng gói',created_at=str(datetime.utcnow()))
            validate(db)
            for table in TABLES:
                print(table,db.execute('select count(*) from '+table).fetchone()[0])


if __name__=='__main__':
    run()
