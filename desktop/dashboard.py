"""KhoQR desktop overview, refreshed outside the Qt GUI thread."""
from datetime import datetime
from urllib.parse import urlencode

from PySide6.QtCore import (Qt, QRectF, QPointF, QObject, QRunnable, QThreadPool,
                            QTimer, QDate, Signal, Slot)
from PySide6.QtGui import QPainter, QColor, QPen, QLinearGradient
from PySide6.QtWidgets import (QFrame, QLabel, QWidget, QGridLayout, QHBoxLayout,
    QVBoxLayout, QSizePolicy, QScrollArea, QPushButton, QLineEdit, QComboBox,
    QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QToolTip, QMessageBox)

from desktop.motion import animate
from desktop.theme import button, icon, raised

NAVY, SLATE, GREEN, ORANGE, BLUE = '#142b47','#516680','#06745b','#a94b09','#215aa0'
CENTER = Qt.AlignmentFlag.AlignCenter
PALETTE = [BLUE, '#06947b', '#ee982e', '#7456ba', '#3489ad', '#8593aa']


def label(text,color='#fff3df',size=13,weight=600):
    item=QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setStyleSheet(f'color:{color};font-size:{size}px;font-weight:{weight};background:transparent;')
    return item


def link(text,action,color=BLUE):
    b=QPushButton(text.replace('&','&&'))
    b.setStyleSheet(f'QPushButton{{color:{color};background:transparent;border:none;padding:3px;text-align:left;'
                    'min-height:20px;font-size:12px;font-weight:650;} QPushButton:hover,QPushButton:focus'
                    '{background:#e7effb;border-radius:5px;}')
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(lambda:action())
    b.setToolTip(text)
    b.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
    return b


def money(n):
    return f'{n:,}'.replace(',','.')+' ₫'


def detail(parent,title,body):
    box=QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(body)
    box.exec()


class Ready(QObject):
    done=Signal(object)


class Fetch(QRunnable):
    def __init__(self,api,path,callback):
        super().__init__()
        self.api,self.path=api,path
        self.ready=Ready()
        self.ready.done.connect(callback,Qt.ConnectionType.QueuedConnection)

    def run(self):
        try:
            result=self.api.request(self.path)
        except Exception as exc:
            result=str(exc)
        self.ready.done.emit(result)


