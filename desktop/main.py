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
QWidget,QDialog,QMainWindow {background:#171109;color:#fff1dd;font:14px "Segoe UI";}
QLabel {background:transparent;}
QLabel#heading {font-size:28px;font-weight:800;}
QLabel#subtitle {color:#d5b895;}
QFrame#sidebar,QFrame#topbar {background:#201a12;border:1px solid #473a2c;}
QLabel#navgroup {color:#b59c7c;letter-spacing:1px;font-size:10px;padding:12px 10px 5px;}
QPushButton {background:#412509;color:#ffab43;border:1px solid #754410;border-top:2px solid #935f29;border-radius:11px;font-weight:650;min-height:20px;padding:10px 14px;}
QPushButton#light,QPushButton#topaction {background:#33291b;color:#ffedcf;border-color:#5a4935;}
QPushButton#nav {background:transparent;border:1px solid transparent;text-align:left;padding:10px;color:#ffa232;}
QPushButton#nav[active="true"],QPushButton#nav:hover,QPushButton:hover {background:#443729;border:1px solid #875018;color:#ffb652;}
QPushButton#danger {background:#602b1e;color:#ffcdba;}
QPushButton:disabled {color:#aa9176;background:#282017;border-color:#433626;}
QFrame#hero,QFrame#surface,QFrame#stat {
background:qlineargradient(x1:0,y1:0,x2:0.1,y2:1,stop:0 #514434,stop:0.05 #3b3124,stop:0.59 #251e14,stop:1 #4a3e32);
border:1px solid #6a5741;border-top:2px solid #9a876e;border-radius:17px;}
QLineEdit,QComboBox,QSpinBox,QTextEdit,QDateTimeEdit {background:#241c13;border:1px solid #665138;padding:9px;border-radius:9px;min-height:22px;selection-background-color:#85490e;}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QTextEdit:focus {border-color:#ff9919;}
QTableWidget {background:#241c12;alternate-background-color:#302619;gridline-color:#443729;border:1px solid #5e4e39;border-radius:10px;selection-background-color:#714519;selection-color:#fff2da;}
QTableWidget::item {padding:6px;}
QHeaderView::section {background:#413426;color:#f1c995;border:0;padding:12px;font-weight:bold;}
QScrollArea {border:0;background:transparent;}
QScrollBar:vertical {width:9px;background:#211b12;}
QScrollBar::handle:vertical {background:#71604a;border-radius:4px;min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QCalendarWidget QAbstractItemView {background:#352819;color:#f8e6cb;selection-background-color:#884a11;}
''' 
class LoginDialog(QDialog):
    def __init__(self,api):
        super().__init__();self.api=api
        self.setWindowTitle('KhoQR • Đăng nhập');self.setMinimumWidth(430)
        lay=QVBoxLayout(self);lay.setContentsMargins(36,34,36,32);lay.setSpacing(16)
        head=QLabel('▦  KhoQR');head.setStyleSheet('font-size:31px;font-weight:800;color:#ff9823');lay.addWidget(head)
        intro=QLabel('Đăng nhập để quản lý kho hàng của bạn');intro.setStyleSheet('color:#64748B;font-size:13px');lay.addWidget(intro);lay.addSpacing(12)
        self.username=QLineEdit();self.username.setPlaceholderText('Tên đăng nhập');self.username.setClearButtonEnabled(True)
        self.password=QLineEdit();self.password.setEchoMode(QLineEdit.EchoMode.Password);self.password.setPlaceholderText('Mật khẩu')
        lay.addWidget(QLabel('TÊN ĐĂNG NHẬP'));lay.addWidget(self.username);lay.addWidget(QLabel('MẬT KHẨU'));lay.addWidget(self.password)
        btn=QPushButton('Đăng nhập  →');btn.setMinimumHeight(44);btn.clicked.connect(self.sign_in);lay.addSpacing(5);lay.addWidget(btn)
        self.password.returnPressed.connect(self.sign_in)
    def sign_in(self):
        try:self.api.login(self.username.text().strip(),self.password.text());self.accept()
        except ApiError as e:QMessageBox.warning(self,'Đăng nhập thất bại',str(e))

class MiniChart(QWidget):
    def __init__(self,points):super().__init__();self.setStyleSheet('background:transparent');self.points=points;self.setMinimumHeight(230)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect=self.rect();L=55;T=24;B=40;R=15;h=max(20,rect.height()-T-B);w=max(20,rect.width()-L-R)
        maximum=max([1]+[max(x.get('nhap',0),x.get('xuat',0)) for x in self.points])*1.15
        p.setPen(QPen(QColor('#695640'),1))
        for tick in range(5):
            y=T+h*tick/4;p.drawLine(L,int(y),L+w,int(y));p.setPen(QColor('#d6b690'))
            p.drawText(5,int(y)+4,str(round(maximum*(4-tick)/4)));p.setPen(QPen(QColor('#695640'),1))
        count=max(1,len(self.points));step=w/count
        for i,item in enumerate(self.points):
            center=L+(i+.5)*step;bw=min(27,step*.25)
            for j,(key,color) in enumerate([('nhap','#ff951f'),('xuat','#ffdeac')]):
                val=item.get(key,0);bar_h=h*val/maximum
                x=center+(j-.5)*bw-1
                p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(color))
                p.drawRoundedRect(int(x),int(T+h-bar_h),int(bw),int(bar_h),3,3)
            p.setPen(QColor('#d6b690'));p.drawText(int(center-step*.4),int(T+h+20),int(step*.8),20,Qt.AlignmentFlag.AlignCenter,item['month'][5:])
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
         ('tasks','✓   Công việc'),('assistant','✦   Trợ lý Gemini'),('history','◷   Nhật ký'),('users','♙   Tài khoản'),('settings','⚙   Cài đặt')]
    GROUPS=[('TỔNG QUAN',['dashboard','tasks','assistant']),('QUẢN LÝ HÀNG HÓA',['products','catalog','packages','qr','stock']),
            ('VẬN HÀNH KHO',['in','out','transfer','count','locations']),
            ('HỆ THỐNG',['reports','history','users','settings'])]
    def __init__(self,api):
        super().__init__(); self.api=api; self.lead=api.user["role"] in ("ADMIN","QUAN_LY"); self.setWindowTitle('KhoQR  |  Warehouse Control Center')
        self.resize(1480,920); self.setMinimumSize(1060,690)
        self._buttons={}
        root=QWidget(); self.setCentralWidget(root)
        main=QHBoxLayout(root); main.setContentsMargins(0,0,0,0); main.setSpacing(0)
        sidebar=QFrame(); sidebar.setObjectName('sidebar'); sidebar.setFixedWidth(252)
        side=QVBoxLayout(sidebar); side.setContentsMargins(15,24,15,17); side.setSpacing(5)
        brand=QLabel('▦   KhoQR'); brand.setStyleSheet('font-size:27px;font-weight:900;color:white;')
        side.addWidget(brand)
        sub=QLabel('WAREHOUSE CONTROL CENTER');sub.setStyleSheet('color:#d6b68c;font-size:10px;font-weight:750;letter-spacing:1px;')
        side.addWidget(sub); side.addSpacing(17)
        nav_scroll=QScrollArea();nav_scroll.setWidgetResizable(True);nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner=QWidget();inner.setStyleSheet('background:transparent;')
        nl=QVBoxLayout(inner);nl.setContentsMargins(0,0,0,0);nl.setSpacing(2)
        names=dict(self.NAV)
        for group,keys in self.GROUPS:
            keys=[k for k in keys if k!='users' or self.api.user['role']=='ADMIN']
            if not self.lead:keys=[k for k in keys if k!='reports']
            if self.api.user['role']=='KIEM_KE':keys=[k for k in keys if k not in ('in','out','transfer')]
            if not keys:continue
            section=QLabel(group);section.setObjectName('navgroup');nl.addWidget(section)
            for key in keys:
                btn=QPushButton(names[key]);btn.setObjectName('nav');btn.setProperty('active',False)
                btn.clicked.connect(lambda checked=False,k=key:self.show_page(k))
                nl.addWidget(btn); self._buttons[key]=btn
        nl.addStretch();nav_scroll.setWidget(inner);side.addWidget(nav_scroll,1)
        identity=QFrame();identity.setStyleSheet('QFrame{background:#392d20;border-radius:11px;}QLabel{color:#fff1dd;}')
        il=QVBoxLayout(identity);il.setContentsMargins(12,11,12,11);il.setSpacing(3)
        userlabel=QLabel('●  '+self.api.user['full_name']);userlabel.setStyleSheet('font-size:12px;font-weight:800;')
        role=QLabel('     '+self.api.user['role']);role.setStyleSheet('color:#fdb755;font-size:11px;')
        il.addWidget(userlabel);il.addWidget(role);side.addWidget(identity)
        main.addWidget(sidebar)
        right=QWidget();right_lay=QVBoxLayout(right);right_lay.setContentsMargins(0,0,0,0);right_lay.setSpacing(0)
        bar=QFrame();bar.setObjectName('topbar');bar_lay=QHBoxLayout(bar);bar_lay.setContentsMargins(32,13,32,13)
        section=QVBoxLayout();section.setSpacing(2)
        self.breadcrumb=QLabel('KHO HÀNG  /  TỔNG QUAN');self.breadcrumb.setStyleSheet('color:#e9ac66;font-size:10px;font-weight:800;')
        self.bar_title=QLabel('Trung tâm điều hành');self.bar_title.setStyleSheet('color:#ffeedd;font-size:17px;font-weight:800;')
        section.addWidget(self.breadcrumb);section.addWidget(self.bar_title);bar_lay.addLayout(section);bar_lay.addStretch()
        date=QLabel(datetime.now().strftime('%d/%m/%Y'));date.setStyleSheet('color:#d8be99;font-weight:650;')
        bar_lay.addWidget(date);bar_lay.addSpacing(16)
        refresh=QPushButton('↻  Làm mới');refresh.setObjectName('topaction');refresh.clicked.connect(lambda:self.show_page(self.current_page));bar_lay.addWidget(refresh)
        right_lay.addWidget(bar)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True)
        self.body=QWidget();self.body_layout=QVBoxLayout(self.body)
        self.body_layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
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
        head=QLabel(title);head.setStyleSheet('font-size:16px;font-weight:800;color:#ffeedd;');layout.addWidget(head)
        if description:
            sub=QLabel(description);sub.setStyleSheet('color:#d1b58d;');layout.addWidget(sub)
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
            'tasks':self.tasks,'assistant':self.assistant,'users':self.users,'settings':self.settings}[key]()
            self.body_layout.addStretch();self.scroll.verticalScrollBar().setValue(0)
        except (ApiError,ValueError,KeyError,TypeError) as e:self.error(e)
    def dashboard(self):
        d=self.api.request('/api/dashboard')
        board=self.api.request('/api/board')
        hero=QFrame();hero.setObjectName('hero');hero_layout=QHBoxLayout(hero)
        hero_layout.setContentsMargins(28,25,25,25)
        intro=QVBoxLayout();intro.setSpacing(9)
        eyebrow=QLabel('✦  BẢNG ĐIỀU KHIỂN KHOQR');eyebrow.setStyleSheet('font-size:11px;color:#ffb547;font-weight:800;letter-spacing:1px;')
        title=QLabel(('Kho demo  /  ' if board['demo'] else 'KhoQR  /  ')+str(len(board['alerts']))+' cảnh báo');title.setWordWrap(True)
        title.setStyleSheet('font-size:23px;font-weight:850;color:white;')
        subtitle=QLabel(str(sum(t['state']!='DONE' for t in board['jobs']))+' việc đang mở   •   '+str(len(board['team']))+' tài khoản'+(f"   •   {board['value']:,} ₫" if self.lead else ''))
        subtitle.setWordWrap(True);subtitle.setStyleSheet('font-size:12px;color:#eed4ae;')
        intro.addWidget(eyebrow);intro.addWidget(title);intro.addWidget(subtitle)
        hero_layout.addLayout(intro,1)
        qr=QPushButton('▧  Tạo mã QR  →');qr.setObjectName('primary')
        qr.clicked.connect(lambda:self.show_page('qr'));hero_layout.addWidget(qr)
        self.body_layout.addWidget(hero)
        labels=[('▤','Loại sản phẩm',d['product_count'],'#60bbff','#243337'),
                ('▣','Kiện hàng',d['package_count'],'#ffa42e','#492d12'),
                ('↙','Lượt nhập tháng này',d['incoming_entries'],'#25d3b3','#19392d'),
                ('↗','Lượt xuất tháng này',d['outgoing_entries'],'#ffb139','#492d12')]
        grid=QGridLayout();grid.setSpacing(13)
        for i,(ico,label,value,color,bg) in enumerate(labels):
            card=QFrame();card.setObjectName('stat');lay=QVBoxLayout(card)
            lay.setContentsMargins(19,18,19,19);lay.setSpacing(10);card.setMinimumHeight(150)
            top=QHBoxLayout();caption=QLabel(label);caption.setStyleSheet('color:#dabc96;font-weight:650;')
            symbol=QLabel(ico);symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
            symbol.setFixedSize(37,37);symbol.setStyleSheet(f'background:{bg};color:{color};border-radius:10px;font-size:19px;font-weight:800;')
            top.addWidget(caption,1);top.addWidget(symbol);lay.addLayout(top)
            n=QLabel(f'{value:,}');n.setStyleSheet('font-size:31px;font-weight:900;color:#fff1dd;')
            lay.addWidget(n);foot=QLabel('Dữ liệu thời gian thực');foot.setStyleSheet('font-size:11px;color:#cfb593;');lay.addWidget(foot)
            grid.addWidget(card,i//2,i%2)
        self.body_layout.addLayout(grid)
        summary,summary_lay=self.surface('Thống kê hoạt động','Biến động nhập và xuất trong 6 tháng gần đây')
        legend=QLabel('<span style="color:#ff951f">● Nhập kho</span>　<span style="color:#ffdeac">● Xuất kho</span>')
        legend.setStyleSheet('color:#f6dfbb;font-size:12px;font-weight:650;');summary_lay.addWidget(legend)
        chart=MiniChart(d['chart']);chart.setMinimumHeight(270);summary_lay.addWidget(chart)
        self.body_layout.addWidget(summary)
        low=d['low_stock'];alerts,alerts_lay=self.surface('⚠  Sản phẩm cần chú ý',f'{len(low)} sản phẩm đang ở mức tồn tối thiểu hoặc thấp hơn')
        if low:
            alerts_lay.addWidget(table(['Mã sản phẩm','Tên sản phẩm','Tồn hiện tại','Ngưỡng tối thiểu'],
                    [[x['sku'],x['name'],x['quantity'],x['min_stock']] for x in low]))
        else:
            ok=QLabel('✓  Chưa có sản phẩm nào cần cảnh báo tồn kho.')
            ok.setStyleSheet('color:#44e4a3;font-weight:650;padding:12px;');alerts_lay.addWidget(ok)
        self.body_layout.addWidget(alerts)
        byunit='   •   '.join(f'{unit}: {value}' for unit,value in d.get('stock_by_unit',{}).items()) or 'Chưa có dữ liệu'
        unit=QLabel('Tồn kho theo đơn vị    '+byunit);unit.setStyleSheet('color:#d5b088;font-size:12px;')
        self.body_layout.addWidget(unit)
        self.actionbar(('↻  Cập nhật tổng quan',lambda:self.show_page('dashboard')))
    def products(self):
        self.heading('Quản lý sản phẩm','Kho hàng tổng hợp • Thêm, sửa và lưu hình ảnh')
        search=QLineEdit();search.setPlaceholderText('Tìm theo mã hoặc tên sản phẩm');self.body_layout.addWidget(search)
        rows=self.api.request('/api/products');t=table(['ID','Mã','Tên','Danh mục','ĐVT','Tồn','Tối thiểu','Giá (VND)','Trạng thái'],
          [[x['id'],x['sku'],x['name'],x['category'],x['unit'],x['quantity'],x['min_stock'],x['price_vnd'],'Sử dụng' if x['active'] else 'Ngừng'] for x in rows]);self.body_layout.addWidget(t)
        search.textChanged.connect(lambda txt:[t.setRowHidden(i,txt.lower() not in (x['sku']+' '+x['name']).lower()) for i,x in enumerate(rows)])
        if not self.lead:return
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
            if self.lead:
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
        if not self.lead:return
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
        self.heading('Kiểm kê kho','Kiểm đếm tại vị trí và chờ quản lý duyệt chênh lệch')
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
            def cancel():
                if QMessageBox.question(dlg,'Hủy phiếu','Hủy phiếu này và giữ nguyên tồn kho?') == QMessageBox.StandardButton.Yes:
                    self.api.request(f"/api/counts/{x['id']}/cancel",'POST')
                    dlg.accept()
                    self.show_page('count')
            def approve():
                if QMessageBox.question(dlg,'Duyệt phiếu','Xác nhận điều chỉnh tồn kho?') != QMessageBox.StandardButton.Yes:
                    return
                self.api.request('/api/counts/'+str(x['id'])+'/approve','POST');dlg.accept();self.show_page('count')
            buttons=QHBoxLayout();a=QPushButton('Nhập số thực tế');a.clicked.connect(lambda:self.call(set_count));a.setEnabled(data['status']=='OPEN');buttons.addWidget(a)
            if self.lead:
                if data['status']=='OPEN':
                    cancel_btn=QPushButton('Hủy phiếu')
                    cancel_btn.clicked.connect(lambda:self.call(cancel))
                    buttons.addWidget(cancel_btn)
                b=QPushButton('Duyệt và điều chỉnh');b.clicked.connect(lambda:self.call(approve));b.setEnabled(data['status']=='OPEN');buttons.addWidget(b)
            lay.addLayout(buttons);dlg.exec()
        self.actionbar(('☑ Xem / Cập nhật phiếu',lambda:self.call(detail)),('↻ Làm mới',lambda:self.show_page('count')))
    def locations(self):
        self.heading('Quản lý vị trí kho','Cấu trúc: Khu vực → Kệ → Ô')
        rows=self.api.request('/api/locations');t=table(['ID','Khu vực','Kệ','Ô'],
            [[x['id'],x['zone'],x['shelf'],x['bin']] for x in rows]);self.body_layout.addWidget(t)
        def label():
            x=self.selected(t,rows)
            path,_=QFileDialog.getSaveFileName(self,'Tem QR vị trí',f"Vi-tri-{x['id']}.png")
            if path:Path(path).write_bytes(self.api.request(f"/api/locations/{x['id']}/qr",raw=True))
        self.actionbar(('Lưu QR vị trí',lambda:self.call(label)))
        if not self.lead:return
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
        hint.setStyleSheet('color:#cfbb9c;font-size:12px;')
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
        if self.lead:
            logs=self.api.request('/api/audit');self.body_layout.addWidget(QLabel('Nhật ký thao tác'))
            self.body_layout.addWidget(table(['Thời gian','Tài khoản','Hành động','Chi tiết'],
              [[x['created_at'][:19],x['username'],x['action'],x['detail']] for x in logs]))
    def tasks(self):
        from PySide6.QtCore import QDateTime
        import base64
        board=self.api.request('/api/board')
        names={p['id']:p['name'] for p in board['team']}
        jobs=board['jobs']
        self.heading('Điều phối công việc','Chọn nhiệm vụ để cập nhật, xem ảnh hoặc phê duyệt')
        states={'NEW':'Chờ nhận','DOING':'Đang làm','REVIEW':'Chờ duyệt','DONE':'Đã duyệt'}
        grid=table(['Việc','Phụ trách','Hạn','Ưu tiên','Trạng thái','Kết quả'],
            [[j['title'],names[j['owner']],QDateTime.fromString(j['due'],Qt.DateFormat.ISODate).toLocalTime().toString('dd/MM HH:mm'),
              j['priority'],states[j['state']]+(' • Trễ' if j['overdue'] else ''),j['note']] for j in jobs])
        def advance():
            j=self.selected(grid,jobs)
            state={'NEW':'DOING','DOING':'REVIEW','REVIEW':'DONE'}.get(j['state'])
            if not state:raise ApiError('Đã duyệt')
            body={'state':state}
            if state=='REVIEW':
                note,ok=QInputDialog.getText(self,'Báo cáo','Kết quả')
                if not ok:return
                body['note']=note
                path,_=QFileDialog.getOpenFileName(self,'Ảnh xác nhận (hủy để bỏ qua)','','Ảnh (*.jpg *.png)')
                if path:
                    if Path(path).stat().st_size>3000000:raise ApiError('Ảnh tối đa 3 MB')
                    body['proof']=base64.b64encode(Path(path).read_bytes()).decode()
            if QMessageBox.question(self,'Cập nhật',j['title']+' → '+states[state]+'?')==QMessageBox.StandardButton.Yes:
                self.api.request('/api/tasks/'+str(j['id']),'PATCH',body)
                self.show_page('tasks')
        def proof():
            j=self.selected(grid,jobs)
            data=self.api.request(f"/api/tasks/{j['id']}/proof")
            pic=QPixmap();pic.loadFromData(base64.b64decode(data['proof']))
            popup=QDialog(self);box=QVBoxLayout(popup);label=QLabel()
            label.setPixmap(pic.scaled(640,480,Qt.AspectRatioMode.KeepAspectRatio))
            box.addWidget(label);popup.exec()
        actions=[('Cập nhật / Duyệt',lambda:self.call(advance)),('Xem ảnh',lambda:self.call(proof))]
        if self.lead:actions.insert(0,('＋ Giao việc',lambda:self.call(self.assign)))
        self.actionbar(*actions)
        self.body_layout.addWidget(grid)
        self.body_layout.addWidget(table(['Nhân viên','Vai trò','Đã duyệt','Tổng việc','Số phiếu • 30 ngày'],
            [[p['name'],p['role'],sum(j['owner']==p['id'] and j['state']=='DONE' for j in jobs),
              sum(j['owner']==p['id'] for j in jobs),p['receipts30']] for p in board['team']]))
        self.body_layout.addWidget(table(['Thông báo và cảnh báo'],[[s] for s in board['notices']+board['alerts']]))

    def assign(self,draft=None):
        from PySide6.QtCore import QDateTime
        from PySide6.QtWidgets import QDateTimeEdit
        draft=draft or {}
        dialog=QDialog(self);dialog.setWindowTitle('Xác nhận giao việc')
        form=QFormLayout(dialog)
        title=QLineEdit(draft.get('title',''))
        owner=self.combo([p for p in self.api.request('/api/board')['team'] if p['active']])
        if draft:owner.setCurrentIndex(owner.findData(draft['owner']))
        due=QDateTimeEdit(QDateTime.currentDateTime().addDays(1))
        due.setCalendarPopup(True);due.setDisplayFormat('dd/MM/yyyy HH:mm')
        if draft:due.setDateTime(QDateTime.fromString(draft['due'],Qt.DateFormat.ISODate).toLocalTime())
        priority=QComboBox();priority.addItems(['Thường','Cao']);priority.setCurrentText(draft.get('priority','Thường'))
        for label,widget in [('Công việc',title),('Người nhận',owner),('Thời hạn',due),('Ưu tiên',priority)]:form.addRow(label,widget)
        save=QPushButton('Xác nhận giao việc');save.clicked.connect(dialog.accept);form.addRow(save)
        if dialog.exec():
            self.api.request('/api/tasks','POST',dict(title=title.text(),owner=owner.currentData(),
                due=due.dateTime().toUTC().toString(Qt.DateFormat.ISODate),priority=priority.currentText()))
            self.show_page('tasks')

    def assistant(self):
        from PySide6.QtWidgets import QTextEdit
        self.heading('Trợ lý Gemini','Gửi câu hỏi và số liệu cho Google. Lưu lịch sử theo tài khoản. Tránh thông tin riêng tư.')
        board=self.api.request('/api/board')
        question=QLineEdit();question.setPlaceholderText('Sản phẩm nào nên nhập thêm trong tuần tới?')
        answer=QTextEdit();answer.setReadOnly(True);answer.setMinimumHeight(140)
        if not board['gemini']:answer.setPlaceholderText('Chưa có GEMINI_API_KEY. Dự báo bên dưới vẫn hoạt động.')
        self.body_layout.addWidget(question);self.body_layout.addWidget(answer)
        def ask():
            from concurrent.futures import ThreadPoolExecutor
            from PySide6.QtCore import QTimer
            if not question.isEnabled():return
            question.setEnabled(False);answer.setPlainText('Đang phân tích…')
            pool=ThreadPoolExecutor(max_workers=1)
            job=pool.submit(self.api.request,'/api/assistant','POST',{'question':question.text()})
            pool.shutdown(wait=False)
            timer=QTimer(answer)
            def complete():
                if not job.done():return
                timer.stop();question.setEnabled(True)
                try:result=job.result()
                except ApiError as exc:answer.setPlainText(str(exc));return
                answer.setPlainText(result['answer'])
                if result.get('draft'):self.call(lambda:self.assign(result['draft']))
            timer.timeout.connect(complete);timer.start(150)
        def export(ext):
            path,_=QFileDialog.getSaveFileName(self,'Báo cáo','KhoQR.'+ext)
            if path:Path(path).write_bytes(self.api.request('/api/summary/'+ext,'POST',{'text':answer.toPlainText()},raw=True))
        buttons=[('✦ Hỏi Gemini',lambda:self.call(ask))]
        if self.lead:buttons.extend([('PDF',lambda:self.call(lambda:export('pdf'))),('Excel',lambda:self.call(lambda:export('xlsx')))])
        self.actionbar(*buttons)
        self.body_layout.addWidget(QLabel('Dự trù 7 ngày theo lượng xuất 30 ngày và mức tồn tối thiểu'))
        self.body_layout.addWidget(table(['Mã','Tên','Tồn','Xuất 30 ngày','Còn (ngày)','Nên nhập'],
            [[r['sku'],r['name'],r['qty'],r['out30'],r['days'],r['buy']] for r in board['forecast']]))

    def users(self):
        self.heading('Quản lý tài khoản','Hồ sơ, quyền truy cập và trạng thái đăng nhập')
        rows=self.api.request('/api/users');t=table(['ID','Tên đăng nhập','Họ tên','Vai trò','Trạng thái'],
          [[x['id'],x['username'],x['full_name'],x['role'],'Hoạt động' if x['active'] else 'Khóa'] for x in rows]);self.body_layout.addWidget(t)
        def add(original=None):
            d=QDialog(self);d.setWindowTitle('Chỉnh sửa' if original else 'Tạo tài khoản');form=QFormLayout(d)
            name=QLineEdit();full=QLineEdit();password=QLineEdit();password.setEchoMode(QLineEdit.EchoMode.Password)
            role=QComboBox();role.addItems(['NHAN_VIEN','KIEM_KE','QUAN_LY','ADMIN'])
            if original:
                name.setText(original['username']);name.setReadOnly(True)
                full.setText(original['full_name']);role.setCurrentText(original['role'])
                password.setPlaceholderText('Bỏ trống để giữ nguyên')
            for label,widget in [('Tên đăng nhập',name),('Họ tên',full),('Mật khẩu >=8 ký tự',password),('Vai trò',role)]:form.addRow(label,widget)
            b=QPushButton('Lưu' if original else 'Tạo');form.addRow(b)
            def save():
                if original:
                    self.api.request('/api/users/'+str(original['id']),'PATCH',dict(full_name=full.text(),role=role.currentText(),password=password.text() or None))
                    d.accept();return
                self.api.request('/api/users','POST',{'username':name.text(),'full_name':full.text(),
                   'password':password.text(),'role':role.currentText()});d.accept()
            b.clicked.connect(lambda:self.call(save))
            if d.exec():self.show_page('users')
        def toggle():
            x=self.selected(t,rows)
            if QMessageBox.question(self,'Xác nhận','Đổi trạng thái '+x['username']+'?')!=QMessageBox.StandardButton.Yes:return
            self.api.request('/api/users/'+str(x['id'])+'/toggle','PATCH');self.show_page('users')
        self.actionbar(('＋ Tạo tài khoản',lambda:self.call(add)),('Sửa / Đổi mật khẩu',lambda:self.call(lambda:add(self.selected(t,rows)))),('⇄ Khóa/Mở khóa',lambda:self.call(toggle)))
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
