"""KhoQR API and Mobile Web. Run: uvicorn backend.main:app --host 0.0.0.0 --port 8000"""
import io, os, secrets, sqlite3
from pathlib import Path
from datetime import datetime, date, time
from contextlib import asynccontextmanager
from fastapi import FastAPI,Request, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, func, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from backend.workflows import router,location_code,revoke,spaces
from backend.models import OperatorSession,Avatar
from backend.jobs import profile
from backend.database import ROOT, DB_PATH, SessionLocal, get_db, init_db
from backend.models import (TransferItem,User,StaffAccess,StaffJob,Category,Unit,Location,Product,Package,QRCode,Stock,
    Receipt,ReceiptItem,StockMovement,CountSession,CountLine,AuditLog,Transfer)
from backend.schemas import (LoginIn,AccessUpdate,UserCreate,NamedIn,LocationIn,ProductIn,ProductEdit,
                             PackageIn,ReceiptIn,TransferIn,CountLineUpdate,BatchQR)
from backend.security import current_user,permissions_for,require_permission,admin_only,check_password,hash_password,make_token
from backend.core import audit,fail,receipt_create,transfer_create,start_count,approve_count,query_stock
from backend.qr_utils import png_data,labels_pdf,payload
from backend.reports import spreadsheet,printable_pdf
from backend.conversation import respond, chat_reply
from typing import Literal
from backend.dashboard import overview, local, ZONE
from datetime import timezone, timedelta

@asynccontextmanager
async def lifespan(app:FastAPI):
    init_db()
    yield
app=FastAPI(title='KhoQR API',version='1.0.0',lifespan=lifespan)
app.include_router(router)
STORAGE = Path(os.environ.get('KHOQR_STORAGE', ROOT/'storage'))
(STORAGE/'product_images').mkdir(parents=True,exist_ok=True)
app.mount('/static',StaticFiles(directory=str(ROOT/'mobile_web'/'static')),name='static')
app.mount('/media',StaticFiles(directory=str(STORAGE/'product_images')),name='media')

