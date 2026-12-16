"""Sidebar widgets. Navigation uses the same role checks as the pages."""
from PySide6.QtCore import Qt,QSize,QTimer,QPoint
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import (QPushButton,QLabel,QMenu,QLineEdit,QHBoxLayout,
                               QVBoxLayout,QFrame,QScrollArea,QWidget)
from desktop.theme import icon
from backend.jobs import profile
from desktop.dashboard import label
from desktop.views import fold
from desktop.motion import animate


class NavButton(QPushButton):
    def __init__(self,key,title):
        super().__init__(title)
        self.setObjectName('nav')
        self.key=key
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(19,19))
        self.badge=QLabel(self)
        self.badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setFixedSize(26,20)
        self.badge.setStyleSheet('background:#ffd078;color:#132942;border-radius:9px;font-size:11px;font-weight:800;')
        self.badge.hide()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.badge.move(self.width()-35,(self.height()-20)//2)

    def enterEvent(self,event):
        super().enterEvent(event)
        animate(self,'_pop',200,lambda t:self.setIconSize(QSize(19,19)*(1+.15*(1-abs(2*t-1)))))


def sync_badges(w,data):
    for key,metric in [('stock','low_stock_count'),('count','pending')]:
        b=w._buttons.get(key)
        if not b:continue
        n=data.get(metric,0)
        b.badge.setText(str(n) if n<100 else '99+')
        b.badge.setVisible(bool(n) and not w.compact)
        b.setToolTip(b.accessibleName()+(f' · {n} '+('mã cần chú ý' if key=='stock' else 'phiếu chờ duyệt') if n else ''))


def filter_menu(w):
    term=fold(w.nav_search.text().strip()) if not w.compact else ''
    if getattr(w.marker,'_slide',None):w.marker._slide.stop()
    w.marker.hide()
    for header,keys in w.groups:
        visible=False
        for k in keys:
            b=w._buttons[k]
            match=not term or term in fold(b.accessibleName()) or term in fold(header.text())
            visible|=match
            b.setVisible(match and (w.compact or bool(term) or header.isChecked()))
            b.badge.setVisible(bool(b.badge.text()) and b.badge.text()!='0' and not w.compact)
        header.setVisible(visible and not w.compact and len(keys)>1)
    w.empty.setVisible(not any(not b.isHidden() for b in w._buttons.values()))


def install_menu(w,side):
    w.nav_search=QLineEdit()
    w.nav_search.setAccessibleName('Tìm chức năng')
    w.nav_search.setObjectName('navSearch')
    w.nav_search.setClearButtonEnabled(True)
    w.nav_search.addAction(icon('search','#b2c8df'),QLineEdit.ActionPosition.LeadingPosition)
    side.addWidget(w.nav_search)
    area=w.nav_scroll=QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setObjectName("navScroll")
    bar=area.verticalScrollBar()
    hide_bar=QTimer(area)
    hide_bar.setSingleShot(True)
    def paint_bar(active):
        color='#557796' if active else 'transparent'
        bar.setStyleSheet('QScrollBar:vertical{width:5px;background:transparent;}'
                          'QScrollBar::handle:vertical{min-height:25px;border-radius:2px;background:'+color+';}'
                          'QScrollBar::handle:vertical:hover{background:#7792ae;}')
    def scroll_changed(value):
        paint_bar(True)
        hide_bar.start(900)
    hide_bar.timeout.connect(lambda:paint_bar(False))
    bar.valueChanged.connect(scroll_changed)
    paint_bar(False)
    inner=QWidget()
    inner.setObjectName('transparent')
    nl=QVBoxLayout(inner)
    nl.setContentsMargins(0,4,2,0)
    nl.setSpacing(2)
    w.marker=QFrame(inner)
    w.marker.setStyleSheet('background:#ffb340;border-radius:2px')
    w.marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    if getattr(w.marker,'_slide',None):w.marker._slide.stop()
    w.marker.hide()
    names=dict(w.NAV)
    w.groups=[]
    for group,keys in w.GROUPS:
        keys=[k for k in keys if w.can_open(k)]
        if not keys:continue
        header=QPushButton(group)
        header.setObjectName('groupToggle')
        header.setCheckable(True)
        header.setChecked(group!='HỆ THỐNG' or len(keys)==1)
        header.setCursor(Qt.CursorShape.PointingHandCursor)
        header.setAccessibleName(group)
        def toggle(on,b=header):
            b.setIcon(icon('minus' if on else 'add','#a4c1db'))
            filter_menu(w)
        header.setIcon(icon('minus' if header.isChecked() else 'add','#a4c1db'))
        header.setIconSize(QSize(13,13))
        header.toggled.connect(toggle)
        nl.addWidget(header)
        w.groups.append((header,keys))
        for key in keys:
            btn=NavButton(key,names[key])
            btn.clicked.connect(lambda checked=False,k=key:w.show_page(k))
            nl.addWidget(btn)
            w._buttons[key]=btn
    w.empty=label('Không tìm thấy chức năng','#bcd3e9',11)
    nl.addWidget(w.empty)
    nl.addStretch()
    area.setWidget(inner)
    side.addWidget(area,1)
    w.nav_search.textChanged.connect(lambda:filter_menu(w))
    def go():
        first=next((b for b in w._buttons.values() if not b.isHidden()),None)
        if first:
            w.nav_search.clear()
            first.click()
            first.setFocus()
    w.nav_search.returnPressed.connect(go)
    def search():
        w.set_compact(False)
        w.nav_search.setFocus()
        w.nav_search.selectAll()
    w.search_shortcut=QShortcut(QKeySequence('Ctrl+K'),w)
    w.search_shortcut.activated.connect(search)
    w.nav_search.setPlaceholderText('Tìm chức năng   Ctrl+K')
    install_account(w,side)


def install_account(w,side):
    w.identity=QFrame()
    w.identity.setObjectName('identity')
    row=QHBoxLayout(w.identity)
    row.setContentsMargins(9,10,8,10)
    row.setSpacing(8)
    full=w.api.user['full_name']
    words=full.split()
    initials=''.join(word[0] for word in words[-2:]).upper() or 'K'
    avatar=QLabel(initials)
    avatar.setTextFormat(Qt.TextFormat.PlainText)
    avatar.setFixedSize(36,36)
    avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
    avatar.setObjectName('accountAvatar')
    row.addWidget(avatar)
    details=QVBoxLayout()
    details.setSpacing(3)
    name=label(full,'#ffffff',12,700)
    name.setWordWrap(True)
    name.setMinimumWidth(0)
    name.setToolTip(full)
    details.addWidget(name)
    title=label(profile(w.api.user)['title'],'#ffd078',11)
    title.setWordWrap(True)
    details.addWidget(title)
    row.addLayout(details,1)
    menu=QMenu(w)
    menu.setObjectName('profilePopup')
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    menu.setMinimumWidth(224)
    username=w.api.user.get('username') or full
    caption=menu.fontMetrics().elidedText('@'+username,Qt.TextElideMode.ElideRight,160)
    menu.addAction(icon('users','#96b8db'),caption.replace('&','&&')).setEnabled(False)
    menu.addSeparator()
    settings=menu.addAction(icon('settings','#ffca76'),'Cài đặt',lambda:w.show_page('settings'))
    menu.addAction(icon('logout','#ffad9c'),'Đăng xuất',w.logout)

    def show_profile():
        anchor=w.account_short if w.account_short.isVisible() else w.identity
        menu.popup(anchor.mapToGlobal(QPoint(0,-menu.sizeHint().height()-8)))
        menu.setActiveAction(settings)

    for compact in (False,True):
        opt=QPushButton(initials if compact else '•••')
        opt.setObjectName('accountShort' if compact else 'accountMenu')
        opt.setAccessibleName('Menu tài khoản · '+full)
        opt.setToolTip(full+' · Cài đặt và đăng xuất')
        opt.setCursor(Qt.CursorShape.PointingHandCursor)
        opt.clicked.connect(show_profile)
        if compact:
            w.account_short=opt
            opt.setFixedHeight(44)
        else:
            opt.setFixedSize(32,32)
            row.addWidget(opt)
    side.addWidget(w.identity)
    side.addWidget(w.account_short)
