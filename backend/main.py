"""KhoQR API and Mobile Web. Run: uvicorn backend.main:app --host 0.0.0.0 --port 8000"""
import io, os, secrets, sqlite3
from pathlib import Path
from datetime import datetime, date, time, timedelta, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, func, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from backend.database import ROOT, DB_PATH, SessionLocal, get_db, init_db
from backend.models import (User,Category,Unit,Location,Product,Package,QRCode,Stock,
    Receipt,ReceiptItem,StockMovement,CountSession,CountLine,AuditLog,Transfer)
from backend.schemas import (LoginIn,UserCreate,NamedIn,LocationIn,ProductIn,ProductEdit,
                             PackageIn,ReceiptIn,TransferIn,CountLineUpdate,BatchQR)
from backend.security import manager,operator,current_user,admin_only,check_password,hash_password,make_token
from backend.core import open_count_for_update,audit,fail,receipt_create,transfer_create,start_count,approve_count,query_stock
from backend.qr_utils import png_data,labels_pdf,payload
from backend.reports import spreadsheet,printable_pdf

@asynccontextmanager
async def lifespan(app:FastAPI):
    init_db()
    yield
app=FastAPI(title='KhoQR API',version='1.0.0',lifespan=lifespan)
BACKUPS=ROOT/'storage'/'backups'
if DB_PATH.name=='demo.db': BACKUPS=BACKUPS/'demo'
app.mount('/static',StaticFiles(directory=str(ROOT/'mobile_web'/'static')),name='static')
(ROOT/'storage'/'product_images').mkdir(parents=True,exist_ok=True)
app.mount('/media',StaticFiles(directory=str(ROOT/'storage'/'product_images')),name='media')

@app.get('/',include_in_schema=False)
def mobile_home():return FileResponse(ROOT/'mobile_web'/'templates'/'index.html')

@app.get('/api/health')
def health():return {'status':'ok','db':'sqlite','message':'KhoQR server running'}

def summary_product(db,p,user):
    total=db.scalar(select(func.coalesce(func.sum(Stock.quantity),0)).where(Stock.product_id==p.id)) or 0
    qr=db.scalar(select(QRCode).where(QRCode.product_id==p.id))
    return {'id':p.id,'sku':p.sku,'name':p.name,'category_id':p.category_id,'category':p.category.name,
       'unit_id':p.unit_id,'unit':p.unit.name,'min_stock':p.min_stock,'price_vnd':p.price_vnd if user.role in ('ADMIN','QUAN_LY') else None,
       'description':p.description,'image_url':('/media/'+p.image_path if p.image_path else None),
       'active':p.active,'quantity':total,'qr':qr.code if qr else None}

def location_dict(x):return {'id':x.id,'zone':x.zone,'shelf':x.shelf,'bin':x.bin,'label':f'{x.zone} / {x.shelf} / {x.bin}'}

def stock_dict(db,s):
    p=db.get(Product,s.product_id);loc=db.get(Location,s.location_id)
    pkg=db.get(Package,s.package_id) if s.package_id else None
    return {'id':s.id,'product_id':s.product_id,'sku':p.sku,'name':p.name,
        'location_id':s.location_id,'location':location_dict(loc)['label'],
        'package_id':s.package_id,'package_code':pkg.code if pkg else None,
        'quantity':s.quantity,'unit':p.unit.name}

def guard_commit(db):
    try:db.commit()
    except IntegrityError:
        db.rollback();fail(409,'Dữ liệu đã tồn tại hoặc vi phạm ràng buộc')

def response_bytes(content,filename,media_type):
    return StreamingResponse(io.BytesIO(content),media_type=media_type,
           headers={'Content-Disposition':f'attachment; filename="{filename}"'})

@app.post('/api/auth/login',tags=['Auth'])
def login(body:LoginIn,db:Session=Depends(get_db)):
    user=db.scalar(select(User).where(User.username==body.username))
    if not user or not user.active or not check_password(body.password,user.password_hash):
        if user: audit(db,user,'LOGIN_FAILED','Đăng nhập không thành công');db.commit()
        fail(401,'Tên đăng nhập hoặc mật khẩu không đúng')
    audit(db,user,'LOGIN',user.username);db.commit()
    return {'access_token':make_token(user),'token_type':'bearer',
            'user':{'id':user.id,'username':user.username,'full_name':user.full_name,'role':user.role}}

