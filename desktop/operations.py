"""Stock forms keep drafts within the signed-in window."""
from collections import Counter
from urllib.parse import unquote
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QLineEdit,QHBoxLayout,QLabel,QComboBox,QSpinBox,
    QTableWidgetItem,QHeaderView,QMessageBox)
from desktop.theme import button,icon
from PySide6.QtWidgets import QWidget,QBoxLayout,QSizePolicy
from desktop.dashboard import label, GREEN, BLUE, NAVY, SLATE, ORANGE
from desktop.motion import confirmation, flash_row, animate
from desktop.api_client import ApiError
from desktop.photos import Photos,ZoomPhoto
from desktop.map import RackView
from PySide6.QtWidgets import QScrollArea,QVBoxLayout,QPushButton


class ItemPicker(QComboBox):
    # Keep full bin and package descriptions in the popup.
    def paintEvent(self,event):
        from PySide6.QtWidgets import QStylePainter,QStyleOptionComboBox,QStyle
        item=self.currentData()
        if not item:return super().paintEvent(event)
        painter=QStylePainter(self)
        option=QStyleOptionComboBox()
        self.initStyleOption(option)
        text=item['sku']+' · '+item['name']
        option.currentText=self.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,max(1,self.width()-55))
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox,option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel,option)
        painter.end()


class DraftColumns(QWidget):
    def __init__(self):
        super().__init__()
        self.box=QBoxLayout(QBoxLayout.Direction.TopToBottom,self)
        self.box.setSpacing(14)
        self.box.setContentsMargins(0,0,0,0)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        wide=event.size().width()>=1040
        self.box.setDirection(QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom)


def product_picker(w,layout,source):
    row=QHBoxLayout()
    preview=ZoomPhoto(w.api)
    preview.photos=Photos(preview,w.api)
    def refresh(*args):
        selected=source.currentData() or {}
        url=selected.get('image_url')
        preview.choose(url)
        preview.photos.bind(preview,url,74)
    source.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    source.setMinimumContentsLength(12)
    source.currentTextChanged.connect(source.setToolTip)
    source.setToolTip(source.currentText())
    row.addWidget(preview)
    row.addWidget(source,1)
    layout.addLayout(row)
    detail=QLabel()
    detail.setWordWrap(True)
    detail.setTextFormat(Qt.TextFormat.PlainText)
    detail.setStyleSheet('color:#385574;font-size:13px;')
    layout.addWidget(detail)
    def show_selection():
        s=source.currentData() or {}
        detail.setText('  ·  '.join(x for x in [s.get('package_code') or 'Hàng rời',s.get('location')] if x))
        detail.setVisible(bool(s))
    source.currentIndexChanged.connect(show_selection)
    show_selection()
    source.currentIndexChanged.connect(refresh)
    refresh()
    return detail


def source_picker(w):
    stocks=w.api.request('/api/stocks')
    source=ItemPicker()
    source.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    source.setMinimumContentsLength(12)
    search=QLineEdit()
    search.setPlaceholderText('Quét QR hoặc tìm mã, tên, vị trí')
    def filter_items(text):
        term=unquote(text.strip()).split('/')[-1].casefold()
        source.clear()
        for s in stocks:
            key=s['package_code'] or 'Hàng rời'
            title=f"{s['sku']} · {s['name']} · {key} · {s['location']}"
            match=(term==('khoqr:k:'+key.casefold()) or term==('khoqr:p:'+s['sku'].casefold())
                   or term in title.casefold())
            if s['quantity'] and match:
                source.addItem(title,s)
        source.setPlaceholderText('Không có hàng phù hợp')
        if source.count():source.setCurrentIndex(0)
    search.textChanged.connect(filter_items)
    filter_items('')
    return stocks,search,source


