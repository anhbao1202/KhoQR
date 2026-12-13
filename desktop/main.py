"""KhoQR Desktop - PySide6. Start server separately, then python -m desktop.main."""
import sys
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QDate
from PySide6.QtGui import QFont, QPixmap, QPainter, QColor, QPen
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,QDialog,QFormLayout,
    QMessageBox,QComboBox,QSpinBox,QTextEdit,QInputDialog,QFileDialog,QFrame,QScrollArea,QAbstractItemView,
    QDateEdit,QCheckBox)
from desktop.api_client import ApiClient,ApiError

STYLE='''
QMainWindow, QWidget, QDialog {background:#F5F7FB; color:#18243C; font-family:"Segoe UI"; font-size:13px;}
QLabel {background:transparent;}
QLabel#heading {font-size:29px; font-weight:800; color:#172B4D;}
QLabel#subtitle {font-size:13px; color:#71829A;}
QFrame#sidebar {background:#101B32;border:0;}
QFrame#sidebar QLabel {background:transparent;color:#EEF4FF;}
QLabel#navgroup {color:#7F94B3;font-size:10px;font-weight:800;letter-spacing:1.2px;padding:13px 12px 4px;}
QPushButton#nav {background:transparent;border:0;border-radius:10px;color:#ADBBD2;text-align:left;font-weight:600;font-size:13px;padding:11px 13px;min-height:18px;}
QPushButton#nav:hover {background:#1C2E4C;color:white;}
QPushButton#nav[active="true"] {background:#2857DD;color:white;font-weight:800;}
QFrame#topbar {background:white;border-bottom:1px solid #E7EDF5;}
QFrame#topbar QLabel {background:transparent;}
QFrame#hero {background:#182D66;border-radius:19px;}
QFrame#hero QLabel {color:white;}
QFrame#stat {background:white;border:1px solid #E5EBF4;border-radius:16px;}
QFrame#stat QLabel {background:transparent;}
QFrame#surface {background:white;border:1px solid #E5EBF4;border-radius:17px;}
QFrame#surface QLabel {background:transparent;}
QPushButton {background:#305CE8;border:1px solid #305CE8;color:white;border-radius:9px;padding:10px 15px;font-weight:700;min-height:20px;}
QPushButton:hover {background:#224BD0;border-color:#224BD0;}
QPushButton:disabled {background:#E2E8F0;color:#8794A6;border-color:#E2E8F0;}
QPushButton#light {background:#EDF3FF;border:1px solid #DCE7FF;color:#2751BC;}
QPushButton#danger {background:#D94B5B;border-color:#D94B5B;}
QPushButton#topaction {background:#F1F5FB;border:1px solid #E4EAF3;color:#2A4264;padding:7px 13px;}
QLineEdit,QComboBox,QSpinBox,QTextEdit {background:white;color:#192B45;border:1px solid #D8E2EF;border-radius:9px;padding:9px 11px;min-height:22px;selection-background-color:#C8D9FF;}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QTextEdit:focus {border:2px solid #6186FF;}
QTableWidget {background:white;alternate-background-color:#F8FAFE;border:1px solid #E2E9F3;border-radius:12px;gridline-color:#F0F3F8;selection-background-color:#E1EAFF;selection-color:#172D60;outline:none;}
QTableWidget::item {padding:8px;border-bottom:1px solid #EEF2F7;}
QHeaderView::section {background:#EFF3FA;color:#60718A;border:0;border-bottom:1px solid #E4EAF3;padding:12px;font-weight:800;}
QDateEdit {background:white;color:#192B45;border:1px solid #D8E2EF;border-radius:9px;padding:9px 11px;min-height:28px;}
QDateEdit:focus {border:2px solid #6186FF;}
QDateEdit:disabled {background:#F0F3F8;color:#A1ADBE;}
QDateEdit::drop-down {width:38px;border:0;border-left:1px solid #E1E8F2;background:#EFF4FF;border-top-right-radius:8px;border-bottom-right-radius:8px;}
QDateEdit::down-arrow {image:none;width:0;height:0;}
QCheckBox {spacing:9px;color:#425775;font-size:13px;}
QCheckBox::indicator {width:17px;height:17px;}
QCalendarWidget QWidget#qt_calendar_navigationbar {background:#244BCC;}
QCalendarWidget QToolButton {color:white;background:#244BCC;border:0;border-radius:5px;padding:5px;}
QCalendarWidget QToolButton:hover {background:#416BE6;}
QCalendarWidget QAbstractItemView {background:white;color:#1D3151;selection-background-color:#305CE8;selection-color:white;outline:none;}
QCalendarWidget QSpinBox {background:white;color:#192B45;}
QScrollArea {border:0;background:transparent;}
QScrollBar:vertical {width:8px;background:transparent;}
QScrollBar::handle:vertical {background:#C7D2E3;border-radius:4px;min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
''' 
class LoginDialog(QDialog):
    def __init__(self,api):
        super().__init__();self.api=api
        self.setWindowTitle('KhoQR • Đăng nhập');self.setMinimumWidth(430)
        lay=QVBoxLayout(self);lay.setContentsMargins(36,34,36,32);lay.setSpacing(16)
        head=QLabel('▦  KhoQR');head.setStyleSheet('font-size:31px;font-weight:800;color:#245CDA');lay.addWidget(head)
        intro=QLabel('Đăng nhập để quản lý kho hàng của bạn');intro.setStyleSheet('color:#64748B;font-size:13px');lay.addWidget(intro);lay.addSpacing(12)
        self.username=QLineEdit();self.username.setPlaceholderText('Tên đăng nhập');self.username.setText('admin')
        self.password=QLineEdit();self.password.setEchoMode(QLineEdit.EchoMode.Password);self.password.setPlaceholderText('Mật khẩu')
        lay.addWidget(QLabel('TÊN ĐĂNG NHẬP'));lay.addWidget(self.username);lay.addWidget(QLabel('MẬT KHẨU'));lay.addWidget(self.password)
        btn=QPushButton('Đăng nhập  →');btn.setMinimumHeight(44);btn.clicked.connect(self.sign_in);lay.addSpacing(5);lay.addWidget(btn)
        self.password.returnPressed.connect(self.sign_in)
    def sign_in(self):
        try:self.api.login(self.username.text().strip(),self.password.text());self.accept()
        except ApiError as e:QMessageBox.warning(self,'Đăng nhập thất bại',str(e))

