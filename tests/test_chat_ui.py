"""Regression tests for KhoQR desktop chat and count progress."""
import os
import pytest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PySide6')
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QTableWidget
from desktop.assistant import AssistantDialog
from desktop.theme import install, WORKSPACE_STYLE


@pytest.fixture(scope='module')
def qt():
    app=QApplication.instance() or QApplication([])
    install(app)
    return app


class Demo:
    user=dict(role='NHAN_VIEN',permissions=['count'],username='test',full_name='Thử nghiệm')
    def __init__(self):
        self.calls=[]
    def request(self,path,method='GET',data=None):
        if path=='/api/locations':
            return [dict(id=1,label='Khu A / Kệ A02 / Ô 02')]
        if path=='/api/counts':
            return [dict(id=i,code='KK-2026121323141450000'+str(i),location_id=1,
                created_at='2026-12-13T16:14:14',status=status,total=total,done=done,
                diff=1 if i==0 else 0) for i,(status,done,total) in enumerate([
                ('OPEN',2,2),('APPROVED',2,2),('OPEN',0,1),('OPEN',0,0)])]
        assert path=='/api/assistant'
        self.calls.append(data)
        if data['question']=='lỗi mạng':
            raise ConnectionError()
        return {'answer':'DM002 · Bàn phím\n• Khu A / Kệ A02 / Ô 02'}


def test_chat_keyboard_mouse_and_history(qt,monkeypatch):
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1')
    w=QWidget()
    w.api=Demo()
    w.setStyleSheet(WORKSPACE_STYLE)
    w.show()
    d=AssistantDialog(w)
    d.show()
    QTest.qWait(30)
    modals=[]
    def dismiss():
        popup=qt.activeModalWidget()
        if popup:
            modals.append(popup.windowTitle())
            popup.reject()
    timer=QTimer(w)
    timer.timeout.connect(dismiss)
    timer.start(10)
    try:
        assert 'Quyền của tôi' in [b.text() for b in d.options]
        for mode in ('return','enter','button','prompt','network','return'):
            n=len(w.api.calls)
            question='lỗi mạng' if mode=='network' else 'DM002'
            d.entry.setFocus()
            d.entry.setText(question)
            if mode in ('button','prompt'):
                target=d.send if mode=='button' else d.options[0]
                QTest.mouseClick(target,Qt.MouseButton.LeftButton)
            else:
                QTest.keyClick(d.entry, Qt.Key.Key_Enter if mode=='enter' else Qt.Key.Key_Return)
            for _ in range(100):
                QTest.qWait(10)
                if d.send.isEnabled():break
            assert d.send.isEnabled() and d.entry.isEnabled()
            assert len(w.api.calls)==n+1
            assert len(w.api.calls[-1]['history'])<=3
            assert not modals
            assert not any(b.isDefault() or b.autoDefault() for b in d.findChildren(QPushButton))
            if mode=='network':assert 'Chưa lấy' in d.latest.text()
        d.entry.setText('   ')
        QTest.keyClick(d.entry,Qt.Key.Key_Return)
        assert len(w.api.calls)==6 and not modals
        QTest.mouseClick(d.archive_button,Qt.MouseButton.LeftButton)
        assert modals==['Lịch sử trong phiên']
        assert len(w.api.calls)==6
    finally:
        timer.stop()
        d.close()
        w.close()


def test_count_progress_only_rendered_once(qt,monkeypatch):
    from desktop.main import MainWindow
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1')
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QWidget()))
    w=MainWindow(Demo())
    w.show()
    w.show_page('count')
    try:
        for width in (970,1366,1600):
            w.resize(width,768)
            QTest.qWait(60)
            table=w.body.findChild(QTableWidget)
            for row,expected in enumerate(('2/2','2/2','0/1','0/0')):
                assert not table.item(row,3).text()
                bar=table.cellWidget(row,3)
                assert bar.text()==expected
                assert bar.accessibleName().endswith(expected)
                assert bar.width()>45
            assert table.columnWidth(0)>=table.fontMetrics().horizontalAdvance(table.item(0,0).text())
            if os.getenv('KHOQR_UI_PREVIEW') and width==1366:
                table.grab().save(os.environ['KHOQR_UI_PREVIEW'])
    finally:
        w.close()


