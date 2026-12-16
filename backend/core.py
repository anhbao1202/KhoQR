"""Single source of truth for stock mutations from Desktop and Mobile Web."""
from datetime import datetime
from sqlalchemy import select, update, text
import hashlib
from backend.models import Submission,Capacity,Tracking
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

def reserve(db,user,kind,payload):
    if not payload.request_id:return None
    key=f'{user.id}:{payload.request_id}'
    digest=hashlib.sha256((kind+payload.model_dump_json()).encode()).hexdigest()
    result=db.execute(text("INSERT OR IGNORE INTO submissions (key,digest,created_at) VALUES (:k,:d,CURRENT_TIMESTAMP)"),dict(k=key,d=digest))
    record=db.get(Submission,key)
    if not result.rowcount and record.digest!=digest:fail(409,'Mã gửi lại đã dùng cho nội dung khác')
    return record

def capacity_limit(rule):
    if not rule.kg or not rule.unit_kg:return rule.maximum
    return min(rule.maximum,int((rule.kg+1e-9)/rule.unit_kg))

def change_stock(db,product_id,location_id,package_id,delta,action,reference,user):
    verify_item(db,product_id,location_id,package_id)
    if delta>0:
        rule=db.get(Capacity,location_id)
        if rule:
            if rule.product_id!=product_id:fail(409,'Ô đã dành cho mã hàng khác')
            total=sum(db.scalars(select(Stock.quantity).where(Stock.location_id==location_id)))
            if total+delta>capacity_limit(rule):fail(409,'Vượt sức chứa hoặc tải trọng ô')
        if package_id:
            other=db.scalar(select(Stock).where(Stock.package_id==package_id,Stock.location_id!=location_id))
            if other:
                if other.quantity:fail(409,'Kiện đang ở ô khác. Hãy điều chuyển nguyên kiện.')
                db.delete(other)
                db.flush()
            track=db.get(Tracking,package_id)
            if track and track.serial and sum(db.scalars(select(Stock.quantity).where(Stock.package_id==package_id)))+delta>1:
                fail(409,'Kiện có số serial chỉ chứa một đơn vị')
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

def receipt_create(db,user,kind,payload,commit=True):
    if kind not in ('IN','OUT'): fail(400,'Loại phiếu không hợp lệ')
    try:
        record=reserve(db,user,kind,payload)
        if record and record.result:return record.result
        code=f'{kind}-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
        receipt=Receipt(kind=kind,code=code,note=payload.note,created_by=user.id)
        db.add(receipt); db.flush()
        for item in payload.items:
            if item.expected is not None:
                prior=query_stock(db,item.product_id,item.location_id,item.package_id)
                if (prior.quantity if prior else 0)!=item.expected:fail(409,'Tồn đã đổi. Kiểm tra lại dòng hàng trước khi gửi.')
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
        result=dict(id=receipt.id,code=code,kind=kind)
        if record:record.result=result
        if commit:db.commit()
        return result
    except HTTPException:
        db.rollback(); raise
    except IntegrityError:
        db.rollback(); fail(409,'Dữ liệu bị trùng hoặc không hợp lệ')

def transfer_create(db,user,payload):
    try:
        record=reserve(db,user,'TRANSFER',payload)
        if record and record.result:return record.result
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
        audit(db,user,'TRANSFER',code)
        result=dict(id=tr.id,code=code)
        if record:record.result=result
        db.commit()
        return result
    except HTTPException:
        db.rollback();raise
    except IntegrityError:
        db.rollback();fail(409,'Điều chuyển không thể hoàn thành')

def start_count(db,user,location_id):
    db.execute(text('UPDATE locations SET zone=zone WHERE id=:id'),dict(id=location_id))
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

def approve_count(db,user,count_id):
    db.execute(text('UPDATE count_sessions SET status=status WHERE id=:id'),dict(id=count_id))
    session=db.get(CountSession,count_id)
    if not session: fail(404,'Không tìm thấy phiếu kiểm kê')
    if session.status!='OPEN': fail(400,'Phiếu đã duyệt hoặc đã hủy')

    if any(line.actual is None for line in session.lines): fail(400,'Chưa nhập đủ số lượng kiểm đếm')
    # Compare to CURRENT stock; stale snapshots must not overwrite transactions made during counting.
    counted_keys={(line.product_id,line.package_id) for line in session.lines}
    current_keys={(row.product_id,row.package_id) for row in db.scalars(
        select(Stock).where(Stock.location_id==session.location_id,Stock.quantity>0))}
    if not current_keys.issubset(counted_keys):
        fail(409,'Có hàng mới phát sinh trong thời gian kiểm kê. Hãy nhờ Admin hủy phiếu rồi tạo lại')
    for line in session.lines:
        present=query_stock(db,line.product_id,line.location_id,line.package_id)
        current=present.quantity if present else 0
        if current!=line.expected:
            fail(409,'Tồn kho đã thay đổi trong thời gian kiểm kê. Hãy nhờ Admin hủy phiếu rồi tạo lại kiểm kê')
    for line in session.lines:
        diff=line.actual-line.expected
        if diff: change_stock(db,line.product_id,line.location_id,line.package_id,diff,'ADJUST',session.code,user)
    session.status='APPROVED';session.approved_by=user.id
    audit(db,user,'COUNT_APPROVE',session.code);db.commit()
    return {'id':session.id,'status':session.status}
