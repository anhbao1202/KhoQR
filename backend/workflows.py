"""Role-scoped warehouse workflows. Use the stock ledger for all physical changes."""
from datetime import date, datetime, timezone
import io, secrets
from typing import Literal
from fastapi import APIRouter, Depends, UploadFile, Response
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, update, func
from sqlalchemy.exc import IntegrityError
from backend.database import get_db
from backend.models import (User,OperatorSession,Avatar,Product,Category,Unit,Location,Capacity,
    Package,Tracking,Stock,Partner,Work,Notice,Receipt,Correction,Feedback,QRCode,AuditLog)
from backend.core import (audit,fail,receipt_create,capacity_limit,change_stock,verify_item)
from backend.schemas import ReceiptIn
from backend.security import current_user,admin_only,permissions_for,check_password,hash_password
from backend.qr_utils import payload,png_data
from backend.dashboard import local

router=APIRouter(prefix='/api')
DB=Depends(get_db)
AUTH=Depends(current_user)
ADMIN=Depends(admin_only)

class Form(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,allow_inf_nan=False)

class Reason(Form):
    reason:str=Field(min_length=1,max_length=300)

def save(db):
    try:db.commit()
    except IntegrityError:
        db.rollback()
        fail(409,'Dữ liệu bị trùng hoặc đã thay đổi. Hãy tải lại.')

@router.post('/counts/{id}/cancel')
def cancel_count(id:int,body:Reason,db=DB,user=ADMIN):
    from backend.models import CountSession
    res=db.execute(update(CountSession).where(CountSession.id==id,CountSession.status=='OPEN').values(status='CANCELLED'))
    if not res.rowcount:fail(409,'Phiếu không còn mở')
    audit(db,user,'COUNT_CANCEL',db.get(CountSession,id).code+' · '+body.reason)
    save(db)
    return dict(status='CANCELLED')

def revoke(db,uid,keep=None):
    db.execute(update(OperatorSession).where(OperatorSession.user_id==uid,
        OperatorSession.id!=keep).values(revoked=True))

@router.get('/sessions')
def sessions(db=DB,user=AUTH):
    return [dict(current=x.id==getattr(user,'session_id',None),device=x.device,
        login=local(x.created_at).isoformat(),seen=local(x.seen).isoformat(),
        closed=x.revoked or (datetime.now(timezone.utc).replace(tzinfo=None)-x.created_at).total_seconds()>=43200)
        for x in db.scalars(select(OperatorSession).where(OperatorSession.user_id==user.id)
        .order_by(OperatorSession.created_at.desc()).limit(30))]

@router.post('/sessions/others')
def others(db=DB,user=AUTH):
    revoke(db,user.id,getattr(user,'session_id',None))
    audit(db,user,'LOGOUT_OTHERS')
    save(db)
    return dict(ok=True)

@router.post('/auth/logout')
def end(db=DB,user=AUTH):
    sid=getattr(user,'session_id',None)
    if sid:db.get(OperatorSession,sid).revoked=True
    save(db)
    return dict(ok=True)

class Password(BaseModel):
    current:str=''
    password:str=Field(min_length=8,max_length=128)

@router.post('/auth/password')
def password(body:Password,db=DB,user=AUTH):
    if not check_password(body.current,user.password_hash):fail(400,'Mật khẩu hiện tại không đúng')
    user.password_hash=hash_password(body.password)
    revoke(db,user.id,getattr(user,'session_id',None))
    audit(db,user,'PASSWORD_CHANGE')
    save(db)
    return dict(ok=True)

@router.post('/users/{id}/password')
def reset_password(id:int,body:Password,db=DB,user=ADMIN):
    target=db.get(User,id)
    if not target or target.role!='NHAN_VIEN':fail(400,'Chỉ đặt lại mật khẩu nhân viên')
    target.password_hash=hash_password(body.password)
    revoke(db,id)
    audit(db,user,'STAFF_PASSWORD_RESET',target.username)
    save(db)
    return dict(ok=True)