@pytest.mark.parametrize('reduce',[True,False])
def test_new_chat_and_layers(qt,monkeypatch,reduce):
    from desktop.main import MainWindow
    from desktop.map import RackView
    from PySide6.QtWidgets import QComboBox,QProgressBar
    monkeypatch.setenv('KHOQR_REDUCED_MOTION',str(int(reduce)))
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QWidget()))
    class MapDemo(Demo):
        user=dict(Demo.user,role='ADMIN')
        def request(self,path,*args,**kwargs):
            if path=='/api/locations':
                return [dict(id=i,zone=z,shelf='Kệ 01',bin='Ô 01',label=z+' / 01 / 01') for i,z in [(1,'A'),(2,'B')]]
            if path=='/api/stocks':return [dict(location_id=2,sku='DM002',name='Laptop Acer',package_code=None,quantity=7,unit='Cái')]
            if path=='/api/map/activity':return {'1':5,'2':1}
            if path=='/api/assistant':return dict(answer='DM002 · Laptop Acer',route=[1,2],reference='MOVE',product={'sku':'DM002'},levels=[dict(sku='DM001',qty=0,minimum=0)])
            return super().request(path,*args,**kwargs)
    w=MainWindow(MapDemo())
    w.show()
    w.open_assistant()
    d=w.assistant
    d.ask('DM002')
    for _ in range(100):
        QTest.qWait(10)
        if d.send.isEnabled():break
    assert d.history and d.findChild(QProgressBar).maximum()==1
    d.pin.click()
    assert d.pin.text()=='Bỏ ghim'
    d.pin.click()
    next(b for b in d.findChildren(QPushButton) if b.text()=='Xem lần chuyển mới nhất').click()
    QTest.qWait(80)
    view=w.body.findChild(RackView)
    assert view.route==(1,2)
    if reduce:assert view.progress==1
    for width in [970,1366]:
        w.resize(width,770)
        QTest.qWait(80)
        layer=next(b for b in w.body.findChildren(QComboBox) if b.accessibleName()=='Lớp dữ liệu sơ đồ')
        layer.setCurrentIndex(1)
        view.search.setText('DM002')
        view.scale_map(.15)
        QTest.qWait(80)
        assert view.matches=={2} and view.heat and view.peak==5
        QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=(view.cells[1].center()*view.zoom).toPoint())
        assert view.selected==1
        view.zones.setCurrentIndex(2)
        QTest.qWait(60)
        assert set(view.cells)=={2}
        view.search.clear()
        layer.setCurrentIndex(0)
    d.show()
    d.fresh.click()
    assert not d.history and not d.archive
    d.close()
    for key in ('dashboard','map','dashboard'):w.show_page(key)
    w.close()


def test_receipt_draft_and_stock_limit(qt,monkeypatch):
    from desktop.main import MainWindow
    from PySide6.QtWidgets import QComboBox
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1')
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QWidget()))
    class ReceiptDemo(Demo):
        user=dict(Demo.user,role='ADMIN')
        def request(self,path,*args,**kwargs):
            if path=='/api/stocks':
                return [dict(id=1,product_id=1,package_id=None,package_code=None,sku='SP001',quantity=2,
                    name='Laptop',unit='cái',location_id=1,location='Kệ 01')]
            if path.startswith('/api/products'):return [dict(id=1,sku='SP001',name='Laptop',unit='cái')]
            if path.startswith('/api/receipts?') or path=='/api/packages':return []
            return super().request(path,*args,**kwargs)
    w=MainWindow(ReceiptDemo())
    w.show()
    def add_button():
        return next(b for b in w.body.findChildren(QPushButton) if 'Thêm dòng' in b.text())
    try:
        for kind in ['in','out']:
            w.show_page(kind)
            QTest.qWait(35)
            if kind=='in':
                assert not add_button().isEnabled()
                next(b for b in w.body.findChildren(QComboBox) if b.currentData() is None).setCurrentIndex(1)
            assert add_button().isEnabled()
            add_button().click()
            assert len(w.drafts[kind.upper()]['lines'])==1
            w.show_page('dashboard')
            QTest.qWait(35)
            w.show_page(kind)
            QTest.qWait(35)
            grid=next(t for t in w.body.findChildren(QTableWidget) if t.horizontalHeaderItem(0).text()=='Sản phẩm')
            assert grid.rowCount()==1 and 'SP001' in grid.item(0,0).text()
        add_button().click()
        assert not add_button().isEnabled()
    finally:w.close()