class TransferPreview(RackView):
    def __init__(self,locations,stock,destination):
        super().__init__(locations,stock)
        self.selector=destination
        self.preview_ids=(None,None)
        self.reveal=1.
        self.area=QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setMinimumSize(320,320)
        self.area.setWidget(self)
        self.setAccessibleName('Chọn ô nhận hàng trên sơ đồ 3D')
        self.labels_by_id={loc['id']:loc['label'] for loc in locations}
        self.setMouseTracking(True)

    def mouseMoveEvent(self,event):
        if self.anchor is None:
            key=self.scene.pick(event.position())
            self.setToolTip(self.labels_by_id.get(key,'Kéo để di chuyển · Cuộn để thu phóng'))
        super().mouseMoveEvent(event)

    def details(self):
        # The form is the single owner of the destination selection.
        self.update()

    def show_plan(self,source,destination):
        if source==destination:destination=None
        if self.preview_ids==(source,destination):return
        self.preview_ids=(source,destination)
        self.scene.reset()
        def frame(t):
            self.reveal=t
            self.update()
        animate(self,'_plan',520,frame)


def transfer(w):
    w.heading('Điều chuyển kho','Chọn ô nhận trên sơ đồ hoặc trong danh sách. Chỉ khi xác nhận, tồn kho mới thay đổi.')
    stocks,search,source=source_picker(w)
    card,layout=w.surface('Hàng cần chuyển')
    search.addAction(icon('scan','#32609a'),QLineEdit.ActionPosition.LeadingPosition)
    search.setClearButtonEnabled(True)
    layout.addWidget(search)
    detail=product_picker(w,layout,source)
    layout.setSpacing(6)
    locations=w.api.request('/api/locations')
    dest=w.combo(locations,key='label')
    dest.setItemText(0,'Chọn ô nhận hàng')
    dest.setAccessibleName('Vị trí đến')
    origin=label('',NAVY,14)
    origin.setWordWrap(True)
    before=label('',BLUE,14)
    after=label('',GREEN,14)
    for title,field,amount,tone,bg in [('01    Vị trí đi',origin,before,'#174f93','#eaf3ff'),
                                      ('02    Vị trí đến',dest,after,'#06695a','#e5f7f0')]:
        layout.addWidget(label(title,tone,14,700))
        layout.addWidget(field)
        amount.setStyleSheet(f'font-size:14px;font-weight:700;color:{tone};background:{bg};padding:8px;border-radius:8px;')
        amount.setWordWrap(True)
        layout.addWidget(amount)
    preview=TransferPreview(locations,stocks,dest)
    panel=QVBoxLayout()
    panel.setSpacing(8)
    panel.addWidget(preview.area,1)
    toolbar=QHBoxLayout()
    legend=QLabel('Xanh dương · Ô đi     /     Vàng · Ô nhận dự kiến')
    legend.setWordWrap(True)
    legend.setStyleSheet('color:#294967;font-size:13px;font-weight:600')
    toolbar.addWidget(legend,1)
    reset=QPushButton('Toàn cảnh')
    reset.setObjectName('prompt')
    reset.clicked.connect(preview.scene.reset)
    toolbar.addWidget(reset)
    panel.addLayout(toolbar)
    split=QWidget()
    row=QHBoxLayout(split)
    row.setContentsMargins(0,0,0,0)
    row.setSpacing(14)
    card.setMinimumWidth(355)
    card.setMaximumWidth(460)
    row.addWidget(card,2)
    row.addLayout(panel,3)
    w.body_layout.addWidget(split,1)
    actions=QHBoxLayout()
    qty=QSpinBox()
    qty.setRange(1,1000000)
    qty.setMinimumWidth(110)
    hint=label('',SLATE)
    hint.setWordWrap(True)
    send=button('  Xác nhận điều chuyển','transfer')
    for field in (QLabel('Số lượng'),qty,hint,send):
        actions.addWidget(field,1 if field is hint else 0)
    w.body_layout.addLayout(actions)
    def update():
        s=source.currentData()
        send.setEnabled(False)
        preview.show_plan(s['location_id'] if s else None,dest.currentData() if s else None)
        before.clear()
        after.setText('Chưa chọn ô nhận')
        if not s:
            origin.setText('Chưa chọn hàng')
            hint.setText('Hãy chọn một dòng tồn kho.')
            return
        detail.hide()
        origin.setText(s['location']+'  ·  '+(s['package_code'] or 'Hàng rời'))
        n=qty.value()
        before.setText(f"Từ {s['quantity']} còn {s['quantity']-n} {s['unit']}")
        if dest.currentData() in (None,s['location_id']):
            hint.setText('Chọn ô đích khác ô nguồn.')
            return
        target=sum(x['quantity'] for x in stocks if x['product_id']==s['product_id']
                   and x['location_id']==dest.currentData() and x['package_id']==s['package_id'])
        after.setText(f"Từ {target} lên {target+n} {s['unit']}")
        hint.setText('Chuyển nguyên kiện' if s['package_id'] else 'Hàng rời')
        send.setEnabled(0<n<=s['quantity'])
    def pick():
        dest.setCurrentIndex(0)
        s=source.currentData()
        qty.setMaximum(s['quantity'] if s else 1)
        qty.setEnabled(bool(s and not s['package_id']))
        qty.setValue(s['quantity'] if s and s['package_id'] else 1)
        update()
    def commit():
        if not send.isEnabled():return
        s=source.currentData()
        item=dict(product_id=s['product_id'],package_id=s['package_id'],quantity=qty.value(),
                  from_location_id=s['location_id'],to_location_id=dest.currentData())
        result=w.api.request('/api/transfers','POST',{'request_id':submission(w,item),'note':'Điều chuyển từ Desktop','items':[item]})
        w.pending_submit=None
        w.show_page('map',route=(item['from_location_id'],item['to_location_id']))
        confirmation(w,'Đã điều chuyển · '+result['code'])
    source.currentIndexChanged.connect(pick)
    qty.valueChanged.connect(update)
    dest.currentIndexChanged.connect(update)
    send.clicked.connect(lambda:w.call(commit))
    pick()