class MiniChart(QWidget):
    def __init__(self,points):super().__init__();self.points=points;self.setMinimumHeight(230)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect=self.rect();L=55;T=24;B=40;R=15;h=max(20,rect.height()-T-B);w=max(20,rect.width()-L-R)
        maximum=max([1]+[max(x.get('nhap',0),x.get('xuat',0)) for x in self.points])*1.15
        p.setPen(QPen(QColor('#CFDCE8'),1))
        for tick in range(5):
            y=T+h*tick/4;p.drawLine(L,int(y),L+w,int(y));p.setPen(QColor('#75889C'))
            p.drawText(5,int(y)+4,str(round(maximum*(4-tick)/4)));p.setPen(QPen(QColor('#CFDCE8'),1))
        count=max(1,len(self.points));step=w/count
        for i,item in enumerate(self.points):
            center=L+(i+.5)*step;bw=min(27,step*.25)
            for j,(key,color) in enumerate([('nhap','#2474B9'),('xuat','#20A88B')]):
                val=item.get(key,0);bar_h=h*val/maximum
                x=center+(j-.5)*bw-1
                p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(color))
                p.drawRoundedRect(int(x),int(T+h-bar_h),int(bw),int(bar_h),3,3)
            p.setPen(QColor('#4C6580'));p.drawText(int(center-step*.4),int(T+h+20),int(step*.8),20,Qt.AlignmentFlag.AlignCenter,item['month'][5:])
        p.end()

def table(headers,rows):
    t=QTableWidget(len(rows),len(headers));t.setHorizontalHeaderLabels(headers)
    t.setAlternatingRowColors(True);t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    for i,row in enumerate(rows):
        for j,val in enumerate(row):
            item=QTableWidgetItem('' if val is None else str(val));t.setItem(i,j,item)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().hide();t.setMinimumHeight(360)
    return t

def field_pair(title,widget):
    box=QVBoxLayout();box.addWidget(QLabel(title));box.addWidget(widget);return box