class Plot(QWidget):
    def __init__(self,d,line=False):
        super().__init__()
        self.hover=-1
        self.points=d['chart']
        self.line=line
        self.series=[]
        if line:
            self.series=[('balance','Tồn',BLUE)]
        else:
            if d['inbound']:
                self.series.append(('nhap','Nhập',GREEN))
            if d['outbound']:
                self.series.append(('xuat','Xuất',ORANGE))
        self.setMinimumHeight(184)
        self.setMouseTracking(True)
        self.hints=[x['label']+'   '+'   '.join(f'{name} {x[key]:,}' for key,name,_ in self.series)
                    for x in self.points]
        self.setAccessibleName('\n'.join(self.hints))
        animate(self,'_grow',290,self.grow)

    def grow(self,t):
        self.progress=t
        self.update()

    def mouseMoveEvent(self,e):
        i=int((e.position().x()-48)*len(self.points)/max(1,self.width()-58))
        self.hover=i if e.position().x()>=48 else -1
        self.update()
        if 0<=self.hover<len(self.hints):
            QToolTip.showText(e.globalPosition().toPoint(),self.hints[i],self)

    def leaveEvent(self,event):
        self.hover=-1
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font=p.font()
        font.setPixelSize(11)
        p.setFont(font)
        w,h=self.width()-58,self.height()-48
        peak=max([1]+[x[k] for x in self.points for k,_,_ in self.series])
        tick=max(1,(peak+3)//4)
        for i in range(5):
            y=int(19+h*i/4)
            p.setPen(QColor(SLATE))
            p.drawText(0,y+4,str(tick*(4-i)))
            p.setPen(QPen(QColor('#dbe4ec'),1,Qt.PenStyle.DashLine))
            p.drawLine(48,y,48+w,y)
        step=w/max(1,len(self.points))
        last=None
        for i,item in enumerate(self.points):
            center=48+(i+.5)*step
            if i==self.hover:
                p.fillRect(QRectF(center-step/2,5,step,h+32),QColor(43,109,185,24))
            bw=min(26,step*.30)
            for j,(key,_,color) in enumerate(self.series):
                val=item[key]
                bh=h*val*self.progress/(4*tick)
                x=center+(j-(len(self.series)-1)/2)*(bw+3)
                y=19+h-bh
                if self.line:
                    point=QPointF(x,y)
                    p.setPen(QPen(QColor(color),2))
                    if last:
                        p.drawLine(last,point)
                    p.setBrush(QColor('#ffffff'))
                    p.drawEllipse(point,3,3)
                    last=point
                elif val:
                    grad=QLinearGradient(x,y,x,19+h)
                    grad.setColorAt(0,QColor('#24ba98' if key=='nhap' else '#ffb749'))
                    grad.setColorAt(1,QColor('#00745a' if key=='nhap' else '#e5771d'))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(grad)
                    p.drawRoundedRect(QRectF(x-bw/2,y,bw,bh),3,3)
                if step>64 and self.progress>.94 and (self.line or len(str(val))<=4):
                    p.setPen(QColor(color))
                    p.drawText(QRectF(x-22,y-18,44,16),CENTER,str(val))
            if i%max(1,int(44/step)+1)==0:
                p.setPen(QColor(SLATE))
                p.drawText(QRectF(center-22,h+22,44,22),CENTER,item['label'])
        p.end()


class Ring(QWidget):
    def __init__(self,values):
        super().__init__()
        self.values=values
        self.setFixedSize(126,126)
        self.setToolTip('\n'.join(f'{k}   {money(v)}' for k,v in values.items()))

    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        start=90*16
        for color,v in zip(PALETTE,self.values.values()):
            span=round(-360*16*v/max(1,sum(self.values.values())))
            p.setPen(QPen(QColor(color),18,Qt.PenStyle.SolidLine,Qt.PenCapStyle.FlatCap))
            p.drawArc(12,12,102,102,start,span)
            start+=span
        p.setPen(QColor(NAVY))
        p.drawText(self.rect(),CENTER,'Giá trị\nhiện tại')
        p.end()


class Card(QFrame):
    def __init__(self,title,value,tint,symbol,caption,action,suffix='',spark=None,order=0):
        super().__init__()
        self.setObjectName('stat')
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action=action
        self.setStyleSheet('QFrame#stat{border-top:3px solid '+tint+';} QFrame#stat:hover,QFrame#stat:focus {border:1px solid #6997c9;border-top:3px solid '+tint+';background:#f4f9ff;}')
        raised(self)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(15,11,15,11)
        layout.setSpacing(3)
        top=QHBoxLayout()
        top.addWidget(label(title,SLATE,12,650))
        top.addStretch()
        badge=QLabel()
        badge.setPixmap(icon(symbol,tint).pixmap(19,19))
        badge.setStyleSheet(f'background:#eef4fb;border-radius:10px;padding:6px;')
        top.addWidget(badge)
        layout.addLayout(top)
        self.number=label('',tint,20 if suffix=='₫' else 25,800)
        self.number.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        layout.addWidget(self.number)
        layout.addWidget(label(caption,SLATE,11,500))
        self.spark=spark
        def display(v):
            return money(v) if suffix=='₫' else f'{v:,}{suffix}'
        self.setAccessibleName(f'{title} {display(value)} {caption}')
        self.setToolTip(self.accessibleName()+(' · Đường xu hướng 7 ngày' if spark else ''))
        delay=min(7,order)*15
        duration=230+delay
        def count_up(t):
            progress=max(0,(t*duration-delay)/230)
            self.number.setText(display(round(progress*value)))
        animate(self.number,'_counter',duration,count_up)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.spark and len(self.spark)>1:
            p=QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor('#7295bd'),2))
            pts=[QPointF(self.width()-78+i*60/(len(self.spark)-1),55-16*v/max(1,max(self.spark)))
                 for i,v in enumerate(self.spark)]
            for a,b in zip(pts,pts[1:]):
                p.drawLine(a,b)
            p.end()

    def enterEvent(self,event):
        self.graphicsEffect().setOffset(0,6)
        super().enterEvent(event)

    def leaveEvent(self,event):
        self.graphicsEffect().setOffset(0,4)
        super().leaveEvent(event)

    def mouseReleaseEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton and self.rect().contains(e.pos()):
            self.action()

    def keyPressEvent(self,e):
        if e.key() in (Qt.Key.Key_Space,Qt.Key.Key_Return):
            self.action()
        else:
            super().keyPressEvent(e)