def receipt(w,kind,table,stamp):
    incoming=kind=='IN'
    w.heading('Nhập kho' if incoming else 'Xuất kho','Phiếu nháp được giữ trong phiên đăng nhập này.')
    if not hasattr(w,'drafts'):
        w.drafts={}
    draft=w.drafts.setdefault(kind,dict(lines=[],note=''))
    lines=draft['lines']
    steps=QHBoxLayout()
    stages=[]
    for text in ('01   Chọn hàng','02   Kiểm tra phiếu','03   Xác nhận'):
        stage=QLabel(text)
        stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        steps.addWidget(stage,1)
        stages.append(stage)
    w.body_layout.addLayout(steps)
    columns=DraftColumns()
    w.body_layout.addWidget(columns)
    card,layout=w.surface('Hàng vào kho' if incoming else 'Hàng xuất kho')
    if incoming:
        stocks=w.api.request('/api/stocks')
        search=QLineEdit()
        search.setPlaceholderText('Quét mã QR, nhập mã hàng hoặc tìm theo tên')
        source=ItemPicker()
        loc=w.location_combo()
        products=w.api.request('/api/products?active_only=true')
        packages=w.api.request('/api/packages')
        def fill(text):
            term=unquote(text.strip()).split('/')[-1].casefold()
            source.clear()
            for p in products:
                for pkg in [None]+[k for k in packages if k['product_id']==p['id']]:
                    key=pkg['code'] if pkg else 'Hàng rời'
                    title=f"{p['sku']} · {p['name']} · {key}"
                    qr='KHOQR:K:'+key if pkg else 'KHOQR:P:'+p['sku']
                    if term in title.casefold() or term==qr.casefold():
                        source.addItem(title,dict(image_url=p.get('image_url'),product_id=p['id'],sku=p['sku'],name=p['name'],unit=p['unit'],
                            package_id=pkg['id'] if pkg else None,package_code=key))
        search.textChanged.connect(fill)
        fill('')
    else:
        stocks,search,source=source_picker(w)
    search.addAction(icon('scan','#32609a'),QLineEdit.ActionPosition.LeadingPosition)
    search.setClearButtonEnabled(True)
    layout.addWidget(search)
    product_picker(w,layout,source)
    if incoming:
        loc.setItemText(0,'Chọn ô nhập hàng')
        layout.addWidget(loc)
    qty=QSpinBox()
    qty.setRange(1,1000000)
    qty.setMinimumWidth(110)
    tip=label('',GREEN if incoming else ORANGE)
    tip.setWordWrap(True)
    add=button('  Thêm dòng','add',True)
    bar=QHBoxLayout()
    tip.setStyleSheet('color:'+ (GREEN if incoming else ORANGE)+';font-weight:700;')
    layout.addWidget(tip)
    bar.addWidget(QLabel('Số lượng'))
    bar.addWidget(qty)
    bar.addStretch()
    bar.addWidget(add)
    layout.addLayout(bar)
    card.setStyleSheet('QFrame#surface{border-top:4px solid '+('#07836b' if incoming else '#d86c14')+';}')
    columns.box.addWidget(card,4)
    card,layout=w.surface('Chi tiết phiếu')
    grid=table(['Sản phẩm','Ô kho','Kiện','Số lượng','Tồn sau'],[])
    grid.photos=Photos(grid,w.api)
    grid.setMinimumHeight(135)
    grid.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
    grid.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Fixed)
    grid.horizontalHeader().setMinimumSectionSize(85)
    grid.setWordWrap(True)
    grid.verticalHeader().setMinimumSectionSize(54)
    grid.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    grid.horizontalHeader().sectionResized.connect(lambda *_:grid.resizeRowsToContents())
    for col,width in [(2,92),(3,100),(4,86)]:
        grid.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeMode.Fixed)
        grid.setColumnWidth(col,width)
    grid.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Expanding)
    grid.setVerticalScrollMode(grid.ScrollMode.ScrollPerPixel)
    empty=QLabel('Chọn hàng và nhấn “Thêm dòng” để xem tồn sau giao dịch.')
    empty.setWordWrap(True)
    empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
    empty.setStyleSheet('color:#476282;background:#f0f6fc;border:1px dashed #abc4df;border-radius:12px;padding:14px;')
    empty.setMinimumHeight(78)
    layout.addWidget(empty,1)
    layout.addWidget(grid,1)
    note=QLineEdit(draft['note'])
    note.setPlaceholderText('Ghi chú phiếu')
    note.textChanged.connect(lambda text:draft.update(note=text))
    layout.addWidget(note)
    remove=button('  Bỏ dòng','minus',True)
    send=button('  Xác nhận '+('nhập' if incoming else 'xuất'),'in' if incoming else 'out')
    total=label('',NAVY)
    total.setWordWrap(True)
    bar=QHBoxLayout()
    bar.addWidget(remove)
    bar.addWidget(total,1)
    bar.addWidget(send)
    layout.addLayout(bar)
    columns.box.addWidget(card,6)
    def key(s):
        return s['product_id'],s['package_id'],s['location_id']
    available=Counter({key(x):x['quantity'] for x in stocks})
    def selected():
        s=source.currentData()
        if not s:return None
        if incoming:
            if not loc.currentData():return None
            s=dict(s,location_id=loc.currentData(),location=loc.currentText())
        return s
    def check():
        s=selected()
        add.setEnabled(False)
        if not s:
            tip.setText('Chọn sản phẩm và vị trí.')
            return
        if incoming and s['package_id'] and any(x['package_id']==s['package_id'] and
                x['quantity'] and x['location_id']!=s['location_id'] for x in stocks+lines):
            tip.setText('Kiện đã có hàng tại ô khác.')
            return
        left=balance[key(s)]
        after=left+qty.value()*(1 if incoming else -1)
        tip.setText(f"Tồn dự kiến {left}  ·  Nếu thêm dòng này {after} {s['unit']}" if after>=0 else f"Có thể thêm tối đa {left} {s['unit']}")
        add.setEnabled(after>=0)
    def recalc():
        balance.clear()
        balance.update(available)
        sums=Counter()
        for i,s in enumerate(lines):
            balance[key(s)]+=s['quantity']*(1 if incoming else -1)
            sums[s['unit']]+=s['quantity']
            grid.setItem(i,4,QTableWidgetItem(str(balance[key(s)])))
        valid=all(v>=0 for v in balance.values())
        total.setText(('  ·  '.join(f'{n:,} {u}' for u,n in sums.items()) or 'Chưa có dòng hàng') if valid else 'Số lượng vượt tồn kho')
        send.setEnabled(bool(lines) and valid)
        for i,stage in enumerate(stages):
            active=0 if not lines else 2 if valid else 1
            bg,fg=('#1b3b61','#ffffff') if i==active else ('#d2efe7','#076651') if i<active else ('#dee8f3','#435a75')
            stage.setStyleSheet(f'background:{bg};color:{fg};padding:10px;border-radius:10px;font-weight:700;')
        stages[1].setText(f'02   Kiểm tra · {len(lines)} dòng' if lines else '02   Kiểm tra phiếu')
        remove.setEnabled(bool(lines))
        check()
    balance=Counter()
    def draw():
        grid.setVisible(bool(lines))
        empty.setVisible(not lines)
        grid.setRowCount(0)
        grid.setRowCount(len(lines))
        for i,s in enumerate(lines):
            for j,v in enumerate([s['sku']+' · '+s['name'],s['location'],s['package_code'] or 'Hàng rời']):
                cell=QTableWidgetItem(v)
                cell.setToolTip(v)
                grid.setItem(i,j,cell)
            field=QSpinBox()
            field.setRange(1,1000000)
            field.setValue(s['quantity'])
            field.valueChanged.connect(lambda n,x=s:(x.update(quantity=n),recalc()))
            grid.setCellWidget(i,3,field)
            grid.setRowHeight(i,52)
        grid.photos.table(grid,0,lines)
        recalc()
    def append():
        s=selected()
        if s and add.isEnabled():
            lines.append(dict(s,quantity=qty.value()))
            qty.setValue(1)
            draw()
            grid.selectRow(len(lines)-1)
            target=stages[1]
            animate(target,'_added',260,lambda t:target.setContentsMargins(round(12*(1-t)),0,0,0))
            search.setFocus()
            search.selectAll()
    def drop():
        if grid.currentRow()<0:raise ApiError('Chọn một dòng hàng để bỏ.')
        lines.pop(grid.currentRow())
        draw()
    def commit():
        items=[{k:x[k] for k in ('product_id','package_id','location_id','quantity')} for x in lines]
        out=w.api.request('/api/receipts/'+kind,'POST',dict(items=items,note=note.text(),request_id=submission(w,(kind,items,note.text()))))
        w.pending_submit=None
        w.drafts.pop(kind)
        w.saved_receipt=out['code']
        w.show_page(kind.lower())
        confirmation(w,'Đã lưu phiếu '+out['code'])
    if incoming:loc.currentIndexChanged.connect(check)
    qty.valueChanged.connect(check)
    source.currentIndexChanged.connect(check)
    add.clicked.connect(append)
    remove.clicked.connect(lambda:w.call(drop))
    send.clicked.connect(lambda:w.call(commit))
    draw()
    rows=w.api.request('/api/receipts?kind='+kind)[:30]
    recent=table(['Mã phiếu','Ngày','Số dòng','Ghi chú'],
                 [[r['code'],stamp(r['created_at']),len(r['items']),r['note']] for r in rows])
    recent.setMinimumHeight(165)
    recent.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Fixed)
    recent.setColumnWidth(2,95)
    recent.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch)
    for i in range(len(rows)):
        recent.item(i,0).setIcon(icon('in' if incoming else 'out',GREEN if incoming else ORANGE))
    w.body_layout.addWidget(label('Phiếu gần đây',NAVY,16))
    w.body_layout.addWidget(recent)
    for i,r in enumerate(rows):
        if r['code']==getattr(w,'saved_receipt',None):
            flash_row(recent,i)
            w.saved_receipt=None



def submission(w,body):
    import uuid
    data=repr(body)
    if not getattr(w,'pending_submit',None) or w.pending_submit[0]!=data:
        w.pending_submit=(data,uuid.uuid4().hex)
    return w.pending_submit[1]
