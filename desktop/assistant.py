from datetime import datetime
from time import monotonic
from desktop.motion import reveal,animate,enabled
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QFrame
from PySide6.QtCore import QTimer
"""Non-blocking local warehouse assistant, scoped to the current sign-in."""
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal
from PySide6.QtWidgets import (QDialog,QHBoxLayout,QLabel,QLineEdit,QPushButton,
                               QScrollArea,QVBoxLayout,QWidget)
from desktop.theme import button,icon


class AnswerSignal(QObject):
    ready=Signal(dict)


class Ask(QRunnable):
    def __init__(self,api,question,history,selected=None):
        self.selected=selected
        self.history=history
        super().__init__()
        self.api=api
        self.question=question
        self.result=AnswerSignal()

    def run(self):
        try:
            reply=self.api.request('/api/assistant','POST',{'question':self.question,'history':self.history,'selected':self.selected})
            photo=(reply.get('product') or {}).get('image')
            if photo and photo.startswith('/media/'):
                try:reply['photo']=self.api.request(photo,raw=True)
                except Exception:pass
        except Exception:
            reply=dict(answer='Chưa lấy được dữ liệu. Hãy kiểm tra máy chủ KhoQR và phiên đăng nhập.')
        self.result.ready.emit(reply)


class AssistantDialog(QDialog):
    def __init__(self,window):
        super().__init__(window)
        self.api=window.api
        self.history=[]
        self.archive=[]
        self.setWindowTitle('Trợ lý KhoQR')
        self.resize(550,690)
        self.setMinimumSize(500,430)
        self.setStyleSheet('QDialog {background:#eff3f8;}')
        layout=QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(0,0,0,12)
        band=QFrame()
        band.setObjectName('aiBand')
        band.setStyleSheet('QFrame#aiBand{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #102640,stop:1 #254a70)} QPushButton#prompt{background:#ffffff0f;color:white;border:1px solid #56718e;border-radius:9px;padding:6px 10px;} QPushButton#prompt:hover{background:#406184;} '.replace('#ffffff0f','#284768'))
        header=QHBoxLayout(band)
        header.setContentsMargins(16,15,16,15)
        mark=QLabel()
        self.mark=mark
        mark.setFixedSize(42,42)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setStyleSheet('background:#ffb33e;border-radius:14px;')
        mark.setPixmap(icon('spark','#172d47').pixmap(27,27))
        header.addWidget(mark)
        heading=QLabel('Trợ lý KhoQR')
        heading.setStyleSheet('color:white;font-size:18px;font-weight:700;')
        title=QVBoxLayout()
        title.setSpacing(0)
        title.addWidget(heading)
        header.addLayout(title)
        header.addStretch()
        mode=QLabel('●  Chỉ đọc')
        mode.setStyleSheet('color:#8ce4cf;font-size:12px;font-weight:600;')
        title.addWidget(mode)
        archive=QPushButton('Hội thoại')
        archive.setObjectName('prompt')
        # QLineEdit.returnPressed sends the question. No other button may capture Return.
        archive.setAutoDefault(False)
        archive.setDefault(False)
        archive.clicked.connect(self.show_history)
        self.archive_button=archive
        header.addWidget(archive)
        self.fresh=self.action('Mới',self.new_chat)
        self.fresh.setToolTip('Bắt đầu cuộc trò chuyện mới')
        header.addWidget(self.fresh)
        self.pin=self.action('Ghim',self.dock)
        header.addWidget(self.pin)
        layout.addWidget(band)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.messages=QWidget()
        self.thread=QVBoxLayout(self.messages)
        self.thread.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.thread.setContentsMargins(17,7,17,4)
        self.thread.setSpacing(6)
        self.scroll.setWidget(self.messages)
        self.scroll.verticalScrollBar().rangeChanged.connect(self.follow)
        layout.addWidget(self.scroll,1)
        self.append('Chào bạn! Hãy nhập “Lịch sử” kèm mã sản phẩm hoặc mã kiện. Sau đó bạn có thể hỏi “Ai đã chuyển nó?”')
        strip=QHBoxLayout()
        strip.setContentsMargins(12,0,12,0)
        self.chips=QScrollArea()
        self.chips.setFixedHeight(42)
        self.chips.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chips.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        choices=QWidget()
        prompts=QHBoxLayout(choices)
        prompts.setContentsMargins(0,1,0,1)
        choices.setStyleSheet('QPushButton#prompt{background:white;color:#23476c;border:1px solid #c5d6e8;border-radius:17px;padding:6px 13px;} QPushButton#prompt:hover{background:#fff0d3;border-color:#efae47;}')
        self.options=[]
        reports=self.api.user.get('role')=='ADMIN' or 'reports' in self.api.user.get('permissions',[])
        from backend.jobs import profile
        quick=profile(self.api.user).get('prompts',['Sắp hết hàng','Nhập xuất tháng này','Phân tích tồn kho'])
        for text in quick:
            option=QPushButton(text)
            option.setObjectName('prompt')
            option.setAutoDefault(False)
            option.clicked.connect(lambda checked=False,q=text:self.ask(q))
            prompts.addWidget(option)
            self.options.append(option)
        more=prompts
        for label in (['Quyền của tôi','Dự báo tồn kho','Hàng chậm luân chuyển'] if reports else ['Việc cần làm hôm nay','Tổng quan kho']):
            if label in quick:continue
            opt=self.action(label,lambda checked=False,q=label:self.ask(q))
            self.options.append(opt)
            more.addWidget(opt)
        for opt in self.options:
            opt.installEventFilter(self)
        choices.adjustSize()
        self.chips.setWidget(choices)
        def slide(sign):
            bar=self.chips.horizontalScrollBar()
            origin=bar.value()
            animate(self.chips,'_slide',200,lambda t:bar.setValue(origin+round(sign*t*self.chips.width()*.75)))
        strip.addWidget(self.tool('back','Gợi ý trước',lambda:slide(-1)))
        strip.addWidget(self.chips,1)
        strip.addWidget(self.tool('next','Gợi ý tiếp',lambda:slide(1)))
        layout.addLayout(strip)
        bottom=QHBoxLayout()
        bottom.setContentsMargins(15,0,15,4)
        self.entry=QLineEdit()
        self.entry.setPlaceholderText('Ví dụ: DM002 ở đâu?')
        self.entry.setAccessibleName('Câu hỏi về kho')
        self.entry.setMaxLength(300)
        self.entry.setClearButtonEnabled(True)
        self.entry.returnPressed.connect(lambda:self.ask(self.entry.text()))
        self.entry.setStyleSheet('QLineEdit{border-radius:23px;padding:11px 16px;min-height:24px;background:white;} QLineEdit:focus{border:2px solid #3873b2;}')
        self.send=button('','send')
        self.send.setToolTip('Gửi')
        self.send.setAccessibleName('Gửi')
        self.send.setFixedSize(47,47)
        self.send.setIconSize(QSize(22,22))
        self.send.setStyleSheet('QPushButton{padding:0;min-height:0;border-radius:22px;}')
        self.send.setAutoDefault(False)
        self.send.clicked.connect(lambda:self.ask(self.entry.text()))
        bottom.addWidget(self.entry,1)
        bottom.addWidget(self.send)
        layout.addLayout(bottom)
        self.busy=QLabel()
        self.busy.setAccessibleName('Trạng thái xử lý câu hỏi')
        self.busy.setStyleSheet('color:#245579;font-weight:600;padding:2px 10px;')
        self.busy.hide()
        self.layout().insertWidget(self.layout().count()-1,self.busy)
        self.waiting=QTimer(self)
        self.waiting.setInterval(100 if enabled() else 1000)
        self.waiting.timeout.connect(self.thinking)
        self.entry.setFocus()

    def eventFilter(self,obj,event):
        from PySide6.QtCore import QEvent
        if event.type()==QEvent.Type.FocusIn and obj in getattr(self,'options',[]):
            self.chips.ensureWidgetVisible(obj)
        return super().eventFilter(obj,event)

    def showEvent(self,event):
        super().showEvent(event)
        if not hasattr(self,'_positioned'):
            self._positioned=True
            rect=self.parentWidget().frameGeometry()
            screen=self.screen().availableGeometry()
            self.resize(min(560,max(500,rect.width()//2)),min(screen.height()-55,max(540,rect.height()-115)))
            x=max(screen.left(),min(screen.right(),rect.right())-self.width()-14)
            y=max(screen.top(),min(rect.top()+65,screen.bottom()-self.height()-40))
            animate(self,'_enter',230,lambda t:self.move(x+round((1-t)*80),y))

    def tool(self,name,label,slot):
        b=self.action('',slot)
        b.setAccessibleName(label)
        b.setToolTip(label)
        b.setIcon(icon(name,'#365573'))
        b.setFixedSize(32,32)
        b.setIconSize(QSize(17,17))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet('QPushButton#prompt{min-height:0;padding:0;border:0;background:transparent;border-radius:10px;} QPushButton#prompt:hover,QPushButton#prompt:focus{background:#d6e5f6;} QPushButton#prompt:checked{background:#a8e4d6;}')
        return b

    def action(self,label,slot):
        b=QPushButton(label)
        b.setObjectName('prompt')
        b.setAutoDefault(False)
        b.clicked.connect(slot)
        return b

    def dock(self):
        if self.pin.text()=='Ghim':
            self.old_geometry=self.geometry()
            rect=self.parentWidget().frameGeometry()
            self.resize(max(500,min(560,rect.width()//2)),max(405,rect.height()-120))
            self.move(rect.right()-self.width()-12,rect.top()+65)
            self.pin.setText('Bỏ ghim')
        else:
            self.setGeometry(self.old_geometry)
            self.pin.setText('Ghim')

    def new_chat(self):
        if self.waiting.isActive():return
        self.history.clear()
        self.archive.clear()
        self.entry.clear()
        while self.thread.count():
            self.thread.takeAt(0).widget().deleteLater()
        self.append('Hội thoại mới. Bạn muốn kiểm tra mặt hàng nào?')
        self.entry.setFocus()

    def visuals(self,data):
        from PySide6.QtWidgets import QProgressBar,QApplication
        from PySide6.QtGui import QPixmap
        if data.get('photo'):
            photo=QPixmap()
            if photo.loadFromData(data['photo']):
                from desktop.photos import ZoomPhoto
                image=ZoomPhoto(self.api)
                image.choose(data['product']['image'])
                image.setAlignment(Qt.AlignmentFlag.AlignCenter)
                image.setPixmap(photo.scaled(170,100,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
                image.setAccessibleName(data['product']['name'])
                self.thread.addWidget(image)
        for row in data.get('levels',[]):
            bar=QProgressBar()
            bar.setRange(0,max(1,row['minimum']))
            bar.setValue(row['qty'])
            bar.setFormat(f"{row['sku']}    {row['qty']} / {row['minimum']}  ·  tồn / ngưỡng")
            bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bar.setAccessibleName(bar.text())
            bar.setStyleSheet('QProgressBar{background:#dee7f3;color:#152f4b;border-radius:6px;min-height:24px}QProgressBar::chunk{background:#ffc567;border-radius:6px}')
            self.thread.addWidget(bar)
        tools=QWidget()
        row=QHBoxLayout(tools)
        row.setContentsMargins(0,0,0,0)
        yes=self.tool('helpful','Hữu ích',lambda:self.rate(data,yes,no))
        no=self.tool('wrong','Chưa đúng',lambda:self.rate(data,no,yes))
        yes.setCheckable(True)
        no.setCheckable(True)
        def copy_text():
            QApplication.clipboard().setText(data['answer'])
            copy.setIcon(icon('check','#087962'))
            QTimer.singleShot(1300,copy,lambda:copy.setIcon(icon('copy','#365573')))
        copy=self.tool('copy','Sao chép',copy_text)
        for tool in (yes,no,copy,self.tool('refresh','Trả lời lại',lambda:self.ask(data['question']))):
            row.addWidget(tool)
        row.addStretch()
        if data['answer'].startswith('Chỗ trống · '):
            empty=next((s[2:] for s in data['answer'].splitlines() if s.startswith('• ') and ' / ' in s),None)
            if empty:
                def locate_empty():
                    self.hide()
                    self.parentWidget().show_page('map',route=empty)
                self.thread.addWidget(self.action('Định vị ô trống đầu tiên trên sơ đồ 3D',locate_empty))
        if data.get('route'):
            def replay():
                self.hide()
                self.parentWidget().show_page('map',route=tuple(data['route']))
            replay_button=self.action('Xem lần chuyển mới nhất',replay)
            replay_button.setToolTip(data['reference'])
            self.thread.addWidget(replay_button)
        if data.get('product'):
            sku=data['product']['sku']
            row.addWidget(self.action('Hành trình',lambda:self.ask('Lịch sử '+sku)))
            if self.api.user.get('role')=='ADMIN' or 'reports' in self.api.user.get('permissions',[]):
                row.addWidget(self.action('Dự báo',lambda:self.ask('Dự báo '+sku)))
        self.thread.addWidget(tools)

    def rate(self,data,button,other):
        other.setChecked(False)
        button.setChecked(True)
        rating=button.accessibleName()
        if data.get('question'):
            try:self.api.request('/api/feedback','POST',dict(question=data['question'],helpful=rating=='Hữu ích'))
            except Exception:button.setToolTip('Chỉ lưu đánh giá trong phiên này')
        for index,line in enumerate(self.archive):
            if line==data['entry']:
                self.archive[index]=line.split('\nĐánh giá · ')[0]+'\nĐánh giá · '+rating
                data['entry']=self.archive[index]
                break

    def thinking(self):
        elapsed=monotonic()-self.started
        phase=int(elapsed*10)
        dots='…'
        if enabled():
            from math import sin
            wave=(1+sin(elapsed*5))/2
            side=round(24+5*wave)
            self.mark.setPixmap(icon('spark','#172d47').pixmap(side,side))
            dots='.'*(1+phase//3%3)
        status='Đang phân tích' if elapsed>=1 else 'Đang tra cứu'
        self.busy.setText(f'{status}{dots}  {int(elapsed)} giây')

    def append(self,text,mine=False,elapsed=None,images=None):
        results=[]
        if not mine and ('loại sản phẩm · trang' in text or images):
            results=[row[2:].partition(' · ') for row in text.splitlines() if row.startswith('• ')]
        caption=text.splitlines()[0].removesuffix(' · trang 1/1') if results else text
        bubble=QLabel(caption)
        bubble.setTextFormat(Qt.TextFormat.PlainText)
        bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        bubble.setObjectName('question' if mine else 'answer')
        bubble.setWordWrap(True)
        bubble.setMinimumWidth(0)
        line=QWidget()
        wrapper=QHBoxLayout(line)
        wrapper.setContentsMargins(46 if mine else 0,0,0 if mine else 25,0)
        if mine:wrapper.addStretch()
        wrapper.addWidget(bubble)
        line.setObjectName('messageRow')
        self.thread.addWidget(line)
        self.latest=bubble
        stamp=datetime.now().strftime('%H:%M')
        if elapsed is not None:
            stamp+=' · '+('dưới 0,1 giây' if elapsed<.1 else f'{elapsed:.1f}'.replace('.',',')+' giây')
        clock=QLabel(stamp)
        clock.setStyleSheet('color:#52677f;font-size:12px;padding:0 5px 3px;')
        clock.setAlignment(Qt.AlignmentFlag.AlignRight if mine else Qt.AlignmentFlag.AlignLeft)
        self.thread.addWidget(clock)
        if not mine and ('• ' in text and ' / ' in text or text.startswith('Kiện ') and ' / ' in text):
            code=text.split(' · ')[0].removeprefix('Kiện ')
            if len(code)<=60 and not any(c.isspace() for c in code):
                link=QPushButton('Định vị 3D')
                link.setObjectName('prompt')
                link.setAutoDefault(False)
                link.clicked.connect(lambda:self.open_map(code))
                links=QWidget()
                actions=QHBoxLayout(links)
                actions.setContentsMargins(0,0,0,0)
                actions.addWidget(link)
                self.thread.addWidget(links)
                if not text.startswith('Kiện '):
                    product=QPushButton('Mở sản phẩm')
                    product.setObjectName('prompt')
                    product.setAutoDefault(False)
                    product.clicked.connect(lambda:self.open_product(code))
                    actions.addWidget(product)
        if results:
            from PySide6.QtWidgets import QTableWidget,QTableWidgetItem,QAbstractItemView,QHeaderView
            grid=QTableWidget(len(results),3)
            grid.setHorizontalHeaderLabels(['Mã','Tên sản phẩm','Tồn'])
            grid.verticalHeader().hide()
            grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            grid.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
            for i,(sku,_,rest) in enumerate(results):
                name,_,qty=rest.rpartition(' — ')
                for j,value in enumerate((sku,name,qty)):
                    grid.setItem(i,j,QTableWidgetItem(value))
            if images:
                from desktop.photos import Photos
                grid.photos=Photos(grid,self.api)
                grid.photos.table(grid,0,[dict(image_url=images.get(sku)) for sku,_,_ in results])
                grid.setColumnWidth(0,120)
                grid.verticalHeader().setDefaultSectionSize(42)
            grid.cellDoubleClicked.connect(lambda i,j:self.open_product(results[i][0]))
            grid.setToolTip('Nhấp đúp để mở sản phẩm. Nhập “Trang 2” nếu có trang sau.')
            grid.ensurePolished()
            grid.setFixedHeight(grid.horizontalHeader().sizeHint().height()+sum(grid.rowHeight(i) for i in range(min(5,len(results))))+2*grid.frameWidth())
            self.thread.addWidget(grid)
        reveal(bubble)
        bubble.setAlignment(Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if mine else Qt.AlignmentFlag.AlignLeft))
        while self.thread.count()>80:
            self.thread.takeAt(0).widget().deleteLater()
            if self.thread.itemAt(0).widget().objectName()=='messageRow':break

    def show_history(self):
        from PySide6.QtWidgets import QPlainTextEdit
        dlg=QDialog(self)
        dlg.setWindowTitle('Lịch sử trong phiên')
        dlg.resize(620,480)
        lay=QVBoxLayout(dlg)
        body=QPlainTextEdit()
        body.setReadOnly(True)
        body.setStyleSheet('background:white;color:#142b47;padding:10px;')
        body.setPlainText('\n\n'.join(self.archive) or 'Chưa có hội thoại.')
        lay.addWidget(body)
        dlg.exec()

    def open_product(self,code):
        self.hide()
        self.parentWidget().focus_sku=code
        self.parentWidget().show_page('products')

    def open_map(self,code):
        self.hide()
        self.parentWidget().show_page('map',query=code)

    def follow(self,minimum,maximum):
        self.scroll.verticalScrollBar().setValue(min(maximum,max(0,self.latest.parentWidget().y()-4)))

    def ask(self,question):
        question=question.strip()
        if not question or not self.send.isEnabled():
            return
        self.append(question,True)
        self.entry.clear()
        self.entry.setPlaceholderText('Đang tra cứu…')
        for control in [self.entry,self.send,*self.options]:
            control.setEnabled(False)
        self.started=monotonic()
        self.thinking()
        self.busy.show()
        self.waiting.start()
        self.pending=question
        self.fresh.setEnabled(False)
        task=Ask(self.api,question,self.history[-3:],getattr(self.parentWidget(),'selected_sku',None))
        task.result.ready.connect(self.receive)
        QThreadPool.globalInstance().start(task)

    def receive(self,data):
        text=data['answer']
        self.fresh.setEnabled(True)
        self.waiting.stop()
        self.busy.hide()
        self.mark.setPixmap(icon('spark','#172d47').pixmap(27,27))
        self.archive=(self.archive+[datetime.now().strftime('%H:%M')+'   '+self.pending+'\n'+text])[-40:]
        data['entry']=self.archive[-1]
        data['question']=self.pending
        self.history=(self.history+[dict(question=self.pending,reply=text[:550])])[-3:]
        self.append(text,elapsed=monotonic()-self.started,images=data.get('images'))
        self.visuals(data)
        data.pop('photo',None)
        for control in [self.entry,self.send,*self.options]:
            control.setEnabled(True)
        self.entry.setPlaceholderText('Hỏi về mã hàng, tồn kho hoặc lịch sử…')
        self.entry.setFocus()
