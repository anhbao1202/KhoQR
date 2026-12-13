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
