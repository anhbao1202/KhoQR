import pytest
from test_chat_matrix import sandbox as base_sandbox

@pytest.fixture
def sandbox():
    yield from base_sandbox.__wrapped__()

def test_orders(sandbox):
    grants,ask,c,h=sandbox
    grants(['in'])
    def post(path,actor='admin',**data):
        return c.post('/api/'+path,headers=h[actor],json=data)
    assert post('partners','staff',kind='supplier',name='ABC').status_code==403
    partner=post('partners',kind='supplier',name='ABC').json()['id']
    w=post('work',title='Nhập chuột',kind='IN',partner=partner,owner=2,location=1,product=1,quantity=3).json()['id']
    assert c.get('/api/work',headers=h['legacy']).json()==[]
    assert post(f'work/{w}/start','staff').is_success
    assert post(f'work/{w}/submit','staff').is_success
    assert post(f'work/{w}/approve','staff').status_code==403
    assert post(f'work/{w}/approve').json()['code']
    assert post(f'work/{w}/approve').status_code==409
    assert len(c.get('/api/notices',headers=h['staff']).json())>=2

def test_balance(sandbox):
    _,ask,c,h=sandbox
    c.headers.update(h['admin'])
    assert c.put('/api/space/1',json=dict(product_id=1,maximum=5,kg=6,unit_kg=2)).is_success
    assert c.get('/api/space').json()[0]['limit']==3
    assert 'Còn chứa 3' in ask('Kho còn chứa bao nhiêu DM001?','admin')
    url='/api/receipts/IN'
    body=dict(request_id='balance001',items=[dict(product_id=1,location_id=1,quantity=2)])
    first=c.post(url,json=body)
    assert first.is_success and first.json()==c.post(url,json=body).json()
    assert c.post(url,json=dict(body,note='edit')).status_code==409
    assert c.post(url,json=dict(body,request_id='balance002')).status_code==409
    reverse=f"/api/receipts/{first.json()['id']}/reverse"
    assert c.post(reverse,json={'reason':'Sai'}).is_success
    assert c.post(reverse,json={'reason':'Sai'}).status_code==409
    assert c.get('/api/space').json()[0]['used']==0
    assert c.get('/api/qrs/location/1.png').content.startswith(b'\x89PNG')
    assert c.put('/api/tracking/1',json={'serial':'12345'}).status_code==409

def test_empty_and_cancel(sandbox):
    _,_,c,h=sandbox
    c.headers.update(h['admin'])
    x=c.post('/api/counts/start/1').json()['id']
    assert c.post(f'/api/counts/{x}/approve').is_success
    assert c.post('/api/counts/1/cancel',json={'reason':'Sai ô'}).is_success
    assert not c.post('/api/counts/1/approve').is_success
    assert c.post('/api/counts/start/2').is_success

def test_profile(sandbox):
    _,_,c,h=sandbox
    assert c.post('/api/users/1/password',json={'password':'temporary'},headers=h['admin']).status_code==400
    assert c.post('/api/users/2/password',json={'password':'temporary'},headers=h['admin']).is_success
    login=lambda:c.post('/api/auth/login',json={'username':'worker','password':'temporary'}).json()
    one,two=login(),login()
    hdr=lambda x:{'Authorization':'Bearer '+x.get('access_token',x.get('token',''))}
    assert len(c.get('/api/sessions',headers=hdr(one)).json())==2
    assert c.post('/api/sessions/others',headers=hdr(one)).is_success
    assert c.get('/api/auth/me',headers=hdr(two)).status_code==401
    assert c.get('/api/auth/me',headers=hdr(one)).is_success

def test_import_and_location_qr(sandbox):
    import io
    from openpyxl import Workbook
    from backend.workflows import location_code
    from types import SimpleNamespace
    _,_,c,h=sandbox
    book=Workbook()
    book.active.append(['SKU','Tên','Danh mục','ĐVT','Tồn tối thiểu','Đơn giá'])
    book.active.append(['TRY001','Mẫu thử','Điện tử','Cái',2,300])
    buf=io.BytesIO()
    book.save(buf)
    send=lambda flag:c.post('/api/import-products?confirm='+flag,headers=h['admin'],files={'file':('a.xlsx',buf.getvalue())})
    assert send('false').json()['count']==1
    assert send('true').is_success
    assert not send('true').is_success
    qr='/api/qrs/lookup/'
    assert c.get(qr+'KHOQR:P:TRY001',headers=h['staff']).json()['product']['sku']=='TRY001'
    label=location_code(SimpleNamespace(id=1,zone='A',shelf='A1',bin='01'))
    assert c.get(qr+label,headers=h['staff']).json()['location']['id']==1
    assert c.get(qr+label+'0',headers=h['staff']).status_code==404

def test_stale_draft_and_adjustment(sandbox):
    grants,ask,c,h=sandbox
    c.headers.update(h['admin'])
    snap=c.post('/api/counts/start/1').json()['id']
    body=dict(kind='ADD',product_id=1,location_id=1,quantity=2,request_id='adjust001',reason='Đếm lại')
    assert c.post('/api/adjustments',json=body).is_success
    assert c.post(f'/api/counts/{snap}/approve').status_code==409
    stale=dict(request_id='draft001',items=[dict(product_id=2,location_id=1,quantity=1,expected=0),
                dict(product_id=1,location_id=1,quantity=1,expected=0)])
    assert c.post('/api/receipts/IN',json=stale).status_code==409
    assert not c.get('/api/receipts').json()
    assert 'quyền' in ask('Gợi ý nhập hàng','staff')
    assert 'Nháp' in ask('Gợi ý nhập hàng','admin')
    assert 'việc' in ask('Nhiệm vụ của tôi','staff')
    assert 'quản trị' in ask('Thống kê theo nhân viên','staff')
    assert 'Dòng biến động' in ask('Thống kê theo nhân viên','admin')
    assert 'đột biến' in ask('Có gì bất thường','admin')


def test_site_permissions(sandbox):
    _,_,c,h=sandbox
    data={'zone':'A','site':'Kho phụ'}
    assert c.put('/api/sites',headers=h['staff'],json=data).status_code==403
    assert c.put('/api/sites',headers=h['admin'],json=data).is_success
    assert c.get('/api/locations',headers=h['staff']).json()[0]['site']=='Kho phụ'


def test_transfer_and_correction(sandbox):
    _,_,c,h=sandbox
    c.headers.update(h['admin'])
    adj=dict(kind='ADD',product_id=2,location_id=1,package_id=1,quantity=1,request_id='adjust003',reason='Thử')
    assert c.post('/api/adjustments',json=adj).status_code==409
    body=dict(request_id='transfer001',items=[dict(product_id=2,from_location_id=2,to_location_id=1,package_id=1,quantity=7)])
    first=c.post('/api/transfers',json=body)
    assert first.is_success and first.json()==c.post('/api/transfers',json=body).json()
    assert c.get('/api/stocks').json()[0]['location_id']==1