def test_photo_previews_never_open_as_windows(qt):
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QLabel, QVBoxLayout
    from desktop.photos import Photos

    opened = []
    class Watch(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.Show and isinstance(obj, QLabel) and obj.isWindow():
                opened.append(obj.size())
            return False

    host = QWidget()
    layout = QVBoxLayout(host)
    photos = Photos(host, Demo())
    watch = Watch()
    qt.installEventFilter(watch)
    try:
        for size in (32, 34, 74):
            label = QLabel()
            photos.bind(label, '/media/test.jpg', size)
            layout.addWidget(label)
        host.show()
        QTest.qWait(30)
        assert all(label.isVisible() for label in host.findChildren(QLabel))
        photos.bind(label, None)
        assert label.isHidden()
        photos.bind(label, '/media/next.jpg')
        assert label.isVisible()
        assert not opened
    finally:
        qt.removeEventFilter(watch)
        host.close()


@pytest.mark.parametrize('reduced',[False,True])
def test_login_states(qt,monkeypatch,reduced):
    from desktop.main import LoginDialog
    from desktop.api_client import ApiError
    from PySide6.QtWidgets import QLineEdit
    import time
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1' if reduced else '0')
    monkeypatch.delenv('KHOQR_DEMO',raising=False)
    class Fake:
        online=False
        calls=0
        def request(self,path):
            assert path=='/api/health'
            if not self.online:raise ApiError('offline')
            return dict(status='ok')
        def login(self,name,pw):
            self.calls+=1
            if self.calls==1:raise ApiError('401: invalid')
            return dict(user={})
    def until(check):
        for _ in range(150):
            time.sleep(.003)
            QTest.qWait(10)
            if check():return
        assert check()
    api=Fake()
    d=LoginDialog(api)
    d.show()
    try:
        until(lambda:'Chưa kết nối' in d.connection.text())
        assert d.art.timer.isActive()!=reduced
        api.online=True
        d.probe()
        until(lambda:'đã kết nối' in d.connection.text())
        for width in (420,960,759,760):
            d.resize(width,520)
            QTest.qWait(40)
            assert d.intro.isVisible()==(width>=760)
            assert d.small_status.isVisible()==(width<760)
            assert d.submit.isVisible()
        d.submit.click()
        assert not api.calls and d.feedback.text()
        d.username.setText('test')
        d.password.setText('test')
        d.eye.trigger()
        assert d.password.echoMode()==QLineEdit.EchoMode.Normal
        d.sign_in()
        d.sign_in()
        until(lambda:not d.busy)
        assert api.calls==1 and 'chưa đúng' in d.feedback.text()
        assert d.password.echoMode()==QLineEdit.EchoMode.Password
        QTest.keyClick(d.password,Qt.Key.Key_Return)
        until(lambda:not d.isVisible())
        assert d.result()==1 and api.calls==2 and not d.password.text()
        assert not d.art.timer.isActive()
    finally:d.close()


def test_sidebar_search_groups_and_roles(qt,monkeypatch):
    from desktop.main import MainWindow
    from desktop.navigation import sync_badges
    from PySide6.QtWidgets import QLabel
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1')
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QLabel('ok')))
    w=MainWindow(Demo())
    w.show()
    QTest.qWait(50)
    try:
        assert 'users' not in w._buttons and 'in' not in w._buttons
        sync_badges(w,{'pending':3,'low_stock_count':7})
        assert w._buttons['count'].badge.text()=='3'
        button=next(b for b,keys in w.groups if 'count' in keys)
        button.click()
        assert w._buttons['count'].isHidden()
        w.nav_search.setText('kiem ke')
        assert [k for k,b in w._buttons.items() if not b.isHidden()]==['count']
        QTest.keyClick(w.nav_search,Qt.Key.Key_Return)
        assert w.current_page=='count' and not w._buttons['count'].isHidden()
        w.nav_search.setText('zzzz')
        assert w.empty.isVisible()
        w.resize(970,680)
        QTest.qWait(40)
        assert w.compact and w.account_short.isVisible() and not w.nav_search.isVisible()
        assert not w._buttons['count'].badge.isVisible()
        w.search_shortcut.activated.emit()
        assert not w.compact and w.nav_search.isVisible()
        w.nav_search.clear()
        assert w._buttons['stock'].badge.isVisible()
    finally:w.close()


def test_forklift_cycle():
    from desktop.depot import lift_pose
    assert lift_pose(0)==lift_pose(20)
    for i in range(201):
        truck,fork,base,load=lift_pose(i/10)
        assert -36<=truck<=43
        assert -75<=load<=4
        if truck<0:
            assert fork>=43 and base>=46
        if 7.5<=i/10<=12.5:
            assert (load,base)==(-75,46)


