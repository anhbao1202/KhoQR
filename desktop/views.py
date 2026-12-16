"""Shared inventory and activity views."""
from datetime import datetime, timezone, timedelta
from unicodedata import normalize, combining
from PySide6.QtCore import Qt,QSize,QUrl
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest
from PySide6.QtGui import QPixmap,QIcon,QColor
from PySide6.QtWidgets import QHeaderView
from PySide6.QtWidgets import (QLineEdit,QComboBox,QHBoxLayout,QVBoxLayout,QWidget,QPushButton,
    QLabel,QListWidget,QListWidgetItem,QListView,QStackedWidget,QSplitter,QDialog,QScrollArea,
    QSpinBox,QCheckBox,QFileDialog,QMessageBox,QAbstractItemView,QGridLayout)
from desktop.dashboard import NAVY,BLUE,GREEN,ORANGE,SLATE,label,money
from desktop.theme import icon,button
from desktop.api_client import ApiError
from desktop.photos import Photos,ZoomPhoto
from pathlib import Path

def stamp(raw):
    dt=datetime.fromisoformat(raw)
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(
        timezone(timedelta(hours=7))).strftime('%d/%m/%Y %H:%M:%S')


def fold(s):
    return ''.join(c for c in normalize('NFD',s.casefold().replace('đ','d')) if not combining(c))