class Dashboard(QWidget):
    def __init__(self,window):
        super().__init__()
        self.host=window
        self.params=dict(span='6m',metric='entries')
        self.data=None
        self.busy=False
        self.advice=''
        self.advice_key=None
        self.line=False
        self.outer=QVBoxLayout(self)
        self.outer.setContentsMargins(2,2,2,6)
        self.outer.setSpacing(13)
        head=QHBoxLayout()
        head.addWidget(label('Tổng quan kho',NAVY,23,800))
        head.addStretch()
        self.search=QLineEdit()
        self.search.setPlaceholderText('Tìm mã, tên hoặc kiện trên sơ đồ')
        self.search.setAccessibleName('Tìm trên sơ đồ kho')
        self.search.setMaximumWidth(330)
        self.search.returnPressed.connect(lambda:window.show_page('map',query=self.search.text().strip()))
        head.addWidget(self.search,1)
        qr=button('  Tạo mã QR','qr')
        qr.clicked.connect(lambda:window.show_page('qr'))
        head.addWidget(qr)
        self.outer.addLayout(head)
        self.status=label('Đang tải dữ liệu kho…',SLATE,11)
        self.outer.addWidget(self.status)
        self.view=QFrame(self)
        self.view.hide()
        self.outer.addWidget(self.view)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.load)
        self.timer.start(60000)
        self.load()

    def load(self):
        if self.busy or self.host.current_page!='dashboard':
            return
        self.busy=True
        self.requested=self.params.copy()
        QThreadPool.globalInstance().start(Fetch(self.host.api,'/api/dashboard?'+urlencode(self.params),self.receive))

    @Slot(object)
    def receive(self,d):
        self.busy=False
        if self.host.current_page!='dashboard':
            return
        if self.requested!=self.params:
            self.load()
            return
        if not isinstance(d,dict) or 'cells' not in d:
            self.status.setText('Không cập nhật được. Kiểm tra phiên đăng nhập và phiên bản máy chủ KhoQR.')
            self.view.hide()
            self.data=None
            return
        from desktop.navigation import sync_badges
        sync_badges(self.host,d)
        self.status.setText('Cập nhật '+datetime.now().strftime('%H:%M:%S')+'   ·   Tự làm mới mỗi phút')
        if d==self.data and getattr(self,'displayed',None)==self.requested:
            return
        self.displayed=self.requested
        self.data=d
        if d['notes']!=self.advice_key:
            self.advice_key=d['notes']
            self.advice=''
            QThreadPool.globalInstance().start(Fetch(self.host.api,'/api/dashboard/advice',self.receive_advice))
        self.render()

    @Slot(object)
    def receive_advice(self,result):
        if self.data and isinstance(result,dict) and result.get('notes')==self.data['notes']:
            self.advice=result['advice']
            self.note.setText(self.note_text())

    def note_text(self):
        return '  '.join(self.data['notes'])+('\nGợi ý AI · '+self.advice if self.advice else '')

    def render(self):
        old=self.view
        self.view=Board(self)
        self.outer.replaceWidget(old,self.view)
        old.hide()
        old.deleteLater()
        self.view.show()

    def change(self,key,value):
        self.params[key]=value
        self.status.setText('Đang cập nhật biểu đồ…')
        self.load()

    def period(self,key):
        if key=='custom':
            dlg=QDialog(self)
            dlg.setWindowTitle('Khoảng thời gian')
            form=QFormLayout(dlg)
            end=QDateEdit(QDate.currentDate())
            start=QDateEdit(end.date().addDays(-29))
            for field,title in [(start,'Từ ngày'),(end,'Đến ngày')]:
                field.setCalendarPopup(True)
                field.setDisplayFormat('dd/MM/yyyy')
                field.setMaximumDate(QDate.currentDate())
                form.addRow(title,field)
            ok=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
            ok.accepted.connect(dlg.accept)
            ok.rejected.connect(dlg.reject)
            form.addRow(ok)
            if not dlg.exec():
                self.render()
                return
            if not 0<=start.date().daysTo(end.date())<=365:
                detail(self,'Khoảng thời gian','Chọn từ 1 đến 366 ngày theo thứ tự tăng dần.')
                self.render()
                return
            self.params.update(start=start.date().toString('yyyy-MM-dd'),end=end.date().toString('yyyy-MM-dd'))
        self.change('span',key)