class Identity(Form):
    full_name:str=Field(min_length=2,max_length=120)

@router.put('/profile')
def identity(body:Identity,db=DB,user=AUTH):
    audit(db,user,'PROFILE_EDIT',user.full_name+' → '+body.full_name)
    user.full_name=body.full_name
    save(db)
    return dict(ok=True)

@router.post('/avatar')
def avatar(image:UploadFile,db=DB,user=AUTH):
    from PIL import Image,ImageOps
    from backend.main import STORAGE
    raw=image.file.read(5242881)
    if len(raw)>5242880:fail(413,'Ảnh vượt quá 5 MB')
    try:
        im=Image.open(io.BytesIO(raw))
        if im.width*im.height>24000000:fail(413,'Kích thước ảnh quá lớn')
        im=ImageOps.fit(ImageOps.exif_transpose(im).convert('RGB'),(240,240))
    except (ValueError,OSError,Image.DecompressionBombError):fail(400,'Ảnh không hợp lệ')
    name=secrets.token_hex(16)+'.jpg'
    im.save(STORAGE/'product_images'/name,'JPEG')
    db.merge(Avatar(user_id=user.id,file=name))
    save(db)
    return dict(url='/media/'+name)

class Space(Form):
    product_id:int
    maximum:int=Field(ge=1,le=10000000)
    dimensions:str=Field(default='',max_length=100)
    kg:float|None=Field(default=None,gt=0)
    unit_kg:float|None=Field(default=None,gt=0)

@router.put('/space/{id}')
def space(id:int,body:Space,db=DB,user=ADMIN):
    if bool(body.kg)!=bool(body.unit_kg):fail(400,'Nhập cả tải trọng và khối lượng đơn vị')
    verify_item(db,body.product_id,id)
    rule=Capacity(location_id=id,**body.model_dump())
    db.merge(rule)
    db.flush()
    rows=list(db.scalars(select(Stock).where(Stock.location_id==id,Stock.quantity>0)))
    if any(r.product_id!=body.product_id for r in rows) or sum(r.quantity for r in rows)>capacity_limit(rule):
        fail(409,'Định mức không phù hợp tồn hiện tại')
    audit(db,user,'CAPACITY',str(id)+' '+str(body.model_dump()))
    save(db)
    return dict(maximum=capacity_limit(rule))

@router.delete('/space/{id}')
def clear_space(id:int,db=DB,user=ADMIN):
    rule=db.get(Capacity,id)
    if not rule:fail(404,'Chưa có định mức')
    db.delete(rule)
    audit(db,user,'CAPACITY_CLEAR',str(id))
    save(db)
    return dict(ok=True)

def spaces(db):
    totals=dict(db.execute(select(Stock.location_id,func.sum(Stock.quantity)).group_by(Stock.location_id)).all())
    return [dict(id=r.location_id,product_id=r.product_id,sku=p.sku,unit=p.unit.name,maximum=r.maximum,
        dimensions=r.dimensions,kg=r.kg,unit_kg=r.unit_kg,limit=capacity_limit(r),used=totals.get(r.location_id,0),
        label=f'{l.zone} / {l.shelf} / {l.bin}') for r,p,l in db.execute(select(Capacity,Product,Location)
        .join(Product,Product.id==Capacity.product_id).join(Location,Location.id==Capacity.location_id))]

@router.get('/space')
def space_list(db=DB,user=AUTH):return spaces(db)

@router.get('/qrs/location/{id}.png')
def qr_location(id:int,db=DB,user=AUTH):
    loc=db.get(Location,id)
    if not loc:fail(404,'Không tìm thấy vị trí')
    return Response(png_data(location_code(loc)),media_type='image/png')

def location_code(loc):
    import hashlib
    tag=hashlib.sha256(repr((loc.zone,loc.shelf,loc.bin)).encode()).hexdigest()[:12]
    return f'KHOQR:L:{loc.id}:{tag}'

class Lot(Form):
    lot:str=Field(default='',max_length=80)
    serial:str=Field(default='',max_length=80)
    expiry:date|None=None

