"""Single source of truth for stock mutations from Desktop and Mobile Web."""
from datetime import datetime
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from backend.models import (Stock,Package,Product,Location,Receipt,ReceiptItem,
    StockMovement,Transfer,TransferItem,CountSession,CountLine,AuditLog)

def fail(code,message): raise HTTPException(code,message)
def audit(db,user,action,detail=''):
    db.add(AuditLog(user_id=user.id,action=action,detail=detail[:800]))

def verify_item(db,product_id,location_id,package_id=None):
    product=db.get(Product,product_id)
    if not product or not product.active: fail(404,'Sản phẩm không tồn tại hoặc đã ngừng sử dụng')
    if not db.get(Location,location_id): fail(404,'Vị trí kho không tồn tại')
    if package_id is not None:
        pkg=db.get(Package,package_id)
        if not pkg or not pkg.active: fail(404,'Kiện hàng không tồn tại hoặc đã ngừng sử dụng')
        if pkg.product_id!=product_id: fail(400,'Kiện hàng không thuộc sản phẩm đã chọn')

def query_stock(db,product_id,location_id,package_id=None):
    stmt=select(Stock).where(Stock.product_id==product_id,Stock.location_id==location_id)
    stmt=stmt.where(Stock.package_id==package_id) if package_id is not None else stmt.where(Stock.package_id.is_(None))
    return db.scalar(stmt)

def change_stock(db,product_id,location_id,package_id,delta,action,reference,user):
    verify_item(db,product_id,location_id,package_id)
    row=query_stock(db,product_id,location_id,package_id)
    if row is None:
        if delta<0: fail(400,'Không đủ tồn kho tại vị trí/kiện đã chọn')
        row=Stock(product_id=product_id,location_id=location_id,package_id=package_id,quantity=delta)
        db.add(row)
        db.flush()
    else:
        # Atomic decrement condition protects against negative stock in concurrent calls.
        statement=update(Stock).where(Stock.id==row.id,Stock.quantity+delta>=0).values(quantity=Stock.quantity+delta)
        result=db.execute(statement)
        if result.rowcount!=1: fail(400,'Không đủ tồn kho tại vị trí/kiện đã chọn')
    db.add(StockMovement(action=action,product_id=product_id,location_id=location_id,
             package_id=package_id,delta=delta,reference=reference,user_id=user.id))

def receipt_create(db,user,kind,payload):
    if kind not in ('IN','OUT'): fail(400,'Loại phiếu không hợp lệ')
    try:
        code=f'{kind}-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
        receipt=Receipt(kind=kind,code=code,note=payload.note,created_by=user.id)
        db.add(receipt); db.flush()
        for item in payload.items:
            if item.package_id is not None and kind=='IN':
                # A package may only be stored at one location at a time.
                existing=db.scalar(select(Stock).where(Stock.package_id==item.package_id))
                if existing and existing.location_id!=item.location_id:
                    if existing.quantity>0: fail(400,'Kiện đang nằm ở vị trí khác: hãy điều chuyển trước')
                    # Empty packages may be restocked at a different location.
                    db.delete(existing);db.flush()
            delta=item.quantity if kind=='IN' else -item.quantity
            change_stock(db,item.product_id,item.location_id,item.package_id,delta,kind,code,user)
            db.add(ReceiptItem(receipt_id=receipt.id,product_id=item.product_id,location_id=item.location_id,
                 package_id=item.package_id,quantity=item.quantity))
        audit(db,user,kind,f'{code}: {len(payload.items)} dòng')
        db.commit()
        return {'id':receipt.id,'code':code,'kind':kind}
    except HTTPException:
        db.rollback(); raise
    except IntegrityError:
        db.rollback(); fail(409,'Dữ liệu bị trùng hoặc không hợp lệ')

