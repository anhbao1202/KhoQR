"""Role-specific workspaces. All navigation passes through MainWindow.can_open."""
from PySide6.QtCore import Qt, QRectF, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QIcon
from PySide6.QtWidgets import (QFrame,QHBoxLayout,QVBoxLayout,QLineEdit,
                               QPushButton,QWidget,QGridLayout,QSizePolicy)
from desktop.dashboard import label
from desktop.depot import Depot
from desktop.map import RackView
from desktop.navigation import sync_badges
from desktop.photos import Photos
from desktop.theme import button,icon,raised

NAVY='#142b47'
TITLE={
    'keeper':('Điều phối kho','Theo dõi vị trí và luân chuyển hàng giữa các kệ.','transfer'),
    'receiving':('Tiếp nhận hàng','Kiểm tra mã hàng và chọn vị trí trước khi nhập.','in'),
    'shipping':('Chuẩn bị xuất hàng','Định vị hàng trên kệ và đối chiếu tồn trước khi xuất.','out'),
    'audit':('Đối soát tồn kho','Kiểm đếm theo từng ô và theo dõi các dòng chênh lệch.','count'),
    'lookup':('Tra cứu hàng hóa','Tìm sản phẩm, kiện hàng và vị trí lưu kho.','stock')
}


class Ring(QWidget):
    def __init__(self,data):
        super().__init__()
        self.setFixedSize(144,144)
        self.ratio=data['done']/data['total'] if data['total'] else 0

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for color,ratio in [('#ffffff35',1),('#fcd184',self.ratio)]:
            p.setPen(QPen(QColor(color),11,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(12,12,120,120),90*16,-round(ratio*5760))
        p.setPen(QColor('white'))
        f=p.font()
        f.setPixelSize(23)
        f.setBold(True)
        p.setFont(f)
        p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,f'{self.ratio:.0%}')
        p.end()


class Preview(RackView):
    def __init__(self,w,d):
        locations=w.api.request('/api/locations')
        super().__init__(locations,w.api.request('/api/stocks'))
        self.host=w
        self.checks={c['id']:('#f88478' if c['status']=='diff' else '#ffc26c')
                     for c in d['cells'] if c['status'] in ('check','diff')}
        self.setFixedHeight(342)
        self.setToolTip('Chọn một ô để mở chi tiết trên sơ đồ')
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self,event):
        key=self.scene.pick(event.position())
        if key is not None:self.host.show_page('map',route=key)

    def wheelEvent(self,event):
        event.ignore()


def surface():
    box=QFrame()
    box.setObjectName('surface')
    raised(box)
    layout=QVBoxLayout(box)
    layout.setContentsMargins(18,14,18,16)
    layout.setSpacing(9)
    return box,layout