class Board(QWidget):
    def __init__(self,root):
        super().__init__()
        self.root=root
        self.host=root.host
        self.d=d=root.data
        from desktop.photos import Photos
        self.photos=Photos(self,self.host.api)
        self.urls={p['sku']:p.get('image_url') for p in d.get('catalog',[])}
        self.wide=None
        self.setMinimumWidth(530)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,4)
        outer.setSpacing(14)
        banner=QFrame()
        banner.setStyleSheet('QFrame#brief{background:qlineargradient(x1:0,y1:0,x2:1,y2:0.8,stop:0 #10243f,stop:0.64 #1f466f,stop:1 #125a63);border-radius:19px;}')
        banner.setObjectName('brief')
        row=QHBoxLayout(banner)
        row.setContentsMargins(16,13,16,13)
        logo=QLabel()
        logo.setPixmap(icon('spark','#ffc15a').pixmap(36,36))
        row.addWidget(logo)
        text=QVBoxLayout()
        text.addWidget(label('KHOQR AI    •    HÔM NAY','#ffcb77',11,800))
        root.note=label(root.note_text(),'#f2f7ff',13,500)
        root.note.setWordWrap(True)
        text.addWidget(root.note)
        row.addLayout(text,1)
        analysis=button('  Phân tích','reports',True)
        analysis.clicked.connect(self.analysis)
        row.addWidget(analysis)
        ask=button('  Hỏi AI','chat')
        ask.clicked.connect(self.host.open_assistant)
        row.addWidget(ask)
        outer.addWidget(banner)
        self.grid=QGridLayout()
        self.grid.setSpacing(12)
        self.cards=[]
        outer.addLayout(self.grid)
        self.metrics()
        self.panels=QGridLayout()
        self.panels.setSpacing(14)
        outer.addLayout(self.panels)
        self.chart=self.chart_panel() if d['chart'] else None
        self.alerts=self.alert_panel()
        self.map=self.map_panel()
        self.extras=[]
        if d['admin']:
            self.extras.append(self.ring_panel())
        if d['outbound']:
            self.extras.append(self.top_panel())
        self.extras.append(self.map)
        self.bottom=QGridLayout()
        self.bottom.setSpacing(14)
        outer.addLayout(self.bottom)
        totals=label('Tồn theo đơn vị     '+'     •     '.join(f'{k}   {v:,}' for k,v in d['stock_by_unit'].items()),SLATE)
        totals.setWordWrap(True)
        outer.addWidget(totals)
        if d.get('admin') and 'operator_activity' in d:
            team,layout=self.panel('Hoạt động hôm nay · số dòng theo người lập')
            for operator in d['operator_activity']:
                lines=operator['lines']
                summary='    ·    '.join(f'{name} {lines.get(key,0)}' for key,name in
                        [('IN','Nhập'),('OUT','Xuất'),('TRANSFER_OUT','Chuyển'),('ADJUST','Điều chỉnh')])
                entry=label(operator['name']+'      '+summary,NAVY,13)
                entry.setWordWrap(True)
                layout.addWidget(entry)
            if not d['operator_activity']:layout.addWidget(label('Hôm nay chưa ghi nhận biến động.',SLATE))
            outer.addWidget(team)
        if d['recent']:
            outer.addWidget(self.timeline())
        self.arrange(self.host.width()-self.host.sidebar.width()-78)

    def analysis(self):
        from PySide6.QtWidgets import QPlainTextEdit
        dlg=QDialog(self)
        dlg.setWindowTitle('Phân tích tình trạng kho')
        dlg.resize(620,490)
        layout=QVBoxLayout(dlg)
        body=QPlainTextEdit()
        body.setStyleSheet('background:white;color:#142b47;padding:10px;')
        body.setReadOnly(True)
        lines=[self.root.note_text()]
        if 'forecast' in self.d:
            lines.extend(['','DỰ BÁO TỒN KHO',
                'Ước tính theo tốc độ xuất trong 30 ngày trọn vẹn gần nhất, giả định không nhập thêm. '
                'Chỉ tính mã có lịch sử xuất ít nhất 30 ngày và có xuất trong ít nhất 3 ngày khác nhau trong kỳ.'])
            for sku,days,qty in self.d['forecast']:
                lines.append(f'{sku}   ·   Đã xuất {qty}   ·   Còn khoảng {days} ngày')
        lines.extend(['','CẢNH BÁO'])
        lines.extend(f"{a['sku']}   ·   {a['name']}   ·   {a['detail']}" for a in self.d['alerts'])
        body.setPlainText('\n'.join(lines))
        layout.addWidget(body)
        close=button('Đóng','check')
        close.clicked.connect(dlg.accept)
        layout.addWidget(close)
        dlg.exec()

    def panel(self,title):
        card,layout=self.host.surface(title)
        layout.setContentsMargins(16,14,16,14)
        layout.setSpacing(8)
        card.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        return card,layout

    def metrics(self):
        d=self.d
        def add(title,value,tint,symbol,caption,action,suffix='',spark=None):
            self.cards.append(Card(title,value,tint,symbol,caption,action,suffix,spark,len(self.cards)))
        def go(key):
            return lambda:self.host.show_page(key)
        add('Loại sản phẩm',d['product_count'],BLUE,'products','Đang quản lý',go('products'))
        add('Kiện hàng',d['package_count'],'#674ca1','packages','Đang hoạt động',go('packages'))
        for key,field,tag,name,color in [('in','incoming','nhap','Nhập',GREEN),('out','outgoing','xuat','Xuất',ORANGE)]:
            if field+'_entries' in d:
                n,prev=d[field+'_entries'],d[field+'_previous']
                change=f'{(n/prev-1):+.0%} so với cùng kỳ' if prev else 'Cùng kỳ trước · 0 lượt'
                add(name+' tháng này',n,color,key,'Lượt  ·  '+change,
                    lambda:self.host.scroll.ensureWidgetVisible(self.chart),spark=d.get(field+'_trend'))
        if d['admin']:
            add('Giá trị tồn kho',d['value'],BLUE,'reports','Theo đơn giá sản phẩm',
                lambda:detail(self,'Giá trị tồn kho','\n'.join(f'{k}   {money(v)}' for k,v in d['categories'].items())),'₫')
        add('Chạm ngưỡng tồn',d['low_stock_count'],'#b44723','stock','Gồm cả mã hết hàng',
            lambda:self.host.scroll.ensureWidgetVisible(self.alerts))
        n=len(d['cells'])
        add('Ô có hàng',round(100*d['used']/n) if n else 0,GREEN,'map',
            f"{d['used']} / {n} ô kho",go('map'),'%')
        if 'pending' in d:
            add('Kiểm kê chờ duyệt',d['pending'],'#6442a1','count','Phiếu đã đếm đủ',go('count'))

    def combo(self,title,choices,selected,action):
        box=QComboBox()
        box.setAccessibleName(title)
        box.setToolTip(title)
        box.setStyleSheet('QComboBox {min-height:22px;padding:4px 8px;font-size:12px;}')
        box.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        for key,caption in choices:
            box.addItem(caption,key)
        box.setCurrentIndex(max(0,box.findData(selected)))
        box.activated.connect(lambda i:action(box.itemData(i)))
        return box

    def chart_panel(self):
        root,d=self.root,self.d
        card,layout=self.panel('Biến động kho')
        row=QHBoxLayout()
        row.addWidget(self.combo('Thời gian',[('1','Hôm nay'),('7','7 ngày'),('30','30 ngày'),
            ('6m','6 tháng'),('12m','1 năm'),('custom','Tùy chỉnh')],root.params['span'],root.period),3)
        choices=[('entries','Lượt'),('receipts','Số phiếu'),('quantity','Số lượng')]
        if d.get('selected'):
            choices.append(('line','Tồn theo mã'))
        def switch(metric):
            root.line=metric=='line'
            if root.line:
                root.render()
            elif root.params['metric']==metric:
                root.render()
            else:
                root.change('metric',metric)
        row.addWidget(self.combo('Phép đo',choices,'line' if root.line else root.params['metric'],switch),3)
        if root.line and d.get('selected'):
            row.addWidget(self.combo('Sản phẩm',[(p['sku'],p['sku']+' · '+p['name']) for p in d['catalog']],
                                     d['selected'],lambda v:root.change('sku',v)),4)
        else:
            root.line=False
            if root.params['metric']=='quantity':
                row.addWidget(self.unit_combo(),2)
        layout.addLayout(row)
        legend=QHBoxLayout()
        graph=Plot(d,root.line)
        for _,name,color in graph.series:
            marker=QFrame()
            marker.setFixedSize(9,9)
            marker.setStyleSheet(f'background:{color};border-radius:3px;')
            legend.addWidget(marker)
            legend.addWidget(label(name,color,12))
        legend.addStretch()
        period={'day':'ngày','month':'tháng','week':'7 ngày'}[d['step']]
        suffix=' · '+d['selected_unit'] if root.line else ''
        legend.addWidget(label(('Cuối kỳ' if root.line else 'Theo')+' '+period+suffix,SLATE,11))
        layout.addLayout(legend)
        if root.params['span']=='custom':
            layout.addWidget(label(root.params['start']+'  →  '+root.params['end'],SLATE,11))
        layout.addWidget(graph,1)
        return card

    def unit_combo(self):
        return self.combo('Đơn vị tính',[(u,u) for u in self.d['stock_by_unit']],self.d['unit'],
                          lambda v:self.root.change('unit',v))

    def listing(self,layout,height):
        scroll=QScrollArea()
        scroll.setMinimumHeight(height)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body=QWidget()
        listing=QVBoxLayout(body)
        listing.setContentsMargins(0,0,5,0)
        listing.setSpacing(6)
        listing.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(body)
        layout.addWidget(scroll,1)
        return listing

    def alert_panel(self):
        alerts=self.d['alerts']
        card,layout=self.panel(f'Cần xử lý   ·   {len(alerts)}')
        listing=self.listing(layout,218)
        colors=['#b32625',ORANGE,'#886218',BLUE]
        levels=['Khẩn','Cảnh báo','Chú ý','Kiểm kê']
        if not alerts:
            listing.addWidget(label('Các chỉ số trong ngưỡng bình thường.',GREEN))
        for i,a in enumerate(alerts):
            row=QHBoxLayout()
            level=a['level']
            status=label(levels[level],colors[level],11,700)
            status.setFixedWidth(64)
            if i==0 and not level:
                animate(status,'_pulse',300,lambda t,w=status:w.setStyleSheet(
                    f'background:rgba(255,181,71,{int(130*4*t*(1-t))});color:#b32625;font-size:11px;font-weight:700;'))
            row.addWidget(status)
            if a['page']!='count' and self.urls.get(a['sku']):
                thumb=QLabel(self)
                self.photos.bind(thumb,self.urls[a['sku']],34)
                row.addWidget(thumb)
            def follow(item=a):
                if item['page']=='count':
                    self.host.show_page('count',query=item['sku'])
                else:
                    self.host.show_page('map',query=item['sku'])
            col=QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(link(a['name'],follow,NAVY))
            sub=label(a['sku'],SLATE,10)
            sub.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
            sub.setToolTip(a['sku'])
            col.addWidget(sub)
            row.addLayout(col,1)
            row.addWidget(label(a['detail'],colors[level],11,700))
            listing.addLayout(row)
        return card

    def map_panel(self):
        card,layout=self.panel('Sơ đồ ô kho')
        colors={'used':'#10856d','empty':'#dfe7f1','check':'#e6a024','diff':'#c44940'}
        key=label('Xanh · có hàng     Xám · trống'+('\nVàng · kiểm kê     Đỏ · lệch' if 'pending' in self.d else ''),SLATE,11)
        layout.addWidget(key)
        listing=self.listing(layout,154)
        zones={}
        for cell in self.d['cells']:
            zones.setdefault(cell['zone'],[]).append(cell)
        for zone,cells in zones.items():
            used=sum(bool(c['items']) for c in cells)
            listing.addWidget(label(f"{zone}    {used}/{len(cells)} ô có hàng  ·  {used/len(cells):.0%}",SLATE,11))
            grid=QGridLayout()
            grid.setSpacing(4)
            for i,c in enumerate(cells):
                b=QPushButton()
                b.setFixedSize(21,21)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setStyleSheet('QPushButton{padding:0;min-height:0;border-radius:4px;border:0;background:'
                                +colors[c['status']]+';} QPushButton:hover,QPushButton:focus{border:2px solid #1c395b;}')
                state={'used':'Có hàng','empty':'Ô trống','check':'Đang kiểm kê','diff':'Chênh lệch'}
                hint=c['label']+' · '+state[c['status']]+'\n'+('\n'.join(c['items']) or 'Ô trống')
                b.setToolTip(hint)
                b.setAccessibleName(hint)
                b.clicked.connect(lambda checked=False,k=c['id']:self.host.show_page('map',route=k))
                grid.addWidget(b,i//9,i%9)
            grid.setColumnStretch(9,1)
            listing.addLayout(grid)
        return card

    def ring_panel(self):
        values=self.d['categories']
        card,layout=self.panel('Giá trị theo danh mục')
        grouped=dict(list(values.items())[:5])
        if len(values)>5:
            grouped['Còn lại']=sum(list(values.values())[5:])
        layout.addWidget(Ring(grouped),0,CENTER)
        for color,(name,v) in zip(PALETTE,grouped.items()):
            row=QHBoxLayout()
            marker=QFrame()
            marker.setFixedSize(9,9)
            marker.setStyleSheet(f'background:{color};border-radius:4px;')
            row.addWidget(marker)
            title=label(name,NAVY,11)
            title.setToolTip(name+' · '+money(v))
            title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            row.addWidget(title,1)
            row.addWidget(label(f"{v/max(1,self.d['value']):.1%}",NAVY,11))
            layout.addLayout(row)
        layout.addStretch()
        return card

    def top_panel(self):
        card,layout=self.panel('Top 5 xuất kho')
        layout.addWidget(self.unit_combo())
        rows=self.d['top']
        if not rows:
            layout.addWidget(label('Chưa có lượt xuất trong kỳ.',SLATE,12))
        for r in rows:
            row=QHBoxLayout()
            row.addWidget(link(r['name'],lambda sku=r['sku']:self.host.show_page('map',query=sku)),1)
            row.addWidget(label(f"{r['qty']:,}",NAVY,12))
            layout.addLayout(row)
            bar=QFrame()
            bar.setFixedHeight(6)
            ratio=min(.999,r['qty']/rows[0]['qty'])
            bar.setStyleSheet('border-radius:3px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,'
                              f'stop:0 #157f73,stop:{ratio} #157f73,stop:{ratio+.001} #eaf0f6,stop:1 #eaf0f6);')
            layout.addWidget(bar)
        layout.addStretch()
        return card

    def timeline(self):
        card,layout=self.panel('Giao dịch gần đây   ·   UTC+7')
        actions={'IN':'Nhập','OUT':'Xuất','TRANSFER':'Điều chuyển','ADJUST':'Điều chỉnh'}
        for r in self.d['recent']:
            row=QHBoxLayout()
            stamp=datetime.fromisoformat(r['created_at']).strftime('%d/%m  %H:%M')
            dot=QFrame()
            dot.setFixedSize(8,8)
            dot.setStyleSheet('background:#258372;border-radius:4px;')
            if self.urls.get(r['sku']):
                self.photos.bind(dot:=QLabel(self),self.urls[r['sku']],32)
            row.addWidget(dot)
            row.addWidget(label(stamp,SLATE,11))
            quantity=format(r['delta'],',' if r['action']=='TRANSFER' else '+,')
            name=f"{actions[r['action']]}   {quantity} {r['unit']}   ·   {r['sku']}   {r['name']}"
            if r['actor']:
                name+='   ·   '+r['actor']
            def show(item=r,title=name):
                dlg=QMessageBox(self)
                dlg.setWindowTitle('Chi tiết giao dịch')
                dlg.setTextFormat(Qt.TextFormat.PlainText)
                dlg.setText('\n'.join([title,item['reference'],item['location'],item['created_at'][:19].replace('T',' ')]))
                history=dlg.addButton('Lịch sử sản phẩm',QMessageBox.ButtonRole.ActionRole)
                dlg.addButton(QMessageBox.StandardButton.Close)
                dlg.exec()
                if dlg.clickedButton()==history:
                    self.host.open_assistant()
                    self.host.assistant.ask('Lịch sử '+item['sku'])
            row.addWidget(link(name,show),2)
            location=label(r['location'],SLATE,11)
            location.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            location.setToolTip(r['location'])
            row.addWidget(location,1)
            layout.addLayout(row)
        return card

    def arrange(self,width):
        wide=width>=990
        if self.wide==wide:
            return
        self.wide=wide
        cols=4 if wide else 2
        for i,card in enumerate(self.cards):
            self.grid.addWidget(card,i//cols,i%cols)
        for i in range(4):
            self.grid.setColumnStretch(i,int(i<cols))
        if self.chart:
            self.panels.addWidget(self.chart,0,0)
        split=wide and self.chart is not None
        self.panels.addWidget(self.alerts,int(bool(self.chart) and not wide),int(split))
        self.panels.setColumnStretch(0,6)
        self.panels.setColumnStretch(1,4 if split else 0)
        for i,card in enumerate(self.extras):
            self.bottom.addWidget(card,0 if wide else i,i if wide else 0)
            self.bottom.setColumnStretch(i,int(wide or i==0))

    def resizeEvent(self,event):
        self.arrange(event.size().width())
        super().resizeEvent(event)
