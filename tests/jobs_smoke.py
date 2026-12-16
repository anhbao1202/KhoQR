"""Role presets, custom grants and rendered screens. Uses only test accounts."""
import os,sys,tempfile,runpy
from pathlib import Path
from urllib.parse import urlparse
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
os.environ.update(QT_QPA_PLATFORM='offscreen',KHOQR_DB_PATH=tmp.name+'/db',KHOQR_STORAGE=tmp.name+'/store')
f=runpy.run_path('tests/test_chat_matrix.py')['sandbox'].__wrapped__()
grants,ask,client,headers=next(f)
from backend.jobs import JOBS
from desktop.main import MainWindow
from desktop.theme import install
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QComboBox, QCheckBox
from PySide6.QtCore import QThreadPool,QTimer
from PySide6.QtTest import QTest

def request(path,method='GET',data=None,**kwargs):
    r=client.request(method,path,headers=headers['staff'],json=data)
    assert r.status_code==200,(path,r.text)
    return r.json()
def assign(key,permissions):
    r=client.patch('/api/users/2/permissions',headers=headers['admin'],json=dict(job=key,permissions=permissions))
    assert r.status_code==200,r.text
    user=request('/api/auth/me')
    assert user['profile']['key']==key and set(user['permissions'])==set(permissions)
    return user
def shot(name,save):
    folder=os.getenv('KHOQR_SCREENSHOTS')
    if folder:
        Path(folder).mkdir(exist_ok=True,parents=True)
        save(str(Path(folder)/(name+'.png')))

app=QApplication([])
install(app)
def error(self,message):raise AssertionError(message)
MainWindow.error=error
def admin_request(path,method='GET',data=None,**kwargs):
    r=client.request(method,path,headers=headers['admin'],json=data)
    assert r.status_code==200,(path,r.text)
    return r.json()

admin=MainWindow(SimpleNamespace(user=admin_request('/api/auth/me'),request=admin_request))
admin.show()
QThreadPool.globalInstance().waitForDone()
QTest.qWait(100)
admin.show_page('users')
errors=[]
def fill_form():
    dialog=app.activeModalWidget()
    try:
        combo=dialog.findChild(QComboBox,'staffJob')
        combo.setCurrentIndex(combo.findData('shipping'))
        checks=dialog.findChildren(QCheckBox)
        assert [c.text() for c in checks if c.isChecked()]==['Xuất kho']
        checks[0].setChecked(True)
        for edit,value in zip(dialog.findChildren(QLineEdit),['job_test','Nhân viên thử','test-only-password']):
            edit.setText(value)
        app.processEvents()
        shot('form',lambda path:dialog.grab().save(path))
        next(b for b in dialog.findChildren(QPushButton) if b.text()=='Tạo tài khoản').click()
    except Exception as e:
        errors.append(e)
        dialog.reject()
QTimer.singleShot(100,fill_form)
next(b for b in admin.body.findChildren(QPushButton) if b.text().strip()=='Tạo tài khoản').click()
assert not errors,errors
new=client.post('/api/auth/login',json={'username':'job_test','password':'test-only-password'}).json()['user']
assert new['profile']['key']=='shipping' and set(new['permissions'])=={'in','out'}
admin.close()
app.processEvents()
for key,(title,accent,rights) in JOBS.items():
    user=assign(key,rights)
    w=MainWindow(SimpleNamespace(user=user,request=request))
    for width in (970,1366):
        w.resize(width,800)
        w.show()
        app.processEvents()
        assert 'users' not in w._buttons
        assert ('count' in w._buttons)==('count' in rights)
        assert w.body_layout.count()>3
        assert 'operator_activity' not in request('/api/dashboard')
        if key=='audit' and width==970:
            from desktop.staff_home import Preview
            view=w.findChild(Preview)
            assert view.scene.hits

        shot(key+str(width),lambda path:w.grab().save(path))
        assert w.scroll.horizontalScrollBar().maximum()==0,(key,width)
    w.close()
    app.processEvents()
QThreadPool.globalInstance().waitForDone()
assign('audit',[])
assert 'progress' not in request('/api/dashboard')
assert client.get('/api/counts',headers=headers['staff']).status_code==403
assert client.patch('/api/users/2/permissions',headers=headers['staff'],json={'job':'keeper','permissions':['in']}).status_code==403
assert client.patch('/api/users/2/permissions',headers=headers['admin'],json={'job':'admin','permissions':[]}).status_code==422
if '--web' in sys.argv:
    from playwright.sync_api import sync_playwright
    def handle(route):
        req=route.request
        url=urlparse(req.url)
        if url.hostname!='localhost':return route.abort()
        r=client.request(req.method,url.path,headers=headers['staff'])
        route.fulfill(status=r.status_code,content_type=r.headers.get('content-type'),body=r.content)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        for key,(title,accent,rights) in JOBS.items():
            assign(key,rights)
            page=browser.new_page(viewport={'width':360,'height':800},is_mobile=True,has_touch=True)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.route('**/*',handle)
            page.set_default_timeout(4000)
            page.add_init_script("sessionStorage.setItem('khoqr_token','test')")
            page.goto('http://localhost/')
            page.wait_for_selector('#jobStats strong')
            assert title==page.text_content('#jobName')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            shot(key+'360',lambda path:page.screenshot(path=path))
            page.tap('#jobAction')
            tab={'keeper':'bins','receiving':'bins','shipping':'stock','audit':'count','lookup':'stock'}[key]
            assert page.is_visible('#panel-'+tab)
            assert not errors,errors
            page.close()
        browser.close()
f.close()
tmp.cleanup()
print('Role smoke passed')
