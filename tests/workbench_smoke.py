"""Open the real desktop web panel using a temporary local API and database."""
import os, sys, socket, tempfile, threading, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
os.environ.update(KHOQR_DB_PATH=tmp.name+'/db',KHOQR_STORAGE=tmp.name+'/store',QT_QPA_PLATFORM='offscreen',QTWEBENGINE_CHROMIUM_FLAGS='--disable-gpu')
import uvicorn
from backend.main import app
from backend.database import init_db,SessionLocal,engine
from backend.models import User
from backend.security import make_token
from desktop.api_client import ApiClient
from desktop.main import MainWindow
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtWebEngineWidgets import QWebEngineView
init_db()
with SessionLocal() as db:
    actor=User(username='operator',full_name='Admin thử',role='ADMIN',password_hash='unused')
    db.add(actor)
    db.commit()
    token=make_token(actor)
sock=socket.socket()
sock.bind(('127.0.0.1',0))
server=uvicorn.Server(uvicorn.Config(app,log_level='error'))
worker=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
worker.start()
for _ in range(100):
    if server.started:break
    time.sleep(.05)
try:
    api=ApiClient('http://127.0.0.1:'+str(sock.getsockname()[1]))
    api.token=token
    api.user=api.request('/api/auth/me')
    import zipfile
    info=api.request('/api/backup','POST')
    with zipfile.ZipFile(Path(tmp.name)/'store'/'backups'/info['name'].replace('.db','.zip')) as archive:
        assert 'quanlykho.db' in archive.namelist()
        assert archive.testzip() is None
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    qt=QApplication([])
    window=MainWindow(api)
    window.show()
    window.show_page('work')
    view=window.findChild(QWebEngineView)
    assert view
    result=[]
    for i in range(500):
        qt.processEvents()
        if i%10==0:view.page().runJavaScript('document.querySelectorAll("article").length',result.append)
        if result and result[-1]==2:break
        time.sleep(.02)
    assert result and result[-1]==2,result
    window.show_page('settings')
    for i in range(20):qt.processEvents()
    print('Desktop workbench passed')
finally:
    server.should_exit=True
    worker.join(5)
    engine.dispose()
    tmp.cleanup()