def test_spatial_actions(qt,monkeypatch):
    from desktop.main import MainWindow
    from desktop.map import RackView
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1')
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QWidget()))
    class Warehouse(Demo):
        def request(self,path,*args,**kwargs):
            if path=='/api/locations':
                return [dict(id=i,label=f'A / A1 / {i}',zone='A',shelf='A1',bin=str(i)) for i in range(1,5)]
            if path=='/api/stocks':
                return [dict(location_id=i,sku='DM002' if i<3 else 'DM0021',name='Laptop',quantity=1,unit='Cái',package_code=None) for i in (1,2,3)]
            if path=='/api/assistant':return dict(answer='Chỗ trống · Toàn kho\n• A / A1 / 4')
            if path=='/api/counts':return []
            return super().request(path,*args,**kwargs)
    w=MainWindow(Warehouse())
    w.show()
    w.open_assistant()
    d=w.assistant
    d.ask('ô nào còn trống')
    assert d.busy.isVisible()
    for _ in range(100):
        QTest.qWait(10)
        if d.send.isEnabled():break
    assert not d.busy.isVisible()
    next(b for b in d.findChildren(QPushButton) if 'Định vị ô trống' in b.text()).click()
    QTest.qWait(100)
    v=w.body.findChild(RackView)
    assert v.spatial and v.selected==4
    v.search.setText('DM002')
    QTest.qWait(100)
    assert v.matches=={1,2} and v.selected==1
    v.next_hit.click()
    assert v.selected==2
    def click(title):
        next(b for b in w.body.findChildren(QPushButton) if title in b.text()).click()
        QTest.qWait(90)
    click('Xoay phải')
    v.scale_map(.15)
    QTest.qWait(60)
    assert v.scene.pick(v.cells[2].center())==2
    click('Xem 2D')
    assert not v.spatial and v.selected==2
    click('Xem 3D')
    assert v.spatial and v.selected==2
    v.travel(1,4)
    assert v.progress==1 and v.replay.isVisible()
    v.search.clear()
    assert v.route is None and not v.replay.isVisible()
    w.close()


def test_multi_product_bin_photos(qt,monkeypatch):
    from desktop.main import MainWindow
    from desktop.map import RackView
    from desktop.photos import Photos,ZoomPhoto
    from PySide6.QtGui import QPixmap
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1')
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QWidget()))
    pending={}
    def load(self,url,callback):
        pending[url]=callback
    monkeypatch.setattr(Photos,'load',load)
    class Warehouse(Demo):
        def request(self,path,*args,**kwargs):
            if path=='/api/locations':
                return [dict(id=i,label=f'C / C02 / {i}',zone='C',shelf='C02',bin=str(i)) for i in (1,2)]
            if path=='/api/stocks':
                return [dict(location_id=1,sku=code,name=name,quantity=1,unit='Cái',package_code=None,
                             image_url='/media/'+code+'.png') for code,name in [('DM009','USB 32 GB'),('DM021','Giấy tem 50 × 30 mm')]]
            return []
    w=MainWindow(Warehouse())
    w.resize(970,700)
    w.show()
    w.show_page('map')
    QTest.qWait(100)
    v=w.body.findChild(RackView)
    QTest.mouseClick(v,Qt.MouseButton.LeftButton,pos=v.cells[1].center().toPoint())
    QTest.qWait(100)
    assert v.cards.count()==2 and w.selected_sku is None
    assert w.scroll.verticalScrollBar().maximum()==0
    for i,code in enumerate(['DM009','DM021']):
        card=v.cards.itemAt(i).widget()
        photo=card.findChild(ZoomPhoto)
        assert photo.source=='/media/'+code+'.png'
        assert card.height()>=card.layout().heightForWidth(card.width())
    pix=QPixmap(100,50)
    pix.fill(Qt.GlobalColor.red)
    pending['/media/DM021.png'](pix)
    assert photo.pixmap().width()==76
    v.selector.setCurrentIndex(2)
    QTest.qWait(70)
    pending['/media/DM009.png'](pix)
    assert not v.listing.findChildren(ZoomPhoto)
    w.close()