@app.get('/api/auth/me',tags=['Auth'])
def me(user:User=Depends(current_user)):
    return {'id':user.id,'username':user.username,'full_name':user.full_name,'role':user.role}

@app.get('/api/users',tags=['Users'])
def users(db:Session=Depends(get_db),user:User=Depends(admin_only)):
    return [{'id':u.id,'username':u.username,'full_name':u.full_name,'role':u.role,'active':u.active} for u in db.scalars(select(User).order_by(User.id))]

@app.post('/api/users',tags=['Users'])
def add_user(body:UserCreate,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    if body.role not in ('ADMIN','NHAN_VIEN','QUAN_LY','KIEM_KE'):fail(400,'Vai trò không hợp lệ')
    if len(body.username.strip())<3 or len(body.full_name.strip())<2:fail(400,'Tên quá ngắn')
    u=User(username=body.username.strip(),full_name=body.full_name.strip(),password_hash=hash_password(body.password),role=body.role)
    db.add(u);audit(db,user,'USER_CREATE',u.username);guard_commit(db)
    return {'id':u.id,'username':u.username}

@app.patch('/api/users/{id}/toggle',tags=['Users'])
def toggle_user(id:int,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    u=db.get(User,id)
    if not u:fail(404,'Không tìm thấy tài khoản')
    if u.id==user.id or u.username=='anhbao':fail(400,'Không thể tự khóa tài khoản đang dùng')
    u.active=not u.active;audit(db,user,'USER_TOGGLE',u.username);db.commit()
    return {'id':u.id,'active':u.active}

@app.get('/api/categories',tags=['Catalog'])
def categories(db:Session=Depends(get_db),user:User=Depends(current_user)):
    return [{'id':x.id,'name':x.name} for x in db.scalars(select(Category).order_by(Category.name))]

@app.post('/api/categories',tags=['Catalog'])
def add_category(body:NamedIn,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=Category(name=body.name.strip());db.add(x);audit(db,user,'CATEGORY_ADD',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.get('/api/units',tags=['Catalog'])
def units(db:Session=Depends(get_db),user:User=Depends(current_user)):
    return [{'id':x.id,'name':x.name} for x in db.scalars(select(Unit).order_by(Unit.id))]

@app.post('/api/units',tags=['Catalog'])
def add_unit(body:NamedIn,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=Unit(name=body.name.strip());db.add(x);audit(db,user,'UNIT_ADD',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.put('/api/categories/{id}',tags=['Catalog'])
def edit_category(id:int,body:NamedIn,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=db.get(Category,id)
    if not x:fail(404,'Không có danh mục')
    x.name=body.name.strip();audit(db,user,'CATEGORY_EDIT',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.delete('/api/categories/{id}',tags=['Catalog'])
def delete_category(id:int,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=db.get(Category,id)
    if not x:fail(404,'Không có danh mục')
    if db.scalar(select(Product.id).where(Product.category_id==id).limit(1)):
        fail(409,'Danh mục đang có sản phẩm, không thể xóa')
    db.delete(x);audit(db,user,'CATEGORY_DELETE',x.name);guard_commit(db)
    return {'ok':True}

@app.put('/api/units/{id}',tags=['Catalog'])
def edit_unit(id:int,body:NamedIn,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=db.get(Unit,id)
    if not x:fail(404,'Không có đơn vị')
    x.name=body.name.strip();audit(db,user,'UNIT_EDIT',x.name);guard_commit(db)
    return {'id':x.id,'name':x.name}

@app.delete('/api/units/{id}',tags=['Catalog'])
def delete_unit(id:int,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=db.get(Unit,id)
    if not x:fail(404,'Không có đơn vị')
    if db.scalar(select(Product.id).where(Product.unit_id==id).limit(1)):
        fail(409,'Đơn vị đang được sử dụng, không thể xóa')
    db.delete(x);audit(db,user,'UNIT_DELETE',x.name);guard_commit(db)
    return {'ok':True}

@app.get('/api/locations',tags=['Location'])
def locations(db:Session=Depends(get_db),user:User=Depends(current_user)):
    return [location_dict(x) for x in db.scalars(select(Location).order_by(Location.zone,Location.shelf,Location.bin))]

@app.post('/api/locations',tags=['Location'])
def add_location(body:LocationIn,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=Location(zone=body.zone.strip(),shelf=body.shelf.strip(),bin=body.bin.strip());db.add(x)
    audit(db,user,'LOCATION_ADD',f'{x.zone}/{x.shelf}/{x.bin}');guard_commit(db)
    return location_dict(x)

@app.put('/api/locations/{id}',tags=['Location'])
def edit_location(id:int,body:LocationIn,db:Session=Depends(get_db),user:User=Depends(manager)):
    x=db.get(Location,id)
    if not x:fail(404,'Vị trí không tồn tại')
    x.zone=body.zone.strip();x.shelf=body.shelf.strip();x.bin=body.bin.strip()
    audit(db,user,'LOCATION_EDIT',f'{x.zone}/{x.shelf}/{x.bin}');guard_commit(db)
    return location_dict(x)

@app.delete('/api/locations/{id}',tags=['Location'])
def delete_location(id:int,db:Session=Depends(get_db),user:User=Depends(manager)):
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
    return [summary_product(db,x,user) for x in db.scalars(stmt)]

@app.post('/api/products',tags=['Products'])
def add_product(body:ProductIn,db:Session=Depends(get_db),user:User=Depends(manager)):
    if not db.get(Category,body.category_id) or not db.get(Unit,body.unit_id):fail(400,'Danh mục hoặc đơn vị không tồn tại')
    if db.scalar(select(Product).where(Product.sku==body.sku)):
        fail(409,'Mã sản phẩm đã tồn tại')
    p=Product(**body.model_dump());db.add(p);db.flush()
    db.add(QRCode(code=payload('P',p.sku),product_id=p.id));audit(db,user,'PRODUCT_ADD',p.sku)
    guard_commit(db)
    return summary_product(db,p,user)

@app.get('/api/products/{id}',tags=['Products'])
def get_product(id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    p=db.get(Product,id)
    if not p:fail(404,'Không tìm thấy sản phẩm')
    data=summary_product(db,p,user)
    data['stock_by_location']=[stock_dict(db,s) for s in db.scalars(select(Stock).where(Stock.product_id==id,Stock.quantity>0))]
    return data

@app.put('/api/products/{id}',tags=['Products'])
def edit_product(id:int,body:ProductEdit,db:Session=Depends(get_db),user:User=Depends(manager)):
    p=db.get(Product,id)
    if not p:fail(404,'Không tìm thấy sản phẩm')
    for key,value in body.model_dump(exclude_unset=True).items():
        if value is not None:setattr(p,key,value)
    audit(db,user,'PRODUCT_EDIT',p.sku);guard_commit(db)
    return summary_product(db,p,user)

@app.post('/api/products/{id}/image',tags=['Products'])
async def upload_image(id:int,image:UploadFile=File(...),db:Session=Depends(get_db),user:User=Depends(manager)):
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
    im.save(ROOT/'storage'/'product_images'/filename,format='JPEG',quality=83)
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
def add_package(body:PackageIn,db:Session=Depends(get_db),user:User=Depends(manager)):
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
def create_receipt(kind:str,body:ReceiptIn,db:Session=Depends(get_db),user:User=Depends(operator)):
    return receipt_create(db,user,kind.upper(),body)

@app.get('/api/receipts',tags=['Receipts'])
def receipts(kind:str|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    stmt=select(Receipt).order_by(Receipt.id.desc()).limit(200)
    if kind:stmt=stmt.where(Receipt.kind==kind.upper())
    return [{'id':r.id,'code':r.code,'kind':r.kind,'note':r.note,
             'created_at':r.created_at.isoformat(),'created_by':r.created_by,
             'items':[{'product_id':i.product_id,'location_id':i.location_id,
                       'package_id':i.package_id,'quantity':i.quantity} for i in r.items]} for r in db.scalars(stmt)]

@app.post('/api/transfers',tags=['Stock'])
def transfer(body:TransferIn,db:Session=Depends(get_db),user:User=Depends(operator)):
    return transfer_create(db,user,body)

@app.get('/api/movements',tags=['Stock'])
def movements(limit:int=Query(default=100,ge=1,le=1000),db:Session=Depends(get_db),user:User=Depends(current_user)):
    rows=db.scalars(select(StockMovement).order_by(StockMovement.id.desc()).limit(limit))
    return [{'id':m.id,'action':m.action,'sku':db.get(Product,m.product_id).sku,'product_id':m.product_id,
      'location_id':m.location_id,'package_id':m.package_id,'delta':m.delta,'reference':m.reference,
      'user_id':m.user_id,'created_at':m.created_at.isoformat()} for m in rows]

@app.post('/api/counts/start/{location_id}',tags=['Count'])
def count_start(location_id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    return start_count(db,user,location_id)

@app.get('/api/counts',tags=['Count'])
def counts(db:Session=Depends(get_db),user:User=Depends(current_user)):
    return [{'id':x.id,'code':x.code,'location_id':x.location_id,'status':x.status,
       'created_by':x.created_by,'created_at':x.created_at.isoformat()} for x in db.scalars(select(CountSession).order_by(CountSession.id.desc()))]

@app.get('/api/counts/{id}',tags=['Count'])
def count_detail(id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    c=db.get(CountSession,id)
    if not c:fail(404,'Không tìm thấy phiếu')
    return {'id':c.id,'code':c.code,'status':c.status,'location_id':c.location_id,
            'lines':[{'id':x.id,'product_id':x.product_id,'sku':db.get(Product,x.product_id).sku,
                 'name':db.get(Product,x.product_id).name,'package_id':x.package_id,
                 'expected':x.expected,'actual':x.actual} for x in c.lines]}

@app.patch('/api/counts/{id}/lines/{line_id}',tags=['Count'])
def count_set(id:int,line_id:int,body:CountLineUpdate,db:Session=Depends(get_db),user:User=Depends(current_user)):
    c=open_count_for_update(db,id);x=db.get(CountLine,line_id)
    if not c or not x or x.count_id!=c.id:fail(404,'Không tìm thấy dòng kiểm kê')
    x.actual=body.actual;audit(db,user,'COUNT_LINE',f'{c.code}:{line_id}={body.actual}');db.commit()
    return {'id':x.id,'actual':x.actual}

class CountUnexpected(BaseModel):
    product_id:int
    package_id:int|None=None
    actual:int=Field(ge=0)

@app.post('/api/counts/{id}/lines',tags=['Count'])
def count_add_unexpected(id:int,body:CountUnexpected,db:Session=Depends(get_db),user:User=Depends(current_user)):
    c=open_count_for_update(db,id)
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

@app.post('/api/counts/{id}/cancel', tags=['Count'])
def cancel_count(id: int, db: Session = Depends(get_db), user: User = Depends(manager)):
    session = open_count_for_update(db, id)
    session.status = 'CANCELLED'
    audit(db, user, 'COUNT_CANCEL', session.code)
    db.commit()
    return {'id': id, 'status': session.status}


@app.post('/api/counts/{id}/approve',tags=['Count'])
def count_approve(id:int,db:Session=Depends(get_db),user:User=Depends(manager)):
    return approve_count(db,user,id)

@app.get('/api/qrs/lookup/{code:path}',tags=['QR'])
def qr_lookup(code:str,db:Session=Depends(get_db),user:User=Depends(current_user)):
    if code.startswith('KHOQR:L:') and code[8:].isdigit():
        loc=db.get(Location,int(code[8:]))
        if not loc:fail(404,'Không tìm thấy vị trí')
        return {'kind':'LOCATION','location':location_dict(loc)}
    qr=db.scalar(select(QRCode).where(QRCode.code==code))
    if not qr:fail(404,'Không tìm thấy mã QR')
    if qr.product_id:
        p=db.get(Product,qr.product_id)
        info=summary_product(db,p,user)
        info['stock_by_location']=[stock_dict(db,s) for s in db.scalars(select(Stock).where(Stock.product_id==p.id,Stock.quantity>0))]
        return {'kind':'PRODUCT','code':code,'product':info}
    pkg=db.get(Package,qr.package_id);p=db.get(Product,pkg.product_id)
    row=db.scalar(select(Stock).where(Stock.package_id==pkg.id))
    return {'kind':'PACKAGE','code':code,'package':{'id':pkg.id,'code':pkg.code,'description':pkg.description,
       'quantity':row.quantity if row else 0,'location_id':row.location_id if row else None,
       'location':location_dict(db.get(Location,row.location_id))['label'] if row else None},
       'product':summary_product(db,p,user)}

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
    labels=[]
    for pid in body.product_ids:
        p=db.get(Product,pid)
        if p:labels.append((payload('P',p.sku),p.sku,p.name))
    for kid in body.package_ids:
        p=db.get(Package,kid)
        if p:labels.append((payload('K',p.code),p.code,p.product.name))
    if not labels:fail(400,'Chưa chọn sản phẩm/kiện để tạo nhãn')
    if len(labels)>200:fail(400,'Tối đa 200 nhãn mỗi lần')
    return response_bytes(labels_pdf(labels),'KhoQR_nhan_A4.pdf','application/pdf')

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
    stmt=select(StockMovement).order_by(StockMovement.id.desc())
    if start:stmt=stmt.where(StockMovement.created_at>=datetime.combine(start,time.min))
    if end:stmt=stmt.where(StockMovement.created_at<=datetime.combine(end,time.max))
    rows=[]
    for m in db.scalars(stmt):
        p=db.get(Product,m.product_id);loc=db.get(Location,m.location_id)
        rows.append((m.id,m.created_at.strftime('%d/%m/%Y %H:%M'),m.action,p.sku,p.name,
                f'{loc.zone}/{loc.shelf}/{loc.bin}',m.delta,m.reference))
    return ['ID','Ngày giờ','Nghiệp vụ','Mã SP','Sản phẩm','Vị trí','Biến động','Phiếu'],rows

def get_receipt_report(db,start=None,end=None):
    stmt=select(Receipt).order_by(Receipt.id.desc())
    if start:stmt=stmt.where(Receipt.created_at>=datetime.combine(start,time.min))
    if end:stmt=stmt.where(Receipt.created_at<=datetime.combine(end,time.max))
    rows=[]
    for r in db.scalars(stmt):
        rows.append((r.code,'Nhập' if r.kind=='IN' else 'Xuất',r.created_at.strftime('%d/%m/%Y %H:%M'),
           db.get(User,r.created_by).username,len(r.items),sum(x.quantity for x in r.items),r.note))
    return ['Mã phiếu','Loại','Ngày giờ','Tài khoản','Số dòng','Tổng SL','Ghi chú'],rows

def get_count_report(db,start=None,end=None):
    stmt=select(CountSession).order_by(CountSession.id.desc())
    if start:stmt=stmt.where(CountSession.created_at>=datetime.combine(start,time.min))
    if end:stmt=stmt.where(CountSession.created_at<=datetime.combine(end,time.max))
    rows=[]
    for c in db.scalars(stmt):
        loc=db.get(Location,c.location_id)
        for line in c.lines:
            p=db.get(Product,line.product_id);pkg=db.get(Package,line.package_id) if line.package_id else None
            rows.append((c.code,c.status,c.created_at.strftime('%d/%m/%Y %H:%M'),
               f'{loc.zone}/{loc.shelf}/{loc.bin}',p.sku,p.name,pkg.code if pkg else 'Hàng rời',
               line.expected,line.actual,line.actual-line.expected if line.actual is not None else ''))
    return ['Mã kiểm kê','Trạng thái','Ngày','Vị trí','Mã SP','Tên sản phẩm','Kiện','Theo máy','Thực tế','Chênh lệch'],rows

@app.get('/api/reports/{report}.{ext}',tags=['Reports'])
def report(report:str,ext:str,start:date|None=None,end:date|None=None,
           db:Session=Depends(get_db),user:User=Depends(manager)):
    if report not in ('stock','movements','receipts','counts') or ext not in ('xlsx','pdf'):
        fail(404,'Loại báo cáo không tồn tại')
    if start and end and start>end:fail(400,'Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc')
    if report=='stock':headers,rows=get_stock_report(db);title='BÁO CÁO TỒN KHO HIỆN TẠI'
    elif report=='movements':headers,rows=get_movement_report(db,start,end);title='BÁO CÁO BIẾN ĐỘNG KHO'
    elif report=='receipts':headers,rows=get_receipt_report(db,start,end);title='BÁO CÁO PHIẾU NHẬP XUẤT'
    else:headers,rows=get_count_report(db,start,end);title='BÁO CÁO KIỂM KÊ'
    if report!='stock' and (start or end):
        title+=f' ({start.isoformat() if start else "..."} - {end.isoformat() if end else "..."})'
    if ext=='xlsx':return response_bytes(spreadsheet(title,headers,rows),f'KhoQR_{report}.xlsx',
       'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    return response_bytes(printable_pdf(title,headers,rows),f'KhoQR_{report}.pdf','application/pdf')

@app.get('/api/dashboard',tags=['Dashboard'])
def dashboard(db:Session=Depends(get_db),user:User=Depends(current_user)):
    prods=list(db.scalars(select(Product).where(Product.active.is_(True))))
    totals={p.id:int(db.scalar(select(func.coalesce(func.sum(Stock.quantity),0)).where(Stock.product_id==p.id)) or 0) for p in prods}
    movements=list(db.scalars(select(StockMovement).order_by(StockMovement.id.desc())))
    month=datetime.now(timezone(timedelta(hours=7))).strftime('%Y-%m')
    incoming=sum(m.delta for m in movements if m.action=='IN' and (m.created_at+timedelta(hours=7)).strftime('%Y-%m')==month)
    outgoing=sum(-m.delta for m in movements if m.action=='OUT' and (m.created_at+timedelta(hours=7)).strftime('%Y-%m')==month)
    incoming_entries=sum(1 for m in movements if m.action=='IN' and (m.created_at+timedelta(hours=7)).strftime('%Y-%m')==month)
    outgoing_entries=sum(1 for m in movements if m.action=='OUT' and (m.created_at+timedelta(hours=7)).strftime('%Y-%m')==month)
    chart=[]
    now=datetime.now(timezone(timedelta(hours=7)))
    for offset in range(5,-1,-1):
        year=now.year;mon=now.month-offset
        while mon<=0:mon+=12;year-=1
        tag=f'{year:04d}-{mon:02d}'
        chart.append({'month':tag,'nhap':sum(1 for m in movements if m.action=='IN' and (m.created_at+timedelta(hours=7)).strftime('%Y-%m')==tag),
                      'xuat':sum(1 for m in movements if m.action=='OUT' and (m.created_at+timedelta(hours=7)).strftime('%Y-%m')==tag)})
    low=[{'sku':p.sku,'name':p.name,'quantity':totals[p.id],'min_stock':p.min_stock} for p in prods if totals[p.id]<=p.min_stock]
    unit_totals={}
    for p in prods:unit_totals[p.unit.name]=unit_totals.get(p.unit.name,0)+totals[p.id]
    recent=[{'action':m.action,'sku':db.get(Product,m.product_id).sku,'delta':m.delta,
              'created_at':m.created_at.isoformat()} for m in movements[:8]]
    return {'product_count':len(prods),'package_count':db.scalar(select(func.count(Package.id))) or 0,
      'stock_total':sum(totals.values()),'stock_by_unit':unit_totals,'incoming_month':incoming,'outgoing_month':outgoing,
      'incoming_entries':incoming_entries,'outgoing_entries':outgoing_entries,
      'low_stock':low[:20],'chart':chart,'recent':recent}

@app.get('/api/audit',tags=['Audit'])
def audits(db:Session=Depends(get_db),user:User=Depends(manager)):
    return [{'id':x.id,'username':db.get(User,x.user_id).username,'action':x.action,'detail':x.detail,
      'created_at':x.created_at.isoformat()} for x in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(300))]

@app.post('/api/backup',tags=['Backup'])
def backup(db:Session=Depends(get_db),user:User=Depends(admin_only)):
    db.commit()
    folder=BACKUPS;folder.mkdir(parents=True,exist_ok=True)
    dest=folder/f'KhoQR_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.db'
    source=sqlite3.connect(str(DB_PATH));target=sqlite3.connect(str(dest))
    try:source.backup(target)
    finally:source.close();target.close()
    audit(db,user,'BACKUP',dest.name);db.commit()
    return {'name':dest.name,'size':dest.stat().st_size,'message':'Sao lưu hoàn tất'}

@app.get('/api/backup/download/{filename}',tags=['Backup'])
def backup_download(filename:str,db:Session=Depends(get_db),user:User=Depends(admin_only)):
    # Only basename matching our own generated backups can be downloaded.
    if '/' in filename or '\\' in filename or not filename.startswith('KhoQR_') or not filename.endswith('.db'):
        fail(400,'Tên file không hợp lệ')
    dest=BACKUPS/filename
    if not dest.is_file():fail(404,'Không tìm thấy bản sao lưu')
    return FileResponse(dest,filename=filename,media_type='application/octet-stream')

from backend.smart import router
app.include_router(router)