def staff_home(w):
    d=w.api.request('/api/dashboard')
    sync_badges(w,d)
    key=w.profile['key']
    tint=w.profile['accent']
    title,subtitle,primary=TITLE[key]
    if not w.can_open(primary):
        primary='map'
        subtitle='Tra cứu tồn kho và vị trí. Quyền thao tác do quản trị viên cấp.'
    banner=QFrame()
    banner.setObjectName('staffBanner')
    banner.setStyleSheet('QFrame#staffBanner{border-radius:18px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0.4,stop:0 #112b47,stop:1 '+tint+');}')
    row=QHBoxLayout(banner)
    row.setContentsMargins(21,12,18,12)
    info=QVBoxLayout()
    info.addWidget(label(w.profile['title'].upper(),'#ffda90',11,750))
    info.addWidget(label(title,'#ffffff',22,800))
    note=label(subtitle,'#e1edf9',13,500)
    note.setWordWrap(True)
    info.addWidget(note)
    actions=QHBoxLayout()
    for page in dict.fromkeys((primary,'map' if primary!='map' else 'stock')):
        b=button('  '+dict(w.NAV)[page],page,page!=primary)
        b.clicked.connect(lambda checked=False,k=page:w.show_page(k))
        actions.addWidget(b)
    actions.addStretch()
    info.addLayout(actions)
    row.addLayout(info,1)
    if key=='audit' and 'progress' in d:
        row.addWidget(Ring(d['progress']))
    elif key in ('receiving','shipping'):
        art=Depot()
        art.setFixedSize(238,174)
        art.setToolTip('Minh họa vận hành kho')
        row.addWidget(art)
    w.body_layout.addWidget(banner)
    search=QLineEdit()
    search.setPlaceholderText('Tìm mã, tên sản phẩm hoặc kiện hàng trên sơ đồ')
    search.addAction(icon('search','#356089'),QLineEdit.ActionPosition.LeadingPosition)
    search.setClearButtonEnabled(True)
    search.returnPressed.connect(lambda:w.show_page('map',query=search.text().strip()))
    w.body_layout.addWidget(search)
    stats=QHBoxLayout()
    stats.setSpacing(12)
    for name,value in d.get('staff_stats',[]):
        box,layout=surface()
        layout.addWidget(label(name,'#465f79',12,600))
        layout.addWidget(label(str(value),tint,23,800))
        stats.addWidget(box,1)
    w.body_layout.addLayout(stats)

    def section(title):
        box,layout=surface()
        layout.addWidget(label(title,NAVY,16,750))
        w.body_layout.addWidget(box)
        return layout

    def item(layout,text,page,query='',route=None):
        b=QPushButton(text.replace('&','&&'))
        b.setObjectName('prompt')
        b.setStyleSheet('text-align:left;')
        b.setToolTip(text)
        b.setMinimumWidth(0)
        b.setSizePolicy(QSizePolicy.Policy.Ignored,b.sizePolicy().verticalPolicy())
        b.clicked.connect(lambda:w.show_page(page,query,route))
        layout.addWidget(b)

    if key in ('keeper','shipping','audit'):
        w.body_layout.addWidget(Preview(w,d))
    if key=='lookup':
        layout=section('Danh mục nhanh')
        grid=QGridLayout()
        layout.addLayout(grid)
        photos=Photos(layout.parentWidget(),w.api)
        for i,r in enumerate(d['catalog'][:8]):
            b=QPushButton(r['sku']+'   '+r['name'].replace('&','&&'))
            b.setObjectName('prompt')
            b.setStyleSheet('text-align:left;')
            b.setIcon(icon('products',tint))
            b.setToolTip(r['name'])
            b.clicked.connect(lambda checked=False,q=r['sku']:w.show_page('map',q))
            b.setSizePolicy(QSizePolicy.Policy.Ignored,b.sizePolicy().verticalPolicy())
            b.setIconSize(QSize(42,42))
            photos.load(r.get('image_url'),lambda pix,btn=b:btn.setIcon(QIcon(pix)))
            grid.addWidget(b,i//2,i%2)
        if not d['catalog']:layout.addWidget(label('Chưa có sản phẩm.',NAVY))
    if key=='receiving':
        layout=section('Ô trống để kiểm tra trước khi xếp hàng')
        empty=[c for c in d['cells'] if not c['items']]
        for c in empty[:3]:item(layout,c['label'],'map',route=c['id'])
        if not empty:layout.addWidget(label('Chưa có ô trống.',NAVY))
    if 'my_lines' in d:
        layout=section('Phiếu của tôi hôm nay')
        for r in d['my_lines']:
            item(layout,f"{r['time']}    {r['code']}    {r['sku']}    {r['qty']} {r['unit']}    {r['location']}",'map',r['sku'])
        if not d['my_lines']:layout.addWidget(label('Bạn chưa lập phiếu nào hôm nay.',NAVY))
    if key in ('keeper','audit','shipping'):
        if key=='audit' and not w.can_open('count'):return
        layout=section('Phiếu đang mở' if key=='audit' else 'Cần chú ý')
        alerts=[a for a in d['alerts'] if w.can_open(a['page']) and (key!='audit' or a['page']=='count')]
        for a in alerts[:5]:
            item(layout,a['name']+'    ·    '+a['detail'],a['page'],a['sku'])
        if not alerts:layout.addWidget(label('Không có mục cần xử lý.',NAVY))