@router.put('/tracking/{id}')
def tracking(id:int,body:Lot,db=DB,user=ADMIN):
    if not db.get(Package,id):fail(404,'Không tìm thấy kiện')
    db.execute(update(Package).where(Package.id==id).values(active=Package.active))
    if body.serial and db.scalar(select(Stock.id).where(Stock.package_id==id,Stock.quantity>1)):
        fail(409,'Serial chỉ áp dụng kiện đơn chiếc')
    db.merge(Tracking(package_id=id,serial=body.serial.upper() or None,lot=body.lot,expiry=body.expiry))
    audit(db,user,'TRACK_PACKAGE',str(id)+' '+str(body.model_dump()))
    save(db)
    return dict(ok=True)

@router.get('/tracking')
def lots(db=DB,user=AUTH):
    return [dict(id=p.id,code=p.code,lot=t.lot,serial=t.serial,expiry=t.expiry)
            for t,p in db.execute(select(Tracking,Package).join(Package).order_by(Tracking.expiry))]

class PartnerIn(Form):
    name:str=Field(min_length=1,max_length=150)
    kind:Literal['supplier','customer']
    contact:str=Field(default='',max_length=200)

@router.post('/partners')
def partner(body:PartnerIn,db=DB,user=ADMIN):
    obj=Partner(**body.model_dump())
    db.add(obj)
    audit(db,user,'PARTNER_ADD',body.name)
    save(db)
    return dict(id=obj.id)

@router.get('/partners')
def partners(db=DB,user=ADMIN):
    return [dict(id=x.id,kind=x.kind,name=x.name,contact=x.contact) for x in db.scalars(select(Partner).order_by(Partner.name))]

class Assignment(Form):
    title:str=Field(min_length=1,max_length=200)
    owner:int
    kind:Literal['TASK','IN','OUT']='TASK'
    product:int|None=None
    location:int|None=None
    partner:int|None=None
    quantity:int|None=Field(default=None,gt=0)

def notify(db,uid,msg):
    db.add(Notice(owner=uid,message=msg[:400]))

@router.post('/work')
def assign(body:Assignment,db=DB,user=ADMIN):
    person=db.get(User,body.owner)
    if not person or not person.active:fail(400,'Tài khoản không hoạt động')
    if body.kind!='TASK':
        if body.kind.lower() not in permissions_for(person):fail(400,'Người nhận thiếu quyền lập phiếu')
        partner=db.get(Partner,body.partner) if body.partner else None
        if not partner or partner.kind!=('supplier' if body.kind=='IN' else 'customer'):fail(400,'Chọn đúng loại đối tác')
        if not all((body.product,body.location,body.quantity)):fail(400,'Thiếu thông tin đơn hàng')
        verify_item(db,body.product,body.location)
    elif any([body.product,body.location,body.partner,body.quantity]):fail(400,'Nhiệm vụ chỉ cần tiêu đề và người nhận')
    w=Work(creator=user.id,**body.model_dump())
    db.add(w)
    notify(db,body.owner,'Được giao · '+body.title)
    audit(db,user,'ASSIGN',f'{person.username} · {body.title}')
    save(db)
    return dict(id=w.id)

@router.get('/work')
def work_list(db=DB,user=AUTH):
    stmt=select(Work).order_by(Work.id.desc())
    admin=user.role=='ADMIN'
    if not admin:stmt=stmt.where(Work.owner==user.id)
    result=[]
    for w in db.scalars(stmt):
        loc=db.get(Location,w.location) if w.location else None
        result.append(dict(id=w.id,kind=w.kind,title=w.title,status=w.status,mine=w.owner==user.id,
            owner=db.get(User,w.owner).full_name if admin else '',code=w.reference,
            partner=db.get(Partner,w.partner).name if w.partner else '',
            location=f'{loc.zone} / {loc.shelf} / {loc.bin}' if loc else '',
            product=db.get(Product,w.product).sku if w.product else '',quantity=w.quantity))
    return result

