"""Load product previews without blocking the Qt event loop."""
from PySide6.QtCore import Qt,QSize,QUrl
from PySide6.QtGui import QPixmap,QIcon
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest
from PySide6.QtWidgets import QLabel,QDialog,QVBoxLayout
from shiboken6 import isValid


class Photos:
    def __init__(self,owner,api):
        self.base=getattr(api,'base','').rstrip('/')
        self.manager=QNetworkAccessManager(owner)
        self.pending={}
        self.cache={}

    def load(self,url,callback):
        if not self.base or not url or not url.startswith('/media/'):return
        if url in self.cache:
            callback(self.cache[url])
            return
        if url in self.pending:
            self.pending[url].append(callback)
            return
        self.pending[url]=[callback]
        req=QNetworkRequest(QUrl(self.base+url))
        req.setTransferTimeout(9000)
        reply=self.manager.get(req)
        def done():
            callbacks=self.pending.pop(url,[])
            reply.deleteLater()
            pix=QPixmap()
            if not pix.loadFromData(reply.readAll()):return
            small=pix.scaled(220,155,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
            self.cache[url]=small
            for cb in callbacks:cb(small)
        reply.finished.connect(done)

    def table(self,table,column,rows,visible=None):
        table.setIconSize(QSize(32,32))
        for i in (range(len(rows)) if visible is None else visible):
            cell=table.item(i,column)
            def show(pix,item=cell):
                if isValid(item):item.setIcon(QIcon(pix))
            self.load(rows[i].get('image_url'),show)

    def bind(self,label,url,size=48):
        label.setFixedSize(size,size)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Qt treats a parentless label as a window. Let its layout show it.
        if not url or label.parentWidget() is not None:
            label.setVisible(bool(url))
        label.clear()
        label.setProperty('source',url)
        def show(pix):
            if isValid(label) and label.property('source')==url:
                label.setPixmap(pix.scaled(size,size,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.load(url,show)


class ZoomPhoto(QLabel):
    def __init__(self,api):
        super().__init__()
        self.api=api
        self.source=None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def choose(self,url):
        self.source=url
        self.setToolTip('Nhấn để phóng to ảnh sản phẩm' if url else 'Chưa có ảnh')
        self.setCursor(Qt.CursorShape.PointingHandCursor if url else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self,event):
        if not self.source or event.button()!=Qt.MouseButton.LeftButton:return
        dialog=QDialog(self)
        dialog.setWindowTitle('Ảnh sản phẩm')
        layout=QVBoxLayout(dialog)
        photo=QLabel('Đang tải ảnh…')
        photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(photo)
        screen=self.screen().availableGeometry()
        dialog.resize(min(760,int(screen.width()*.8)),min(640,int(screen.height()*.8)))
        manager=QNetworkAccessManager(dialog)
        request=QNetworkRequest(QUrl(self.api.base.rstrip('/')+self.source))
        request.setTransferTimeout(9000)
        reply=manager.get(request)
        def done():
            pix=QPixmap()
            if pix.loadFromData(reply.readAll()):
                photo.setPixmap(pix.scaled(dialog.width()-32,dialog.height()-32,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            else:photo.setText('Không tải được ảnh.')
        reply.finished.connect(done)
        dialog.exec()
        dialog.deleteLater()
