"""KhoQR Desktop - PySide6. Start server separately, then python -m desktop.main."""
import sys, os
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QDate, QTimer, QThreadPool, Slot
from desktop.depot import Depot
from desktop.dashboard import Fetch
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,QDialog,QFormLayout,
    QMessageBox,QComboBox,QSpinBox,QTextEdit,QInputDialog,QFileDialog,QFrame,QScrollArea,QAbstractItemView,
    QDateEdit,QCheckBox)
from desktop.api_client import ApiClient,ApiError

from desktop.map import build_map
from desktop import views, operations
from desktop.views import stamp
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QSplitter, QProgressBar
from PySide6.QtGui import QColor
from desktop.theme import Blueprint, WORKSPACE_STYLE, button, icon, install, raised
from desktop.dashboard import Dashboard, label
from desktop.assistant import AssistantDialog
from desktop.motion import animate, reveal, DialogMotion, confirmation, spin, flash_row, enabled


class LoginDialog(QDialog):
    def __init__(self,api):
        super().__init__()
        self.api=api
        demo=bool(os.getenv('KHOQR_DEMO'))
        self.setStyleSheet(WORKSPACE_STYLE + '''
        QDialog {background:#edf3fa;}
        QFrame#intro{background:qlineargradient(x1:0,y1:0,x2:0.7,y2:1,stop:0 #0b1d35,stop:.72 #163c61,stop:1 #102944);}
        QFrame#login {background:white;border:1px solid #d6e2ef;border-radius:20px;}
        QLineEdit{padding:11px 10px;border-radius:11px;border:1px solid #bfcfe1;background:#f8fbff;}
        QLineEdit:focus{background:white;border:2px solid #286ab0;padding:10px 9px;}
        ''')
        self.setWindowTitle('KhoQR • Đăng nhập')
        self.resize(960,555)
        self.setMinimumSize(390,455)
        self.success_timer=QTimer(self)
        self.success_timer.setSingleShot(True)
        self.success_timer.timeout.connect(self.accept)
        self.busy=self.checking=False
        root=QHBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(0)
        self.intro=QFrame()
        self.intro.setObjectName('intro')
        root.addWidget(self.intro,10)
        intro=QVBoxLayout(self.intro)
        intro.setContentsMargins(30,32,30,28)
        brand=QHBoxLayout()
        logo=QLabel()
        logo.setPixmap(icon('brand').pixmap(44,44))
        brand.addWidget(logo)
        brand.addWidget(label('KhoQR','#ffffff',size=27,weight=800))
        brand.addStretch()
        intro.addLayout(brand)
        self.art=Depot()
        intro.addWidget(self.art,1)
        intro.addWidget(label('HỆ THỐNG QUẢN LÝ KHO','#ffd078',12,700))
        self.connection=label('Đang kiểm tra máy chủ…','#c2d9f3',12,500)
        intro.addWidget(self.connection)
        form=QFrame()
        form.setObjectName('login')
        raised(form)
        self.right=QVBoxLayout()
        root.addLayout(self.right,11)
        self.right.addStretch()
        self.right.addWidget(form)
        self.right.addStretch()
        self.fields=lay=QVBoxLayout(form)
        lay.setContentsMargins(28,28,28,30)
        lay.setSpacing(10)
        lay.addWidget(label('KhoQR   /   '+('KHO MẪU' if demo else 'KHO CHÍNH'),'#99510a',12,700))
        lay.addWidget(label('Chào mừng trở lại','#112b49',24,800))
        self.small_status=label('Đang kiểm tra máy chủ…','#50637a',12,500)
        lay.addWidget(self.small_status)
        if demo:
            lay.addWidget(label('Mật khẩu trong data/demo/tai_khoan.txt','#53657c',12))
        lay.addSpacing(6)
        self.username=QLineEdit()
        self.username.setPlaceholderText('Tên đăng nhập')
        if demo:
            self.username.setText('admin')
        self.password=QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText('Nhập mật khẩu')
        for title,field in [('Tên đăng nhập',self.username),('Mật khẩu',self.password)]:
            field.addAction(icon('lock' if field is self.password else 'users','#536e8e'),QLineEdit.ActionPosition.LeadingPosition)
            field.setAccessibleName(title)
            lay.addWidget(label(title,'#223b56'))
            lay.addWidget(field)
        self.eye=self.password.addAction(icon('eye','#365779'),QLineEdit.ActionPosition.TrailingPosition)
        self.eye.setToolTip('Hiện mật khẩu')
        self.eye.setCheckable(True)
        self.eye.toggled.connect(self.toggle_password)
        self.feedback=label('','#ae3027',12,550)
        self.feedback.setWordWrap(True)
        self.feedback.setMinimumHeight(22)
        self.message=''
        lay.addWidget(self.feedback)
        self.submit=btn=button('  Đăng nhập','arrow')
        btn.setDefault(True)
        btn.clicked.connect(self.sign_in)
        lay.addSpacing(5)
        lay.addWidget(btn)
        (self.password if demo else self.username).setFocus()
        self.username.textEdited.connect(self.clear_error)
        self.password.textEdited.connect(self.clear_error)
        self.health=QTimer(self)
        self.health.setInterval(15000)
        self.health.timeout.connect(self.probe)
        self.caps=QTimer(self)
        self.caps.setInterval(250)
        self.caps.timeout.connect(self.status)

    def resizeEvent(self,event):
        narrow=self.width()<760
        self.intro.setVisible(not narrow)
        self.small_status.setVisible(narrow)
        margin=14 if self.width()<860 or self.height()<510 else 32
        self.right.setContentsMargins(margin,8,margin,8)
        self.fields.setContentsMargins(margin,margin,margin,margin)
        super().resizeEvent(event)

    def showEvent(self,event):
        super().showEvent(event)
        self.probe()
        self.health.start()
        self.caps.start()

    def hideEvent(self,event):
        self.success_timer.stop()
        self.health.stop()
        self.caps.stop()
        super().hideEvent(event)

    def probe(self):
        if self.checking or self.busy:return
        self.checking=True
        QThreadPool.globalInstance().start(Fetch(self.api,'/api/health',self.health_result))

    @Slot(object)
    def health_result(self,data):
        self.checking=False
        ok=isinstance(data,dict) and data.get('status')=='ok'
        text='●  Máy chủ đã kết nối' if ok else '●  Chưa kết nối máy chủ'
        self.connection.setText(text)
        self.connection.setStyleSheet('color:'+('#83ebc9' if ok else '#ffd078')+';font-size:12px;')
        self.small_status.setText(text)

    def toggle_password(self,visible):
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.eye.setIcon(icon('eye-off' if visible else 'eye','#365779'))
        self.eye.setToolTip('Ẩn mật khẩu' if visible else 'Hiện mật khẩu')
        self.password.setFocus()

    def clear_error(self):
        self.message=''
        self.status()

    def status(self):
        caps=False
        if sys.platform=='win32' and self.password.hasFocus():
            import ctypes
            caps=bool(ctypes.windll.user32.GetKeyState(0x14)&1)
        self.feedback.setText(self.message or ('Caps Lock đang bật' if caps else ''))

    def sign_in(self):
        if self.busy:return
        name=self.username.text().strip()
        password=self.password.text()
        if not name or not password:
            self.message='Hãy nhập đủ tên đăng nhập và mật khẩu.'
            (self.username if not name else self.password).setFocus()
            self.status()
            return
        self.busy=True
        self.clear_error()
        self.eye.setChecked(False)
        for control in (self.username,self.password,self.submit):control.setEnabled(False)
        self.submit.setText('  Đang xác thực…')
        self.submit.setIcon(icon('refresh','#405b79'))
        spin(self.submit)
        from desktop.depot import LoginJob
        QThreadPool.globalInstance().start(LoginJob(self.api,name,password,self.complete))

    @Slot(object)
    def complete(self,result):
        if not self.isVisible():return
        if getattr(self.submit,'_spin',None):self.submit._spin.stop()
        if result is not None:
            self.busy=False
            self.message=('Tên đăng nhập hoặc mật khẩu chưa đúng.' if result=='401'
                          else 'Đăng nhập thất bại. Kiểm tra máy chủ và thử lại.')
            self.submit.setText('  Đăng nhập')
            self.submit.setIcon(icon('arrow','#321c0d'))
            for control in (self.username,self.password,self.submit):control.setEnabled(True)
            self.password.setFocus()
            self.password.selectAll()
            self.status()
            self.probe()
            return
        self.password.clear()
        self.submit.setText('  Đăng nhập thành công')
        self.submit.setIcon(icon('check','#ffffff'))
        self.submit.setStyleSheet('QPushButton:disabled{background:#08785f;color:white;border-color:#075a47;}')
        def success(t):
            self.art.success=t
            self.art.update()
        animate(self.art,'_lift',400,success)
        self.success_timer.start(440 if enabled() else 0)