@router.post('/work/{id}/{step}')
def progress(id:int,step:Literal['start','submit','approve','cancel','return'],db=DB,user=AUTH):
    stages={'start':('OPEN','ACTIVE'),'submit':('ACTIVE','REVIEW'),'approve':('REVIEW','DONE'),
            'return':('REVIEW','ACTIVE'),'cancel':(None,'CANCELLED')}
    previous,status=stages[step]
    if step in ('approve','cancel','return') and user.role!='ADMIN':fail(403,'Chỉ quản trị viên')
    stmt=update(Work).where(Work.id==id,Work.status.in_([previous] if previous else ['OPEN','ACTIVE','REVIEW']))
    if step in ('start','submit'):stmt=stmt.where(Work.owner==user.id)
    if not db.execute(stmt.values(status=status)).rowcount:fail(409,'Công việc đã đổi trạng thái hoặc không được giao cho bạn')
    w=db.get(Work,id)
    audit(db,user,'WORK_'+status,f'#{id} · {w.title}')
    notify(db,w.creator if step in ('start','submit') else w.owner,
           w.title+' · '+dict(ACTIVE='Đang làm',REVIEW='Chờ duyệt',DONE='Đã duyệt',CANCELLED='Đã hủy')[status])
    if step=='approve' and w.kind!='TASK':
        employee=db.get(User,w.owner)
        if not employee.active or w.kind.lower() not in permissions_for(employee):fail(409,'Nhân viên không còn quyền thực hiện')
        body=ReceiptIn(note=f'Đơn #{id} · {w.title}',items=[dict(product_id=w.product,quantity=w.quantity,location_id=w.location)])
        result=receipt_create(db,user,w.kind,body,commit=False)
        w.reference=result['code']
    save(db)
    return dict(status=status,code=w.reference)

@router.get('/notices')
def notices(db=DB,user=AUTH):
    return [dict(id=x.id,message=x.message,seen=x.seen,time=local(x.created_at).isoformat())
        for x in db.scalars(select(Notice).where(Notice.owner==user.id).order_by(Notice.id.desc()).limit(50))]

@router.post('/notices/read')
def mark_read(db=DB,user=AUTH):
    db.execute(update(Notice).where(Notice.owner==user.id).values(seen=True))
    save(db)
    return dict(ok=True)

@router.post('/receipts/{id}/reverse')
def reverse(id:int,body:Reason,db=DB,user=ADMIN):
    r=db.get(Receipt,id)
    if not r:fail(404,'Không tìm thấy phiếu')
    record=Correction(receipt_id=id,reason=body.reason,kind='REVERSE')
    db.add(record)
    try:db.flush()
    except IntegrityError:fail(409,'Phiếu đã được đảo')
    items=[dict(product_id=x.product_id,package_id=x.package_id,location_id=x.location_id,quantity=x.quantity) for x in r.items]
    result=receipt_create(db,user,'OUT' if r.kind=='IN' else 'IN',
        ReceiptIn(items=items,note=f'Đảo {r.code} · {body.reason}'),commit=False)
    record.reference=result['code']
    db.execute(update(Work).where(Work.reference==r.code).values(status='REVERSED'))
    audit(db,user,'REVERSE',r.code+' → '+result['code']+' · '+body.reason)
    save(db)
    return result

class Adjustment(Reason):
    kind:Literal['DAMAGE','CUSTOMER_RETURN','SUPPLIER_RETURN','ADD','REMOVE']
    product_id:int
    package_id:int|None=None
    location_id:int
    quantity:int=Field(gt=0)
    request_id:str=Field(min_length=8,max_length=80)

@router.post('/adjustments')
def adjust(body:Adjustment,db=DB,user=ADMIN):
    from backend.core import reserve
    sub=reserve(db,user,'ADJUST',body)
    if sub.result:return sub.result
    ref='ADJ-'+secrets.token_hex(7).upper()
    delta=body.quantity if body.kind in ('ADD','CUSTOMER_RETURN') else -body.quantity
    change_stock(db,body.product_id,body.location_id,body.package_id,delta,'ADJUST',ref,user)
    db.add(Correction(reference=ref,kind=body.kind,reason=body.reason))
    audit(db,user,body.kind,ref+' · '+body.reason)
    sub.result=dict(code=ref)
    save(db)
    return sub.result