def small(text):
    b=QPushButton(text)
    b.setObjectName('prompt')
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def filters(w,t,records,facets=(),placeholder='Tìm kiếm…',cards=None,load_visible=None):
    line=QHBoxLayout()
    q=QLineEdit()
    q.setPlaceholderText(placeholder)
    q.setAccessibleName(placeholder)
    line.addWidget(q,1)
    boxes=[]
    for title,values in facets:
        box=QComboBox()
        box.setAccessibleName(title)
        box.addItem(title)
        box.addItems(sorted(set(values)))
        box.setMaximumWidth(185)
        boxes.append((box,values))
        line.addWidget(box)
    back=small('‹')
    next_btn=small('›')
    back.setAccessibleName('Trang trước')
    next_btn.setAccessibleName('Trang sau')
    caption=label('',SLATE,12)
    for item in [back,caption,next_btn]:
        line.addWidget(item)
    page=0
    keys=[fold(' '.join(map(str,row))) for row in records]
    def refresh(move=0):
        nonlocal page
        words=fold(q.text()).split()
        ids=[i for i,s in enumerate(keys) if all(word in s for word in words)
             and all(not b.currentIndex() or b.currentText()==v[i] for b,v in boxes)]
        pages=max(1,(len(ids)+23)//24)
        page=max(0,min(pages-1,page+move)) if move else 0
        visible=set(ids[page*24:page*24+24])
        t.setCurrentCell(-1,-1)
        t.clearSelection()
        for i in range(len(records)):
            t.setRowHidden(i,i not in visible)
            if cards:cards.item(i).setHidden(i not in visible)
        if cards:cards.doItemsLayout()
        back.setEnabled(page>0)
        next_btn.setEnabled(page+1<pages)
        caption.setText(f'{len(ids)} dòng  ·  {page+1}/{pages}' if ids else 'Không có kết quả')
        if visible:t.setCurrentCell(min(visible),0 if not t.isColumnHidden(0) else 1)
        t.scrollToTop()
        if load_visible:load_visible(visible)
    q.textChanged.connect(lambda:refresh())
    for b,_ in boxes:b.currentIndexChanged.connect(lambda:refresh())
    back.clicked.connect(lambda:refresh(-1))
    next_btn.clicked.connect(lambda:refresh(1))
    w.body_layout.addLayout(line)
    refresh()
    return line


def inventory(w,rows,mode,table):
    pkg=mode=='packages'
    stock=mode=='stock'
    products=rows if mode=='products' else w.api.request('/api/products')
    catalog={p['id']:p for p in products}
    stocks=rows if stock else w.api.request('/api/stocks')
    locations={x['id']:x['label'] for x in w.api.request('/api/locations')}
    def product(x):
        return catalog[x['product_id']] if stock or pkg else x
    def status(p):
        if not p['active']:return 'Đã ẩn'
        if not p['quantity']:return 'Hết hàng'
        return 'Tồn thấp' if p['quantity']<=p['min_stock'] else 'Đủ hàng'
    records=[]
    for x in rows:
        p=product(x)
        n=x['quantity']
        if stock:
            records.append([x['sku'],p['name'],x['location'],x['package_code'] or 'Hàng rời',n,p['unit']])
        elif pkg:
            records.append([x['code'],p['sku'],p['name'],n,locations.get(x['location_id'],'Chưa nhập')])
        else:
            records.append([p['sku'],p['name'],p['category'],n,p['unit'],status(p)])
    headers={'products':['Mã','Tên','Danh mục','Tồn','ĐVT','Trạng thái'],
             'packages':['Mã kiện','Mã SP','Sản phẩm','Tồn','Vị trí'],
             'stock':['Mã SP','Sản phẩm','Vị trí','Kiện','Tồn','ĐVT']}[mode]
    t=table(headers,records)
    t.horizontalHeader().setMinimumSectionSize(48)
    t.setColumnWidth(1,145)
    for i,title in enumerate(headers):
        if title in ('Vị trí','Sản phẩm'):t.setColumnWidth(i,152)
        if title=='Danh mục':t.setColumnWidth(i,108)
        if title=='Trạng thái':t.setColumnWidth(i,88)
    if pkg:t.setColumnWidth(1,94)
    cards=QListWidget()
    cards.setViewMode(QListView.ViewMode.IconMode)
    cards.setMovement(QListView.Movement.Static)
    cards.setResizeMode(QListView.ResizeMode.Adjust)
    cards.setGridSize(QSize(222,205))
    cards.setIconSize(QSize(154,112))
    cards.setWordWrap(True)
    cards.setStyleSheet('QListWidget{background:#eaf0f7;border:0;border-radius:13px;}'
        'QListWidget::item{border-radius:16px;background:white;border:1px solid #d8e4f0;padding:10px;margin:4px;} QListWidget::item:hover{background:#fff6e2;border-color:#e0a444;}'
        'QListWidget::item:selected{background:#cfe5fb;color:#142b47;}')
    fallback=icon('packages' if pkg else 'products',BLUE)
    images={}
    pending=set()
    manager=QNetworkAccessManager(t)
    # Only fetch pictures for the filtered page. Use small pixmaps for both list modes.
    t.setIconSize(QSize(32,32))
    def display_photo(i,photo):
        thumb=QIcon(photo)
        cards.item(i).setIcon(thumb)
        t.item(i,0).setIcon(thumb)
        if t.currentRow()==i:
            pic.setPixmap(photo.scaled(98,98,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation) if pkg else photo)
    def loaded(url,reply):
        pending.discard(url)
        raw=reply.readAll()
        reply.deleteLater()
        photo=QPixmap()
        if not photo.loadFromData(raw):return
        images[url]=photo.scaled(182,115,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
        for i,x in enumerate(rows):
            if product(x)['image_url']==url:
                display_photo(i,images[url])
    def load_visible(visible):
        for i in sorted(visible):
            url=product(rows[i]).get('image_url')
            if not url or not url.startswith('/media/') or url in pending or url in images:continue
            pending.add(url)
            req=QNetworkRequest(QUrl(w.api.base.rstrip('/')+url))
            req.setTransferTimeout(12000)
            reply=manager.get(req)
            reply.finished.connect(lambda u=url,r=reply:loaded(u,r))
    for i,x in enumerate(rows):
        p=product(x)
        item=QListWidgetItem(fallback,f"{records[i][0]}  ·  {x['quantity']} {p['unit']}\n{p['name']}")
        cards.addItem(item)
        item.setToolTip(' · '.join(map(str,records[i])))
        t.item(i,0).setIcon(fallback)
    stack=QStackedWidget()
    stack.addWidget(t)
    stack.addWidget(cards)
    side,layout=w.surface('Chi tiết')
    side.setMinimumWidth(214)
    side.setMaximumWidth(310)
    pic=ZoomPhoto(w.api)
    pic.setStyleSheet('background:white;border:1px solid #e0e8f1;border-radius:12px;padding:6px;')
    pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
    if pkg:
        pair=QHBoxLayout()
        qr_label=QLabel()
        qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_label.setStyleSheet('background:white;border-radius:10px;')
        qr_label.setFixedSize(106,112)
        pair.addWidget(pic,1)
        pair.addWidget(qr_label)
        layout.addLayout(pair)
        side.setMinimumWidth(254)
    else:layout.addWidget(pic)
    summary=label('',NAVY,13)
    summary.setWordWrap(True)
    layout.addWidget(summary)
    layout.addStretch()
    from PySide6.QtWidgets import QProgressBar
    meter=QProgressBar()
    meter.setAccessibleName('Tồn so với ngưỡng tối thiểu')
    layout.addWidget(meter)
    actions=[small(s) for s in ['Xem trên sơ đồ','Lịch sử · Hỏi AI','Tạo tem QR']]
    for b in actions:layout.addWidget(b)
    current={}
    def select(i,*args):
        current.clear()
        pic.choose(None)
        if pkg:qr_label.clear()
        w.selected_sku=None
        for b in actions:b.setEnabled(i>=0)
        if i<0:
            meter.hide()
            pic.clear()
            summary.setText('Chưa chọn mặt hàng.')
            return
        x=rows[i]
        p=product(x)
        w.selected_sku=p['sku'] if not pkg else None
        meter.setVisible(p['min_stock']>0)
        meter.setRange(0,max(1,p['min_stock']))
        meter.setValue(min(p['quantity'],p['min_stock']))
        meter.setFormat(f"{p['quantity']} / {p['min_stock']}")
        code=x['code'] if pkg else x.get('package_code') or p['sku']
        ispkg=pkg or bool(x.get('package_code'))
        ident=x['id'] if pkg else x.get('package_id') or p['id']
        current.update(code=code,route=('package' if ispkg else 'product',ident))
        cards.setCurrentRow(i)
        image=fallback.pixmap(60,60)
        try:
            pic.choose(p.get('image_url'))
            if p.get('image_url'):
                image=images.get(p['image_url'],image)
            if pkg:
                raw=w.api.request(f'/api/qrs/package/{ident}.png',raw=True)
                qr=QPixmap()
                if qr.loadFromData(raw):qr_label.setPixmap(qr.scaled(102,102))
        except ApiError:
            pass
        pic.setPixmap(image.scaled(98,98,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation) if pkg else image)
        places=list(dict.fromkeys(s['location'] for s in stocks if s['product_id']==p['id'] and s['quantity']
                    and (not ispkg or s['package_id']==ident)))
        desc=[p['name'],code+'  ·  '+p['category'],f"Tồn {x['quantity']} {p['unit']}  ·  {status(p)}",
              f"Ngưỡng toàn mã   {p['min_stock']}"]
        if w.api.user['role']=='ADMIN':
            desc.append('Giá trị   '+money(x['quantity']*p['price_vnd']))
        desc.extend(places[:2] or ['Chưa có vị trí'])
        if len(places)>2:desc.append(f'Và {len(places)-2} vị trí khác')
        summary.setText('\n'.join(desc))
    t.currentCellChanged.connect(select)
    cards.currentRowChanged.connect(lambda i:t.setCurrentCell(i,0) if i>=0 and not t.isRowHidden(i) else None)
    actions[0].clicked.connect(lambda:w.show_page('map',query=current['code']))
    def ask():
        w.open_assistant()
        w.assistant.ask('Lịch sử '+current['code'])
    actions[1].clicked.connect(ask)
    actions[2].clicked.connect(lambda:w.show_page('qr',route=current['route']))
    facets=[('Danh mục',[product(x)['category'] for x in rows])]
    if stock or pkg:
        facets.append(('Vị trí',[r[2 if stock else 4] for r in records]))
    else:
        facets.append(('Trạng thái',[status(x) for x in rows]))
    select(-1)
    line=filters(w,t,records,facets,'Mã, tên, vị trí…',cards,load_visible)
    if mode=='products' and getattr(w,'focus_sku',''):
        line.itemAt(0).widget().setText(w.focus_sku)
        w.focus_sku=''
    toggle=small('Dạng thẻ')
    def switch():
        stack.setCurrentIndex(1-stack.currentIndex())
        toggle.setText('Dạng bảng' if stack.currentIndex() else 'Dạng thẻ')
    toggle.clicked.connect(switch)
    line.addWidget(toggle)
    split=QSplitter()
    split.addWidget(stack)
    split.addWidget(side)
    split.setCollapsible(0,False)
    split.setSizes([760,255])
    w.body_layout.addWidget(split)
    if stock:
        box=small('Xem dự báo')
        def forecast():
            data=w.api.request('/api/dashboard?span=30')
            text='\n'.join(f'{code}  ·  Khoảng {days} ngày  ·  Đã xuất {qty} trong 30 ngày' for code,days,qty in data.get('forecast',[]))
            QMessageBox.information(w,'Dự báo theo tốc độ xuất',text or 'Chưa đủ dữ liệu dự báo.')
        box.clicked.connect(lambda:w.call(forecast))
        if w.can_open('out') or w.can_open('reports'):w.body_layout.addWidget(box)
    return t


def history(w,table):
    w.heading('Nhật ký kho','Giờ Việt Nam · Mở một dòng để xem lịch sử mã hàng.')
    records=w.api.request('/api/movements?limit=1000&timeline=true')
    names={'TRANSFER':'Điều chuyển','IN':'Nhập','OUT':'Xuất','ADJUST':'Điều chỉnh','TRANSFER_IN':'Chuyển đến','TRANSFER_OUT':'Chuyển đi'}
    admin=w.api.user['role']=='ADMIN'
    headers=['Thời gian','Nghiệp vụ','Mã SP','Thay đổi','Vị trí','Mã phiếu']
    if admin:headers.append('Người thực hiện')
    rows=[[stamp(x['created_at']),names.get(x['action'],x['action']),x['sku'],str(x['delta']) if x['action']=='TRANSFER' else f"{x['delta']:+}" ,x['location'],x['reference']]
          +([x['actor']] if admin else []) for x in records]
    t=table(headers,rows)
    for i,record in enumerate(records):
        tint={'IN':GREEN,'OUT':ORANGE,'TRANSFER':BLUE}.get(record['action'],SLATE)
        for col in (1,3):t.item(i,col).setForeground(QColor(tint))
    for col,width in [(1,120),(2,110),(3,90)]:
        t.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeMode.Fixed)
        t.setColumnWidth(col,width)
    t.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeMode.Stretch)
    t.setColumnWidth(0,158)
    t.horizontalHeader().setMinimumSectionSize(100)
    t.setColumnWidth(5,190)
    if admin:t.setColumnWidth(6,124)
    facets=[('Nghiệp vụ',[r[1] for r in rows])]
    if admin:facets.append(('Người thực hiện',[r[-1] for r in rows]))
    photos=Photos(t,w.api)
    filters(w,t,rows,facets,'Ngày, mã hàng, ô hoặc phiếu…',load_visible=lambda visible:photos.table(t,2,records,visible))
    t.setColumnWidth(2,118)
    t.setWordWrap(True)
    t.verticalHeader().setMinimumSectionSize(44)
    t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    def trace(i,j):
        dlg=QMessageBox(w)
        dlg.setWindowTitle('Giao dịch kho')
        dlg.setTextFormat(Qt.TextFormat.PlainText)
        dlg.setText('\n'.join(f'{h}   {v}' for h,v in zip(headers,rows[i])))
        history=dlg.addButton('Lịch sử sản phẩm',QMessageBox.ButtonRole.ActionRole)
        dlg.addButton(QMessageBox.StandardButton.Close)
        dlg.exec()
        if dlg.clickedButton()==history:
            w.open_assistant()
            w.assistant.ask('Lịch sử '+rows[i][2])
    t.cellDoubleClicked.connect(trace)
    w.body_layout.addWidget(t)
    if admin:
        logs=w.api.request('/api/audit')
        w.body_layout.addWidget(label('Thao tác hệ thống',NAVY,16))
        events=[[stamp(x['created_at']),x['username'],x['action'].replace('_',' '),x['detail']] for x in logs]
        audit=table(['Thời gian','Tài khoản','Hành động','Chi tiết'],events)
        audit.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch)
        filters(w,audit,events,placeholder='Tìm tài khoản, hành động hoặc chi tiết…')
        w.body_layout.addWidget(audit)


