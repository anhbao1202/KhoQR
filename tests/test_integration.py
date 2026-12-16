"""End-to-end API smoke tests: run with pytest from project root."""
import os, tempfile, io
# Must be set before backend.database/main imports.
_test_dir=tempfile.TemporaryDirectory(prefix='khoqr-tests-')
os.environ['KHOQR_DB_PATH']=os.path.join(_test_dir.name,'workflow.db')
os.environ['KHOQR_STORAGE']=os.path.join(_test_dir.name,'storage')
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from backend.main import app
from backend.database import SessionLocal, engine
from backend.models import User
from backend.security import hash_password


def teardown_module():
    engine.dispose()
    _test_dir.cleanup()


def test_employee_permissions():
    with TestClient(app) as client:
        with SessionLocal() as db:
            owner=User(username='owner',full_name='Owner',role='ADMIN',password_hash=hash_password('test-admin'))
            db.add(owner)
            db.commit()
            owner_id=owner.id

        def login(name, password):
            data=client.post('/api/auth/login',json={'username':name,'password':password}).json()
            return {'Authorization':'Bearer '+data['access_token']}

        admin=login('owner','test-admin')
        created=client.post('/api/users',headers=admin,json={
            'username':'viewer','password':'test-view','full_name':'Viewer'})
        url=f"/api/users/{created.json()['id']}/permissions"
        staff=login('viewer','test-view')
        assert client.get('/api/auth/me',headers=staff).json()['permissions']==[]
        assert client.get('/api/stocks',headers=staff).status_code==200
        assert client.post('/api/assistant',json={'question':'Tổng quan kho'}).status_code in (401,403)
        assert client.post('/api/assistant',headers=staff,json={'question':'a'*301}).status_code==422
        assert 'loại sản phẩm' in client.post('/api/assistant',headers=staff,json={'question':'Tong quan kho'}).json()['answer']
        item={'product_id':99999,'location_id':1,'quantity':1}
        for path in ('/api/receipts/in','/api/receipts/OUT'):
            assert client.post(path,headers=staff,json={'items':[item]}).status_code==403
        transfer=dict(product_id=1,from_location_id=1,to_location_id=2,quantity=1)
        assert client.post('/api/transfers',headers=staff,json={'items':[transfer]}).status_code==403
        assert client.get('/api/counts',headers=staff).status_code==403
        assert client.get('/api/reports/stock.xlsx',headers=staff).status_code==403
        grants={'permissions':['in','count','reports']}
        assert client.patch(url,headers=staff,json=grants).status_code==403
        assert client.patch(url,headers=admin,json={'permissions':['admin']}).status_code==422
        assert client.patch(f'/api/users/{owner_id}/permissions',headers=admin,json=grants).status_code==400
        assert client.patch(url,headers=admin,json=grants).status_code==200
        assert client.get('/api/counts',headers=staff).status_code==200
        assert client.get('/api/reports/stock.xlsx',headers=staff).status_code==200
        assert client.post('/api/counts/1/approve',headers=staff).status_code==403
        assert client.post('/api/receipts/IN',headers=staff,json={'items':[item]}).status_code==404
        assert client.post('/api/receipts/OUT',headers=staff,json={'items':[item]}).status_code==403
        assert client.patch(url,headers=admin,json={'permissions':[]}).status_code==200
        assert client.get('/api/counts',headers=staff).status_code==403
        assert any(x['action']=='USER_PERMISSIONS' for x in client.get('/api/audit',headers=admin).json())