class Rating(Form):
    question:str=Field(min_length=1,max_length=500)
    helpful:bool

@router.post('/feedback')
def feedback(body:Rating,db=DB,user=AUTH):
    db.add(Feedback(user_id=user.id,**body.model_dump()))
    save(db)
    return dict(ok=True)

@router.get('/feedback')
def ratings(db=DB,user=ADMIN):
    return [dict(question=q,helpful=ok,n=n) for q,ok,n in db.execute(select(Feedback.question,Feedback.helpful,
        func.count()).group_by(Feedback.question,Feedback.helpful).order_by(Feedback.helpful,func.count().desc()).limit(100))]

@router.post('/import-products')
def import_file(file:UploadFile,confirm:bool=False,db=DB,user=ADMIN):
    from openpyxl import load_workbook
    from zipfile import ZipFile,BadZipFile
    from backend.schemas import ProductIn
    from pydantic import ValidationError
    buf=io.BytesIO(file.file.read(5000001))
    if len(buf.getbuffer())>5000000:fail(413,'Tệp vượt 5 MB')
    try:
        with ZipFile(buf) as z:
            if sum(i.file_size for i in z.infolist())>25000000:fail(413,'Tệp giải nén quá lớn')
        book=load_workbook(buf,read_only=True,data_only=True)
        rows=book.active.iter_rows(values_only=True,max_col=6)
        if list(next(rows))!=['SKU','Tên','Danh mục','ĐVT','Tồn tối thiểu','Đơn giá']:fail(400,'Sai tiêu đề bảng')
        categories={r.name:r.id for r in db.scalars(select(Category))}
        units={r.name:r.id for r in db.scalars(select(Unit))}
        seen=set(db.scalars(select(Product.sku)))
        entries=[]
        for i,(sku,name,cat,unit,minimum,price) in enumerate(rows,2):
            if i>1001:fail(400,'Mỗi tệp tối đa 1.000 sản phẩm')
            if not any([sku,name,cat,unit,minimum,price]):continue
            sku=str(sku or '').strip()
            if sku in seen or cat not in categories or unit not in units:fail(400,f'Dòng {i} trùng SKU hoặc sai danh mục, đơn vị')
            seen.add(sku)
            try:
                entries.append(ProductIn(sku=sku,name=str(name or '').strip(),category_id=categories[cat],
                    unit_id=units[unit],min_stock=minimum or 0,price_vnd=price or 0))
            except ValidationError:fail(400,f'Dòng {i} không hợp lệ')
        book.close()
    except (BadZipFile,ValueError,KeyError,StopIteration,TypeError,OSError,RuntimeError):fail(400,'Tệp Excel không hợp lệ')
    if not entries:fail(400,'Bảng chưa có sản phẩm')
    if confirm:
        for row in entries:
            product=Product(**row.model_dump())
            db.add(product)
            db.flush()
            db.add(QRCode(code=payload('P',row.sku),product_id=product.id))
        audit(db,user,'IMPORT_PRODUCTS',str(len(entries)))
        save(db)
    return dict(count=len(entries),preview=[x.sku+' · '+x.name for x in entries[:5]])

class SiteAssignment(Form):
    zone:str=Field(min_length=1,max_length=120)
    site:str=Field(min_length=1,max_length=120)

@router.put('/sites')
def assign_site(body:SiteAssignment,db=DB,user=ADMIN):
    from backend.models import SiteZone
    if not db.scalar(select(Location.id).where(Location.zone==body.zone)):
        fail(404,'Khu không còn tồn tại')
    db.merge(SiteZone(**body.model_dump()))
    audit(db,user,'SITE_ASSIGN',body.zone+' → '+body.site)
    save(db)
    return dict(ok=True)