def transfer_create(db,user,payload):
    try:
        code=f'TR-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
        tr=Transfer(code=code,note=payload.note,created_by=user.id)
        db.add(tr);db.flush()
        for item in payload.items:
            if item.from_location_id==item.to_location_id: fail(400,'Vị trí nguồn và đích phải khác nhau')
            if item.package_id is not None:
                source=query_stock(db,item.product_id,item.from_location_id,item.package_id)
                if not source or source.quantity!=item.quantity:
                    fail(400,'Điều chuyển kiện phải chuyển toàn bộ số lượng của kiện')
                dest=db.scalar(select(Stock).where(Stock.package_id==item.package_id,Stock.quantity>0,Stock.location_id!=item.from_location_id))
                if dest: fail(400,'Kiện có dữ liệu tồn không hợp lệ tại vị trí khác')
            change_stock(db,item.product_id,item.from_location_id,item.package_id,-item.quantity,'TRANSFER_OUT',code,user)
            # Package unique stock location: remove the zero-source record before inserting dest.
            if item.package_id is not None:
                source=query_stock(db,item.product_id,item.from_location_id,item.package_id)
                db.delete(source);db.flush()
            change_stock(db,item.product_id,item.to_location_id,item.package_id,item.quantity,'TRANSFER_IN',code,user)
            db.add(TransferItem(transfer_id=tr.id,product_id=item.product_id,
                from_location_id=item.from_location_id,to_location_id=item.to_location_id,
                quantity=item.quantity,package_id=item.package_id))
        audit(db,user,'TRANSFER',code);db.commit()
        return {'id':tr.id,'code':code}
    except HTTPException:
        db.rollback();raise
    except IntegrityError:
        db.rollback();fail(409,'Điều chuyển không thể hoàn thành')

def start_count(db,user,location_id):
    # Serialize the open-session check and snapshot on SQLite.
    db.execute(update(Location).where(Location.id == location_id).values(zone=Location.zone))
    if not db.get(Location,location_id): fail(404,'Vị trí không tồn tại')
    if db.scalar(select(CountSession).where(CountSession.location_id==location_id,CountSession.status=='OPEN')):
        fail(409,'Vị trí này đang có phiếu kiểm kê chưa hoàn tất')
    code=f'KK-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
    session=CountSession(code=code,location_id=location_id,created_by=user.id)
    db.add(session);db.flush()
    for stock in db.scalars(select(Stock).where(Stock.location_id==location_id,Stock.quantity>0)):
        db.add(CountLine(count_id=session.id,product_id=stock.product_id,location_id=location_id,
              package_id=stock.package_id,expected=stock.quantity))
    audit(db,user,'COUNT_START',code);db.commit()
    return {'id':session.id,'code':code,'status':'OPEN'}

def open_count_for_update(db, count_id):
    # Reserve the SQLite writer before reading quantities or changing count lines.
    result = db.execute(update(CountSession).where(
        CountSession.id == count_id, CountSession.status == 'OPEN'
    ).values(status='OPEN'))
    if not result.rowcount:
        if not db.get(CountSession, count_id):
            fail(404, 'Không tìm thấy phiếu kiểm kê')
        fail(409, 'Phiếu đã duyệt hoặc đã hủy')
    return db.get(CountSession, count_id)


def approve_count(db,user,count_id):
    session = open_count_for_update(db, count_id)
    if not session.lines: fail(400,'Phiếu kiểm kê chưa có dòng nào')
    if any(line.actual is None for line in session.lines): fail(400,'Chưa nhập đủ số lượng kiểm đếm')
    # Compare to CURRENT stock; stale snapshots must not overwrite transactions made during counting.
    counted_keys={(line.product_id,line.package_id) for line in session.lines}
    current_keys={(row.product_id,row.package_id) for row in db.scalars(
        select(Stock).where(Stock.location_id==session.location_id,Stock.quantity>0))}
    if not current_keys.issubset(counted_keys):
        fail(409,'Có hàng mới phát sinh trong thời gian kiểm kê. Hãy tạo lại phiếu')
    for line in session.lines:
        present=query_stock(db,line.product_id,line.location_id,line.package_id)
        current=present.quantity if present else 0
        if current!=line.expected:
            fail(409,'Tồn kho đã thay đổi trong thời gian kiểm kê. Hãy tạo lại phiếu kiểm kê')
    for line in session.lines:
        diff=line.actual-line.expected
        if diff: change_stock(db,line.product_id,line.location_id,line.package_id,diff,'ADJUST',session.code,user)
    session.status='APPROVED';session.approved_by=user.id
    audit(db,user,'COUNT_APPROVE',session.code);db.commit()
    return {'id':session.id,'status':session.status}