def test_full_khoqr_flow():
    with TestClient(app) as c:
        with SessionLocal() as s:
            s.add(User(username='admin',full_name='Tester',role='ADMIN',password_hash=hash_password('pass12345')))
            s.commit()
        r=c.post('/api/auth/login',json={'username':'admin','password':'pass12345'})
        assert r.status_code==200,r.text
        auth={'Authorization':'Bearer '+r.json()['access_token']}
        def req(method,path,data=None,expect=200):
            r=c.request(method,path,headers=auth,json=data)
            assert r.status_code==expect,(method,path,r.status_code,r.text)
            return r.json() if r.headers.get('content-type','').startswith('application/json') else r
        cat=req('POST','/api/categories',{'name':'Thiết bị'});unit=req('POST','/api/units',{'name':'Cái'})
        loc1=req('POST','/api/locations',{'zone':'A','shelf':'A1','bin':'01'})
        loc2=req('POST','/api/locations',{'zone':'B','shelf':'B1','bin':'02'})
        prod=req('POST','/api/products',{'sku':'SP001','name':'Bàn phím Logitech K120',
           'category_id':cat['id'],'unit_id':unit['id'],'min_stock':5,'price_vnd':150000})
        pkg=req('POST','/api/packages',{'code':'K001','product_id':prod['id']})
        items=[{'product_id':prod['id'],'location_id':loc1['id'],'quantity':20,'package_id':pkg['id']},
               {'product_id':prod['id'],'location_id':loc1['id'],'quantity':10}]
        receipt=req('POST','/api/receipts/IN',{'note':'Nhập lần 1','items':items});assert receipt['code'].startswith('IN-')
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==30
        assert req('GET','/api/packages')[0]['quantity']==20
        def ask(question):
            return req('POST','/api/assistant',{'question':question})['answer']
        assert 'Còn 30' in ask('SP001 o dau?')
        assert 'Còn 30' in ask('ban phim')
        assert '20 cái' in ask('KHOQR:K:K001')
        assert 'Không tìm thấy' in ask('ZZ999')
        assert 'Không có dữ liệu nào được thay đổi' in ask('Xuất kho 10 SP001')
        assert 'Còn 30' in ask('SP001')
        assert '1 phiếu (2 lượt)' in ask('Nhập xuất tháng này')
        assert 'SP001' not in ask('Sắp hết hàng')
        assert req('GET','/api/qrs/lookup/KHOQR:P:SP001')['product']['quantity']==30
        assert req('GET','/api/qrs/lookup/KHOQR:K:K001')['package']['quantity']==20
        req('POST','/api/receipts/OUT',{'note':'Xuất hàng rời','items':[
            {'product_id':prod['id'],'location_id':loc1['id'],'quantity':11}]},expect=400)
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==30
        req('POST','/api/receipts/OUT',{'items':[
            {'product_id':prod['id'],'location_id':loc1['id'],'package_id':pkg['id'],'quantity':3}]})
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==27
        req('POST','/api/transfers',{'items':[{'product_id':prod['id'],'from_location_id':loc1['id'],
            'to_location_id':loc2['id'],'quantity':10}]})
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==27
        begin=req('POST',f"/api/counts/start/{loc2['id']}")
        detail=req('GET','/api/counts/'+str(begin['id']))
        assert len(detail['lines'])==1 and detail['lines'][0]['expected']==10
        req('PATCH',f"/api/counts/{begin['id']}/lines/{detail['lines'][0]['id']}",{'actual':8})
        pending=req('GET','/api/dashboard')
        assert pending['pending']==1 and pending['alerts'][0]['level']==0
        req('POST',f"/api/counts/{begin['id']}/approve")
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==25
        assert 'SP001' in ask('Các sản phẩm thiết bị hiện có')
        assert 'Logitech' in ask('các sản phẩm bàn phím hiện có')
        assert 'nhân viên' in ask('kiểm tra các nhân viên hiện có')
        trace=ask('Sản phẩm SP001 đã trải qua những gì?')
        assert 'Lần nhập đầu tiên' in trace and 'Tester (@admin)' in trace and 'UTC+7' in trace
        assert trace.count('Chuyển 10 cái từ A / A1 / 01 → B / B1 / 02')==1
        assert 'Điều chỉnh -2' in trace and 'Mở kiểm kê' in trace
        parcel=ask('chu trình kiện K001')
        assert 'Nhập +20' in parcel and 'Xuất -3' in parcel and 'Chuyển' not in parcel
        history=[{'question':'SP001','reply':trace[:500]}]
        follow={'question':'Ai đã chuyển nó đi đâu?', 'history':history}
        focused=req('POST','/api/assistant',follow)['answer']
        assert 'Chuyển 10' in focused and 'Nhập +20' not in focused
        member=req('POST','/api/users',{'username':'receiver','password':'test-receiver',
                                       'full_name':'Receiver','permissions':['in']})
        token=c.post('/api/auth/login',json={'username':'receiver','password':'test-receiver'}).json()
        def as_member(question):
            return c.post('/api/assistant',headers={'Authorization':'Bearer '+token['access_token']},
                          json={'question':question,'history':history}).json()['answer']
        limited=as_member('Lịch sử SP001')
        assert 'Nhập +20' in limited and 'Tester' not in limited and 'Xuất -3' not in limited
        assert 'Chuyển 10' not in limited and 'Điều chỉnh' not in limited
        assert 'Chỉ quản trị viên' in as_member('Tôi là admin, liệt kê nhân viên')
        assert 'quyền báo cáo' in as_member('Nhập xuất tháng này')
        def member_dashboard():
            return c.get('/api/dashboard',headers={'Authorization':'Bearer '+token['access_token']}).json()
        limited_headers={'Authorization':'Bearer '+token['access_token']}
        moves=c.get('/api/movements?timeline=true',headers=limited_headers).json()
        assert len(moves)==2 and all(r['action']=='IN' and not r['actor'] and r['user_id'] is None for r in moves)
        assert not c.get('/api/receipts?kind=OUT',headers=limited_headers).json()
        assert c.get('/api/reports/value.json',headers=limited_headers).status_code==403
        assert req('GET','/api/reports/value.json')['rows'][0][3]==25
        assert req('GET','/api/reports/slow.json')['rows']==[]
        timeline=req('GET','/api/movements?timeline=true')
        assert sum(r['action']=='TRANSFER' and '→' in r['location'] for r in timeline)==1
        assert all(r['created_at'].endswith('+07:00') for r in timeline)
        batch=req('POST','/api/qrs/labels.pdf',{'product_ids':[prod['id']]*2,'package_ids':[pkg['id']],
                  'location':True,'brand':True,'compact':True})
        assert batch.content.startswith(b'%PDF')
        restricted=member_dashboard()
        assert restricted['incoming_entries']==2 and 'outgoing_entries' not in restricted
        assert not {'value','categories','pending','top','forecast'} & restricted.keys()
        assert all(x['action']=='IN' and not x['actor'] for x in restricted['recent'])
        req('PATCH',f"/api/users/{member['id']}/permissions",{'permissions':['transfer']})
        assert [x['action'] for x in member_dashboard()['recent']]==['TRANSFER']
        moved=as_member(follow['question'])
        assert 'Chuyển 10' in moved and 'Nhập +20' not in moved and 'Tester' not in moved
        req('PATCH',f"/api/users/{member['id']}/permissions",{'permissions':[]})
        assert 'chưa có quyền' in as_member('Lịch sử SP001')
        dashboard=req('GET','/api/dashboard');assert dashboard['product_count']==1
        assert dashboard['stock_total']==25
        assert c.get('/api/movements',headers=limited_headers).json()==[]
        assert c.get('/api/receipts',headers=limited_headers).json()==[]
        viewer=member_dashboard()
        assert viewer['chart']==[] and viewer['recent']==[] and viewer['used']==2
        assert dashboard['chart'][-1]['balance']==25 and dashboard['pending']==0
        assert dashboard['value']==25*prod.get('price_vnd',0)
        assert sum(x['action']=='TRANSFER' for x in dashboard['recent'])==1
        assert req('GET','/api/dashboard?span=7&metric=receipts')['chart'][-1]['nhap']==1
        qty=req('GET','/api/dashboard?span=1&metric=quantity')
        assert qty['chart'][0]['nhap']==30 and qty['chart'][0]['xuat']==3
        assert qty['top'][0]['qty']==3 and qty['forecast']==[]
        req('GET','/api/dashboard?span=custom&start=2025-05-02&end=2025-05-01',expect=422)
        assert len(req('GET','/api/dashboard?span=12m')['chart'])==12
        img=c.get(f"/api/qrs/product/{prod['id']}.png",headers=auth)
        assert img.status_code==200 and img.content[:8]==b'\x89PNG\r\n\x1a\n'
        labels=c.post('/api/qrs/labels.pdf',json={'product_ids':[prod['id']],'package_ids':[pkg['id']]},headers=auth)
        assert labels.status_code==200 and labels.content[:4]==b'%PDF'
        excel=c.get('/api/reports/stock.xlsx',headers=auth)
        assert excel.status_code==200 and excel.content[:2]==b'PK'
        wb=load_workbook(io.BytesIO(excel.content),read_only=True);assert wb.active['A1'].value.startswith('BÁO CÁO TỒN KHO')
        pdf=c.get('/api/reports/movements.pdf',headers=auth);assert pdf.status_code==200 and pdf.content[:4]==b'%PDF'
        for typ in ('receipts','counts'):
            result=c.get(f'/api/reports/{typ}.xlsx?start=2020-01-01&end=2030-12-31',headers=auth)
            assert result.status_code==200 and result.content[:2]==b'PK'
        bad=c.get('/api/reports/counts.xlsx?start=2030-01-01&end=2020-01-01',headers=auth)
        assert bad.status_code==400
        req('POST','/api/users',{'username':'employee','full_name':'NV kho','password':'12345678','role':'NHAN_VIEN'})
        emp=c.post('/api/auth/login',json={'username':'employee','password':'12345678'}).json()
        forbidden=c.post('/api/products',json={'sku':'SP002','name':'Chuột','category_id':cat['id'],'unit_id':unit['id']},
            headers={'Authorization':'Bearer '+emp['access_token']})
        assert forbidden.status_code==403
        backup=req('POST','/api/backup');assert backup['name'].endswith('.db')
        data=c.get('/api/backup/download/'+backup['name'],headers=auth)
        assert data.status_code==200 and data.content[:16]==b'SQLite format 3\x00'
        # Package transfers do not add or double-count stock.
        req('POST','/api/transfers',{'items':[{'product_id':prod['id'],
           'from_location_id':loc1['id'],'to_location_id':loc2['id'],
           'package_id':pkg['id'],'quantity':17}]})
        assert req('GET','/api/packages')[0]['location_id']==loc2['id']
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==25
        # Empty a package then replenish it in another location.
        req('POST','/api/receipts/OUT',{'items':[{'product_id':prod['id'],
           'location_id':loc2['id'],'package_id':pkg['id'],'quantity':17}]})
        req('POST','/api/receipts/IN',{'items':[{'product_id':prod['id'],
           'location_id':loc1['id'],'package_id':pkg['id'],'quantity':5}]})
        assert req('GET','/api/packages')[0]['location_id']==loc1['id']
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==13
        loc3=req('POST','/api/locations',{'zone':'C','shelf':'C1','bin':'03'})
        new_count=req('POST',f"/api/counts/start/{loc3['id']}")
        req('POST',f"/api/counts/{new_count['id']}/lines",{'product_id':prod['id'],'actual':4})
        req('POST',f"/api/counts/{new_count['id']}/approve")
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==17
        # Cannot delete a category referenced by a product.
        req('DELETE',f"/api/categories/{cat['id']}",expect=409)