def test_qr_desktop_export_without_database(qt,monkeypatch,tmp_path):
    from desktop.main import MainWindow
    from backend.qr_utils import png_data,payload,labels_pdf
    from PySide6.QtWidgets import QFileDialog,QMessageBox,QComboBox,QSpinBox
    monkeypatch.setenv('KHOQR_REDUCED_MOTION','1')
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QWidget()))
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda w,title,name,fmt:(str(tmp_path/name),fmt))
    calls=[]
    class Labels(Demo):
        user=dict(Demo.user,role='ADMIN')
        def request(self,path,method='GET',data=None,**kwargs):
            if path=='/api/stocks':return []
            if path=='/api/products':return [dict(id=11,sku='TEST-QR-001',name='Hàng thử')]
            if path=='/api/packages':return [dict(id=22,code='K-TEST-002',product_name='Hàng thử')]
            if path=='/api/qrs/product/11.png':return png_data(payload('P','TEST-QR-001'))
            if path=='/api/qrs/package/22.png':return png_data(payload('K','K-TEST-002'))
            assert method=='POST' and path=='/api/qrs/labels.pdf'
            calls.append(data)
            return labels_pdf([('KHOQR:K:K-TEST-002','K-TEST-002','Hàng thử')]*2,compact=data['compact'])
    w=MainWindow(Labels())
    w.show_page('qr')
    w.show()
    QTest.qWait(50)
    def click(text):
        next(b for b in w.body.findChildren(QPushButton) if text in b.text()).click()
    try:
        click('Tải QR PNG')
        assert (tmp_path/'KhoQR.png').read_bytes()==png_data('KHOQR:P:TEST-QR-001')
        for box in w.body.findChildren(QComboBox):box.setCurrentIndex(1)
        w.body.findChild(QSpinBox).setValue(2)
        click('Tải QR PNG')
        assert (tmp_path/'KhoQR.png').read_bytes()==png_data('KHOQR:K:K-TEST-002')
        click('Xuất PDF A4')
        assert calls[-1]['package_ids']==[22,22] and calls[-1]['compact']
        assert (tmp_path/'KhoQR.pdf').read_bytes().startswith(b'%PDF')
    finally:w.close()


@pytest.mark.parametrize('reduced',[True,False])
def test_manage_location_and_transfer_preview(qt,monkeypatch,reduced):
    from desktop.main import MainWindow
    from desktop.operations import TransferPreview
    from desktop.map import RackView
    from desktop.api_client import ApiError
    from PySide6.QtWidgets import QComboBox,QTreeWidget
    monkeypatch.setenv('KHOQR_REDUCED_MOTION',str(int(reduced)))
    monkeypatch.setattr(MainWindow,'dashboard',lambda self:self.body_layout.addWidget(QWidget()))
    class DemoMove(Demo):
        user=dict(Demo.user,role='ADMIN')
        def request(self,path,method='GET',data=None):
            if path=='/api/locations':
                return [dict(id=i,label=f'A / A1 / {i}',zone='A',shelf='A1',bin=str(i)) for i in (12,25)]
            if path=='/api/stocks':
                return [dict(location_id=12,sku='SP1',product_id=7,name='USB',quantity=4,unit='Cái',package_code=None,package_id=None,location='A / A1 / 12')]
            if path=='/api/counts':return []
            assert path=='/api/transfers' and method=='POST'
            self.calls.append(data)
            if len(self.calls)==1:raise ApiError('Lỗi thử')
            return dict(code='TEST')
    api=DemoMove()
    w=MainWindow(api)
    errors=[]
    w.error=errors.append
    w.resize(970,700)
    w.show()
    def btn(text):
        return next(b for b in w.body.findChildren(QPushButton) if b.text().strip()==text)
    def select(view,key):
        QTest.mouseClick(view,Qt.MouseButton.LeftButton,pos=view.cells[key].center().toPoint())
        QTest.qWait(40)
    try:
        w.show_page('locations')
        QTest.qWait(100)
        v=w.body.findChild(RackView)
        select(v,12)
        assert v.selected==12 and btn('Sửa').isEnabled()
        btn('Danh sách').click()
        tree=w.body.findChild(QTreeWidget)
        assert tree.isVisible() and tree.currentItem().text(0)=='12'
        tree.setCurrentItem(tree.currentItem().parent().child(1))
        assert v.selected==25
        btn('Sơ đồ').click()
        next(box for box in w.body.findChildren(QComboBox) if box.accessibleName()=='Tình trạng vị trí').setCurrentIndex(2)
        QTest.qWait(100)
        assert set(v.cells)=={25} and v.selected is None and not btn('Xóa').isEnabled()
        v.search.setText('zzz')
        QTest.qWait(70)
        assert not v.cells and not v.scene.hits
        w.show_page('transfer')
        QTest.qWait(100)
        preview=w.body.findChild(TransferPreview)
        confirm=btn('Xác nhận điều chuyển')
        select(preview,12)
        assert not confirm.isEnabled()
        select(preview,25)
        assert preview.preview_ids==(12,25) and confirm.isEnabled()
        assert not api.calls and preview.route is None
        confirm.click()
        assert errors and w.current_page=='transfer' and preview.route is None
        confirm.click()
        QTest.qWait(100)
        assert api.calls[-1]['items'][0]['to_location_id']==25
        view=w.body.findChild(RackView)
        assert w.current_page=='map' and view.route==(12,25)
        assert (view.progress==1)==reduced
    finally:w.close()
