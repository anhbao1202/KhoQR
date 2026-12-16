"""Interactive schematic. Geometry represents grouping, not physical distances."""
from collections import defaultdict
from math import sin,pi
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer
from PySide6.QtGui import QColor,QPainter,QPolygonF,QPen
from PySide6.QtWidgets import QWidget,QLabel,QLineEdit,QComboBox,QScrollArea,QHBoxLayout,QPushButton
from desktop.motion import animate
from desktop.scene import Scene
from desktop.photos import Photos, ZoomPhoto
from PySide6.QtWidgets import QVBoxLayout,QFrame
from desktop.theme import icon


class ItemCard(QFrame):
    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Reserve all wrapped lines before the scroll area distributes space.
        height=self.layout().heightForWidth(event.size().width())
        if height>0:self.setMinimumHeight(height)


class RackView(QWidget):
    def __init__(self,locations,stock):
        super().__init__()
        self.racks=defaultdict(list)
        self.stock=defaultdict(list)
        for loc in locations:
            self.racks[loc['zone'],loc['shelf']].append(loc)
        for item in stock:
            self.stock[item['location_id']].append(item)
        self.activity={}
        self.heat=False
        self.peak=0
        self.shown_bin=-1
        self.cells={}
        self.zoom=1.0
        self.spatial=True
        self.zone=''
        self.anchor=None
        self.checks={}
        self.capacity={}
        self.selected=None
        self.matches=set()
        self.route=None
        self.progress=1.
        self.box=icon('packages','#254967').pixmap(23,23)
        self.scene=Scene(self)
        self.parcel=icon("brand").pixmap(36,36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
    def wheelEvent(self,event):
        if self.spatial and event.angleDelta().y():
            self.scene.zoom(1.16**(event.angleDelta().y()/120),event.position())
            event.accept()
        else:super().wheelEvent(event)

    def scale_map(self,change=0):
        if self.spatial:
            self.zoom=1.
            self.scene.layout()
            self.setMinimumSize(320,300)
            if change:self.scene.zoom(1+change)
            self.update()
            return
        self.zoom=max(.75,min(2.,self.zoom+change))
        self.cells.clear()
        rows=sum((len(group)+3)//4 for (z,_),group in self.racks.items() if not self.zone or self.zone==z)
        self.setMinimumSize(round(710*self.zoom),round((rows*84+18)*self.zoom))
        self.update()

    def mousePressEvent(self,event):
        self.anchor=event.globalPosition()
        if self.spatial:
            self.scene.cancel()
            self.start_pan=self.scene.pan
        self.pan=(self.area.horizontalScrollBar().value(),self.area.verticalScrollBar().value())
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self,event):
        if self.anchor is None:return
        d=event.globalPosition()-self.anchor
        if self.spatial:
            self.scene.pan=self.start_pan+d
            self.update()
            return
        self.area.horizontalScrollBar().setValue(self.pan[0]-round(d.x()))
        self.area.verticalScrollBar().setValue(self.pan[1]-round(d.y()))

    def mouseReleaseEvent(self,event):
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        anchor,self.anchor=self.anchor,None
        if anchor is None or (event.globalPosition()-anchor).manhattanLength()>5:return
        if self.spatial:
            key=self.scene.pick(event.position())
            if key is not None:
                self.route=None
                self.selector.setCurrentIndex(self.selector.findData(key))
                self.details()
            return
        for key,rect in self.cells.items():
            if rect.contains(event.position()/self.zoom):
                self.selector.setCurrentIndex(self.selector.findData(key))
                return

    def highlight(self,term):
        term=term.strip().casefold()
        self.zones.setCurrentIndex(0)
        self.matches={k for k,rows in self.stock.items() if term and any(
            term in ' '.join((x['sku'],x['name'],x['package_code'] or '')).casefold() for x in rows)}
        exact={k for k in self.matches if any(term in (r['sku'].casefold(),(r['package_code'] or '').casefold()) for r in self.stock[k])}
        if exact:self.matches=exact
        self.route=None
        self.scene.reset()
        if getattr(self,"_travel",None):self._travel.stop()
        self.selector.setCurrentIndex(next((i for i in range(1,self.selector.count())
                                            if self.selector.itemData(i) in self.matches),0))
        self.details()
        self.update()

    def show_items(self):
        rows=self.stock.get(self.selected,[])
        self.trace.setEnabled(bool(rows))
        self.bin_title.setText(self.selector.currentText() if self.selected is not None else 'Chi tiết vị trí')
        state=(self.selected,self.spatial,self.heat)
        if self.shown_bin==state:return
        self.shown_bin=state
        while self.cards.count():
            old=self.cards.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.listing.verticalScrollBar().setValue(0)
        if not rows:
            guide=ItemCard()
            legend=QVBoxLayout(guide)
            legend.setContentsMargins(1,4,1,4)
            legend.setSpacing(10)
            entries=[('Có hàng','#13947c'),('Ô trống','#91a5bc'),('Đang chọn','#efa028'),
                     ('Đang kiểm kê','#c19215'),('Chênh lệch','#d34a37')]
            if self.heat:entries=[('Nhiều giao dịch','#ef9541'),('Chưa phát sinh','#91a5bc')]
            for title,color in entries:
                row=QHBoxLayout()
                dot=QLabel()
                dot.setFixedSize(12,12)
                dot.setStyleSheet(f'background:{color};border-radius:4px;')
                row.addWidget(dot)
                row.addWidget(QLabel(title),1)
                legend.addLayout(row)
            hint=QLabel('Kéo để di chuyển. Cuộn để thu phóng bản đồ 3D.' if self.spatial else 'Kéo để di chuyển bản đồ.')
            hint.setWordWrap(True)
            hint.setStyleSheet('color:#52677f;font-size:13px;')
            legend.addWidget(hint)
            self.cards.addWidget(guide)
        for item in rows:
            card=ItemCard()
            card.setObjectName('binItem')
            line=QHBoxLayout(card)
            line.setContentsMargins(8,10,8,10)
            line.setSpacing(10)
            photo=ZoomPhoto(self.host.api)
            line.addWidget(photo)
            url=item.get('image_url')
            photo.choose(url)
            photo.setAccessibleName('Ảnh '+item['name'])
            self.photos.bind(photo,url,76)
            if not url or photo.pixmap().isNull():
                photo.setPixmap(self.box)
                photo.show()
            fields=QVBoxLayout()
            fields.setSpacing(4)
            line.addLayout(fields,1)
            for value,style in [(item['sku'],'color:#305d8d;font-size:12px;font-weight:700'),
                                (item['name'],'color:#152f4e;font-weight:700'),
                                (f"{item['quantity']} {item['unit']}",'color:#007460;font-weight:700'),
                                (item['package_code'] or 'Hàng rời','color:#53657b;font-size:12px')]:
                label=QLabel(value)
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                label.setStyleSheet(style)
                fields.addWidget(label)
            self.cards.addWidget(card)

    def details(self):
        self.selected=self.selector.currentData()
        text=[]
        if self.heat:
            text.append('Dòng nhập / xuất trong 30 ngày theo quyền xem · Cam đậm hơn khi có nhiều giao dịch hơn')
            if not self.peak:text.append('Chưa ghi nhận lượt nào trong kỳ.')
            if self.selected is not None:
                text.append(f'Ô đang chọn · {self.activity.get(self.selected,0)} lượt')
        if self.search.text() and not hasattr(self,'location_summary'):
            text.append(f'{len(self.matches)} vị trí khớp')
        if self.selected is not None:
            rows=self.stock[self.selected]
            rule=self.capacity.get(self.selected)
            if rule:text.append(f"{rule['sku']} · {rule['used']}/{rule['limit']} {rule['unit']} · {100*rule['used']/max(1,rule['limit']):.0f}%")
            if rows:text.append(f"{len({r['sku'] for r in rows})} mã sản phẩm")
            if not rows:text.append('Ô trống')
            if hasattr(self,'host'):
                self.host.selected_sku=rows[0]['sku'] if len({x['sku'] for x in rows})==1 else None
        elif hasattr(self,'host'):
            self.host.selected_sku=None
        self.show_items()
        if self.selected is not None:
            QTimer.singleShot(50,self,self.focus_cell)
        if hasattr(self,'next_hit'):self.next_hit.setVisible(len(self.matches)>1)
        if hasattr(self,'replay'):self.replay.setVisible(bool(self.route))
        if self.route:text.insert(0,'Đường chuyển minh họa giữa hai ô đã ghi nhận')
        if not text and hasattr(self,'location_summary'):text.append(self.location_summary)
        if not text:text.append('Chọn một ô để xem ảnh, số lượng và mã kiện.')
        self.info.setText('\n'.join(text) or 'Kéo để di chuyển · Xanh ngọc có hàng · Xám trống · Xanh dương đang chọn · Vàng kiểm kê · Đỏ lệch · Cam điều chuyển')
        self.update()

    def focus_cell(self):
        if self.spatial:
            if not self.route:self.scene.focus(self.selected)
            return
        if self.selected in self.cells:
            point=(self.cells[self.selected].center()*self.zoom).toPoint()
            self.area.ensureVisible(point.x(),point.y(),80,70)

    def travel(self,source,dest):
        self.scene.reset()
        if not all(k in self.scene.coords for k in (source,dest)):
            self.info.setText('Vị trí điều chuyển đã thay đổi. Hãy tra cứu lại.')
            return
        self.route=(source,dest)
        self.details()
        def draw(t):
            self.progress=t
            self.update()
        animate(self,'_travel',2100,draw)

    def fill_color(self,key,default):
        rule=self.capacity.get(key)
        if not rule:return default
        if rule['used']>=rule['limit']:return '#bb94e8'
        return '#6bbcdc' if rule['used']>=.8*rule['limit'] else default

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.spatial:
            try:self.scene.paint(p)
            finally:p.end()
            return
        p.scale(self.zoom,self.zoom)
        self.cells.clear()
        width=(self.width()/self.zoom-154)/4
        y=12
        for (zone,shelf),bins in self.racks.items():
            if self.zone and zone!=self.zone:continue
            for j in range((len(bins)+3)//4):
                base=y+84*j
                p.fillRect(QRectF(130,base+61,4*width-2,8),QColor('#46617e'))
                p.fillRect(QRectF(130,base+69,4*width-2,3),QColor('#a3b7cb'))
                for post in (127,128+4*width):
                    p.fillRect(QRectF(post,base,5,74),QColor('#2f4965'))
                    p.fillRect(QRectF(post,base+60,5,10),QColor('#ffa735'))
            p.setPen(QColor('#284467'))
            p.drawText(QRectF(4,y,130,60),Qt.AlignmentFlag.AlignVCenter,zone+'\n'+shelf)
            for i,loc in enumerate(bins):
                if i and i%4==0:y+=84
                key=loc['id']
                x=138+(i%4)*width
                w=width-18
                rect=QRectF(x,y+9,w,54)
                self.cells[key]=rect
                selected=key==self.selected
                count=len(self.stock[key])
                color=QColor('#ffb046' if self.route and key in self.route else '#91c8ff' if selected or key in self.matches
                             else self.checks.get(key,self.fill_color(key,'#9fe1d2' if count else '#e0e8f1')))
                hits=self.activity.get(key,0)
                if self.heat and not (self.route and key in self.route):
                    ratio=hits/max(1,self.peak)
                    color=QColor(255,round(232-85*ratio),round(181-115*ratio)) if hits else QColor('#e0e8f1')
                p.fillRect(rect.translated(4,5),QColor(17,39,64,36))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color.lighter(116))
                p.drawPolygon(QPolygonF([rect.topLeft(),rect.topRight(),rect.topRight()+QPointF(9,-9),rect.topLeft()+QPointF(9,-9)]))
                p.setBrush(color.darker(132))
                p.drawPolygon(QPolygonF([rect.topRight(),rect.bottomRight(),rect.bottomRight()+QPointF(9,-9),rect.topRight()+QPointF(9,-9)]))
                p.fillRect(rect,color)
                p.setPen(QPen(QColor('#162e48'),1))
                if selected or key in self.matches:
                    p.setPen(QPen(QColor('#1459a1'),3 if selected else 2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(rect,4,4)
                    p.setPen(QPen(QColor('#162e48'),1))
                detail=f'{hits} lượt' if self.heat else f'{count} dòng hàng' if count else 'Trống'
                caption=rect
                if count and not self.heat and w>128:
                    p.drawPixmap(int(x+9),int(y+24),self.box)
                    caption=rect.adjusted(26,0,0,0)
                p.drawText(caption,Qt.AlignmentFlag.AlignCenter,loc['bin']+'\n'+detail)
            y+=84
        if self.route and all(k in self.cells for k in self.route):
            a,b=[self.cells[k].center() for k in self.route]
            p.setPen(QPen(QColor('#8f4800'),3,Qt.PenStyle.DashLine))
            p.drawLine(a,b)
            t=self.progress
            pos=a*(1-t)+b*t-QPointF(0,32*sin(pi*t))
            p.drawPixmap(int(pos.x()-18),int(pos.y()-18),self.parcel)
        p.end()


def build_map(window,query='',route=None,management=None):
    # The application header already identifies this page.
    if management:
        locations,stock,tree=management
    else:
        locations=window.api.request('/api/locations')
        stock=window.api.request('/api/stocks')
    view=RackView(locations,stock)
    view.host=window
    view.capacity={r['id']:r['rule'] for r in locations if r.get('rule')}
    view.search=QLineEdit()
    view.search.setPlaceholderText('Tìm mã sản phẩm, tên hàng hoặc mã kiện')
    view.search.setAccessibleName('Tìm hàng trên sơ đồ')
    view.selector=QComboBox()
    view.selector.setAccessibleName('Chọn vị trí')
    view.selector.addItem('Chọn khu / kệ / ô',None)
    for loc in locations:view.selector.addItem(loc['label'],loc['id'])
    view.info=QLabel()
    view.info.setWordWrap(True)
    view.info.setTextFormat(Qt.TextFormat.PlainText)
    area=view.area=QScrollArea()
    area.setWidgetResizable(True)
    area.setMinimumHeight(310)
    area.setWidget(view)
    if window.can_open('count'):
        view.checks={c['location_id']:('#f8a09b' if c['diff'] else '#ffdf86')
                     for c in window.api.request('/api/counts') if c['status']=='OPEN'}
    controls=QHBoxLayout()
    zones=view.zones=QComboBox()
    zones.addItem('Tất cả khu','')
    sites={x['zone']:x.get('site') for x in locations}
    for z in sorted(sites):zones.addItem(f'{sites[z]} · {z}' if sites[z] and sites[z]!='Kho chính' else z,z)
    def choose_zone():
        view.zone=zones.currentData()
        view.route=None
        if getattr(view,"_travel",None):view._travel.stop()
        view.matches.clear()
        view.search.blockSignals(True)
        view.search.clear()
        view.search.blockSignals(False)
        view.selector.setCurrentIndex(0)
        view.scale_map()
        view.details()
    if not management:zones.currentIndexChanged.connect(choose_zone)
    controls.setSpacing(9)
    controls.addWidget(view.search,3)
    view.search.setPlaceholderText('Tìm mã, tên hàng hoặc kiện')
    view.search.setClearButtonEnabled(True)
    controls.addWidget(zones)
    controls.addWidget(view.selector,2)
    view.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    view.selector.setMinimumContentsLength(13)
    if management:
        view.search.setPlaceholderText('Tìm khu, kệ hoặc ô')
        view.search.setAccessibleName('Tìm vị trí')
        state=QComboBox()
        state.setAccessibleName('Tình trạng vị trí')
        state.addItems(['Tất cả vị trí','Có hàng','Trống'])
        controls.addWidget(state)
    elif any(window.can_open(k) for k in ('in','out','reports')):
        layer=QComboBox()
        layer.setAccessibleName('Lớp dữ liệu sơ đồ')
        layer.addItems(['Tồn kho','Tần suất · 30 ngày'])
        def change_layer(index):
            if index:
                try:
                    view.activity={int(k):v for k,v in window.api.request('/api/map/activity').items()}
                except Exception:
                    layer.setCurrentIndex(0)
                    view.info.setText('Không tải được tần suất. Hãy kiểm tra quyền và kết nối.')
                    return
                view.peak=max(view.activity.values(),default=0)
            view.heat=bool(index)
            view.details()
        layer.currentIndexChanged.connect(change_layer)
        controls.addWidget(layer)
    def ask_location():
        items=[x for x in view.stock.get(view.selected,[]) if x['quantity']>0]
        if not items:
            view.info.setText('Hãy chọn ô có hàng để xem hành trình.')
            return
        codes=list(dict.fromkeys(x['package_code'] or x['sku'] for x in items))
        code=codes[0]
        if len(codes)>1:
            from PySide6.QtWidgets import QInputDialog
            code,ok=QInputDialog.getItem(window,'Hành trình','Mã hàng hoặc kiện',codes,0,False)
            if not ok:return
        window.open_assistant()
        window.assistant.ask('Lịch sử '+code)
    trace=QPushButton('Hành trình')
    trace.setObjectName('prompt')
    trace.clicked.connect(ask_location)
    window.body_layout.addLayout(controls)
    view.scale_map()
    view.photos=Photos(view,window.api)
    panel=QFrame()
    panel.setObjectName('binPanel')
    panel.setStyleSheet('QFrame#binPanel{background:white;border:1px solid #d1dfed;border-radius:14px;}'
                        'QFrame#binItem{background:#f2f6fb;border:1px solid #dce6f2;border-radius:10px;}'
                        'QScrollArea{background:transparent;border:none;}')
    panel.setMinimumWidth(245)
    panel.setMaximumWidth(335)
    side=view.side=QVBoxLayout(panel)
    side.setContentsMargins(12,15,12,12)
    side.setSpacing(9)
    view.bin_title=QLabel()
    view.bin_title.setTextFormat(Qt.TextFormat.PlainText)
    view.bin_title.setWordWrap(True)
    view.bin_title.setStyleSheet('font-size:16px;font-weight:700;color:#163659')
    side.addWidget(view.bin_title)
    view.info.setStyleSheet('color:#50647b;font-size:13px')
    side.addWidget(view.info)
    view.listing=QScrollArea()
    view.listing.setWidgetResizable(True)
    view.listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    items=QWidget()
    items.setObjectName('photoList')
    items.setStyleSheet('QWidget#photoList{background:transparent;}')
    view.cards=QVBoxLayout(items)
    view.cards.setContentsMargins(0,0,0,0)
    view.cards.setSpacing(8)
    view.cards.setAlignment(Qt.AlignmentFlag.AlignTop)
    view.listing.setWidget(items)
    side.addWidget(view.listing,1)
    view.trace=trace
    side.addWidget(trace)
    main=QHBoxLayout()
    main.setSpacing(12)
    if management:
        from PySide6.QtWidgets import QStackedWidget
        stack=QStackedWidget()
        stack.addWidget(area)
        stack.addWidget(tree)
        main.addWidget(stack,3)
    else:main.addWidget(area,3)
    main.addWidget(panel,1)
    window.body_layout.addLayout(main,1)
    camera=QHBoxLayout()
    camera.setSpacing(7)
    def control(title,callback):
        button=QPushButton(title)
        button.setObjectName('prompt')
        button.clicked.connect(lambda checked=False:callback())
        camera.addWidget(button)
        return button
    def rotate(delta):
        view.scene.angle=(view.scene.angle+delta)%360
        view.scene.reset()
        if view.selected and not view.route:view.scene.focus(view.selected)
    def toggle():
        view.spatial=not view.spatial
        mode.setText('Xem 2D' if view.spatial else 'Xem 3D')
        for b in (left,right,home):b.setVisible(view.spatial)
        view.scale_map()
        view.details()
    mode=control('Xem 2D',toggle)
    left=control('↶  Xoay trái',lambda:rotate(-30))
    right=control('Xoay phải  ↷',lambda:rotate(30))
    home=control('Toàn cảnh',view.scene.reset)
    def advance():
        keys=[key for key in view.scene.coords if key in view.matches]
        if not keys:return
        current=keys.index(view.selected) if view.selected in keys else -1
        view.selector.setCurrentIndex(view.selector.findData(keys[(current+1)%len(keys)]))
    view.next_hit=control('Ô tiếp theo',advance)
    camera.addStretch()
    for title,step in [('−',-.15),('+',.15)]:
        button=control(title,lambda s=step:view.scale_map(s))
        hint='Thu nhỏ' if step<0 else 'Phóng to'
        button.setToolTip(hint)
        button.setAccessibleName(hint)
        button.setFixedWidth(42)
    replay=control('Phát lại',lambda:view.travel(*view.route) if view.route else None)
    replay.hide()
    view.replay=replay
    window.body_layout.addLayout(camera)

    def select_location():
        key=view.selector.currentData()
        view.route=None
        if view.zone and key and not any(x['id']==key and x['zone']==view.zone for x in locations):
            view.zones.setCurrentIndex(0)
            view.selector.setCurrentIndex(view.selector.findData(key))
        view.details()
    view.selector.currentIndexChanged.connect(select_location)
    if management:
        manage_locations(view,tree,stack,state,locations,camera)
        return view
    view.search.textChanged.connect(view.highlight)
    view.details()
    view.search.setText(query)
    if query and not view.matches:view.info.setText("Không còn hàng khớp tại các ô trong kho.")
    if isinstance(route,str):
        index=view.selector.findText(route)
        if index>0:
            view.selector.setCurrentIndex(index)
            if any(r['quantity']>0 for r in view.stock[view.selected]):
                view.info.setText('Ô này hiện đã có hàng. '+view.info.text())
        else:view.info.setText('Vị trí đã thay đổi. Hãy tra cứu lại.')
    elif isinstance(route,int):
        view.selector.setCurrentIndex(view.selector.findData(route))
    elif route:
        view.selector.setCurrentIndex(view.selector.findData(route[1]))
        view.travel(*route)


def manage_locations(view,tree,stack,state,locations,camera):
    from desktop.views import fold,small
    switch=small('Danh sách')
    camera.insertWidget(0,switch)
    navigation=[camera.itemAt(i).widget() for i in range(1,camera.count())]
    def toggle_list():
        listing=stack.currentIndex()==0
        stack.setCurrentIndex(int(listing))
        switch.setText('Sơ đồ' if listing else 'Danh sách')
        for control in navigation:
            if control is None:continue
            if listing:
                control.setProperty('restore',not control.isHidden())
                control.hide()
            else:control.setVisible(bool(control.property('restore')))
        if not listing:view.details()
    switch.clicked.connect(toggle_list)
    def from_tree(item,old):
        index=item.data(0,Qt.ItemDataRole.UserRole) if item else None
        key=locations[index]['id'] if index is not None else None
        view.selector.setCurrentIndex(max(0,view.selector.findData(key)))
    tree.currentItemChanged.connect(from_tree)
    nodes={}
    def sync():
        tree.blockSignals(True)
        node=nodes.get(view.selector.currentData())
        tree.setCurrentItem(node)
        if node:tree.scrollToItem(node)
        tree.blockSignals(False)
    view.selector.currentIndexChanged.connect(sync)
    def refresh():
        terms=fold(view.search.text()).split()
        zone=view.zones.currentData()
        visible=[loc for loc in locations if (not zone or loc['zone']==zone)
                 and all(word in fold(loc['label']) for word in terms)
                 and (not state.currentIndex() or bool(view.stock[loc['id']])==(state.currentIndex()==1))]
        ids={loc['id'] for loc in visible}
        view.selector.setCurrentIndex(0)
        view.selector.blockSignals(True)
        view.selector.clear()
        view.selector.addItem('Chọn khu / kệ / ô',None)
        view.racks.clear()
        for loc in visible:
            view.racks[loc['zone'],loc['shelf']].append(loc)
            view.selector.addItem(loc['label'],loc['id'])
        view.selector.blockSignals(False)
        def visit(node):
            idx=node.data(0,Qt.ItemDataRole.UserRole)
            if idx is None:
                shown=sum(visit(node.child(i)) for i in range(node.childCount()))
                node.setText(1,f'{shown} ô')
            else:
                key=locations[idx]['id']
                nodes[key]=node
                shown=int(key in ids)
            node.setHidden(not shown)
            return shown
        tree.blockSignals(True)
        for i in range(tree.topLevelItemCount()):visit(tree.topLevelItem(i))
        tree.expandAll()
        tree.blockSignals(False)
        sync()
        view.scene.zone=None
        view.scene.layout()
        view.cells.clear()
        view.scale_map()
        filled=sum(bool(view.stock[key]) for key in ids)
        view.location_summary=f'{len(ids)} ô  ·  {filled} có hàng  ·  {len(ids)-filled} trống' if ids else 'Không có vị trí phù hợp.'
        view.details()
    view.search.textChanged.connect(refresh)
    state.currentIndexChanged.connect(refresh)
    view.zones.currentIndexChanged.connect(refresh)
    refresh()