def table(headers,rows):
    t=QTableWidget(len(rows),len(headers));t.setHorizontalHeaderLabels(headers)
    t.setAlternatingRowColors(True);t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    for i,row in enumerate(rows):
        for j,val in enumerate(row):
            item=QTableWidgetItem('' if val is None else str(val));t.setItem(i,j,item)
    for j,title in enumerate(headers):
        if title=='ID':t.hideColumn(j)
        for i in range(t.rowCount()):
            cell=t.item(i,j)
            if title in ('Tồn','Số lượng','Giá (VND)','Thay đổi','Chênh lệch','Số mã','Số dòng','Dòng lệch'):
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
            if title in ('Trạng thái','Chênh lệch'):
                val=cell.text()
                good=val in ('Hoạt động','Đã duyệt','Đủ hàng','0')
                warn=val in ('Đang đếm','Chờ duyệt','Tồn thấp','Đang kiểm')
                cell.setForeground(QColor('#006b51' if good else '#984905' if warn else '#aa3535'))
                cell.setBackground(QColor('#def6ee' if good else '#fff2dc' if warn else '#ffeae7'))
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(42)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.horizontalHeader().setMinimumSectionSize(60)
    t.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    t.setMinimumHeight(320)
    widths={'ID':55,'Giá (VND)':120,'Ngày':175,'Thời gian':175,'Ngày lập':175,'Danh mục':180,
            'Tên đăng nhập':138,'Vai trò':118,'Trạng thái':115,'Người thực hiện':150,'Tài khoản':120,'Hành động':168}
    for col,title in enumerate(headers):
        if title in ('Tên sản phẩm','Sản phẩm','Mã phiếu','Mã QR','Tham chiếu','Vị trí','Chi tiết','Ghi chú','Họ tên','Tên'):
            widths[title]=240
        if title in widths and not (len(headers)==2 and col==1):
            t.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeMode.Interactive)
            t.setColumnWidth(col,widths[title])
    for r in range(t.rowCount()):
        for c in range(t.columnCount()):
            t.item(r,c).setToolTip(t.item(r,c).text())
    return t

def field_pair(title,widget):
    box=QVBoxLayout();box.addWidget(QLabel(title));box.addWidget(widget);return box

from backend.jobs import JOBS, profile

ACCESS_LABELS = {
    'in': 'Nhập kho', 'out': 'Xuất kho', 'transfer': 'Điều chuyển',
    'count': 'Kiểm kê', 'reports': 'Xuất báo cáo',
}