def qr(w,route):
    w.heading('Thiết kế tem QR','Chọn nhiều dòng bằng Ctrl hoặc Shift. Tệp PNG chứa mã đang xem.')
    split=QSplitter()
    left,a=w.surface('Nội dung tem')
    right,b=w.surface('Xem trước')
    kind=QComboBox()
    kind.addItems(['Sản phẩm','Kiện hàng'])
    if route:kind.setCurrentIndex(int(route[0]=='package'))
    search=QLineEdit()
    search.setPlaceholderText('Tìm tên hoặc mã…')
    choices=QListWidget()
    choices.setStyleSheet('QListWidget{background:white;border:1px solid #cedbea;border-radius:9px;}'
                          'QListWidget::item{padding:7px;} QListWidget::item:selected{background:#d8eafe;color:#142b47;}')
    choices.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    choices.setMinimumHeight(150)
    size=QComboBox()
    size.addItems(['6 tem / A4','12 tem / A4'])
    copies=QSpinBox()
    copies.setRange(1,200)
    copies.setSuffix(' bản / mã')
    for widget in (kind,search,choices,size,copies):a.addWidget(widget)
    opts={}
    for k,title in [('brand','KhoQR'),('show_code','Mã'),('show_name','Tên'),('location','Vị trí khi in')]:
        opts[k]=QCheckBox(title)
        opts[k].setChecked(k!='location')
    flags=QGridLayout()
    for i,c in enumerate(opts.values()):flags.addWidget(c,i//2,i%2)
    a.addLayout(flags)
    for panel in (left,right):split.addWidget(panel)
    w.body_layout.addWidget(split)
    brand=label('KhoQR',NAVY,20,800)
    img=QLabel()
    caption=label('',NAVY,14)
    caption.setWordWrap(True)
    for widget in (brand,img,caption):
        widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b.addWidget(widget)
    stocks=w.api.request('/api/stocks')
    data={}
    def show():
        item=choices.currentItem()
        w.selected_sku=None
        data.clear()
        img.clear()
        caption.clear()
        brand.setVisible(opts['brand'].isChecked())
        if not item or item.isHidden():return
        ident,code,name=item.data(Qt.ItemDataRole.UserRole)
        pkg=kind.currentIndex()
        if not pkg:w.selected_sku=code
        raw=w.api.request(f"/api/qrs/{'package' if pkg else 'product'}/{ident}.png",raw=True)
        data['png']=raw
        pic=QPixmap()
        pic.loadFromData(raw)
        img.setPixmap(pic.scaled(184 if size.currentIndex() else 244,184 if size.currentIndex() else 244))
        parts=[]
        if opts['show_code'].isChecked():parts.append(code)
        if opts['show_name'].isChecked():parts.append(name)
        if opts['location'].isChecked():
            places=set(x['location'] for x in stocks if x['quantity'] and x['package_id' if pkg else 'product_id']==ident)
            if places:parts.append(next(iter(places)) if len(places)==1 else f'{len(places)} vị trí')
        caption.setText('\n'.join(parts))
    def reload():
        choices.clear()
        search.clear()
        pkg=kind.currentIndex()
        rows=w.api.request('/api/packages' if pkg else '/api/products')
        idx=0
        for i,x in enumerate(rows):
            code=x['code'] if pkg else x['sku']
            name=x['product_name'] if pkg else x['name']
            item=QListWidgetItem(code+'   ·   '+name)
            item.setData(Qt.ItemDataRole.UserRole,(x['id'],code,name))
            choices.addItem(item)
            if route and route[1]==x['id']:idx=i
        if rows:choices.setCurrentRow(idx)
    def filter_items(text):
        choices.clearSelection()
        idx=-1
        for i in range(choices.count()):
            hidden=fold(text) not in fold(choices.item(i).text())
            choices.item(i).setHidden(hidden)
            if not hidden and idx<0:idx=i
        choices.setCurrentRow(idx)
        show()
    def export(pdf):
        ids=[x.data(Qt.ItemDataRole.UserRole)[0] for x in choices.selectedItems() if not x.isHidden()]*copies.value()
        if not ids or not data:raise ApiError('Chọn ít nhất một mã.')
        if pdf and len(ids)>200:raise ApiError('Tối đa 200 tem mỗi lần.')
        ext='pdf' if pdf else 'png'
        path,_=QFileDialog.getSaveFileName(w,'Lưu tem','KhoQR.'+ext,ext.upper()+' (*.'+ext+')')
        if not path:return
        body={k:v.isChecked() for k,v in opts.items()}
        body['package_ids' if kind.currentIndex() else 'product_ids']=ids
        body['compact']=bool(size.currentIndex())
        raw=w.api.request('/api/qrs/labels.pdf','POST',body,raw=True) if pdf else data['png']
        Path(path).write_bytes(raw)
        QMessageBox.information(w,'KhoQR','Đã lưu tem.')
    for cb in opts.values():cb.toggled.connect(lambda:w.call(show))
    search.textChanged.connect(filter_items)
    choices.currentRowChanged.connect(lambda:w.call(show))
    kind.currentIndexChanged.connect(lambda:w.call(reload))
    size.currentIndexChanged.connect(lambda:w.call(show))
    reload()
    w.actionbar(('▤ Xuất PDF A4',lambda:w.call(lambda:export(True))),('↓ Tải QR PNG',lambda:w.call(lambda:export(False))))

