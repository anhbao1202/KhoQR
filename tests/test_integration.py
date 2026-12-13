"""End-to-end API smoke tests: run with pytest from project root."""
import os, tempfile, io
# Must be set before backend.database/main imports.
_test_dir=tempfile.TemporaryDirectory(prefix='khoqr-tests-')
os.environ['KHOQR_DB_PATH']=os.path.join(_test_dir.name,'workflow.db')
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from backend.main import app
from backend.database import SessionLocal
from backend.models import User
from backend.security import hash_password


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
        req('POST',f"/api/counts/{begin['id']}/approve")
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==25
        dashboard=req('GET','/api/dashboard');assert dashboard['product_count']==1
        assert dashboard['stock_total']==25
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
        from secrets import token_urlsafe
        employee_password = token_urlsafe(20)
        req('POST','/api/users',{'username':'employee','full_name':'NV kho','password':employee_password,'role':'NHAN_VIEN'})
        emp=c.post('/api/auth/login',json={'username':'employee','password':employee_password}).json()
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
        # A receipt during a count invalidates its snapshot. Preserve all movements.
        start_path = f"/api/counts/start/{loc3['id']}"
        old = req('POST',start_path)
        path = f"/api/counts/{old['id']}"
        line = req('GET',path)['lines'][0]
        req('PATCH',f"{path}/lines/{line['id']}",{'actual':3})
        req('POST','/api/receipts/IN',{'items':[{'product_id':prod['id'],
            'location_id':loc3['id'],'quantity':2}]})
        req('POST',path+'/approve',expect=409)
        req('POST',start_path,expect=409)
        staff={'Authorization':'Bearer '+emp['access_token']}
        assert c.post(path+'/cancel',headers=staff).status_code==403
        assert c.get('/api/products',headers=staff).json()[0]['price_vnd'] is None
        assert req('POST',path+'/cancel')['status']=='CANCELLED'
        req('POST',path+'/approve',expect=409)
        req('PATCH',f"{path}/lines/{line['id']}",{'actual':0},expect=409)
        fresh=req('POST',start_path)
        assert req('GET',f"/api/counts/{fresh['id']}")['lines'][0]['expected']==6
        assert req('GET','/api/products/'+str(prod['id']))['quantity']==19
        assert any(a['action']=='COUNT_CANCEL' for a in req('GET','/api/audit'))
        # Cannot delete a category referenced by a product.
        req('DELETE',f"/api/categories/{cat['id']}",expect=409)


def test_staff_workflow_and_gemini(monkeypatch):
    from backend import smart
    from backend.security import make_token
    import base64
    import json
    from PIL import Image

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with TestClient(app) as c, SessionLocal() as s:
        accounts = {}
        for role in ("ADMIN", "QUAN_LY", "NHAN_VIEN", "KIEM_KE"):
            u = User(username="flow_"+role, full_name="Tên riêng "+role, role=role,
                     password_hash=hash_password("temporary-test"))
            s.add(u)
            s.flush()
            accounts[role] = (u.id, {"Authorization": "Bearer "+make_token(u)})
        s.commit()
        _, admin = accounts["ADMIN"]
        _, manager = accounts["QUAN_LY"]
        uid, employee = accounts["NHAN_VIEN"]
        _, counter = accounts["KIEM_KE"]
        job = {"title":"Đếm hàng", "owner":uid, "due":"2030-02-01T17:00:00+07:00"}
        assert c.post("/api/tasks",json=job,headers=employee).status_code == 403
        assert c.get("/api/users",headers=manager).status_code == 403
        assert c.get("/api/reports/stock.xlsx",headers=employee).status_code == 403
        assert c.post("/api/receipts/IN",json={"items":[dict(product_id=1,location_id=1,quantity=1)]},headers=counter).status_code == 403
        task = c.post("/api/tasks",json=job,headers=manager).json()
        path = f"/api/tasks/{task['id']}"
        assert c.get('/api/board',headers=counter).json()['jobs']==[]
        board=c.get('/api/board',headers=employee).json()
        assert board['value'] is None and len(board['team'])==1 and board['notices']
        assert c.patch(path,json={"state":"DOING"},headers=counter).status_code==403
        assert c.patch(path,json={"state":"DONE"},headers=admin).status_code==409
        assert c.patch(path,json={"state":"DOING"},headers=employee).status_code==200
        image=io.BytesIO()
        Image.new('RGB',(4,4)).save(image,'PNG')
        photo=base64.b64encode(image.getvalue()).decode()
        assert c.patch(path,json={"state":"REVIEW","proof":photo},headers=employee).status_code==200
        assert c.get(path+'/proof',headers=counter).status_code==404
        assert c.get(path+'/proof',headers=manager).json()['proof']
        assert c.patch(path,json={"state":"DONE"},headers=employee).status_code==403
        assert c.patch(path,json={"state":"DONE"},headers=manager).status_code==200

        payload={"question":"Tổng hợp báo cáo", "image":photo}
        assert c.post('/api/assistant',json=payload,headers=employee).status_code==503
        monkeypatch.setenv("GEMINI_API_KEY","mock")
        class Reply:
            status_code=200
            def raise_for_status(self): pass
            def json(self):
                answer={"answer":"Đề xuất","draft":job,"invoice":[{"sku":"SP001","quantity":1}]}
                return {"candidates":[{"content":{"parts":[{"text":json.dumps(answer)}]}}]}
        def post(url,**kwargs):
            assert url.startswith("https://generativelanguage.googleapis.com/")
            sent=str(kwargs['json'])
            assert 'password_hash' not in sent and 'Tên riêng' not in sent
            return Reply()
        monkeypatch.setattr(smart.httpx,'post',post)
        assert c.post('/api/assistant',json=payload,headers=employee).json()=={"answer":"Đề xuất"}
        result=c.post('/api/assistant',json=payload,headers=admin).json()
        assert result['draft']['owner']==uid and result['invoice']
        assert len(c.get('/api/assistant/history',headers=admin).json())==1
        assert c.get('/api/assistant/history',headers=counter).json()==[]
        assert c.delete('/api/assistant/history',headers=admin).status_code==200
        assert c.get('/api/assistant/history',headers=admin).json()==[]
        assert c.post('/api/notices',json={'message':'Đổi ca','recipient':uid},headers=manager).status_code==200
        assert 'Đổi ca' in c.get('/api/notices/latest',headers=employee).json()['message']
        assert c.get('/api/notices/latest',headers=counter).json()['id']==0
        assert len(c.get('/api/board',headers=employee).json()['jobs'])==1
        for ext,magic in [('pdf',b'%PDF'),('xlsx',b'PK')]:
            assert c.post('/api/summary/'+ext,json={"text":"=1+1"},headers=admin).content.startswith(magic)
        assert c.patch(f'/api/users/{uid}',headers=admin,json=dict(
            role='KIEM_KE',full_name='Tên mới',password='test-reset')).status_code==200
        assert c.get('/api/board',headers=employee).status_code==401