class MainWindow(QMainWindow):
    def can_open(self, key):
        if self.api.user['role']=='ADMIN':
            return True
        return key!='users' and (key not in ACCESS_LABELS or key in self.api.user.get('permissions', []))

    NAV=[('dashboard','Tổng quan'),('products','Sản phẩm'),('catalog','Danh mục / ĐVT'),
         ('packages','Kiện hàng'),('qr','Mã QR và nhãn'),('stock','Tồn kho'),('map','Sơ đồ kho'),
         ('in','Nhập kho'),('out','Xuất kho'),('transfer','Điều chuyển'),
         ('count','Kiểm kê'),('locations','Vị trí kho'),('reports','Báo cáo'),
         ('work','Vận hành kho'),('history','Nhật ký'),('users','Tài khoản'),('settings','Cài đặt')]
    GROUPS=[('TỔNG QUAN',['dashboard']),('QUẢN LÝ HÀNG HÓA',['products','catalog','packages','qr','stock','map']),
            ('VẬN HÀNH KHO',['work','in','out','transfer','count','locations']),
            ('HỆ THỐNG',['reports','history','users','settings'])]
    def __init__(self,api):
        super().__init__(); self.api=api; self.setWindowTitle('KhoQR  |  Warehouse Control Center')
        self.profile=profile(api.user)
        tint=self.profile['accent']
        style=WORKSPACE_STYLE
        if self.profile['key']!='admin':
            style+=f'QPushButton#nav[active="true"]{{background:{tint};color:white;border-left:4px solid #ffca68;}}'
            self.GROUPS=[self.GROUPS[0],self.GROUPS[2],self.GROUPS[1],self.GROUPS[3]] if self.profile['key'] in ('receiving','shipping','audit') else self.GROUPS
        self.setStyleSheet(style)
        self.resize(1420,910); self.setMinimumSize(840,580)
        self._buttons={}
        root=QWidget(); root.setObjectName('workspace'); self.setCentralWidget(root)
        main=QHBoxLayout(root); main.setContentsMargins(0,0,0,0); main.setSpacing(0)
        self.sidebar=sidebar=QFrame()
        sidebar.setObjectName('sidebar')
        self.compact=None
        side=QVBoxLayout(sidebar)
        side.setContentsMargins(12,20,12,15)
        side.setSpacing(6)
        brand=QHBoxLayout()
        logo=QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(icon('brand').pixmap(42,42))
        brand.addWidget(logo)
        self.brand=label('KhoQR',size=23,weight=700)
        brand.addWidget(self.brand,1)
        side.addLayout(brand)
        side.addSpacing(6)
        from desktop.navigation import install_menu
        install_menu(self,side)
        main.addWidget(sidebar)
        right=QWidget();right_lay=QVBoxLayout(right);right_lay.setContentsMargins(0,0,0,0);right_lay.setSpacing(0)
        bar=QFrame();bar.setObjectName('topbar');bar_lay=QHBoxLayout(bar);bar_lay.setContentsMargins(32,13,32,13)
        self.menu=button('','menu',True)
        self.menu.setAccessibleName('Thu gọn hoặc mở thanh bên')
        self.menu.clicked.connect(lambda:self.set_compact(not self.compact))
        bar_lay.addWidget(self.menu)
        bar_lay.addSpacing(8)
        section=QVBoxLayout();section.setSpacing(2)
        self.breadcrumb=QLabel('KHO HÀNG  /  TỔNG QUAN');self.breadcrumb.setStyleSheet('color:#995311;font-size:10px;font-weight:800;')
        self.bar_title=QLabel('Trung tâm điều hành');self.bar_title.setStyleSheet('color:#17263a;font-size:17px;font-weight:800;')
        section.addWidget(self.breadcrumb);section.addWidget(self.bar_title);bar_lay.addLayout(section);bar_lay.addStretch()
        date=QLabel(datetime.now().strftime('%d/%m/%Y'));date.setStyleSheet('color:#455b73;font-weight:650;')
        bar_lay.addWidget(date);bar_lay.addSpacing(16)
        refresh=button('  Làm mới','refresh',True);refresh.clicked.connect(lambda:spin(refresh));refresh.clicked.connect(lambda:self.show_page(self.current_page));bar_lay.addWidget(refresh)
        self.assistant=None
        self.chat_button=button('  Trợ lý kho','chat')
        self.chat_button.clicked.connect(self.open_assistant)
        bar_lay.addWidget(self.chat_button)
        right_lay.addWidget(bar)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True)
        self.body=Blueprint(self);self.body_layout=QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(31,29,31,38);self.body_layout.setSpacing(17)
        self.scroll.setWidget(self.body);right_lay.addWidget(self.scroll,1)
        main.addWidget(right,1);self.set_compact(self.width()<1150);self.show_page('dashboard')
    def open_assistant(self):
        if self.assistant is None:
            self.assistant=AssistantDialog(self)
        self.assistant.show()
        self.assistant.raise_()
        self.assistant.activateWindow()

    def set_compact(self,compact):
        if self.compact==compact:return
        self.marker.hide()
        self.compact=compact
        self.nav_search.setVisible(not compact)
        self.account_short.setVisible(compact)
        from desktop.navigation import filter_menu
        filter_menu(self)
        target=80 if compact else 250
        start=self.sidebar.width() if self.isVisible() else target
        animate(self.sidebar,'_width',190 if start!=target else 0,
                lambda t:self.sidebar.setFixedWidth(round(start+(target-start)*t)))
        for section in (self.brand,self.identity):
            section.setVisible(not compact)
        for key,btn in self._buttons.items():
            btn.setText('' if compact else '  '+dict(self.NAV)[key])
            btn.setProperty('compact',compact)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.menu.setToolTip('Mở thanh bên' if compact else 'Thu gọn thanh bên')

    def resizeEvent(self,event):
        if hasattr(self,'menu') and (event.oldSize().width()<1150)!=(self.width()<1150):
            self.set_compact(self.width()<1150)
        super().resizeEvent(event)

    def logout(self):
        if QMessageBox.question(self,'Đăng xuất','Đăng xuất khỏi KhoQR? Dữ liệu chưa lưu trên màn hình sẽ bị bỏ qua.')==QMessageBox.StandardButton.Yes:
            if self.assistant:self.assistant.close()
            try:self.api.request('/api/auth/logout','POST')
            except ApiError:pass
            self.api.token=''
            self.api.user={}
            self.close()

    def error(self,e):QMessageBox.warning(self,'KhoQR',str(e))
    def call(self,fun):
        try:return fun()
        except (ApiError,ValueError,KeyError,TypeError) as e:self.error(e);return None
    def clear(self):
        while self.body_layout.count():
            item=self.body_layout.takeAt(0)
            if item.widget():item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    inner=item.layout().takeAt(0)
                    if inner.widget():inner.widget().deleteLater()
    def heading(self,title,subtitle=''):
        if self.current_page in ('catalog','in','out','transfer','count','locations','reports','history','users','settings'):
            banner=QFrame()
            banner.setObjectName('taskBanner')
            row=QHBoxLayout(banner)
            row.setContentsMargins(18,12,18,12)
            row.setSpacing(14)
            mark=QLabel()
            mark.setObjectName('taskMark')
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mark.setFixedSize(46,46)
            mark.setPixmap(icon(self.current_page,'#172f4c').pixmap(25,25))
            row.addWidget(mark)
            words=QVBoxLayout()
            words.setSpacing(3)
            head=QLabel(title)
            head.setObjectName('taskTitle')
            words.addWidget(head)
            if subtitle:
                sub=QLabel(subtitle)
                sub.setWordWrap(True)
                sub.setObjectName('taskHint')
                words.addWidget(sub)
            row.addLayout(words,1)
            self.body_layout.addWidget(banner)
            return
        h=QLabel(title);h.setObjectName('heading');self.body_layout.addWidget(h)
        if subtitle:
            sub=QLabel(subtitle);sub.setWordWrap(True);sub.setObjectName('subtitle');self.body_layout.addWidget(sub)
    def actionbar(self,*pairs):
        row=QHBoxLayout();row.setSpacing(10)
        for i,(title,cb) in enumerate(pairs):
            symbols={'＋':'add','✎':'edit','↻':'refresh','☑':'count','－':'minus','✓':'check','⇆':'transfer',
                     '▧':'out','↓':'in','▤':'reports','⇄':'lock','▣':'stock','✕':'delete','×':'delete'}
            symbol=symbols.get(title[0])
            if symbol:title=title[1:].strip()
            if 'Xóa' in title:symbol='delete'
            b=button('  '+title,symbol or 'settings',i>0)
            if symbol=='delete':b.setObjectName('danger')
            b.clicked.connect(lambda checked=False,action=cb:action());row.addWidget(b)
        row.addStretch();self.body_layout.addLayout(row)
    def surface(self,title,description=''):
        card=QFrame();card.setObjectName('surface');raised(card);layout=QVBoxLayout(card)
        layout.setContentsMargins(17,14,17,16);layout.setSpacing(10)
        head=QLabel(title);head.setStyleSheet('font-size:16px;font-weight:800;color:#17263a;');layout.addWidget(head)
        if description:
            sub=QLabel(description);sub.setWordWrap(True);sub.setStyleSheet('color:#53657b;');layout.addWidget(sub)
        return card,layout
    def combo(self,rows,key='name'):
        cb=QComboBox();cb.addItem('— Chọn —',None)
        for x in rows:cb.addItem(str(x.get(key,'?')),x['id'])
        return cb
    def product_combo(self):
        return self.combo([dict(x,name=x['sku']+' — '+x['name']) for x in self.api.request('/api/products?active_only=true')])
    def package_combo(self):
        return self.combo([dict(x,name=x['code']+' • '+x['sku']+' ('+str(x['quantity'])+')') for x in self.api.request('/api/packages')])
    def location_combo(self):return self.combo(self.api.request('/api/locations'),key='label')
    def selected(self,t,rows):
        idx=t.currentRow()
        if idx<0 or idx>=len(rows) or t.isRowHidden(idx):raise ApiError('Vui lòng chọn một dòng trong bảng')
        return rows[idx]
    def show_page(self,key,query="",route=None):
        if not self.can_open(key):return
        try:
            self.clear();self.current_page=key;self.selected_sku=None
            self.bar_title.setText(dict(self.NAV).get(key,'KhoQR').split('   ')[-1])
            self.breadcrumb.setText('KHO MẪU   /   DEMO' if os.getenv('KHOQR_DEMO') else 'KHO CHÍNH')
            for k,b in self._buttons.items():
                b.setIcon(icon(k,'#ffc165' if k==key else '#becfe2'));b.setProperty('active',k==key);b.style().unpolish(b);b.style().polish(b)
            {'dashboard':self.dashboard,'products':self.products,'catalog':self.catalog,
            'packages':self.packages,'qr':lambda:views.qr(self,route),'stock':self.stock,'map':lambda:build_map(self,query,route),'in':lambda:self.receipt('IN'),
            'out':lambda:self.receipt('OUT'),'transfer':self.transfer,'count':lambda:self.counts(query),
            'locations':self.locations,'reports':self.reports,'history':self.history,
            'work':self.workbench,'users':self.users,'settings':self.settings}[key]()
            self.body_layout.addStretch();self.scroll.verticalScrollBar().setValue(0)
            if self.body_layout.itemAt(0).widget() and key!='dashboard':
                reveal(self.body_layout.itemAt(0).widget())
            btn=self._buttons[key]
            if not self.compact:
                if self.nav_search.text():self.nav_search.clear()
                for header,keys in self.groups:
                    if key in keys:header.setChecked(True)
            if self.isVisible():
                self.nav_scroll.widget().layout().activate()
                self.nav_scroll.ensureWidgetVisible(btn,0,12)
                start=self.marker.y() if self.marker.isVisible() else btn.y()+5
                animate(btn,'_pop',270,lambda t:btn.setIconSize(QSize(19+round(4*(1-abs(2*t-1))),19+round(4*(1-abs(2*t-1))))))
                self.marker.show()
                self.marker.raise_()
                animate(self.marker,'_slide',210,lambda t:self.marker.setGeometry(
                    0,round(start+(btn.y()+5-start)*t),4,btn.height()-10))
        except (ApiError,ValueError,KeyError,TypeError) as e:self.error(e)
    def dashboard(self):
        if self.profile['key']=='admin':
            self.body_layout.addWidget(Dashboard(self))
        else:
            from desktop.staff_home import staff_home
            staff_home(self)

    def products(self):
        self.heading('Quản lý sản phẩm','Kho hàng tổng hợp • Thêm, sửa và lưu hình ảnh')
        rows=self.api.request('/api/products')
        t=views.inventory(self,rows,'products',table)
        if self.api.user['role']!='ADMIN':return
        def editor(original=None):
            d=QDialog(self);d.setWindowTitle('Sửa sản phẩm' if original else 'Thêm sản phẩm');form=QFormLayout(d);d.setMinimumWidth(440)
            sku=QLineEdit(original['sku'] if original else '');sku.setReadOnly(bool(original))
            name=QLineEdit(original['name'] if original else '');category=self.combo(self.api.request('/api/categories'));unit=self.combo(self.api.request('/api/units'))
            for cb,k in [(category,'category_id'),(unit,'unit_id')]:
                if original:cb.setCurrentIndex(cb.findData(original[k]))
            minimum=QSpinBox();minimum.setRange(0,1_000_000);minimum.setValue(original['min_stock'] if original else 5)
            price=QSpinBox();price.setRange(0,2_000_000_000);price.setValue(original['price_vnd'] if original else 0)
            description=QTextEdit(original.get('description','') if original else '');description.setFixedHeight(75)
            for label,widget in [('Mã sản phẩm',sku),('Tên sản phẩm',name),('Danh mục',category),('Đơn vị',unit),('Tồn tối thiểu',minimum),('Giá VND',price),('Mô tả',description)]:form.addRow(label,widget)
            btn=QPushButton('Lưu sản phẩm');form.addRow(btn)
            def save():
                data={'name':name.text().strip(),'category_id':category.currentData(),'unit_id':unit.currentData(),
                     'min_stock':minimum.value(),'price_vnd':price.value(),'description':description.toPlainText()}
                if not data['name'] or not data['category_id'] or not data['unit_id']:raise ApiError('Điền đầy đủ thông tin sản phẩm')
                if original:self.api.request(f"/api/products/{original['id']}",'PUT',data)
                else:
                    if not sku.text().strip():raise ApiError('Thiếu mã sản phẩm')
                    self.api.request('/api/products','POST',dict(data,sku=sku.text().strip()))
                d.accept()
            btn.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('products')
        def toggle():
            x=self.selected(t,rows);self.api.request(f"/api/products/{x['id']}",'PUT',{'active':not x['active']});self.show_page('products')
        def upload():
            x=self.selected(t,rows);path,_=QFileDialog.getOpenFileName(self,'Chọn ảnh','','Ảnh (*.jpg *.jpeg *.png *.webp)')
            if path:self.api.upload_image(x['id'],path);self.show_page('products');QMessageBox.information(self,'KhoQR','Đã tải ảnh lên')
        self.actionbar(('＋ Thêm',lambda:self.call(lambda:editor())),('✎ Sửa',lambda:self.call(lambda:editor(self.selected(t,rows)))),
          ('⇄ Bật/Tắt',lambda:self.call(toggle)),('▧ Tải ảnh',lambda:self.call(upload)),('↻ Làm mới',lambda:self.show_page('products')))
    def catalog(self):
        self.heading('Danh mục và đơn vị tính','Phân loại sản phẩm trong kho hàng tổng hợp')
        catalog_items=self.api.request('/api/products')
        columns=QHBoxLayout()
        self.body_layout.addLayout(columns)
        for title,path in [('Danh mục','categories'),('Đơn vị tính','units')]:
            card,layout=self.surface(title)
            columns.addWidget(card,1)
            rows=self.api.request('/api/'+path)
            key='category_id' if path=='categories' else 'unit_id'
            t=table(['ID','Tên','Số mã'],[[x['id'],x['name'],sum(p[key]==x['id'] for p in catalog_items)] for x in rows])
            t.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
            t.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Fixed)
            t.setColumnWidth(2,80)
            tone='#2461a4' if path=='categories' else '#087861'
            for i,x in enumerate(rows):
                t.item(i,1).setIcon(icon('catalog' if path=='categories' else 'packages',tone))
                count=t.item(i,2)
                count.setForeground(QColor(tone if count.text()!='0' else '#627286'))
                count.setBackground(QColor('#e6f1fd' if path=='categories' else '#e0f5ee'))
            search=QLineEdit()
            search.setPlaceholderText('Tìm trong '+str(len(rows))+' '+title.lower())
            search.setClearButtonEnabled(True)
            def filter_names(term,grid=t):
                grid.setCurrentCell(-1,-1)
                grid.clearSelection()
                for r in range(grid.rowCount()):
                    grid.setRowHidden(r,views.fold(term) not in views.fold(grid.item(r,1).text()))
            search.textChanged.connect(filter_names)
            layout.addWidget(search)
            layout.addWidget(t)
            if self.api.user['role']=='ADMIN':
                def add(path=path):
                    name,ok=QInputDialog.getText(self,'Thêm mới','Nhập tên:')
                    if ok and name.strip():self.api.request('/api/'+path,'POST',{'name':name.strip()});self.show_page('catalog')
                def edit(path=path,rows=rows,t=t):
                    x=self.selected(t,rows);name,ok=QInputDialog.getText(self,'Sửa tên','Tên mới:',text=x['name'])
                    if ok and name.strip():self.api.request(f"/api/{path}/{x['id']}",'PUT',{'name':name.strip()});self.show_page('catalog')
                def delete(path=path,rows=rows,t=t):
                    x=self.selected(t,rows)
                    if QMessageBox.question(self,'Xác nhận',f"Xóa {x['name']}?")!=QMessageBox.StandardButton.Yes:return
                    self.api.request(f"/api/{path}/{x['id']}",'DELETE');self.show_page('catalog')
                buttons=QHBoxLayout()
                for text,fn in [('Thêm',add),('Sửa',edit),('Xóa',delete)]:
                    b=button('  Thêm','add') if text=='Thêm' else views.small(text)
                    if text!='Thêm':b.setIcon(icon('edit' if text=='Sửa' else 'delete',tone if text=='Sửa' else '#ad3737'))
                    b.clicked.connect(lambda checked=False,action=fn:self.call(action))
                    buttons.addWidget(b)
                layout.addLayout(buttons)
    def packages(self):
        self.heading('Quản lý kiện hàng','Mỗi kiện chứa một loại sản phẩm, có QR riêng')
        views.inventory(self,self.api.request('/api/packages'),'packages',table)
        if self.api.user['role']!='ADMIN':return
        def add():
            d=QDialog(self);d.setWindowTitle('Tạo kiện hàng');form=QFormLayout(d)
            code=QLineEdit();code.setPlaceholderText('K001');product=self.product_combo();desc=QLineEdit();
            form.addRow('Mã kiện',code);form.addRow('Sản phẩm',product);form.addRow('Ghi chú',desc)
            btn=QPushButton('Tạo kiện và QR');form.addRow(btn)
            def save():
                if not code.text().strip() or not product.currentData():raise ApiError('Thiếu mã kiện hoặc sản phẩm')
                self.api.request('/api/packages','POST',{'code':code.text().strip(),'product_id':product.currentData(),'description':desc.text()});d.accept()
            btn.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('packages')
        self.actionbar(('＋ Thêm kiện',lambda:self.call(add)),('↻ Làm mới',lambda:self.show_page('packages')))
    def stock(self):
        rows=self.api.request('/api/stocks')
        loose=sum(x['package_id'] is None for x in rows)
        self.heading('Tồn kho',f'{loose} dòng hàng rời   ·   {len(rows)-loose} dòng theo kiện')
        views.inventory(self,rows,'stock',table)
    def receipt(self,kind):
        operations.receipt(self,kind,table,stamp)
    def transfer(self):
        operations.transfer(self)
    def counts(self,code=''):
        self.heading('Kiểm kê kho','Kiểm đếm tại vị trí và chờ ADMIN duyệt chênh lệch')
        loc=self.location_combo()
        loc.setItemText(0,'Chọn vị trí kiểm kê')
        create=QHBoxLayout()
        create.addWidget(loc,1)
        def start():
            if not loc.currentData():raise ApiError('Chọn vị trí kho')
            self.api.request('/api/counts/start/'+str(loc.currentData()),'POST');self.show_page('count')
        new=button('  Tạo phiếu kiểm kê','add')
        new.clicked.connect(lambda:self.call(start))
        create.addWidget(new)
        self.body_layout.addLayout(create)
        locations={loc.itemData(i):loc.itemText(i) for i in range(loc.count())}
        rows=self.api.request('/api/counts')
        data_rows=[]
        for r in rows:
            state='Đã hủy' if r['status']=='CANCELLED' else 'Đã duyệt' if r['status']=='APPROVED' else 'Chờ duyệt' if r['done']==r['total'] else 'Đang đếm'
            data_rows.append([r['code'],locations.get(r['location_id'],'—'),state,
                f"{r['done']}/{r['total']}",r['diff'],stamp(r['created_at'])])
        strip=QHBoxLayout()
        for state,color in [('Đang đếm','#2262a7'),('Chờ duyệt','#a45408'),('Đã duyệt','#08775f')]:
            item=QLabel(f"{state}    {sum(row[2]==state for row in data_rows)}")
            item.setStyleSheet('background:white;color:'+color+';border-radius:11px;border-left:4px solid '+color+';padding:12px;font-weight:700;')
            strip.addWidget(item)
        self.body_layout.addLayout(strip)
        t=table(['Mã phiếu','Vị trí','Trạng thái','Tiến độ','Dòng lệch','Ngày lập'],data_rows)
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        t.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeMode.ResizeToContents)
        t.setColumnWidth(2,112)
        t.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Fixed)
        t.setColumnWidth(3,104)
        t.setWordWrap(True)
        t.verticalHeader().setMinimumSectionSize(44)
        t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.setMinimumHeight(208)
        for i,r in enumerate(rows):
            # Only the progress widget paints the fraction. Keep the same text for accessibility.
            t.item(i,3).setText('')
            progress=QProgressBar()
            progress.setAccessibleName('Đã đếm '+data_rows[i][3])
            progress.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            progress.setToolTip(data_rows[i][3]+' dòng đã đếm')
            progress.setRange(0,max(1,r['total']))
            progress.setValue(0)
            animate(progress,'_fill',260,lambda value,bar=progress,n=r['done']:bar.setValue(round(n*value)))
            progress.setFormat(data_rows[i][3])
            t.setCellWidget(i,3,progress)
        views.filters(self,t,data_rows,[('Trạng thái',[r[2] for r in data_rows])])
        self.body_layout.addWidget(t)
        def detail():
            x=self.selected(t,rows);data=self.api.request('/api/counts/'+str(x['id']))
            dlg=QDialog(self);dlg.setWindowTitle('Kiểm kê • '+data['code']);dlg.resize(780,550);lay=QVBoxLayout(dlg)
            title=QLabel('Tồn theo hệ thống là số chốt lúc tạo phiếu');lay.addWidget(title)
            if x['creator']:lay.addWidget(QLabel('Người lập  '+x['creator']+'     ·     Người duyệt  '+(x['approver'] or 'Chưa duyệt')))
            dlg.resize(980,550)
            lines=data['lines'];t2=table(['ID','Mã SP','Tên','Kiện ID','Theo máy','Thực tế','Chênh lệch'],
                [[l['id'],l['sku'],l['name'],l['package_id'] or 'Hàng rời',l['expected'],l['actual'] if l['actual'] is not None else 'Chưa nhập',l['actual']-l['expected'] if l['actual'] is not None else '—'] for l in lines]);lay.addWidget(t2)
            from desktop.photos import Photos
            t2.photos=Photos(t2,self.api)
            t2.photos.table(t2,1,lines)
            t2.setColumnWidth(1,122)
            def set_count():
                line=self.selected(t2,lines)
                num,ok=QInputDialog.getInt(dlg,'Số lượng thực tế',line['sku'],line['actual'] if line['actual'] is not None else line['expected'],0,1_000_000)
                if ok:
                    self.api.request(f"/api/counts/{x['id']}/lines/{line['id']}",'PATCH',{'actual':num})
                    dlg.accept();self.show_page('count')
            def approve():
                self.api.request('/api/counts/'+str(x['id'])+'/approve','POST');dlg.accept();self.show_page('count')
            buttons=QHBoxLayout();a=QPushButton('Nhập số thực tế');a.clicked.connect(lambda:self.call(set_count));a.setEnabled(bool(lines) and data['status']=='OPEN');buttons.addWidget(a)
            if self.api.user['role']=='ADMIN':
                def cancel_count():
                    reason,ok=QInputDialog.getText(dlg,'Hủy phiếu '+x['code'],'Lý do hủy')
                    if ok and reason.strip():
                        self.api.request(f"/api/counts/{x['id']}/cancel",'POST',{'reason':reason.strip()})
                        dlg.accept()
                        self.show_page('count')
                cancel=QPushButton('Hủy phiếu')
                cancel.setEnabled(data['status']=='OPEN')
                cancel.clicked.connect(lambda:self.call(cancel_count))
                buttons.addWidget(cancel)
                b=QPushButton('Duyệt và điều chỉnh' if lines else 'Xác nhận ô trống');b.clicked.connect(lambda:self.call(approve));b.setEnabled(data['status']=='OPEN');buttons.addWidget(b)
            lay.addLayout(buttons);dlg.exec()
        self.actionbar(('☑ Xem / Cập nhật phiếu',lambda:self.call(detail)),('↻ Làm mới',lambda:self.show_page('count')))
        if code:
            for i,row in enumerate(rows):
                if row['code']==code:
                    t.setRowHidden(i,False);t.selectRow(i)
                    self.call(detail)
                    break
    def locations(self):

        rows=self.api.request('/api/locations')
        stocks=self.api.request('/api/stocks')
        used={x['location_id'] for x in stocks if x['quantity']>0}
        tree=QTreeWidget()
        tree.setAlternatingRowColors(True)
        tree.setHeaderLabels(['Khu vực và kệ','Tình trạng'])
        tree.header().setStretchLastSection(False)
        tree.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        tree.header().setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed)
        tree.setColumnWidth(1,180)
        tree.setMinimumHeight(340)
        groups={}
        for i,x in enumerate(rows):
            for key,parent,name in [(x['zone'],tree,x['zone']),((x['zone'],x['shelf']),None,x['shelf'])]:
                if key not in groups:groups[key]=QTreeWidgetItem(parent or groups[x['zone']],[name])
            node=QTreeWidgetItem(groups[x['zone'],x['shelf']],[x['bin'],'Có hàng' if x['id'] in used else 'Trống'])
            node.setData(0,Qt.ItemDataRole.UserRole,i)
            node.setForeground(1,QColor('#047059' if x['id'] in used else '#52677f'))
            node.setIcon(0,icon('packages' if x['id'] in used else 'locations','#3574ac'))
        for key,parent in groups.items():
            parent.setIcon(0,icon('stock' if isinstance(key,str) else 'catalog','#284b71'))
        view=build_map(self,management=(rows,stocks,tree))
        def chosen():
            key=view.selector.currentData()
            loc=next((x for x in rows if x['id']==key),None)
            if not loc:raise ApiError('Chọn ô trên sơ đồ hoặc danh sách vị trí.')
            return loc
        tree.itemDoubleClicked.connect(lambda item,col:self.show_page('map',route=chosen()['id'])
                                       if item.data(0,Qt.ItemDataRole.UserRole) is not None else None)
        if self.api.user['role']!='ADMIN':return
        def add():
            d=QDialog(self);d.setWindowTitle('Thêm vị trí kho');form=QFormLayout(d)
            zone=QLineEdit();shelf=QLineEdit();bin=QLineEdit()
            for label,widget in [('Khu vực',zone),('Kệ',shelf),('Ô',bin)]:form.addRow(label,widget)
            b=QPushButton('Lưu');form.addRow(b)
            def save():
                self.api.request('/api/locations','POST',{'zone':zone.text(),'shelf':shelf.text(),'bin':bin.text()});d.accept()
            b.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('locations')
        def edit():
            x=chosen()
            d=QDialog(self);d.setWindowTitle('Sửa vị trí kho');form=QFormLayout(d)
            zone=QLineEdit(x['zone']);shelf=QLineEdit(x['shelf']);bin=QLineEdit(x['bin'])
            for label,widget in [('Khu vực',zone),('Kệ',shelf),('Ô',bin)]:form.addRow(label,widget)
            b=QPushButton('Lưu');form.addRow(b)
            def save():
                self.api.request(f"/api/locations/{x['id']}",'PUT',{'zone':zone.text(),'shelf':shelf.text(),'bin':bin.text()});d.accept()
            b.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('locations')
        def delete():
            x=chosen()
            if QMessageBox.question(self,'Xác nhận','Xóa vị trí '+x['label']+'?')!=QMessageBox.StandardButton.Yes:return
            self.api.request(f"/api/locations/{x['id']}",'DELETE');self.show_page('locations')
        add_button=button('  Thêm vị trí','add')
        add_button.clicked.connect(lambda:self.call(add))
        view.side.addWidget(add_button)
        actions=QHBoxLayout()
        for title,symbol,fn in [('Sửa','edit',edit),('Xóa','delete',delete)]:
            b=views.small(title)
            b.setIcon(icon(symbol,'#aa3737' if symbol=='delete' else '#28547a'))
            b.clicked.connect(lambda checked=False,action=fn:self.call(action))
            b.setEnabled(False)
            view.selector.currentIndexChanged.connect(lambda i,btn=b:btn.setEnabled(i>0))
            actions.addWidget(b)
        view.side.addLayout(actions)
    def reports(self):
        self.heading('Báo cáo và xuất dữ liệu', 'Excel/PDF: tồn kho, biến động, phiếu nhập/xuất và kiểm kê')
        panel, layout = self.surface('Bộ lọc thời gian', 'Tích chọn để lọc theo khoảng ngày; bỏ chọn để xuất toàn bộ dữ liệu.')
        filters = QHBoxLayout()
        filters.setSpacing(18)

        today = QDate.currentDate()
        first_day = QDate(today.year(), today.month(), 1)

        def date_control(label, default_date):
            section = QWidget()
            column = QVBoxLayout(section)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(8)
            enabled = QCheckBox(label)
            date = QDateEdit()
            date.setCalendarPopup(True)
            date.setDisplayFormat('dd/MM/yyyy')
            date.setDate(default_date)
            date.setMinimumDate(QDate(2000, 1, 1))
            date.setMaximumDate(QDate(2100, 12, 31))
            date.setEnabled(False)
            date.setMinimumWidth(220)
            enabled.toggled.connect(date.setEnabled)
            column.addWidget(enabled)
            column.addWidget(date)
            return section, enabled, date

        left, use_start, start_date = date_control('Lọc từ ngày', first_day)
        right, use_end, end_date = date_control('Lọc đến ngày', today)
        filters.addWidget(left, 1)
        filters.addWidget(right, 1)
        layout.addLayout(filters)

        for field in (start_date,end_date):field.setToolTip('Mở lịch để chọn ngày, tháng và năm.')

        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(10)
        current_month = QPushButton('Tháng này')
        current_month.setObjectName('light')
        all_dates = QPushButton('Tất cả thời gian')
        all_dates.setObjectName('light')

        def this_month():
            start_date.setDate(QDate(QDate.currentDate().year(), QDate.currentDate().month(), 1))
            end_date.setDate(QDate.currentDate())
            use_start.setChecked(True)
            use_end.setChecked(True)

        def clear_filter():
            use_start.setChecked(False)
            use_end.setChecked(False)

        current_month.clicked.connect(this_month)
        all_dates.clicked.connect(clear_filter)
        shortcuts.addWidget(current_month)
        shortcuts.addWidget(all_dates)
        shortcuts.addStretch()
        layout.addLayout(shortcuts)
        self.body_layout.addWidget(panel)

        def download(code, ext):
            from urllib.parse import urlencode
            filter_values = {}
            if use_start.isChecked():
                filter_values['start'] = start_date.date().toString('yyyy-MM-dd')
            if use_end.isChecked():
                filter_values['end'] = end_date.date().toString('yyyy-MM-dd')
            if use_start.isChecked() and use_end.isChecked() and start_date.date() > end_date.date():
                raise ApiError('Ngày bắt đầu không được lớn hơn ngày kết thúc.')
            if ext=='advice':
                from desktop.dashboard import Fetch
                from PySide6.QtCore import QThreadPool, Slot
                class Insight(QDialog):
                    @Slot(object)
                    def display(self,result):
                        self.text.setText(result['text'] if isinstance(result,dict) else str(result))
                dlg=Insight(self)
                dlg.setWindowTitle('Phân tích báo cáo')
                dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
                dlg.setMinimumWidth(440)
                view=QVBoxLayout(dlg)
                dlg.text=QLabel('Đang phân tích dữ liệu…')
                dlg.text.setWordWrap(True)
                dlg.text.setTextFormat(Qt.TextFormat.PlainText)
                view.addWidget(dlg.text)
                path=f'/api/reports/{code}.advice'
                if code not in ('stock','value','slow') and filter_values:path+='?'+urlencode(filter_values)
                QThreadPool.globalInstance().start(Fetch(self.api,path,dlg.display))
                dlg.show()
                return
            if ext=='json':
                path=f'/api/reports/{code}.json'
                if code not in ('stock','value','slow') and filter_values:path+='?'+urlencode(filter_values)
                report=self.api.request(path)
                dlg=QDialog(self);dlg.resize(1030,600);dlg.setWindowTitle(report['title'])
                view=QVBoxLayout(dlg)
                view.addWidget(QLabel(f"{len(report['rows'])} dòng   ·   "+report['title']))
                view.addWidget(table(report['headers'],report['rows']))
                dlg.exec()
                return
            filename, _ = QFileDialog.getSaveFileName(
                self, 'Xuất báo cáo', f'KhoQR_{code}.{ext}', f'{ext.upper()} (*.{ext})'
            )
            if filename:
                path = f'/api/reports/{code}.{ext}'
                if code not in ('stock','value','slow') and filter_values:
                    path += '?' + urlencode(filter_values)
                Path(filename).write_bytes(self.api.request(path, raw=True))
                QMessageBox.information(self, 'KhoQR', 'Đã xuất: ' + filename)

        def compare():
            from urllib.parse import urlencode
            from desktop.dashboard import Plot
            a=start_date.date() if use_start.isChecked() else first_day
            b=end_date.date() if use_end.isChecked() else today
            days=a.daysTo(b)+1
            if not 1<=days<=366 or b>today:raise ApiError('Chọn khoảng từ 1 đến 366 ngày đã qua.')
            box=QDialog(self);box.resize(810,530);box.setWindowTitle('So sánh với kỳ liền trước')
            lay=QVBoxLayout(box)
            for offset in [0,-days]:
                period=dict(span='custom',start=a.addDays(offset).toString('yyyy-MM-dd'),end=b.addDays(offset).toString('yyyy-MM-dd'))
                result=self.api.request('/api/dashboard?'+urlencode(period))
                lay.addWidget(QLabel(f"{period['start']} → {period['end']}     Nhập {sum(r['nhap'] for r in result['chart'])} lượt     Xuất {sum(r['xuat'] for r in result['chart'])} lượt"))
                lay.addWidget(Plot(result))
            box.exec()
        compare_button=views.small('So sánh hai kỳ')
        compare_button.clicked.connect(lambda:self.call(compare))
        shortcuts.addWidget(compare_button)
        card,card_layout=self.surface('Chọn báo cáo')
        choices=QComboBox()
        choices.setAccessibleName('Loại báo cáo')
        for code, label in [('stock', 'Báo cáo tồn kho'),
                            ('movements', 'Biến động nhập/xuất'),
                            ('receipts', 'Danh sách phiếu nhập/xuất'),
                            ('counts', 'Kết quả kiểm kê'),('slow','Hàng tồn lâu · hiện tại'),('value','Giá trị tồn kho · hiện tại')]:
            if code=='value' and self.api.user['role']!='ADMIN':continue
            choices.addItem(icon('reports','#255283'),label,code)
        card_layout.addWidget(choices)
        actions=QHBoxLayout()
        for name,ext in [('Phân tích AI','advice'),('Xem trước','json'),('Xuất Excel','xlsx'),('Xuất PDF','pdf')]:
            control=button('  '+name,'in',ext=='pdf') if ext in ('pdf','xlsx') else views.small(name)
            control.clicked.connect(lambda checked=False,fmt=ext:self.call(lambda:download(choices.currentData(),fmt)))
            actions.addWidget(control)
        card_layout.addLayout(actions)
        self.body_layout.addWidget(card)

    def history(self):
        views.history(self,table)
    def users(self):
        rows=self.api.request('/api/users')
        self.heading('Quản lý tài khoản',f"{sum(x['active'] for x in rows)}/{len(rows)} hoạt động   ·   {sum(x['role']=='ADMIN' for x in rows)} quản trị viên")
        def summary(x):
            if x['role']=='ADMIN': return 'Toàn quyền'
            return ', '.join(ACCESS_LABELS[k] for k in x['permissions']) or 'Chỉ tra cứu'
        t=table(['Tên đăng nhập','Họ tên','Chức vụ','Trạng thái','Quyền nghiệp vụ'],
                [[x['username'],x['full_name'],profile(x)['title'],'Hoạt động' if x['active'] else 'Khóa',
                  summary(x)] for x in rows])
        for i,x in enumerate(rows):
            t.item(i,0).setIcon(icon('users','#215aa0' if x['active'] else '#7e8999'))
        views.filters(self,t,[[t.item(i,j).text() for j in range(t.columnCount())] for i in range(len(rows))],
                      [('Trạng thái',['Hoạt động' if x['active'] else 'Khóa' for x in rows])])
        t.setColumnWidth(1,165)
        t.setColumnWidth(2,190)
        t.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeMode.Stretch)
        t.setWordWrap(True)
        t.verticalHeader().setMinimumSectionSize(44)
        t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.horizontalHeader().sectionResized.connect(lambda col,*_:t.resizeRowsToContents() if col==4 else None)
        t.setMinimumHeight(350)
        self.body_layout.addWidget(t)

        def editor(staff=None):
            if staff and staff['role']!='NHAN_VIEN':
                raise ApiError('Tài khoản quản trị có toàn quyền.')
            d=QDialog(self)
            d.setWindowTitle('Phân quyền • '+staff['username'] if staff else 'Tạo tài khoản')
            form=QFormLayout(d)
            if not staff:
                name=QLineEdit()
                full=QLineEdit()
                password=QLineEdit()
                password.setEchoMode(QLineEdit.EchoMode.Password)
                role=QComboBox()
                role.addItem('Nhân viên','NHAN_VIEN')
                role.addItem('Quản trị viên','ADMIN')
                for label,widget in [('Tên đăng nhập',name),('Họ tên',full),('Mật khẩu từ 8 ký tự',password),('Vai trò',role)]:
                    form.addRow(label,widget)
            else:
                form.addRow('Nhân viên',QLabel(staff['full_name']))
            box=QWidget()
            layout=QVBoxLayout(box)
            job=QComboBox()
            job.setObjectName('staffJob')
            job.addItem('Tự động theo quyền',None)
            for key,(title,_,_) in JOBS.items():job.addItem(title,key)
            if staff and staff.get('job'):job.setCurrentIndex(job.findData(staff['job']))
            layout.addWidget(QLabel('Chức vụ'))
            layout.addWidget(job)
            layout.addWidget(QLabel('Chọn chức vụ để điền quyền mẫu. Bạn có thể chỉnh lại từng quyền.'))
            checks={}
            for key,label in ACCESS_LABELS.items():
                check=QCheckBox(label)
                check.setChecked(bool(staff and key in staff['permissions']))
                layout.addWidget(check)
                checks[key]=check
            def preset():
                key=job.currentData()
                if key:
                    for permission,check in checks.items():
                        check.setChecked(permission in JOBS[key][2])
            job.currentIndexChanged.connect(preset)
            form.addRow(box)
            if not staff:
                role.currentIndexChanged.connect(lambda _:box.setVisible(role.currentData()=='NHAN_VIEN'))
            b=QPushButton('Lưu quyền' if staff else 'Tạo tài khoản')
            form.addRow(b)
            def save():
                grants=[k for k,v in checks.items() if v.isChecked()]
                if staff:
                    self.api.request(f"/api/users/{staff['id']}/permissions",'PATCH',{'permissions':grants,'job':job.currentData()})
                else:
                    self.api.request('/api/users','POST',{'username':name.text().strip(),'full_name':full.text().strip(),
                        'password':password.text(),'role':role.currentData(),'permissions':grants,'job':job.currentData() if role.currentData()=='NHAN_VIEN' else None})
                d.accept()
            b.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('users')
        def toggle():
            x=self.selected(t,rows);self.api.request('/api/users/'+str(x['id'])+'/toggle','PATCH');self.show_page('users')
        def matrix():
            dlg=QDialog(self);dlg.resize(940,510);dlg.setWindowTitle('Ma trận quyền nghiệp vụ')
            layout=QVBoxLayout(dlg)
            layout.addWidget(table(['Họ tên',*ACCESS_LABELS.values()],
                [[r['full_name']]+['Có' if k in r['permissions'] or r['role']=='ADMIN' else '—' for k in ACCESS_LABELS] for r in rows]))
            dlg.exec()
        def reset_staff():
            x=self.selected(t,rows)
            if x['role']=='ADMIN':
                QMessageBox.information(self,'Tài khoản','Chỉ đặt lại mật khẩu nhân viên.')
                return
            value,ok=QInputDialog.getText(self,'Đặt lại mật khẩu',x['username']+' · Ít nhất 8 ký tự',QLineEdit.EchoMode.Password)
            if ok:
                self.api.request('/api/users/'+str(x['id'])+'/password','POST',{'password':value})
                QMessageBox.information(self,'Đã cập nhật','Nhân viên cần đăng nhập lại.')
        self.actionbar(('＋ Tạo tài khoản',lambda:self.call(editor)),('Phân quyền',lambda:self.call(lambda:editor(self.selected(t,rows)))),('⇄ Khóa/Mở khóa',lambda:self.call(toggle)),('Ma trận',matrix),('Đặt lại mật khẩu',lambda:self.call(reset_staff)))
    def workbench(self):
        import json
        from PySide6.QtCore import QUrl
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWebEngineCore import QWebEngineProfile
        web_profile=QWebEngineProfile(self)
        view=QWebEngineView(web_profile,self)
        view.destroyed.connect(web_profile.deleteLater)
        def download(request):
            if request.mimeType()!='image/png':return
            filename,_=QFileDialog.getSaveFileName(self,'Lưu tem vị trí','KhoQR.png','PNG (*.png)')
            if filename:
                request.setDownloadDirectory(str(Path(filename).parent))
                request.setDownloadFileName(Path(filename).name)
                request.accept()
        web_profile.downloadRequested.connect(download)
        view.setMinimumHeight(max(540,self.scroll.viewport().height()-78))
        self.body_layout.addWidget(view)
        url=QUrl(self.api.base+'/static/workbench.html?v=2')
        def connected(ok):
            if ok and view.url()==url and self.current_page=='work':
                view.page().runJavaScript('boot('+json.dumps(self.api.token)+')')
        view.loadFinished.connect(connected)
        view.load(url)
    def settings(self):
        self.heading('Cài đặt và sao lưu','SQLite lưu cục bộ trên máy chạy FastAPI')
        profile,layout=self.surface('Tài khoản và kết nối')
        layout.addWidget(QLabel(self.api.user['full_name']+'   ·   '+self.api.user['username']))
        layout.addWidget(QLabel('Máy chủ   '+self.api.base))
        pane=QHBoxLayout()
        pane.addWidget(profile,1)
        prefs,layout=self.surface('Giao diện và trợ lý','Trợ lý cục bộ chỉ đọc dữ liệu theo quyền tài khoản.')
        motion=QCheckBox('Giảm chuyển động trong phiên này')
        motion.setChecked(os.getenv('KHOQR_REDUCED_MOTION')=='1')
        motion.toggled.connect(lambda active:os.environ.update(KHOQR_REDUCED_MOTION='1' if active else '0'))
        layout.addWidget(motion)
        ask=views.small('Mở trợ lý KhoQR')
        ask.clicked.connect(self.open_assistant)
        layout.addWidget(ask)
        pane.addWidget(prefs,1)
        self.body_layout.addLayout(pane)
        if self.api.user['role']!='ADMIN':return
        def backup():
            info=self.api.request('/api/backup','POST')
            filename,kind=QFileDialog.getSaveFileName(self,'Lưu bản sao lưu',info['name'].replace('.db','.zip'),'Kho và ảnh (*.zip);;SQLite (*.db)')
            if '*.zip' in kind:info['name']=info['name'].replace('.db','.zip')
            if filename:Path(filename).write_bytes(self.api.request('/api/backup/download/'+info['name'],raw=True))
            QMessageBox.information(self,'Sao lưu','Đã tạo bản sao lưu '+info['name'])
        storage,layout=self.surface('Sao lưu dữ liệu','Dừng máy chủ trước khi khôi phục theo hướng dẫn trong README.')
        save=button('  Sao lưu kho và ảnh','stock')
        save.clicked.connect(lambda:self.call(backup))
        layout.addWidget(save,0,Qt.AlignmentFlag.AlignLeft)
        self.body_layout.addWidget(storage)

def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app=QApplication(sys.argv);install(app)
    motion=DialogMotion(app)
    app.installEventFilter(motion)
    while True:
        api=ApiClient(os.getenv('KHOQR_API_URL','http://127.0.0.1:8000'))
        dialog=LoginDialog(api)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return 0
        window=MainWindow(api)
        if os.getenv('KHOQR_DEMO'):
            window.setWindowTitle('KhoQR DEMO • Dữ liệu mẫu')
        slide=enabled() and not window.compact
        if slide:window.sidebar.setFixedWidth(80)
        window.show()
        if slide and not window.compact:
            animate(window.sidebar,'_width',220,lambda t:window.sidebar.setFixedWidth(round(80+170*t)))
        result=app.exec()
        if api.token:return result
        window.deleteLater()

if __name__=='__main__':sys.exit(main())
