"""Shared local fonts and vector icons for the warehouse console."""
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QLinearGradient
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QPushButton

ASSETS = Path(__file__).resolve().parents[1]/'mobile_web'/'static'
STYLE = Path(__file__).with_name('warehouse.qss').read_text(encoding='utf8')


WORKSPACE_STYLE = Path(__file__).with_name('workspace.qss').read_text(encoding='utf8').replace(
    'CHECK_ICON', (ASSETS/'icons'/'check.svg').as_posix())


def install(app):
    for path in (ASSETS/'fonts').glob('*.ttf'):
        QFontDatabase.addApplicationFont(str(path))
    app.setStyle('Fusion')
    app.setFont(QFont('Be Vietnam Pro',10))
    palette=app.palette()
    for role,color in [('Window','#191512'),('WindowText','#fff3df'),('Text','#fff3df'),
                       ('Button','#40342c'),('ButtonText','#fff3df'),('Base','#211c19'),
                       ('Highlight','#80481b'),('HighlightedText','#fff3df'),('PlaceholderText','#ad9b8b')]:
        palette.setColor(getattr(QPalette.ColorRole,role),QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon('brand'))


def icon(name, color='#efdbc2'):
    data=(ASSETS/'icons'/(name+'.svg')).read_bytes().replace(b'#efdbc2',color.encode())
    renderer=QSvgRenderer(data)
    pixmap=QPixmap(96,96)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


def raised(widget, depth=4):
    effect=QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(depth*3)
    effect.setOffset(0,depth)
    effect.setColor(QColor(36,62,94,32) if widget.objectName() in ('stat','surface') else QColor(5,2,0,145))
    widget.setGraphicsEffect(effect)


def button(text, symbol, secondary=False):
    b=QPushButton(text)
    b.setObjectName('light' if secondary else 'primary')
    b.setIcon(icon(symbol,'#ffcd82' if secondary else '#321c0d'))
    b.setIconSize(QSize(18,18))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    raised(b,3)
    return b


class Blueprint(QWidget):
    """Paint the exposed warehouse workspace behind opaque panels."""
    def __init__(self, host):
        super().__init__()
        self.host=host
        self.plan=QSvgRenderer(str(ASSETS/'icons'/'rack-plan.svg'),self)

    def paintEvent(self,event):
        p=QPainter(self)
        region=event.rect()
        wash=QLinearGradient(0,0,self.width(),min(760,self.height()))
        wash.setColorAt(0,QColor('#f4f8fd'))
        wash.setColorAt(1,QColor('#e3edf7'))
        p.fillRect(region,wash)
        for vertical in (True,False):
            start,end=(region.left(),region.right()) if vertical else (region.top(),region.bottom())
            for n in range(start//32*32,end+1,32):
                p.setPen(QColor(39,91,144,20 if n%128==0 else 10))
                if vertical:p.drawLine(n,region.top(),n,region.bottom())
                else:p.drawLine(region.left(),n,region.right(),n)
        dashboard=getattr(self.host,'current_page','')=='dashboard'
        right=self.width()-(550 if dashboard else 38)
        span=min(300,right-(270 if dashboard else 475))
        if span>=145 and region.top()<115:
            p.setOpacity(.24)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.plan.render(p,QRectF(right-span,54-span*.165,span,span*.33))
        p.end()