class MainWindow(QMainWindow):
    NAV=[('dashboard','◫   Tổng quan'),('products','▤   Sản phẩm'),('catalog','▦   Danh mục / ĐVT'),
         ('packages','▣   Kiện hàng'),('qr','▧   Mã QR & nhãn'),('stock','▥   Tồn kho'),
         ('in','↙   Nhập kho'),('out','↗   Xuất kho'),('transfer','⇄   Điều chuyển'),
         ('count','☑   Kiểm kê'),('locations','⌗   Vị trí kho'),('reports','▤   Báo cáo'),
         ('history','◷   Nhật ký'),('users','♙   Tài khoản'),('settings','⚙   Cài đặt')]
    GROUPS=[('TỔNG QUAN',['dashboard']),('QUẢN LÝ HÀNG HÓA',['products','catalog','packages','qr','stock']),
            ('VẬN HÀNH KHO',['in','out','transfer','count','locations']),
            ('HỆ THỐNG',['reports','history','users','settings'])]
    def __init__(self,api):
        super().__init__(); self.api=api; self.setWindowTitle('KhoQR  |  Warehouse Control Center')
        self.resize(1480,920); self.setMinimumSize(1060,690)
        self._buttons={}
        root=QWidget(); self.setCentralWidget(root)
        main=QHBoxLayout(root); main.setContentsMargins(0,0,0,0); main.setSpacing(0)
        sidebar=QFrame(); sidebar.setObjectName('sidebar'); sidebar.setFixedWidth(252)
        side=QVBoxLayout(sidebar); side.setContentsMargins(15,24,15,17); side.setSpacing(5)
        brand=QLabel('▦   KhoQR'); brand.setStyleSheet('font-size:27px;font-weight:900;color:white;')
        side.addWidget(brand)
        sub=QLabel('WAREHOUSE CONTROL CENTER');sub.setStyleSheet('color:#8FA8D1;font-size:10px;font-weight:750;letter-spacing:1px;')
        side.addWidget(sub); side.addSpacing(17)
        nav_scroll=QScrollArea();nav_scroll.setWidgetResizable(True);nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner=QWidget();inner.setStyleSheet('background:transparent;')
        nl=QVBoxLayout(inner);nl.setContentsMargins(0,0,0,0);nl.setSpacing(2)
        names=dict(self.NAV)
        for group,keys in self.GROUPS:
            keys=[k for k in keys if k!='users' or self.api.user['role']=='ADMIN']
            if not keys:continue
            section=QLabel(group);section.setObjectName('navgroup');nl.addWidget(section)
            for key in keys:
                btn=QPushButton(names[key]);btn.setObjectName('nav');btn.setProperty('active',False)
                btn.clicked.connect(lambda checked=False,k=key:self.show_page(k))
                nl.addWidget(btn); self._buttons[key]=btn
        nl.addStretch();nav_scroll.setWidget(inner);side.addWidget(nav_scroll,1)
        identity=QFrame();identity.setStyleSheet('QFrame{background:#1D3151;border-radius:11px;}QLabel{color:#E9F1FF;}')
        il=QVBoxLayout(identity);il.setContentsMargins(12,11,12,11);il.setSpacing(3)
        userlabel=QLabel('●  '+self.api.user['full_name']);userlabel.setStyleSheet('font-size:12px;font-weight:800;')
        role=QLabel('     '+self.api.user['role']);role.setStyleSheet('color:#9DB6DD;font-size:11px;')
        il.addWidget(userlabel);il.addWidget(role);side.addWidget(identity)
        main.addWidget(sidebar)
        right=QWidget();right_lay=QVBoxLayout(right);right_lay.setContentsMargins(0,0,0,0);right_lay.setSpacing(0)
        bar=QFrame();bar.setObjectName('topbar');bar_lay=QHBoxLayout(bar);bar_lay.setContentsMargins(32,13,32,13)
        section=QVBoxLayout();section.setSpacing(2)
        self.breadcrumb=QLabel('KHO HÀNG  /  TỔNG QUAN');self.breadcrumb.setStyleSheet('color:#7C8DA5;font-size:10px;font-weight:800;')
        self.bar_title=QLabel('Trung tâm điều hành');self.bar_title.setStyleSheet('color:#172B4D;font-size:17px;font-weight:800;')
        section.addWidget(self.breadcrumb);section.addWidget(self.bar_title);bar_lay.addLayout(section);bar_lay.addStretch()
        date=QLabel(datetime.now().strftime('%d/%m/%Y'));date.setStyleSheet('color:#60718C;font-weight:650;')
        bar_lay.addWidget(date);bar_lay.addSpacing(16)
        refresh=QPushButton('↻  Làm mới');refresh.setObjectName('topaction');refresh.clicked.connect(lambda:self.show_page(self.current_page));bar_lay.addWidget(refresh)
        right_lay.addWidget(bar)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True)
        self.body=QWidget();self.body_layout=QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(31,29,31,38);self.body_layout.setSpacing(17)
        self.scroll.setWidget(self.body);right_lay.addWidget(self.scroll,1)
        main.addWidget(right,1);self.show_page('dashboard')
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
        h=QLabel(title);h.setObjectName('heading');self.body_layout.addWidget(h)
        if subtitle:
            sub=QLabel(subtitle);sub.setObjectName('subtitle');self.body_layout.addWidget(sub)
    def actionbar(self,*pairs):
        row=QHBoxLayout();row.setSpacing(10)
        for i,(title,cb) in enumerate(pairs):
            b=QPushButton(title);b.setObjectName('light' if i>0 else 'primary')
            b.clicked.connect(cb);row.addWidget(b)
        row.addStretch();self.body_layout.addLayout(row)
    def surface(self,title,description=''):
        card=QFrame();card.setObjectName('surface');layout=QVBoxLayout(card)
        layout.setContentsMargins(22,20,22,22);layout.setSpacing(13)
        head=QLabel(title);head.setStyleSheet('font-size:16px;font-weight:800;color:#172B4D;');layout.addWidget(head)
        if description:
            sub=QLabel(description);sub.setStyleSheet('color:#8190A5;');layout.addWidget(sub)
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
        if idx<0 or idx>=len(rows):raise ApiError('Vui lòng chọn một dòng trong bảng')
        return rows[idx]
    def show_page(self,key):
        try:
            self.clear();self.current_page=key
            self.bar_title.setText(dict(self.NAV).get(key,'KhoQR').split('   ')[-1])
            self.breadcrumb.setText('KHO HÀNG  /  '+dict(self.NAV).get(key,'').split('   ')[-1].upper())
            for k,b in self._buttons.items():
                b.setProperty('active',k==key);b.style().unpolish(b);b.style().polish(b)
            {'dashboard':self.dashboard,'products':self.products,'catalog':self.catalog,
            'packages':self.packages,'qr':self.qr,'stock':self.stock,'in':lambda:self.receipt('IN'),
            'out':lambda:self.receipt('OUT'),'transfer':self.transfer,'count':self.counts,
            'locations':self.locations,'reports':self.reports,'history':self.history,
            'users':self.users,'settings':self.settings}[key]()
            self.body_layout.addStretch();self.scroll.verticalScrollBar().setValue(0)
        except (ApiError,ValueError,KeyError,TypeError) as e:self.error(e)
    def dashboard(self):
        d=self.api.request('/api/dashboard')
        hero=QFrame();hero.setObjectName('hero');hero_layout=QHBoxLayout(hero)
        hero_layout.setContentsMargins(28,25,25,25)
        intro=QVBoxLayout();intro.setSpacing(9)
        eyebrow=QLabel('✦  BẢNG ĐIỀU KHIỂN KHOQR');eyebrow.setStyleSheet('font-size:11px;color:#B9CEFF;font-weight:800;letter-spacing:1px;')
        title=QLabel('Quản lý kho nhanh hơn, chính xác hơn');title.setWordWrap(True)
        title.setStyleSheet('font-size:23px;font-weight:850;color:white;')
        subtitle=QLabel('Theo dõi hàng hóa, in nhãn QR và kiểm soát mọi biến động trong một nơi.')
        subtitle.setWordWrap(True);subtitle.setStyleSheet('font-size:12px;color:#CFDBFF;')
        intro.addWidget(eyebrow);intro.addWidget(title);intro.addWidget(subtitle)
        hero_layout.addLayout(intro,1)
        qr=QPushButton('▧  Tạo mã QR  →');qr.setStyleSheet('QPushButton{background:white;color:#2246AC;border:0;padding:13px 18px;}QPushButton:hover{background:#EAF0FF;}')
        qr.clicked.connect(lambda:self.show_page('qr'));hero_layout.addWidget(qr)
        self.body_layout.addWidget(hero)
        labels=[('▤','Loại sản phẩm',d['product_count'],'#3E63E9','#EDF1FF'),
                ('▣','Kiện hàng',d['package_count'],'#8B5CF6','#F3EEFF'),
                ('↙','Lượt nhập tháng này',d['incoming_entries'],'#169F83','#E6FAF3'),
                ('↗','Lượt xuất tháng này',d['outgoing_entries'],'#E2942D','#FFF4E5')]
        grid=QGridLayout();grid.setSpacing(13)
        for i,(ico,label,value,color,bg) in enumerate(labels):
            card=QFrame();card.setObjectName('stat');lay=QVBoxLayout(card)
            lay.setContentsMargins(19,18,19,19);lay.setSpacing(10);card.setMinimumHeight(150)
            top=QHBoxLayout();caption=QLabel(label);caption.setStyleSheet('color:#687994;font-weight:650;')
            symbol=QLabel(ico);symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
            symbol.setFixedSize(37,37);symbol.setStyleSheet(f'background:{bg};color:{color};border-radius:10px;font-size:19px;font-weight:800;')
            top.addWidget(caption,1);top.addWidget(symbol);lay.addLayout(top)
            n=QLabel(f'{value:,}');n.setStyleSheet('font-size:31px;font-weight:900;color:#192B4B;')
            lay.addWidget(n);foot=QLabel('Dữ liệu thời gian thực');foot.setStyleSheet('font-size:11px;color:#91A0B2;');lay.addWidget(foot)
            grid.addWidget(card,0,i)
        self.body_layout.addLayout(grid)
        summary,summary_lay=self.surface('Thống kê hoạt động','Biến động nhập và xuất trong 6 tháng gần đây')
        legend=QLabel('●  Nhập kho      ●  Xuất kho')
        legend.setStyleSheet('color:#506D95;font-size:12px;font-weight:650;');summary_lay.addWidget(legend)
        chart=MiniChart(d['chart']);chart.setMinimumHeight(270);summary_lay.addWidget(chart)
        self.body_layout.addWidget(summary)
        low=d['low_stock'];alerts,alerts_lay=self.surface('⚠  Sản phẩm cần chú ý',f'{len(low)} sản phẩm đang ở mức tồn tối thiểu hoặc thấp hơn')
        if low:
            alerts_lay.addWidget(table(['Mã sản phẩm','Tên sản phẩm','Tồn hiện tại','Ngưỡng tối thiểu'],
                    [[x['sku'],x['name'],x['quantity'],x['min_stock']] for x in low]))
        else:
            ok=QLabel('✓  Chưa có sản phẩm nào cần cảnh báo tồn kho.')
            ok.setStyleSheet('color:#178768;font-weight:650;padding:12px;');alerts_lay.addWidget(ok)
        self.body_layout.addWidget(alerts)
        byunit='   •   '.join(f'{unit}: {value}' for unit,value in d.get('stock_by_unit',{}).items()) or 'Chưa có dữ liệu'
        unit=QLabel('Tồn kho theo đơn vị    '+byunit);unit.setStyleSheet('color:#63758F;font-size:12px;')
        self.body_layout.addWidget(unit)
        self.actionbar(('↻  Cập nhật tổng quan',lambda:self.show_page('dashboard')))
    def products(self):
        self.heading('Quản lý sản phẩm','Kho hàng tổng hợp • Thêm, sửa và lưu hình ảnh')
        search=QLineEdit();search.setPlaceholderText('Tìm theo mã hoặc tên sản phẩm');self.body_layout.addWidget(search)
        rows=self.api.request('/api/products');t=table(['ID','Mã','Tên','Danh mục','ĐVT','Tồn','Tối thiểu','Giá (VND)','Trạng thái'],
          [[x['id'],x['sku'],x['name'],x['category'],x['unit'],x['quantity'],x['min_stock'],x['price_vnd'],'Sử dụng' if x['active'] else 'Ngừng'] for x in rows]);self.body_layout.addWidget(t)
        search.textChanged.connect(lambda txt:[t.setRowHidden(i,txt.lower() not in (x['sku']+' '+x['name']).lower()) for i,x in enumerate(rows)])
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
            if path:self.api.upload_image(x['id'],path);QMessageBox.information(self,'KhoQR','Đã tải ảnh lên')
        self.actionbar(('＋ Thêm',lambda:self.call(lambda:editor())),('✎ Sửa',lambda:self.call(lambda:editor(self.selected(t,rows)))),
          ('⇄ Bật/Tắt',lambda:self.call(toggle)),('▧ Tải ảnh',lambda:self.call(upload)),('↻ Làm mới',lambda:self.show_page('products')))
    def catalog(self):
        self.heading('Danh mục và đơn vị tính','Phân loại sản phẩm trong kho hàng tổng hợp')
        for title,path in [('Danh mục','categories'),('Đơn vị tính','units')]:
            self.body_layout.addWidget(QLabel(title));rows=self.api.request('/api/'+path)
            t=table(['ID','Tên'],[[x['id'],x['name']] for x in rows]);self.body_layout.addWidget(t)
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
                self.actionbar(('＋ Thêm '+title,lambda fn=add:self.call(fn)),
                               ('✎ Sửa',lambda fn=edit:self.call(fn)),('－ Xóa',lambda fn=delete:self.call(fn)))
    def packages(self):
        self.heading('Quản lý kiện hàng','Mỗi kiện chứa một loại sản phẩm, có QR riêng')
        rows=self.api.request('/api/packages');t=table(['ID','Mã kiện','Mã SP','Tên sản phẩm','Số lượng','Vị trí ID'],
        [[p['id'],p['code'],p['sku'],p['product_name'],p['quantity'],p['location_id']] for p in rows]);self.body_layout.addWidget(t)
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
    def qr(self):
        self.heading('Tạo và tải mã QR','Lưu PNG hoặc xuất nhãn PDF A4 để mang đi in; không cần máy in tại nhà')
        row=QHBoxLayout();kind=QComboBox();kind.addItems(['Sản phẩm','Kiện hàng']);choice=QComboBox();row.addWidget(kind);row.addWidget(choice);self.body_layout.addLayout(row)
        preview=QLabel('Chọn sản phẩm hoặc kiện để xem QR');preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setMinimumHeight(300);preview.setStyleSheet('background:white;border-radius:14px;border:1px solid #DEEAF4')
        self.body_layout.addWidget(preview)
        def reload():
            choice.clear();items=self.api.request('/api/products') if kind.currentIndex()==0 else self.api.request('/api/packages')
            for x in items:choice.addItem((x['sku']+' — '+x['name']) if kind.currentIndex()==0 else (x['code']+' — '+x['product_name']),x['id'])
            show()
        def qrpath():return '/api/qrs/'+('product' if kind.currentIndex()==0 else 'package')+f'/{choice.currentData()}.png'
        def show():
            if choice.currentData() is None:return
            raw=self.api.request(qrpath(),raw=True);img=QPixmap();img.loadFromData(raw)
            preview.setPixmap(img.scaled(285,285,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        def download():
            if choice.currentData() is None:return
            filename,_=QFileDialog.getSaveFileName(self,'Lưu ảnh QR','KhoQR_QR.png','PNG (*.png)')
            if filename:Path(filename).write_bytes(self.api.request(qrpath(),raw=True));QMessageBox.information(self,'KhoQR','Đã lưu ảnh QR')
        def pdf():
            if choice.currentData() is None:return
            filename,_=QFileDialog.getSaveFileName(self,'Lưu nhãn QR A4','KhoQR_nhan_A4.pdf','PDF (*.pdf)')
            if filename:
                data={'product_ids':[choice.currentData()] if kind.currentIndex()==0 else [],'package_ids':[choice.currentData()] if kind.currentIndex()==1 else []}
                Path(filename).write_bytes(self.api.request('/api/qrs/labels.pdf','POST',data,raw=True));QMessageBox.information(self,'KhoQR','Đã lưu nhãn PDF')
        kind.currentIndexChanged.connect(lambda:self.call(reload));choice.currentIndexChanged.connect(lambda:self.call(show));reload()
        self.actionbar(('↓ Tải QR PNG',lambda:self.call(download)),('▤ Xuất nhãn PDF A4',lambda:self.call(pdf)))
    def stock(self):
        self.heading('Tồn kho hiện tại','Theo dõi tồn hàng rời và kiện hàng theo từng vị trí')
        rows=self.api.request('/api/stocks');self.body_layout.addWidget(table(['Mã SP','Sản phẩm','Vị trí','Mã kiện','Tồn','Đơn vị'],
            [[x['sku'],x['name'],x['location'],x['package_code'] or 'Hàng rời',x['quantity'],x['unit']] for x in rows]))
        self.actionbar(('↻ Làm mới',lambda:self.show_page('stock')))
    def receipt(self,kind):
        self.heading('Nhập kho' if kind=='IN' else 'Xuất kho','Tạo phiếu nhiều dòng; tự cập nhật tồn kho và lưu lịch sử')
        lines=[];grid=table(['Mã SP','Vị trí','Kiện','Số lượng'],[]);self.body_layout.addWidget(grid)
        note=QLineEdit();note.setPlaceholderText('Ghi chú phiếu (nếu có)');self.body_layout.addWidget(note)
        def add():
            d=QDialog(self);d.setWindowTitle('Thêm dòng phiếu');form=QFormLayout(d)
            prod=self.product_combo();loc=self.location_combo();pkg=self.package_combo();qty=QSpinBox();qty.setRange(1,1_000_000);qty.setValue(1)
            form.addRow('Sản phẩm',prod);form.addRow('Vị trí',loc);form.addRow('Kiện (để trống nếu hàng rời)',pkg);form.addRow('Số lượng',qty)
            def pkg_changed():
                pid=pkg.currentData()
                if pid is not None:
                    package=next((x for x in self.api.request('/api/packages') if x['id']==pid),None)
                    if package:prod.setCurrentIndex(prod.findData(package['product_id']))
            pkg.currentIndexChanged.connect(lambda: self.call(pkg_changed))
            save=QPushButton('Thêm vào phiếu');form.addRow(save)
            def done():
                if not prod.currentData() or not loc.currentData():raise ApiError('Phải chọn sản phẩm và vị trí')
                lines.append({'product_id':prod.currentData(),'location_id':loc.currentData(),
                  'package_id':pkg.currentData(),'quantity':qty.value(),
                  '_sku':prod.currentText(),'_loc':loc.currentText(),'_pkg':pkg.currentText()})
                grid.setRowCount(len(lines));i=len(lines)-1
                for j,v in enumerate([lines[-1]['_sku'],lines[-1]['_loc'],lines[-1]['_pkg'],qty.value()]):grid.setItem(i,j,QTableWidgetItem(str(v)))
                d.accept()
            save.clicked.connect(lambda:self.call(done));d.exec()
        def remove():
            idx=grid.currentRow()
            if idx<0:raise ApiError('Chọn dòng muốn xóa')
            lines.pop(idx);grid.removeRow(idx)
        def send():
            if not lines:raise ApiError('Phiếu cần ít nhất một dòng')
            out=self.api.request('/api/receipts/'+kind,'POST',{'note':note.text(),'items':[
              {key:l[key] for key in ('product_id','location_id','package_id','quantity')} for l in lines]})
            QMessageBox.information(self,'Lưu thành công','Đã tạo phiếu '+out['code']);self.show_page('in' if kind=='IN' else 'out')
        self.actionbar(('＋ Thêm dòng',lambda:self.call(add)),('－ Bỏ dòng',lambda:self.call(remove)),
                       ('✓ Lưu phiếu',lambda:self.call(send)))
        rows=self.api.request('/api/receipts?kind='+kind)
        self.body_layout.addWidget(QLabel('Phiếu gần đây'))
        self.body_layout.addWidget(table(['Mã phiếu','Ngày','Số dòng','Ghi chú'],
          [[r['code'],r['created_at'][:19],len(r['items']),r['note']] for r in rows[:30]]))
    def transfer(self):
        self.heading('Điều chuyển kho','Chuyển hàng rời hoặc chuyển toàn bộ kiện giữa hai vị trí')
        form=QFormLayout();p=self.product_combo();source=self.location_combo();dest=self.location_combo();pkg=self.package_combo();qty=QSpinBox();qty.setRange(1,1000000)
        for text,widget in [('Sản phẩm',p),('Vị trí đi',source),('Vị trí đến',dest),('Kiện (tùy chọn)',pkg),('Số lượng',qty)]:form.addRow(text,widget)
        host=QWidget();host.setLayout(form);self.body_layout.addWidget(host)
        def send():
            if None in (p.currentData(),source.currentData(),dest.currentData()):raise ApiError('Chọn đầy đủ sản phẩm và vị trí')
            result=self.api.request('/api/transfers','POST',{'note':'Điều chuyển từ Desktop','items':[{
              'product_id':p.currentData(),'from_location_id':source.currentData(),
              'to_location_id':dest.currentData(),'quantity':qty.value(),'package_id':pkg.currentData()}]})
            QMessageBox.information(self,'KhoQR','Đã tạo phiếu '+result['code']);self.show_page('transfer')
        self.actionbar(('⇆ Xác nhận điều chuyển',lambda:self.call(send)))
    def counts(self):
        self.heading('Kiểm kê kho','Kiểm đếm tại vị trí và chờ ADMIN duyệt chênh lệch')
        loc=self.location_combo();self.body_layout.addWidget(loc)
        def start():
            if not loc.currentData():raise ApiError('Chọn vị trí kho')
            self.api.request('/api/counts/start/'+str(loc.currentData()),'POST');self.show_page('count')
        self.actionbar(('＋ Tạo phiếu kiểm kê',lambda:self.call(start)))
        rows=self.api.request('/api/counts');t=table(['ID','Mã phiếu','Vị trí ID','Trạng thái','Ngày lập'],
            [[r['id'],r['code'],r['location_id'],r['status'],r['created_at'][:19]] for r in rows]);self.body_layout.addWidget(t)
        def detail():
            x=self.selected(t,rows);data=self.api.request('/api/counts/'+str(x['id']))
            dlg=QDialog(self);dlg.setWindowTitle('Kiểm kê • '+data['code']);dlg.resize(780,550);lay=QVBoxLayout(dlg)
            title=QLabel('Tồn theo hệ thống là số chốt lúc tạo phiếu');lay.addWidget(title)
            lines=data['lines'];t2=table(['ID','Mã SP','Tên','Kiện ID','Theo máy','Thực tế'],
                [[l['id'],l['sku'],l['name'],l['package_id'] or 'Hàng rời',l['expected'],l['actual'] if l['actual'] is not None else 'Chưa nhập'] for l in lines]);lay.addWidget(t2)
            def set_count():
                line=self.selected(t2,lines)
                num,ok=QInputDialog.getInt(dlg,'Số lượng thực tế',line['sku'],line['actual'] if line['actual'] is not None else line['expected'],0,1_000_000)
                if ok:
                    self.api.request(f"/api/counts/{x['id']}/lines/{line['id']}",'PATCH',{'actual':num})
                    dlg.accept();self.show_page('count')
            def approve():
                self.api.request('/api/counts/'+str(x['id'])+'/approve','POST');dlg.accept();self.show_page('count')
            buttons=QHBoxLayout();a=QPushButton('Nhập số thực tế');a.clicked.connect(lambda:self.call(set_count));a.setEnabled(data['status']=='OPEN');buttons.addWidget(a)
            if self.api.user['role']=='ADMIN':
                b=QPushButton('Duyệt và điều chỉnh');b.clicked.connect(lambda:self.call(approve));b.setEnabled(data['status']=='OPEN');buttons.addWidget(b)
            lay.addLayout(buttons);dlg.exec()
        self.actionbar(('☑ Xem / Cập nhật phiếu',lambda:self.call(detail)),('↻ Làm mới',lambda:self.show_page('count')))
    def locations(self):
        self.heading('Quản lý vị trí kho','Cấu trúc: Khu vực → Kệ → Ô')
        rows=self.api.request('/api/locations');t=table(['ID','Khu vực','Kệ','Ô'],
            [[x['id'],x['zone'],x['shelf'],x['bin']] for x in rows]);self.body_layout.addWidget(t)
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
            x=self.selected(t,rows)
            d=QDialog(self);d.setWindowTitle('Sửa vị trí kho');form=QFormLayout(d)
            zone=QLineEdit(x['zone']);shelf=QLineEdit(x['shelf']);bin=QLineEdit(x['bin'])
            for label,widget in [('Khu vực',zone),('Kệ',shelf),('Ô',bin)]:form.addRow(label,widget)
            b=QPushButton('Lưu');form.addRow(b)
            def save():
                self.api.request(f"/api/locations/{x['id']}",'PUT',{'zone':zone.text(),'shelf':shelf.text(),'bin':bin.text()});d.accept()
            b.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('locations')
        def delete():
            x=self.selected(t,rows)
            if QMessageBox.question(self,'Xác nhận','Xóa vị trí '+x['label']+'?')!=QMessageBox.StandardButton.Yes:return
            self.api.request(f"/api/locations/{x['id']}",'DELETE');self.show_page('locations')
        self.actionbar(('＋ Thêm vị trí',lambda:self.call(add)),('✎ Sửa',lambda:self.call(edit)),
                       ('－ Xóa',lambda:self.call(delete)))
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

        hint = QLabel('Bấm mũi tên trong ô ngày để mở lịch, chọn tháng và năm. Ngày hiển thị: dd/MM/yyyy.')
        hint.setWordWrap(True)
        hint.setStyleSheet('color:#71829A;font-size:12px;')
        layout.addWidget(hint)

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
            filename, _ = QFileDialog.getSaveFileName(
                self, 'Xuất báo cáo', f'KhoQR_{code}.{ext}', f'{ext.upper()} (*.{ext})'
            )
            if filename:
                path = f'/api/reports/{code}.{ext}'
                if code != 'stock' and filter_values:
                    path += '?' + urlencode(filter_values)
                Path(filename).write_bytes(self.api.request(path, raw=True))
                QMessageBox.information(self, 'KhoQR', 'Đã xuất: ' + filename)

        for code, label in [('stock', 'Báo cáo tồn kho'),
                            ('movements', 'Biến động nhập/xuất'),
                            ('receipts', 'Danh sách phiếu nhập/xuất'),
                            ('counts', 'Kết quả kiểm kê')]:
            card, card_layout = self.surface(label)
            actions = QHBoxLayout()
            actions.setSpacing(10)
            excel = QPushButton('↓ Xuất Excel')
            pdf = QPushButton('↓ Xuất PDF')
            pdf.setObjectName('light')
            excel.clicked.connect(lambda checked=False, c=code: self.call(lambda: download(c, 'xlsx')))
            pdf.clicked.connect(lambda checked=False, c=code: self.call(lambda: download(c, 'pdf')))
            actions.addWidget(excel)
            actions.addWidget(pdf)
            actions.addStretch()
            card_layout.addLayout(actions)
            self.body_layout.addWidget(card)

    def history(self):
        self.heading('Nhật ký hoạt động và biến động','Tra cứu thông tin thao tác trên hệ thống')
        records=self.api.request('/api/movements?limit=200')
        self.body_layout.addWidget(QLabel('Lịch sử biến động kho'))
        self.body_layout.addWidget(table(['Thời gian','Nghiệp vụ','Mã SP','Biến động','Mã phiếu','Người thực hiện'],
             [[m['created_at'][:19],m['action'],m['sku'],m['delta'],m['reference'],m['user_id']] for m in records]))
        if self.api.user['role']=='ADMIN':
            logs=self.api.request('/api/audit');self.body_layout.addWidget(QLabel('Nhật ký thao tác'))
            self.body_layout.addWidget(table(['Thời gian','Tài khoản','Hành động','Chi tiết'],
              [[x['created_at'][:19],x['username'],x['action'],x['detail']] for x in logs]))
    def users(self):
        self.heading('Quản lý tài khoản','Phân quyền ADMIN và NHAN_VIEN')
        rows=self.api.request('/api/users');t=table(['ID','Tên đăng nhập','Họ tên','Vai trò','Trạng thái'],
          [[x['id'],x['username'],x['full_name'],x['role'],'Hoạt động' if x['active'] else 'Khóa'] for x in rows]);self.body_layout.addWidget(t)
        def add():
            d=QDialog(self);d.setWindowTitle('Tạo tài khoản');form=QFormLayout(d)
            name=QLineEdit();full=QLineEdit();password=QLineEdit();password.setEchoMode(QLineEdit.EchoMode.Password)
            role=QComboBox();role.addItems(['NHAN_VIEN','ADMIN'])
            for label,widget in [('Tên đăng nhập',name),('Họ tên',full),('Mật khẩu >=8 ký tự',password),('Vai trò',role)]:form.addRow(label,widget)
            b=QPushButton('Tạo');form.addRow(b)
            def save():
                self.api.request('/api/users','POST',{'username':name.text(),'full_name':full.text(),
                   'password':password.text(),'role':role.currentText()});d.accept()
            b.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('users')
        def toggle():
            x=self.selected(t,rows);self.api.request('/api/users/'+str(x['id'])+'/toggle','PATCH');self.show_page('users')
        self.actionbar(('＋ Tạo tài khoản',lambda:self.call(add)),('⇄ Khóa/Mở khóa',lambda:self.call(toggle)))
    def settings(self):
        self.heading('Cài đặt và sao lưu','SQLite lưu cục bộ trên máy chạy FastAPI')
        self.body_layout.addWidget(QLabel('API: '+self.api.base))
        self.body_layout.addWidget(QLabel('Tài khoản: '+self.api.user['username']+' • '+self.api.user['role']))
        if self.api.user['role']!='ADMIN':return
        def backup():
            info=self.api.request('/api/backup','POST')
            filename,_=QFileDialog.getSaveFileName(self,'Lưu bản sao lưu',info['name'],'SQLite (*.db)')
            if filename:Path(filename).write_bytes(self.api.request('/api/backup/download/'+info['name'],raw=True))
            QMessageBox.information(self,'Sao lưu','Đã tạo bản sao lưu '+info['name'])
        self.actionbar(('▣ Sao lưu CSDL ngay',lambda:self.call(backup)))
        self.body_layout.addWidget(QLabel('Khôi phục dữ liệu cần dừng server và thực hiện theo README để tránh hỏng cơ sở dữ liệu.'))

def main():
    app=QApplication(sys.argv);app.setStyleSheet(STYLE);app.setFont(QFont('Segoe UI',10))
    api=ApiClient();dialog=LoginDialog(api)
    if dialog.exec()!=QDialog.DialogCode.Accepted:return 0
    window=MainWindow(api);window.show();return app.exec()
if __name__=='__main__':sys.exit(main())
