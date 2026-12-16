"""Isometric warehouse scene for the sign-in panel."""
from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, QElapsedTimer
from PySide6.QtGui import QPainter, QPen, QColor, QPolygonF, QLinearGradient
from PySide6.QtWidgets import QWidget
from desktop.motion import enabled


def lift_pose(seconds):
    # Reverse the delivery sequence for retrieval without teleporting cargo.
    t=10-abs(seconds%20-10)
    def step(start,end):
        u=max(0,min(1,(t-start)/(end-start)))
        return u*u*(3-2*u)
    truck=43-79*step(3,6.5)+79*step(7.6,10)
    fork=7+7*step(0,1.2)+34*step(1.3,3)-5*step(6.6,7.5)-32*step(8.9,10)
    return truck,fork,max(10 if t<3 else 46,fork+2),truck-39 if t<7.5 else -75


class Depot(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(220,170)
        self.timer=QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.update)
        self.clock=QElapsedTimer()
        self.success=0

    def showEvent(self,event):
        self.clock.start()
        if enabled():self.timer.start()
        super().showEvent(event)

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale=min(self.width()/410,self.height()/320)
        p.translate(self.width()/2,self.height()/2)
        p.scale(scale,scale)
        p.translate(0,-8)
        phase=self.clock.elapsed()/1000 if self.timer.isActive() else 2
        swapped=False
        def pt(x,y,z=0):
            if swapped:x,y=y,x
            return QPointF(x-y,(x+y)*.46-z+59)
        def face(c,*v):
            p.setPen(Qt.PenStyle.NoPen)
            points=[pt(*a) for a in v]
            tone=QColor(c)
            gradient=QLinearGradient(min(points,key=lambda a:a.y()),max(points,key=lambda a:a.y()))
            gradient.setColorAt(0,tone.lighter(120))
            gradient.setColorAt(1,tone.darker(123))
            p.setBrush(gradient)
            p.drawPolygon(QPolygonF(points))
        def line(color,w,a,b):
            p.setPen(QPen(QColor(color),w))
            p.drawLine(pt(*a),pt(*b))
        def box(x,y,z,w,d,h,c):
            a,b,t=c
            X,Y,Z=x+w,y+d,z+h
            face(a,(x,Y,z),(X,Y,z),(X,Y,Z),(x,Y,Z))
            face(b,(X,y,z),(X,Y,z),(X,Y,Z),(X,y,Z))
            face(t,(x,y,Z),(X,y,Z),(X,Y,Z),(x,Y,Z))
            if h>2:
                line('#66ffffff',.65,(x,Y,Z),(X,Y,Z))
                line('#40ffffff',.6,(X,Y,z),(X,Y,Z))
        def shadow(x,y,w,d):
            for margin,alpha in ((4,'10'),(2,'21'),(0,'48')):
                a,b=x-margin,y-margin
                c,e=x+w+margin,y+d+margin
                face('#'+alpha+'031229',(a,b,2),(c,b,2),(c,e,2),(a,e,2))
        steel=('#4981b6','#285280','#9acdf1')
        dark=('#142c4a','#081c32','#375778')
        gold=('#e7811e','#b35711','#ffd078')
        def carton(x,y,z,w,h):
            box(x,y,z,w,w,h,('#df873d','#a75425','#ffbe68'))
            box(x+w*.41,y,z+h-8,w*.18,w+.2,8.4,('#a35827','#924020','#ffd89a'))
            box(x+3,y+w,z+4,w*.37,.35,h*.33,('#fff1ca','#fff1ca','#fff1ca'))
            for i in range(4):
                line('#61351f',.8,(x+5+i*2,y+w+.5,z+5),(x+5+i*2,y+w+.5,z+3+h*.33))
        for j in range(-220,221,22):
            line('#274a69',.55,(-220,j),(220,j))
            line('#274a69',.55,(j,-220),(j,220))
        box(-87,-87,-10,174,174,10,steel)
        box(-87,-87,0,174,174,2,('#3b6d96','#214c79','#35628a'))
        for j in range(-66,87,22):
            line('#424c86af',.8,(j,-86,2),(j,86,2))
            line('#424c86af',.8,(-86,j,2),(86,j,2))
        shadow(-80,-78,143,42)
        shadow(-78,-12,59,31)
        shadow(-68,21,33,31)
        for j in range(-74,72,18):
            line('#f9bc5a',2,(j,-20,2),(j+10,-20,2))
        for x in (-81,-13,55):
            box(x,-79,2,3,3,110,steel)
        for level in range(3):
            z=3+level*36
            box(-81,-79,z,139,33,3,steel)
            box(-81,-46,z,139,2,3,gold)
            for j in range(4):
                if level==1 and j==2:continue
                carton(-76+j*34,-75,z+3,26,23 if j%2 else 27)
        for x in (-81,-13,55):
            box(x,-46,2,3,3,110,steel)
            box(x-1,-47,2,5,5,7,gold)
            for pin in (12,42,78,107):
                line('#102b49',1.6,(x+1,-43,pin),(x+2,-43,pin))
        for z in (6,42,78):
            line('#799db9',1.8,(58,-77,z),(58,-45,z+31))
            line('#799db9',1.8,(58,-45,z),(58,-77,z+31))
        box(-81,-79,111,139,36,3,steel)
        for j in range(2):
            for k in range(2):
                carton(-78+k*29,-12,2+j*26,27,26)
        carton(-68,21,2,30,26)
        # Approach the rack along its normal. The open bay spans x=-8..18.
        x,lift,base,load=lift_pose(phase)
        for rail in (-8,4,15):box(rail,-75,42,3,26,4,gold)
        box(-8,4,2,26,25,5,steel)
        for rail in (-8,4,15):box(rail,4,7,3,25,3,gold)
        swapped=True
        y=-10
        shadow(x,y,42,30)
        carton(load,y+2,base,26,24)
        for j in (5,21):
            box(x-40,y+j,lift,38,3,2,steel)
            box(x-5,y+j,5,4,3,56,dark)
        box(x-5,y+5,58,4,19,3,steel)
        box(x,y,8,41,29,18,gold)
        box(x+28,y,24,13,29,9,gold)
        box(x+11,y+6,26,12,17,6,dark)
        box(x+21,y+6,31,4,17,12,dark)
        box(x+5,y+29,18,31,1,3,dark)
        box(x+39,y+2,26,3,5,4,('#f66535','#c03a21','#ff9978'))
        for j in (3,25):
            box(x+3,y+j,24,3,3,30,dark)
            box(x+26,y+j,24,3,3,30,dark)
        box(x+1,y,54,30,31,3,gold)
        box(x+24,y+4,57,4,4,4,gold)
        for j in (6,35):
            for radius,color in ((8,'#07152b'),(6.4,'#223858'),(5,'#07152b'),(4,'#7698b6'),(2,'#deedfa')):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(color))
                p.drawEllipse(pt(x+j,y+30,10),radius*.87,radius)
        if self.success:
            line('#8bffcb',3,(x+1,y,58),(x+30,y,58))
        p.end()


from PySide6.QtCore import QRunnable
from desktop.dashboard import Ready


class LoginJob(QRunnable):
    def __init__(self,api,name,password,callback):
        super().__init__()
        self.api,self.name,self.password=api,name,password
        self.signal=Ready()
        self.signal.done.connect(callback,Qt.ConnectionType.QueuedConnection)

    def run(self):
        error=None
        try:
            self.api.login(self.name,self.password)
        except Exception as exc:
            error='401' if str(exc).startswith('401') else 'connection'
        finally:
            self.password=None
        self.signal.done.emit(error)
