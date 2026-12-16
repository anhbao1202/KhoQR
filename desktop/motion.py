"""Short, cancellable motion owned by the affected Qt widget."""
import ctypes
import os
import re
from math import sin, pi
from PySide6.QtCore import (Qt, QVariantAnimation, QEasingCurve, QObject, QEvent, QTimer)
from PySide6.QtGui import QPainter, QColor, QIcon, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget, QLabel, QDialog, QGraphicsOpacityEffect

from desktop.theme import ASSETS,icon


def enabled():
    if os.getenv('KHOQR_REDUCED_MOTION')=='1':
        return False
    if os.name=='nt':
        value=ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042,0,ctypes.byref(value),0)
        return bool(value.value)
    return True


def animate(owner,slot,duration,update):
    previous=getattr(owner,slot,None)
    if previous:
        previous.stop()
        previous.deleteLater()
        setattr(owner,slot,None)
    if not enabled():
        update(1.)
        return
    anim=QVariantAnimation(owner)
    setattr(owner,slot,anim)
    anim.setDuration(duration)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.setStartValue(0.)
    anim.setEndValue(1.)
    anim.valueChanged.connect(update)
    update(0.)
    anim.start()


def reveal(widget,delay=0):
    if not enabled() or widget.graphicsEffect():
        return
    effect=QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    def frame(t):
        effect.setOpacity(.25+.75*max(0,t-delay)/(1-delay))
        if t>=1:
            widget.setGraphicsEffect(None)
    animate(widget,'_fade',240,frame)


class DialogMotion(QObject):
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Show and isinstance(obj,QDialog) and obj.isWindow():
            animate(obj,'_openDialog',170,lambda t:obj.setWindowOpacity(.65+.35*t))
        return False


def shake(field):
    origin=field.pos()
    animate(field,'_errorMotion',290,lambda t:field.move(origin.x()+round(7*sin(t*5*pi)*(1-t)),origin.y()))


class ParcelScene(QWidget):
    def __init__(self):
        super().__init__()
        svg=(ASSETS/'warehouse.svg').read_text(encoding='utf8')
        tags=re.findall(r'<use [^>]+/>',svg)
        self.layers=[]
        for i in range(len(tags)+1):
            frame=svg
            for tag in tags[i:]:
                frame=frame.replace(tag,'')
            self.layers.append(QSvgRenderer(frame.encode(),self))
        self.progress=1.

    def showEvent(self,event):
        def draw(t):
            self.progress=t
            self.update()
        animate(self,'_stack',920,draw)

    def paintEvent(self,event):
        t=self.progress
        p=QPainter(self)
        self.layers[min(len(self.layers)-1,int(t*6))].render(p)
        if .65<t<1:
            p.setPen(QColor('#dc7615'))
            p.drawLine(80,int(34+148*(t-.65)/.35),220,int(34+148*(t-.65)/.35))
        p.end()


def confirmation(window,text):
    notice=QLabel(text,window)
    notice.setTextFormat(Qt.TextFormat.PlainText)
    notice.setStyleSheet('background:#153451;color:white;padding:15px 22px;border-left:5px solid #4dddaf;border-radius:13px;font-weight:600;')
    notice.adjustSize()
    animate(notice,'_notice',230,lambda t:notice.move(window.width()-notice.width()-32+round(44*(1-t)),85))
    notice.show()
    reveal(notice)
    QTimer.singleShot(3200,notice,notice.deleteLater)


def spin(button):
    source=icon('refresh','#ffcd82').pixmap(36,36)
    def rotate(t):
        frame=QPixmap(40,40)
        frame.fill(Qt.GlobalColor.transparent)
        p=QPainter(frame)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(20,20)
        p.rotate(360*t)
        p.drawPixmap(-18,-18,source)
        p.end()
        button.setIcon(QIcon(frame if t<1 else source))
    animate(button,'_spin',420,rotate)


def flash_row(table,row):
    cells=[table.item(row,col) for col in range(table.columnCount())]
    original=[cell.background() for cell in cells]
    def paint(t):
        for cell,brush in zip(cells,original):
            cell.setBackground(brush if t>=1 else QColor(66,201,154,int(95*(1-t))))
    animate(table,'_flash',1100,paint)