@app.get('/sw.js',include_in_schema=False)
def sw():
    from fastapi.responses import FileResponse
    return FileResponse(ROOT/'mobile_web'/'static'/'sw.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})

@app.get('/',include_in_schema=False)
def mobile_home():
    page=(ROOT/'mobile_web'/'templates'/'index.html').read_text(encoding='utf8')
    warehouse='Kho mẫu · DEMO' if os.getenv('KHOQR_DEMO') else 'Kho chính'
    import hashlib
    build=hashlib.sha256(page.encode())
    for name in ('style.css','workspace.css','motion.js','app.js','bins.js'):
        build.update((ROOT/'mobile_web'/'static'/name).read_bytes())
    page=page.replace('{{build}}',build.hexdigest()[:14])
    return HTMLResponse(page.replace('{{warehouse}}',warehouse),headers={'Cache-Control':'no-store'})

@app.get('/api/health')
def health():return {'status':'ok','db':'sqlite','message':'KhoQR server running'}

def summary_product(db,p):
    total=db.scalar(select(func.coalesce(func.sum(Stock.quantity),0)).where(Stock.product_id==p.id)) or 0
    qr=db.scalar(select(QRCode).where(QRCode.product_id==p.id))
    return {'id':p.id,'sku':p.sku,'name':p.name,'category_id':p.category_id,'category':p.category.name,
       'unit_id':p.unit_id,'unit':p.unit.name,'min_stock':p.min_stock,'price_vnd':p.price_vnd,
       'description':p.description,'image_url':('/media/'+p.image_path if p.image_path else None),
       'active':p.active,'quantity':total,'qr':qr.code if qr else None}

def location_dict(x):return {'id':x.id,'zone':x.zone,'shelf':x.shelf,'bin':x.bin,'label':f'{x.zone} / {x.shelf} / {x.bin}'}

def stock_dict(db,s):
    p=db.get(Product,s.product_id);loc=db.get(Location,s.location_id)
    pkg=db.get(Package,s.package_id) if s.package_id else None
    return {'id':s.id,'product_id':s.product_id,'sku':p.sku,'name':p.name,
        'location_id':s.location_id,'location':location_dict(loc)['label'],
        'package_id':s.package_id,'package_code':pkg.code if pkg else None,
        'quantity':s.quantity,'unit':p.unit.name,'image_url':'/media/'+p.image_path if p.image_path else None}

def guard_commit(db):
    try:db.commit()
    except IntegrityError:
        db.rollback();fail(409,'Dữ liệu đã tồn tại hoặc vi phạm ràng buộc')

def response_bytes(content,filename,media_type):
    return StreamingResponse(io.BytesIO(content),media_type=media_type,
           headers={'Content-Disposition':f'attachment; filename="{filename}"'})

def account_view(user):
    result=dict(id=user.id,username=user.username,full_name=user.full_name,role=user.role,
                permissions=permissions_for(user),job=user.assignment.job if user.assignment else None)
    from sqlalchemy.orm import object_session
    avatar=object_session(user).get(Avatar,user.id)
    result['avatar']='/media/'+avatar.file if avatar else None
    result['profile']=profile(result)
    return result

@app.post('/api/auth/login',tags=['Auth'])
def login(body:LoginIn,db:Session=Depends(get_db),request:Request=None):
    user=db.scalar(select(User).where(User.username==body.username))
    if not user or not user.active or not check_password(body.password,user.password_hash):
        fail(401,'Tên đăng nhập hoặc mật khẩu không đúng')
    sid=secrets.token_hex(24)
    device=request.headers.get('user-agent','')[:120] if request else 'KhoQR'
    db.add(OperatorSession(id=sid,user_id=user.id,device=device))
    db.commit()
    return {'access_token':make_token(user,sid),'token_type':'bearer',
            'user':account_view(user)}

@app.get('/api/auth/me',tags=['Auth'])
def me(user:User=Depends(current_user)):
    return account_view(user)

@app.get('/api/users',tags=['Users'])
def users(db:Session=Depends(get_db),user:User=Depends(admin_only)):
    return [dict(account_view(u),active=u.active) for u in db.scalars(select(User).order_by(User.id))]

@app.post('/api/users',tags=['Users'])
def add_user(body:UserCreate,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    if body.role not in ('ADMIN','NHAN_VIEN'):fail(400,'Vai trò không hợp lệ')
    u=User(username=body.username.strip(),full_name=body.full_name.strip(),password_hash=hash_password(body.password),role=body.role)
    if u.role == 'NHAN_VIEN':
        if body.job:u.assignment=StaffJob(job=body.job)
        u.access=StaffAccess(permissions=sorted(set(body.permissions)))
    db.add(u);audit(db,user,'USER_CREATE',f'{u.username} {u.role} {permissions_for(u)}');guard_commit(db)
    return {'id':u.id,'username':u.username}

@app.patch('/api/users/{id}/permissions',tags=['Users'])
def update_access(id:int,body:AccessUpdate,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    staff=db.get(User,id)
    if not staff: fail(404,'Không tìm thấy tài khoản')
    if staff.role!='NHAN_VIEN': fail(400,'Chỉ phân quyền cho nhân viên')
    previous=permissions_for(staff)
    previous_job=staff.assignment.job if staff.assignment else None
    if 'job' in body.model_fields_set:
        if not body.job:staff.assignment=None
        elif staff.assignment:staff.assignment.job=body.job
        else:staff.assignment=StaffJob(job=body.job)
    if staff.access is None:
        staff.access=StaffAccess(permissions=[])
    staff.access.permissions=sorted(set(body.permissions))
    current=permissions_for(staff)
    audit(db,user,'USER_PERMISSIONS',f'{staff.username}: {previous} -> {current}, job {previous_job} -> {staff.assignment.job if staff.assignment else None}')
    guard_commit(db)
    return {'id':id,'permissions':current}

@app.patch('/api/users/{id}/toggle',tags=['Users'])
def toggle_user(id:int,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    u=db.get(User,id)
    if not u:fail(404,'Không tìm thấy tài khoản')
    if u.id==user.id:fail(400,'Không thể tự khóa tài khoản đang dùng')
    if u.active:revoke(db,u.id)
    u.active=not u.active;audit(db,user,'USER_TOGGLE',u.username);db.commit()
    return {'id':u.id,'active':u.active}

@app.get('/api/categories',tags=['Catalog'])
def categories(db:Session=Depends(get_db),user:User=Depends(current_user)):
    return [{'id':x.id,'name':x.name} for x in db.scalars(select(Category).order_by(Category.name))]

@app.post('/api/categories',tags=['Catalog'])
def add_category(body:NamedIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=Category(name=body.name.strip());db.add(x);audit(db,user,'CATEGORY_ADD',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.get('/api/units',tags=['Catalog'])
def units(db:Session=Depends(get_db),user:User=Depends(current_user)):
    return [{'id':x.id,'name':x.name} for x in db.scalars(select(Unit).order_by(Unit.id))]

@app.post('/api/units',tags=['Catalog'])
def add_unit(body:NamedIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=Unit(name=body.name.strip());db.add(x);audit(db,user,'UNIT_ADD',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.put('/api/categories/{id}',tags=['Catalog'])
def edit_category(id:int,body:NamedIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=db.get(Category,id)
    if not x:fail(404,'Không có danh mục')
    x.name=body.name.strip();audit(db,user,'CATEGORY_EDIT',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.delete('/api/categories/{id}',tags=['Catalog'])
def delete_category(id:int,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=db.get(Category,id)
    if not x:fail(404,'Không có danh mục')
    if db.scalar(select(Product.id).where(Product.category_id==id).limit(1)):
        fail(409,'Danh mục đang có sản phẩm, không thể xóa')
    db.delete(x);audit(db,user,'CATEGORY_DELETE',x.name);guard_commit(db)
    return {'ok':True}

@app.put('/api/units/{id}',tags=['Catalog'])
def edit_unit(id:int,body:NamedIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=db.get(Unit,id)
    if not x:fail(404,'Không có đơn vị')
    x.name=body.name.strip();audit(db,user,'UNIT_EDIT',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.delete('/api/units/{id}',tags=['Catalog'])
def delete_unit(id:int,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=db.get(Unit,id)
    if not x:fail(404,'Không có đơn vị')
    if db.scalar(select(Product.id).where(Product.unit_id==id).limit(1)):
        fail(409,'Đơn vị đang được sử dụng, không thể xóa')
    db.delete(x);audit(db,user,'UNIT_DELETE',x.name);guard_commit(db)
    return {'ok':True}

@app.get('/api/locations',tags=['Location'])
def locations(db:Session=Depends(get_db),user:User=Depends(current_user)):
    from backend.models import SiteZone
    sites=dict(db.execute(select(SiteZone.zone,SiteZone.site)).all())
    rules={r['id']:r for r in spaces(db)}
    return [dict(location_dict(x),rule=rules.get(x.id),site=sites.get(x.zone,'Kho chính')) for x in db.scalars(select(Location).order_by(Location.zone,Location.shelf,Location.bin))]

@app.post('/api/locations',tags=['Location'])
def add_location(body:LocationIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=Location(zone=body.zone.strip(),shelf=body.shelf.strip(),bin=body.bin.strip());db.add(x)
    audit(db,user,'LOCATION_ADD',f'{x.zone}/{x.shelf}/{x.bin}');guard_commit(db)
    return location_dict(x)

@app.put('/api/locations/{id}',tags=['Location'])
def edit_location(id:int,body:LocationIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=db.get(Location,id)
    if not x:fail(404,'Vị trí không tồn tại')
    x.zone=body.zone.strip();x.shelf=body.shelf.strip();x.bin=body.bin.strip()
    audit(db,user,'LOCATION_EDIT',f'{x.zone}/{x.shelf}/{x.bin}');guard_commit(db)
    return location_dict(x)

@app.delete('/api/locations/{id}',tags=['Location'])
def delete_location(id:int,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    x=db.get(Location,id)
    if not x:fail(404,'Vị trí không tồn tại')
    if db.scalar(select(Stock.id).where(Stock.location_id==id).limit(1)) or \
       db.scalar(select(ReceiptItem.id).where(ReceiptItem.location_id==id).limit(1)) or \
       db.scalar(select(CountSession.id).where(CountSession.location_id==id).limit(1)):
        fail(409,'Vị trí đã phát sinh tồn hoặc lịch sử, không thể xóa')
    # Other history references are protected by SQLite foreign keys as well.
    db.delete(x);audit(db,user,'LOCATION_DELETE',str(id));guard_commit(db)
    return {'ok':True}

@app.get('/api/products',tags=['Products'])
def products(q:str='',active_only:bool=False,db:Session=Depends(get_db),user:User=Depends(current_user)):
    stmt=select(Product).order_by(Product.id.desc())
    if q:stmt=stmt.where(Product.name.ilike(f'%{q}%')|Product.sku.ilike(f'%{q}%'))
    if active_only:stmt=stmt.where(Product.active.is_(True))
    return [summary_product(db,x) for x in db.scalars(stmt)]

@app.post('/api/products',tags=['Products'])
def add_product(body:ProductIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    if not db.get(Category,body.category_id) or not db.get(Unit,body.unit_id):fail(400,'Danh mục hoặc đơn vị không tồn tại')
    if db.scalar(select(Product).where(Product.sku==body.sku)):
        fail(409,'Mã sản phẩm đã tồn tại')
    p=Product(**body.model_dump());db.add(p);db.flush()
    db.add(QRCode(code=payload('P',p.sku),product_id=p.id));audit(db,user,'PRODUCT_ADD',p.sku)
    guard_commit(db)
    return summary_product(db,p)

@app.get('/api/products/{id}',tags=['Products'])
def get_product(id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    p=db.get(Product,id)
    if not p:fail(404,'Không tìm thấy sản phẩm')
    data=summary_product(db,p)
    data['stock_by_location']=[stock_dict(db,s) for s in db.scalars(select(Stock).where(Stock.product_id==id,Stock.quantity>0))]
    return data

@app.put('/api/products/{id}',tags=['Products'])
def edit_product(id:int,body:ProductEdit,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    p=db.get(Product,id)
    if not p:fail(404,'Không tìm thấy sản phẩm')
    for key,value in body.model_dump(exclude_unset=True).items():
        if value is not None:setattr(p,key,value)
    audit(db,user,'PRODUCT_EDIT',p.sku);guard_commit(db)
    return summary_product(db,p)

@app.post('/api/products/{id}/image',tags=['Products'])
async def upload_image(id:int,image:UploadFile=File(...),db:Session=Depends(get_db),user:User=Depends(admin_only)):
    from PIL import Image,UnidentifiedImageError
    p=db.get(Product,id)
    if not p:fail(404,'Sản phẩm không tồn tại')
    raw=await image.read(5*1024*1024+1)
    if len(raw)>5*1024*1024:fail(413,'Ảnh vượt quá 5MB')
    try:
        im=Image.open(io.BytesIO(raw));im.verify()
        im=Image.open(io.BytesIO(raw)).convert('RGB');im.thumbnail((1100,1100))
    except (UnidentifiedImageError,OSError,ValueError):fail(400,'Tập tin không phải ảnh hợp lệ')
    filename=secrets.token_hex(16)+'.jpg'
    im.save(STORAGE/'product_images'/filename,format='JPEG',quality=83)
    p.image_path=filename;audit(db,user,'PRODUCT_IMAGE',p.sku);db.commit()
    return {'image_url':'/media/'+filename}

@app.get('/api/packages',tags=['Packages'])
def packages(product_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    stmt=select(Package).order_by(Package.id.desc())
    if product_id:stmt=stmt.where(Package.product_id==product_id)
    data=[]
    for p in db.scalars(stmt):
        s=db.scalar(select(Stock).where(Stock.package_id==p.id))
        data.append({'id':p.id,'code':p.code,'product_id':p.product_id,'sku':p.product.sku,
          'product_name':p.product.name,'description':p.description,'active':p.active,
          'quantity':s.quantity if s else 0,'location_id':s.location_id if s else None,
          'qr':payload('K',p.code)})
    return data

@app.post('/api/packages',tags=['Packages'])
def add_package(body:PackageIn,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    p=db.get(Product,body.product_id)
    if not p or not p.active:fail(400,'Sản phẩm không hợp lệ')
    if db.scalar(select(Package).where(Package.code==body.code)):
        fail(409,'Mã kiện hàng đã tồn tại')
    x=Package(**body.model_dump());db.add(x);db.flush()
    db.add(QRCode(code=payload('K',x.code),package_id=x.id))
    audit(db,user,'PACKAGE_ADD',x.code);guard_commit(db)
    return {'id':x.id,'code':x.code,'qr':payload('K',x.code)}

@app.get('/api/stocks',tags=['Stock'])
def stocks(q:str='',db:Session=Depends(get_db),user:User=Depends(current_user)):
    stmt=select(Stock).where(Stock.quantity>0).order_by(Stock.product_id,Stock.location_id)
    return [stock_dict(db,s) for s in db.scalars(stmt) if not q or q.lower() in (db.get(Product,s.product_id).name+' '+db.get(Product,s.product_id).sku).lower()]

@app.post('/api/receipts/{kind}',tags=['Receipts'])
def create_receipt(kind:str,body:ReceiptIn,db:Session=Depends(get_db),user:User=Depends(current_user)):
    if kind.upper() not in ('IN','OUT'): fail(400,'Loại phiếu không hợp lệ')
    if kind.lower() not in permissions_for(user):
        fail(403,'Bạn chưa được cấp quyền lập phiếu này')
    return receipt_create(db,user,kind.upper(),body)

@app.get('/api/receipts',tags=['Receipts'])
def receipts(kind:str|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    stmt=select(Receipt).order_by(Receipt.created_at.desc(),Receipt.id.desc()).limit(200)
    grants=permissions_for(user)
    allowed=[k for k in ('IN','OUT') if k.lower() in grants or 'reports' in grants]
    stmt=stmt.where(Receipt.kind.in_(allowed))
    if kind:stmt=stmt.where(Receipt.kind==kind.upper())
    return [{'id':r.id,'code':r.code,'kind':r.kind,'note':r.note,
             'created_at':r.created_at.isoformat(),'created_by':r.created_by if user.role=='ADMIN' else None,
             'items':[{'product_id':i.product_id,'location_id':i.location_id,
                       'package_id':i.package_id,'quantity':i.quantity} for i in r.items]} for r in db.scalars(stmt)]

@app.post('/api/transfers',tags=['Stock'])
def transfer(body:TransferIn,db:Session=Depends(get_db),user:User=Depends(require_permission('transfer'))):
    return transfer_create(db,user,body)

@app.get('/api/movements',tags=['Stock'])
def movements(limit:int=Query(default=100,ge=1,le=1000),timeline:bool=False,
              db:Session=Depends(get_db),user:User=Depends(current_user)):
    grants=permissions_for(user)
    admin=user.role=='ADMIN'
    scope={'IN':'in','OUT':'out','TRANSFER_IN':'transfer','TRANSFER_OUT':'transfer','ADJUST':'count'}
    allowed=[k for k,g in scope.items() if g in grants or 'reports' in grants]
    events=[]
    places={x.id:location_dict(x)['label'] for x in db.scalars(select(Location))}
    codes={pid:(sku,'/media/'+path if path else None) for pid,sku,path in db.execute(select(Product.id,Product.sku,Product.image_path))}
    names=dict(db.execute(select(User.id,User.full_name)).all()) if admin else {}
    def append(ident,kind,pid,loc,pkg,n,ref,actor,at,dest=None):
        label=places[loc]+(' → '+places[dest] if dest else '')
        events.append(dict(id=ident,action=kind,sku=codes[pid][0],image_url=codes[pid][1],product_id=pid,
                           location_id=loc,location=label,package_id=pkg,delta=n,reference=ref,
                           user_id=actor if admin else None,actor=names.get(actor,''),
                           created_at=local(at).isoformat()))
    if timeline and 'TRANSFER_IN' in allowed:
        allowed=[k for k in allowed if not k.startswith('TRANSFER')]
        for tr,item in db.execute(select(Transfer,TransferItem).join(TransferItem)
                                  .order_by(Transfer.created_at.desc(),TransferItem.id.desc()).limit(limit)):
            append(item.id,'TRANSFER',item.product_id,item.from_location_id,item.package_id,
                   item.quantity,tr.code,tr.created_by,tr.created_at,item.to_location_id)
    for m in db.scalars(select(StockMovement).where(StockMovement.action.in_(allowed))
                        .order_by(StockMovement.created_at.desc(),StockMovement.id.desc()).limit(limit)):
        append(m.id,m.action,m.product_id,m.location_id,m.package_id,m.delta,m.reference,m.user_id,m.created_at)
    return sorted(events,key=lambda r:r['created_at'],reverse=True)[:limit]

@app.post('/api/counts/start/{location_id}',tags=['Count'])
def count_start(location_id:int,db:Session=Depends(get_db),user:User=Depends(require_permission('count'))):
    return start_count(db,user,location_id)

@app.get('/api/counts',tags=['Count'])
def counts(db:Session=Depends(get_db),user:User=Depends(require_permission('count'))):
    return [{'id':x.id,'code':x.code,'location_id':x.location_id,'status':x.status,
       'created_by':x.created_by if user.role=='ADMIN' else None,'created_at':local(x.created_at).isoformat(),
       'creator':db.get(User,x.created_by).full_name if user.role=='ADMIN' else '',
       'approver':db.get(User,x.approved_by).full_name if user.role=='ADMIN' and x.approved_by else '',
       'total':len(x.lines),'done':sum(line.actual is not None for line in x.lines),
       'diff':sum(line.actual is not None and line.expected!=line.actual for line in x.lines)} for x in db.scalars(select(CountSession).order_by(CountSession.created_at.desc(),CountSession.id.desc()))]

@app.get('/api/counts/{id}',tags=['Count'])
def count_detail(id:int,db:Session=Depends(get_db),user:User=Depends(require_permission('count'))):
    c=db.get(CountSession,id)
    if not c:fail(404,'Không tìm thấy phiếu')
    return {'id':c.id,'code':c.code,'status':c.status,'location_id':c.location_id,
            'lines':[{'id':x.id,'product_id':x.product_id,'sku':db.get(Product,x.product_id).sku,
                 'name':db.get(Product,x.product_id).name,'package_id':x.package_id,
                 'image_url':('/media/'+path if (path:=db.get(Product,x.product_id).image_path) else None),
                 'expected':x.expected,'actual':x.actual} for x in c.lines]}

@app.patch('/api/counts/{id}/lines/{line_id}',tags=['Count'])
def count_set(id:int,line_id:int,body:CountLineUpdate,db:Session=Depends(get_db),user:User=Depends(require_permission('count'))):
    from sqlalchemy import update
    db.execute(update(CountSession).where(CountSession.id==id).values(status=CountSession.status))
    c=db.get(CountSession,id);x=db.get(CountLine,line_id)
    if not c or not x or x.count_id!=c.id:fail(404,'Không tìm thấy dòng kiểm kê')
    if c.status!='OPEN':fail(400,'Phiếu đã duyệt hoặc đã hủy')
    x.actual=body.actual;audit(db,user,'COUNT_LINE',f'{c.code}:{line_id}={body.actual}');db.commit()
    return {'id':x.id,'actual':x.actual}

class CountUnexpected(BaseModel):
    product_id:int
    package_id:int|None=None
    actual:int=Field(ge=0)

@app.post('/api/counts/{id}/lines',tags=['Count'])
def count_add_unexpected(id:int,body:CountUnexpected,db:Session=Depends(get_db),user:User=Depends(require_permission('count'))):
    from sqlalchemy import update
    db.execute(update(CountSession).where(CountSession.id==id).values(status=CountSession.status))
    c=db.get(CountSession,id)
    if not c:fail(404,'Không tìm thấy phiếu kiểm kê')
    if c.status!='OPEN':fail(400,'Phiếu đã duyệt hoặc đã hủy')
    p=db.get(Product,body.product_id)
    if not p or not p.active:fail(400,'Sản phẩm không hợp lệ')
    if body.package_id is not None:
        pkg=db.get(Package,body.package_id)
        if not pkg or pkg.product_id!=p.id:fail(400,'Kiện hàng không hợp lệ')
    for line in c.lines:
        if line.product_id==p.id and line.package_id==body.package_id:
            fail(409,'Sản phẩm/kiện đã có trong phiếu')
    present=query_stock(db,p.id,c.location_id,body.package_id)
    if present and present.quantity>0:
        fail(409,'Tồn kho đã thay đổi; tạo lại phiếu kiểm kê')
    x=CountLine(count_id=c.id,product_id=p.id,location_id=c.location_id,
        package_id=body.package_id,expected=0,actual=body.actual)
    db.add(x);audit(db,user,'COUNT_UNEXPECTED',f'{c.code}:SP={p.sku};actual={body.actual}')
    db.commit();return {'id':x.id,'expected':0,'actual':x.actual}

@app.post('/api/counts/{id}/approve',tags=['Count'])
def count_approve(id:int,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    return approve_count(db,user,id)

@app.get('/api/qrs/lookup/{code:path}',tags=['QR'])
def qr_lookup(code:str,db:Session=Depends(get_db),user:User=Depends(current_user)):
    if code.startswith('KHOQR:L:'):
        parts=code.split(':')
        loc=db.get(Location,int(parts[2])) if len(parts)==4 and parts[2].isascii() and parts[2].isdigit() and len(parts[2])<19 else None
        if not loc or location_code(loc)!=code:fail(404,'Tem vị trí cũ hoặc không hợp lệ')
        return dict(kind='LOCATION',location=location_dict(loc),code=code)
    qr=db.scalar(select(QRCode).where(QRCode.code==code))
    if not qr:fail(404,'Không tìm thấy mã QR')
    if qr.product_id:
        p=db.get(Product,qr.product_id)
        info=summary_product(db,p)
        info['stock_by_location']=[stock_dict(db,s) for s in db.scalars(select(Stock).where(Stock.product_id==p.id,Stock.quantity>0))]
        return {'kind':'PRODUCT','code':code,'product':info}
    pkg=db.get(Package,qr.package_id);p=db.get(Product,pkg.product_id)
    row=db.scalar(select(Stock).where(Stock.package_id==pkg.id))
    return {'kind':'PACKAGE','code':code,'package':{'id':pkg.id,'code':pkg.code,'description':pkg.description,
       'quantity':row.quantity if row else 0,'location_id':row.location_id if row else None,
       'location':location_dict(db.get(Location,row.location_id))['label'] if row else None},
       'product':summary_product(db,p)}

@app.get('/api/qrs/product/{id}.png',tags=['QR'])
def qr_product_png(id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    p=db.get(Product,id)
    if not p:fail(404,'Sản phẩm không tồn tại')
    return response_bytes(png_data(payload('P',p.sku)),f'{p.sku}.png','image/png')

@app.get('/api/qrs/package/{id}.png',tags=['QR'])
def qr_package_png(id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    p=db.get(Package,id)
    if not p:fail(404,'Kiện không tồn tại')
    return response_bytes(png_data(payload('K',p.code)),f'{p.code}.png','image/png')

@app.post('/api/qrs/labels.pdf',tags=['QR'])
def qr_labels(body:BatchQR,db:Session=Depends(get_db),user:User=Depends(current_user)):
    if len(body.product_ids)+len(body.package_ids)>200:fail(400,'Tối đa 200 nhãn mỗi lần')
    labels=[]
    def add_label(value,code,name,condition):
        if not body.show_name:name=''
        if body.location:
            ids=db.scalars(select(Stock.location_id).where(condition,Stock.quantity>0).distinct()).all()
            if ids:
                name+= (' · ' if name else '')+(location_dict(db.get(Location,ids[0]))['label'] if len(ids)==1 else f'{len(ids)} vị trí')
        labels.append((value,code if body.show_code else '',name))
    for pid in body.product_ids:
        p=db.get(Product,pid)
        if p:add_label(payload('P',p.sku),p.sku,p.name,Stock.product_id==pid)
    for kid in body.package_ids:
        p=db.get(Package,kid)
        if p:add_label(payload('K',p.code),p.code,p.product.name,Stock.package_id==kid)
    if not labels:fail(400,'Chưa chọn sản phẩm/kiện để tạo nhãn')
    if len(labels)>200:fail(400,'Tối đa 200 nhãn mỗi lần')
    return response_bytes(labels_pdf(labels,body.compact,body.brand),'KhoQR_nhan_A4.pdf','application/pdf')

def get_stock_report(db):
    rows=[]
    for s in db.scalars(select(Stock).order_by(Stock.product_id,Stock.location_id)):
        if s.quantity<=0:continue
        p=db.get(Product,s.product_id);loc=db.get(Location,s.location_id)
        pkg=db.get(Package,s.package_id) if s.package_id else None
        rows.append((p.sku,p.name,p.category.name,p.unit.name,
          f'{loc.zone}/{loc.shelf}/{loc.bin}',pkg.code if pkg else 'Hàng rời',s.quantity,p.min_stock))
    return ['Mã SP','Sản phẩm','Danh mục','Đơn vị','Vị trí','Kiện','Tồn thực tế','Tồn tối thiểu'],rows

def get_movement_report(db,start=None,end=None):
    stmt=select(StockMovement).order_by(StockMovement.created_at.desc(),StockMovement.id.desc())
    if start:stmt=stmt.where(StockMovement.created_at>=datetime.combine(start,time.min,ZONE).astimezone(timezone.utc))
    if end:stmt=stmt.where(StockMovement.created_at<=datetime.combine(end,time.max,ZONE).astimezone(timezone.utc))
    rows=[]
    for m in db.scalars(stmt):
        p=db.get(Product,m.product_id);loc=db.get(Location,m.location_id)
        rows.append((m.id,local(m.created_at).strftime('%d/%m/%Y %H:%M'),m.action,p.sku,p.name,
                f'{loc.zone}/{loc.shelf}/{loc.bin}',m.delta,m.reference))
    return ['ID','Ngày giờ','Nghiệp vụ','Mã SP','Sản phẩm','Vị trí','Biến động','Phiếu'],rows

def get_receipt_report(db,start=None,end=None):
    stmt=select(Receipt).order_by(Receipt.created_at.desc(),Receipt.id.desc())
    if start:stmt=stmt.where(Receipt.created_at>=datetime.combine(start,time.min,ZONE).astimezone(timezone.utc))
    if end:stmt=stmt.where(Receipt.created_at<=datetime.combine(end,time.max,ZONE).astimezone(timezone.utc))
    rows=[]
    for r in db.scalars(stmt):
        rows.append((r.code,'Nhập' if r.kind=='IN' else 'Xuất',local(r.created_at).strftime('%d/%m/%Y %H:%M'),
           db.get(User,r.created_by).username,len(r.items),sum(x.quantity for x in r.items),r.note))
    return ['Mã phiếu','Loại','Ngày giờ','Tài khoản','Số dòng','Tổng SL','Ghi chú'],rows

def get_count_report(db,start=None,end=None):
    stmt=select(CountSession).order_by(CountSession.created_at.desc(),CountSession.id.desc())
    if start:stmt=stmt.where(CountSession.created_at>=datetime.combine(start,time.min,ZONE).astimezone(timezone.utc))
    if end:stmt=stmt.where(CountSession.created_at<=datetime.combine(end,time.max,ZONE).astimezone(timezone.utc))
    rows=[]
    for c in db.scalars(stmt):
        loc=db.get(Location,c.location_id)
        for line in c.lines:
            p=db.get(Product,line.product_id);pkg=db.get(Package,line.package_id) if line.package_id else None
            rows.append((c.code,c.status,local(c.created_at).strftime('%d/%m/%Y %H:%M'),
               f'{loc.zone}/{loc.shelf}/{loc.bin}',p.sku,p.name,pkg.code if pkg else 'Hàng rời',
               line.expected,line.actual,line.actual-line.expected if line.actual is not None else ''))
    return ['Mã kiểm kê','Trạng thái','Ngày','Vị trí','Mã SP','Tên sản phẩm','Kiện','Theo máy','Thực tế','Chênh lệch'],rows

@app.get('/api/reports/{report}.{ext}',tags=['Reports'])
def report(report:str,ext:str,start:date|None=None,end:date|None=None,
           db:Session=Depends(get_db),user:User=Depends(require_permission('reports'))):
    if report not in ('stock','movements','receipts','counts','value','slow') or ext not in ('xlsx','pdf','json','advice'):
        fail(404,'Loại báo cáo không tồn tại')
    if start and end and start>end:fail(400,'Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc')
    if report=='value':
        if user.role!='ADMIN':fail(403,'Chỉ quản trị viên được xem giá trị kho')
        title='GIÁ TRỊ TỒN KHO'
        headers=['Mã','Sản phẩm','ĐVT','Tồn','Giá (VND)','Thành tiền (VND)']
        rows=[(sku,name,u,n,v,n*v) for sku,name,u,n,v in (
            (p.sku,p.name,p.unit.name,qty,p.price_vnd) for p,qty in db.execute(
                select(Product,func.sum(Stock.quantity)).join(Stock).where(Product.active.is_(True),Stock.quantity>0).group_by(Product.id)))]
    elif report=='slow':
        title='TỒN LÂU TỪ 30 NGÀY'
        headers=['Mã','Sản phẩm','ĐVT','Tồn','Xuất cuối','Số ngày']
        rows=[]
        today=datetime.now(ZONE).date()
        for p,n in db.execute(select(Product,func.sum(Stock.quantity)).join(Stock).where(Product.active.is_(True),Stock.quantity>0).group_by(Product.id)):
            last=db.scalar(select(func.max(StockMovement.created_at)).where(StockMovement.product_id==p.id,StockMovement.action=='OUT'))
            first=db.scalar(select(func.min(StockMovement.created_at)).where(StockMovement.product_id==p.id,StockMovement.action=='IN'))
            if not (last or first):continue
            days=(today-local(last or first).date()).days
            if days>=30:rows.append((p.sku,p.name,p.unit.name,n,local(last).strftime('%d/%m/%Y') if last else 'Chưa xuất',days))
    elif report=='stock':headers,rows=get_stock_report(db);title='BÁO CÁO TỒN KHO HIỆN TẠI'
    elif report=='movements':headers,rows=get_movement_report(db,start,end);title='BÁO CÁO BIẾN ĐỘNG KHO'
    elif report=='receipts':headers,rows=get_receipt_report(db,start,end);title='BÁO CÁO PHIẾU NHẬP XUẤT'
    else:headers,rows=get_count_report(db,start,end);title='BÁO CÁO KIỂM KÊ'
    if report=='receipts' and user.role!='ADMIN':
        rows=[(*row[:3],'—',*row[4:]) for row in rows]
    if report not in ('stock','slow','value') and (start or end):
        title+=f' ({start.isoformat() if start else "..."} - {end.isoformat() if end else "..."})'
    if ext=='advice':
        from collections import Counter
        facts=[title,f'{len(rows)} dòng trong báo cáo.']
        conditions=[]
        if report=='movements':
            n=Counter(row[2] for row in rows)
            facts.append(f"Nhập {n['IN']} lượt, xuất {n['OUT']} lượt, điều chỉnh {n['ADJUST']} lượt.")
            if n['OUT']>n['IN']:conditions.append('Tần suất xuất cao hơn nhập.')
            if n['ADJUST']:conditions.append('Có điều chỉnh tồn.')
        elif report=='counts':
            diff=sum(r[-1] not in ('',0) for r in rows)
            facts.append(f'{diff} dòng chênh lệch.')
            if diff:conditions.append('Có chênh lệch kiểm kê.')
        elif report=='receipts':
            n=Counter(row[1] for row in rows)
            facts.append(f"Nhập {n['Nhập']} phiếu, xuất {n['Xuất']} phiếu.")
            if n['Xuất']>n['Nhập']:conditions.append('Có nhiều phiếu xuất hơn phiếu nhập.')
        elif report=='value':
            facts.append(f"Tổng giá trị {sum(r[-1] for r in rows):,} ₫.")
            conditions.append('Báo cáo giá trị theo đơn giá đã lưu.')
        elif report=='slow':
            conditions.append('Có hàng tồn lâu cần rà soát.')
        else:
            data=overview(db,user,'7',None,None,'entries','','')
            facts.extend(data['notes'])
            if data['low_stock_count']:conditions.append('Hàng chạm ngưỡng tồn.')
        db.rollback()
        if rows:
            result=chat_reply('Gợi ý một bước kiểm tra cho quản lý, không đưa số liệu.',[],
                              ' '.join(conditions) or 'Đối chiếu phiếu và số liệu kho.')
            advice=result.partition('Gợi ý AI: ')[2]
            if advice and 'duyệt' not in advice.casefold():facts.append('Gợi ý AI · '+advice)
        return dict(text='\n\n'.join(facts))
    if ext=='json':return dict(title=title,headers=headers,rows=rows)
    if ext=='xlsx':return response_bytes(spreadsheet(title,headers,rows),f'KhoQR_{report}.xlsx',
       'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    return response_bytes(printable_pdf(title,headers,rows),f'KhoQR_{report}.pdf','application/pdf')

class ChatTurn(BaseModel):
    question: str = Field(max_length=300)
    reply: str = Field(max_length=600)


class ChatQuestion(BaseModel):
    selected: str | None = Field(default=None,max_length=80)
    history: list[ChatTurn] = Field(default_factory=list,max_length=4)
    question: str = Field(min_length=1,max_length=300)


@app.post('/api/assistant',tags=['Assistant'])
def chat(body:ChatQuestion,db:Session=Depends(get_db),user:User=Depends(current_user)):
    from backend.insights import insights
    return insights(db,user,body.question,body.history,body.selected,respond)


@app.get('/api/map/activity')
def map_activity(db:Session=Depends(get_db),user:User=Depends(current_user)):
    from backend.insights import activity
    from backend.warehouse_chat import chat_grants
    if not set(chat_grants(user)).intersection({'in','out','reports'}):
        raise HTTPException(403,'Bạn chưa có quyền xem hoạt động nhập xuất.')
    return activity(db,user,by_location=True)


@app.get('/api/dashboard/advice',tags=['Dashboard'])
def dashboard_advice(db:Session=Depends(get_db),user:User=Depends(current_user)):
    data = overview(db,user,'7',None,None,'entries','','')
    # Send only server-defined operational conditions, never raw product/actor names.
    conditions = []
    if any(a['page']=='count' and a['level']==0 for a in data['alerts']):
        conditions.append('Phiếu kiểm kê đang có chênh lệch, chưa duyệt.')
    if any(p['quantity']==0 for p in data['low_stock']):
        conditions.append('Có mặt hàng hết tồn.')
    if data['low_stock']:
        conditions.append('Có mặt hàng chạm ngưỡng tồn tối thiểu.')
    if data.get('pending'):
        conditions.append('Có phiếu kiểm kê chờ duyệt.')
    if any(a['level']==2 for a in data['alerts']):
        conditions.append('Có mặt hàng lâu chưa xuất.')
    facts = ' '.join(conditions[:2]) or 'Chưa ghi nhận vấn đề cần xử lý khẩn cấp.'
    db.rollback()  # Release the read transaction before local inference.
    result = chat_reply('Gợi ý một bước kiểm tra thủ công, không duyệt hoặc sửa dữ liệu, tối đa một câu.', [], facts)
    advice = result.partition('Gợi ý AI: ')[2]
    if 'duyệt' in advice.casefold() or len(advice)>250:
        # The assistant must never recommend approving unverified discrepancies.
        advice = ''
    return {'advice': advice, 'notes':data['notes']}


@app.get('/api/dashboard',tags=['Dashboard'])
def dashboard(span: Literal['1','7','30','6m','12m','custom']='6m',
              start:date|None=None,end:date|None=None,
              metric:Literal['entries','receipts','quantity']='entries',
              unit:str='',sku:str='',db:Session=Depends(get_db),user:User=Depends(current_user)):
    return overview(db,user,span,start,end,metric,unit,sku)


@app.get('/api/audit',tags=['Audit'])
def audits(db:Session=Depends(get_db),user:User=Depends(admin_only)):
    return [{'id':x.id,'username':db.get(User,x.user_id).username,'action':x.action,'detail':x.detail,
      'created_at':x.created_at.isoformat()} for x in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc(),AuditLog.id.desc()).limit(300))]

@app.post('/api/backup',tags=['Backup'])
def backup(db:Session=Depends(get_db),user:User=Depends(admin_only)):
    db.commit()
    folder=STORAGE/'backups';folder.mkdir(parents=True,exist_ok=True)
    dest=folder/f'KhoQR_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.db'
    source=sqlite3.connect(str(DB_PATH));target=sqlite3.connect(str(dest))
    try:source.backup(target)
    finally:source.close();target.close()
    import zipfile
    with zipfile.ZipFile(dest.with_suffix('.zip'),'x',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(dest,'quanlykho.db')
        for image in (STORAGE/'product_images').iterdir():
            if image.is_file() and not image.is_symlink():
                archive.write(image,'product_images/'+image.name)
    audit(db,user,'BACKUP',dest.name);db.commit()
    return {'name':dest.name,'size':dest.stat().st_size,'message':'Sao lưu hoàn tất'}

@app.get('/api/backup/download/{filename}',tags=['Backup'])
def backup_download(filename:str,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    # Only basename matching our own generated backups can be downloaded.
    if '/' in filename or '\\' in filename or not filename.startswith('KhoQR_') or not filename.endswith(('.db','.zip')):
        fail(400,'Tên file không hợp lệ')
    dest=STORAGE/'backups'/filename
    if not dest.is_file():fail(404,'Không tìm thấy bản sao lưu')
    return FileResponse(dest,filename=filename,media_type='application/octet-stream')
