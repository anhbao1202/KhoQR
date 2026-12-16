"""Orthographic warehouse. Dimensions describe a schematic, not a measured floor."""
from math import sin, cos, radians, ceil, sqrt, pi
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF, QColor, QPen, QLinearGradient, QPainterPath
from desktop.motion import animate


class Scene:
    def __init__(self, view):
        self.view=view
        self.angle=13
        self.scale=1.
        self.pan=QPointF()
        self.hits=[]
        self.pulse=1.
        self.zone=None
        self.layout()

    def layout(self):
        v=self.view
        if self.zone==v.zone:return
        self.zone=v.zone
        self.hits.clear()
        groups=[(z,s,items[i:i+4]) for (z,s),items in v.racks.items()
                if not v.zone or v.zone==z for i in range(0,len(items),4)]
        cols=max(1,ceil(sqrt(len(groups)*.48)))
        self.coords={}
        self.labels={}
        for i,(z,s,items) in enumerate(groups):
            for j,loc in enumerate(items):
                key=loc['id']
                self.coords[key]=(i%cols*332+j*68,i//cols*150)
                self.labels[key]=(z,s,loc['bin'],j==0)
        self.reset()

    def cancel(self):
        if getattr(self.view,'_camera',None):self.view._camera.stop()
        self.pulse=1.

    def reset(self):
        self.cancel()
        self.scale=1.
        self.pan=QPointF()
        self.view.update()

    def world(self,x,y,z=0):
        a=radians(self.angle)
        return QPointF(x*cos(a)-y*sin(a),.71*(x*sin(a)+y*cos(a))-.704*z)

    def frame(self):
        points=[self.world(*xy) for xy in self.coords.values()]
        bounds=QPolygonF(points).boundingRect().adjusted(-86,-120,86,56)
        self.origin=bounds.center()
        self.fit=min(self.view.width()/bounds.width(),self.view.height()/bounds.height())

    def focus(self,key):
        self.layout()
        if key not in self.coords:return
        self.frame()
        start=self.pan
        scale=self.scale
        target=max(1.,min(6.,1.42/self.fit))
        offset=(self.origin-self.world(*self.coords[key],20))*self.fit*target
        def move(t):
            self.pan=start*(1-t)+offset*t
            self.scale=scale+(target-scale)*t
            self.pulse=t
            self.view.update()
        animate(self.view,'_camera',650,move)

    def zoom(self,factor,anchor=None):
        self.cancel()
        next_scale=max(.55,min(8.,self.scale*factor))
        offset=anchor-self.center() if anchor is not None else QPointF()
        self.pan=offset+(self.pan-offset)*(next_scale/self.scale)
        self.scale=next_scale
        self.view.update()

    def center(self):
        return QPointF(self.view.width()/2,self.view.height()/2)

    def pick(self,pos):
        return next((k for k,poly in reversed(self.hits)
                     if poly.containsPoint(pos,Qt.FillRule.OddEvenFill)),None)

    def paint(self,p):
        v=self.view
        self.layout()
        self.frame()
        self.hits.clear()
        v.cells.clear()
        bg=QLinearGradient(0,0,0,v.height())
        bg.setColorAt(0,QColor('#10253f'))
        bg.setColorAt(1,QColor('#1b405a'))
        p.fillRect(v.rect(),bg)
        if not self.coords:
            p.setPen(QColor('white'))
            p.drawText(v.rect(),Qt.AlignmentFlag.AlignCenter,'Chưa có vị trí')
            return
        size=self.fit*self.scale
        center=self.center()+self.pan
        def at(x,y,z=0):
            return center+(self.world(x,y,z)-self.origin)*size
        # Floor lines are projected with the same camera as the rack bases.
        mx=max(x for x,y in self.coords.values())+90
        my=max(y for x,y in self.coords.values())+90
        p.setPen(QPen(QColor('#274965'),.65))
        for x in range(-90,mx+1,45):p.drawLine(at(x,-90),at(x,my))
        for y in range(-90,my+1,45):p.drawLine(at(-90,y),at(mx,y))
        def polygon(points,color,edge=None):
            poly=QPolygonF([at(*a) for a in points])
            p.setPen(QPen(QColor(edge),1) if edge else Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawPolygon(poly)
            return poly
        def block(x,y,z,w,d,h,color,key=None):
            a,b=x-w/2,x+w/2
            c,e=y-d/2,y+d/2
            X=b if sin(radians(self.angle))>=0 else a
            Y=e if cos(radians(self.angle))>=0 else c
            tone=QColor(color)
            faces=[polygon([(X,c,z),(X,e,z),(X,e,z+h),(X,c,z+h)],tone.darker(round(165+20*sin(radians(self.angle))))),
                   polygon([(a,Y,z),(b,Y,z),(b,Y,z+h),(a,Y,z+h)],tone.darker(round(138-12*cos(radians(self.angle))))),
                   polygon([(a,c,z+h),(b,c,z+h),(b,e,z+h),(a,e,z+h)],tone,'#55ffffff')]
            if key is not None:self.hits.extend((key,f) for f in faces)
            return faces[-1]
        keys=sorted(self.coords,key=lambda k:self.world(*self.coords[k]).y())
        for key in keys:
            x,y=self.coords[key]
            polygon([(x-32,y-22),(x+39,y-22),(x+39,y+38),(x-32,y+38)],'#55040e20')
        start,end=getattr(v,"preview_ids",(None,None))
        captions=[]
        for key in keys:
            x,y=self.coords[key]
            zone,shelf,label,first=self.labels[key]
            occupied=any(r['quantity']>0 for r in v.stock[key])
            hits=v.activity.get(key,0)
            color=v.checks.get(key,v.fill_color(key,'#56cdb5' if occupied else '#9cb1c6'))
            if v.heat:
                ratio=hits/max(1,v.peak)
                color=QColor(255,round(232-85*ratio),round(181-115*ratio)) if hits else '#9cb1c6'
            if key in v.matches:color='#73caff'
            if key==v.selected:color='#ffd06a'
            if key==start:color='#74bbff'
            if key==end:color='#ffc04f'
            if v.route and key in v.route:color='#ffac42'
            block(x,y,0,68,60,7,'#7698bc',key)
            level=39 if occupied else 12
            top=block(x,y,7,59,51,level-7,color,key)
            if occupied:
                block(x,y,level,9,51,1,'#60ffffff')
                side=1 if cos(radians(self.angle))>=0 else -1
                front=y+side*25.6
                polygon([(x-4,front,level),(x+4,front,level),(x+4,front,level-9),(x-4,front,level-9)],'#60ffffff')
                if size>.52:
                    polygon([(x-24,front,14),(x-9,front,14),(x-9,front,24),(x-24,front,24)],'#ebf5fa')
                    p.setPen(QPen(QColor('#25485c'),max(.6,size)))
                    for j in (-22,-20,-17,-15,-12):p.drawLine(at(x+j,front,16),at(x+j,front,22))
            if key in v.checks:
                block(x+19,y+12,level,12,12,3,v.checks[key])
            pos=at(x,y,level)
            v.cells[key]=top.boundingRect()
            if size>.76:
                captions.append((pos,label if not v.heat else f'{hits} lượt','#10253f'))
            if first and size>.45:
                captions.append((at(x,y,level)-QPointF(0,34*size+14),zone+' · '+shelf,'#d2e6fc'))
        p.setPen(QColor('#d2e6fc'))
        tags={}
        for key,title in [(start,'Đi'),(end,'Đến')]:
            if key not in v.cells:continue
            pos=v.cells[key].center()
            name=title+' · '+self.labels[key][1]+' / '+self.labels[key][2]
            width=p.fontMetrics().horizontalAdvance(name)+18
            for delta in (-31*size-30,31*size+7,-31*size-56,31*size+33):
                tag=QRectF(max(2,min(v.width()-width-2,pos.x()-width/2)),
                           max(3,min(v.height()-26,pos.y()+delta)),width,23)
                if not any(tag.intersects(rect) for rect,_ in tags.values()):break
            tags[key]=(tag,name)
        occupied_labels=[tag.adjusted(-4,-3,4,3) for tag,_ in tags.values()]
        for pos,label,color in captions:
            bounds=QRectF(pos.x()-p.fontMetrics().horizontalAdvance(label)/2-3,pos.y()-9,p.fontMetrics().horizontalAdvance(label)+6,18)
            if bounds.width()>v.width() or bounds.bottom()<0 or bounds.top()>v.height():continue
            if color=='#d2e6fc':
                shift=max(3-bounds.left(),min(v.width()-3-bounds.right(),0))
                pos=pos+QPointF(shift,0)
                bounds.translate(shift,0)
            if not v.rect().contains(bounds.toAlignedRect()):continue
            if any(r.intersects(bounds) for r in occupied_labels):continue
            occupied_labels.append(bounds)
            if color=='#d2e6fc':
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor('#df10253f'))
                p.drawRoundedRect(bounds,4,4)
            p.setPen(QColor(color))
            p.drawText(QRectF(pos.x()-86,pos.y()-10,172,20),Qt.AlignmentFlag.AlignCenter,label)
        if start in self.coords:
            def marker(key,shade):
                pos=v.cells[key].center()
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(shade),2.6))
                p.drawEllipse(pos,32*size+4,26*size+4)
                tag,name=tags[key]
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(shade))
                p.drawRoundedRect(tag,7,7)
                p.setPen(QColor('#112b43'))
                p.drawText(tag,Qt.AlignmentFlag.AlignCenter,name)
            if end in self.coords:
                a,b=[v.cells[key].center() for key in (start,end)]
                path=QPainterPath(a)
                path.quadTo((a+b)/2-QPointF(0,min(85,(a-b).manhattanLength()*.4)),b)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor('#a80a2037'),6))
                p.drawPath(path)
                p.setPen(QPen(QColor('#ffce70'),2.6,Qt.PenStyle.DashLine))
                p.drawPath(path)
                marker(end,'#ffc04f')
                if v.reveal<1:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(QColor(255,204,112,round(220*(1-v.reveal))),3))
                    p.drawEllipse(b,32*size+v.reveal*26,26*size+v.reveal*26)
            marker(start,'#74bbff')
        if v.route and all(k in self.coords for k in v.route):
            a,b=[v.cells[k].center() for k in v.route]
            path=QPainterPath(a)
            path.quadTo((a+b)/2-QPointF(0,min(94,max(0,min(a.y(),b.y())-26))),b)
            p.setPen(QPen(QColor('#ffce73'),3,Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            # Lift, travel and settle a carton only after confirmation.
            t=v.progress
            fraction=max(0.,min(1.,(t-.12)/.76))
            point=path.pointAtPercent(fraction)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor('#70061626'))
            p.drawEllipse(point,20,7)
            p.save()
            p.translate(point-QPointF(0,7+19*sin(pi*t)))
            def face(color,*corners):
                p.setBrush(QColor(color))
                p.drawPolygon(QPolygonF([QPointF(*xy) for xy in corners]))
            face('#d37629',(-18,-9),(0,0),(0,19),(-18,10))
            face('#99501f',(18,-9),(0,0),(0,19),(18,10))
            face('#ffc66b',(-18,-9),(0,-18),(18,-9),(0,0))
            face('#fff0b8',(-11,-5.5),(-6,-3),(12,-12),(7,-14.5))
            face('#fff0b8',(-11,-5.5),(-6,-3),(-6,4),(-11,1.5))
            p.restore()
            for pos,text in [(a,'Đi'),(b,'Đến')]:
                p.setPen(QColor('#ffdd90'))
                p.drawText(pos+QPointF(17,-10),text)
        elif v.selected in self.coords:
            pos=at(*self.coords[v.selected],32 if v.stock[v.selected] else 10)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor('#ffe198'),2.5))
            radius=32*size+10+18*sin(self.pulse*3.14159)
            p.drawEllipse(pos,radius,radius)
