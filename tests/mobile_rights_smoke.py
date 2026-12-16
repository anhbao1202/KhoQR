"""Exercise employee login, access changes and account switching in an isolated database."""
import os, runpy, sys, tempfile, secrets
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
os.environ.update(KHOQR_DB_PATH=tmp.name+'/db',KHOQR_STORAGE=tmp.name+'/store')
fixture=runpy.run_path('tests/test_chat_matrix.py')['sandbox'].__wrapped__()
grants,ask,client,headers=next(fixture)
from backend.database import get_db
from backend.models import User, QRCode
from backend.security import hash_password

pw=secrets.token_urlsafe(18)
session=client.app.dependency_overrides[get_db]()
db=next(session)
for uid in [1,2]:
    db.get(User,uid).password_hash=hash_password(pw)
db.add(QRCode(code='PKG',package_id=1))
db.commit()
session.close()

def handle(route):
    req=route.request
    url=urlparse(req.url)
    if url.hostname!='localhost':
        return route.abort()
    response=client.request(req.method,url.path,params=url.query,
        headers={'authorization':req.headers.get('authorization',''),'content-type':'application/json'},
        content=req.post_data)
    route.fulfill(status=response.status_code,content_type=response.headers.get('content-type'),body=response.content)

def grant(keys):
    result=client.patch('/api/users/2/permissions',headers=headers['admin'],json={'permissions':keys})
    assert result.status_code==200,result.text

with sync_playwright() as playwright:
    browser=playwright.chromium.launch(channel='chrome',headless=True)
    page=browser.new_page(viewport={'width':360,'height':800},is_mobile=True,has_touch=True,reduced_motion='reduce')
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('**/*',handle)
    page.set_default_timeout(4000)
    page.goto('http://localhost/')
    def login(name):
        page.fill('#username',name)
        page.fill('#password',pw)
        page.tap('#loginSubmit')
        page.wait_for_selector('#appSection')
    login('manager')
    assert page.is_visible('[data-tab=count]') and not page.is_visible('#staffRights')
    page.tap('#profileBtn')
    assert 'Quản trị viên' in page.inner_text('#profileAccount')
    page.tap('#workBtn')
    frame=page.frame_locator('#workDialog iframe')
    for tab in ['Công việc','Kho','Vị trí','Lô hàng','Giao việc','Điều chỉnh','Nhập Excel','Đánh giá','Cá nhân']:
        frame.get_by_role('button',name=tab,exact=True).click()
        frame.locator('main article').first.wait_for()
        assert not frame.locator('#msg').inner_text()
        assert frame.locator('body').evaluate('b=>b.scrollWidth<=innerWidth+1')
    page.tap('#workClose')
    page.tap('#profileBtn')
    page.tap('#logoutBtn')
    grant(['in'])
    login('worker')
    page.tap('#profileBtn')
    assert page.inner_text('#profileTasks')=='Nhập kho'
    assert 'Nhân viên' in page.inner_text('#profileAccount')
    page.tap('#profileClose')
    assert 'Nhập kho' in page.inner_text('#staffLabel')
    assert not page.is_visible('[data-tab=count]')
    assert page.evaluate("lookup('PKG')")
    assert page.is_visible('#actionBox') and page.input_value('#actionKind')=='IN'
    assert page.is_disabled('#actionKind option[value=OUT]')
    page.evaluate("window.testOriginalScan=startScanner;startScanner=async()=>{}")
    from backend.workflows import location_code
    from types import SimpleNamespace
    code=location_code(SimpleNamespace(id=2,zone='B',shelf='B2',bin='02'))
    page.tap('#scanLoc')
    assert page.evaluate('code=>lookup(code)',code)
    assert page.input_value('#actionLoc')=='2'
    page.tap('#addDraft')
    page.wait_for_selector('#draft button.primary')
    page.reload()
    page.wait_for_selector('#draft button.primary')
    page.once('dialog',lambda dialog:dialog.accept())
    page.tap('#draft button.primary')
    page.wait_for_selector('#draft',state='hidden')
    receipts=client.get('/api/receipts',headers=headers['admin']).json()
    assert len(receipts)==1 and receipts[0]['items'][0]['package_id']==1
    page.tap('#staffLabel')
    for key,label in [('out','Xuất kho'),('transfer','Điều chuyển'),('reports','Báo cáo'),('count','Kiểm kê'),('','Chỉ tra cứu')]:
        grant([key] if key else [])
        if key=='count':
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        else:
            page.tap('#syncRights')
        page.wait_for_selector('#staffLabel:has-text("'+label+'")')
        assert page.is_visible('[data-tab=count]')==(key=='count')
        assert page.is_visible('[data-tab=history]')==bool(key)
        assert page.evaluate("lookup('PKG')")
        assert page.is_visible('#actionBox')==(key=='out')
        if key=='out':
            assert page.input_value('#actionKind')=='OUT'
    assert client.get('/api/users',headers=headers['staff']).status_code==403
    assert client.get('/api/counts',headers=headers['staff']).status_code==403
    assert not errors,errors
    browser.close()
fixture.close()
tmp.cleanup()
print('Mobile staff rights passed')
