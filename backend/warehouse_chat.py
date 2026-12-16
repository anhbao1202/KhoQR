"""Read-only answers scoped to the authenticated KhoQR account."""
from datetime import timedelta, timezone
import re

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from backend.assistant import describe, normalize, stock_rows, classify
from backend.models import (Category, CountLine, CountSession, Location, Package,
                            Product, Stock, StockMovement, Transfer, TransferItem, User)
from backend.security import permissions_for

VN = timezone(timedelta(hours=7))
LABEL = {'in': 'nhập kho', 'out': 'xuất kho', 'transfer': 'điều chuyển',
         'count': 'kiểm kê', 'reports': 'báo cáo'}
TRACE = re.compile(r'\b(lich su|hanh trinh|chu trinh|quy trinh cua|truy vet|truy xuat|'
                   r'vong doi|trai qua|duoc chuyen|nhap vao ngay|nhap khi|nhap lan|doi sang|ai da dua|lan dau|dau tien|ban dau|ke nao truoc|'
                   r'ai (da |la nguoi |da dieu |dieu )?(nhap|xuat|chuyen|doi|dat|de|kiem|duyet|thuc hien)|'
                   r'da (duoc )?(nhap|xuat|chuyen|doi|qua)|di doi|doi di|chuyen di|da dieu chuyen|nguoi chuyen|chuyen no|'
                   r'chuyen tu|chuyen den|chuyen sang|luc nao|khi nao|may gio|ngay nao|'
                   r'ngay thang|do ai|boi ai|nguoi thuc hien|nhung dau)\b')


def chat_grants(user):
    # A legacy staff account without a policy has lookup-only access in chat.
    if user.role != 'ADMIN' and user.access is None:
        return []
    return permissions_for(user)


def access_answer(db, user, q):
    """Handle sensitive or mutating requests before retrieval and free-form chat."""
    admin = user.role == 'ADMIN'
    if not q:
        return 'Hãy nhập câu hỏi hoặc mã hàng cần tra cứu.'
    if re.search(r'\b(mat khau|password|token|api key|khoa api|bi mat)\b', q):
        return 'Trợ lý không cung cấp hoặc thay đổi mật khẩu, mã truy cập hay khóa API.'
    if re.search(r'\b(xoa|sua|tao phieu|lap phieu|cap nhat|khoa tai khoan|mo khoa|'
                 r'cap quyen|thu hoi quyen|doi quyen|them nhan vien|them tai khoan|'
                 r'(?:nhap|xuat|chuyen)(?: kho| them)? \d+)\b', q):
        return 'Tôi chỉ tra cứu. Không có dữ liệu nào được thay đổi. Hãy dùng màn hình nghiệp vụ để lập phiếu.'
    own = ' '.join({'tk':'tai khoan','acc':'tai khoan','lm':'lam','dc':'duoc',
                    'j':'gi','mk':'minh','quyenh':'quyen'}.get(word,word) for word in q.split())
    own = re.sub(r'^(?:cho (?:toi|minh) (?:hoi|biet)|xem|kiem tra) ', '', own)
    subject = r'(?:(?:tai khoan )?(?:cua )?(?:toi|minh|nay|dang dung|dang dang nhap|hien tai))'
    capabilities = r'(?:(?:co|the|duoc|phep|lam|nhung|cac|dang|xem|su dung) )*(?:quyen|chuc nang|thao tac|vai tro|lam)? ?(?:gi|nao)(?: vay| the| trong kho)?'
    if (re.fullmatch(subject+' '+capabilities,own)
            or re.fullmatch(r'(?:phan )?quyen (?:cua )?'+subject,own)
            or re.fullmatch(r'(?:tai khoan )?(?:toi|minh|nay) (?:co )?nhung quyen (?:gi|nao)',own)
            or own in ('quyen cua tai khoan nay','phan quyen tai khoan nay','tai khoan nay co nhung quyen han gi')):
        if admin:
            return 'Quản trị viên · xem toàn bộ nghiệp vụ, nhân viên và giá trị tồn kho. Bạn có thể quản lý tài khoản, phân quyền, nhập, xuất, điều chuyển, kiểm kê và xem báo cáo trong ứng dụng. Trợ lý chỉ đọc.'
        rights = ', '.join(LABEL[k] for k in chat_grants(user))
        return 'Quyền của bạn · tra cứu tồn và vị trí' + (', ' + rights if rights else '') + '.'
    ability = re.fullmatch(r'(?:toi|minh|tai khoan nay|tk nay) (?:co )?(?:(?:duoc|the|dc|quyen|phep|xem|lam|lm) )+(nhap kho|xuat kho|kiem ke|dieu chuyen|bao cao)(?: (?:ko|khong|k|duoc|dc|khong vay))*',q)
    if ability:
        allowed = ability[1] in [normalize(LABEL[k]) for k in chat_grants(user)]
        title = next(v for v in LABEL.values() if normalize(v)==ability[1])
        return ('Bạn có quyền ' if allowed else 'Bạn chưa có quyền ') + title + '. Trợ lý chỉ đọc.'
    if q in ('hom nay can lam gi','hom nay toi can lam gi','viec can lam hom nay',
             'hom nay kho co gi can chu y','kho co gi can chu y','can lam gi hom nay'):
        rows = stock_rows(db)
        low = sorted((p for p in rows if p.qty<=p.min_stock),key=lambda p:p.qty/max(1,p.min_stock))
        lines = ['Ưu tiên hôm nay']
        if 'count' in chat_grants(user):
            pending = db.scalar(select(func.count()).select_from(CountSession).where(CountSession.status=='OPEN'))
            if pending:
                lines.append(f'• Kiểm tra {pending} phiếu kiểm kê đang mở.')
        if low:
            codes = ', '.join(p.sku for p in low[:5])
            lines.append(f'• Có {len(low)} mã chạm hoặc dưới ngưỡng tồn. Kiểm tra trước các mã {codes}.')
        if len(lines)==1:
            lines.append('Chưa có cảnh báo trong phạm vi bạn được xem.')
        return '\n'.join(lines)
    if re.search(r'\b(gia tri|don gia|gia von|tri gia|tong tien|gia ban|gia nhap|bao nhieu tien)\b', q):
        if not admin:
            return 'Chỉ quản trị viên được xem giá trị và đơn giá qua trợ lý.'
        if re.search(r'\b(gia ban|gia nhap|gia von)\b',q):
            return 'Kho chỉ lưu đơn giá sản phẩm, chưa tách riêng giá nhập, giá vốn và giá bán.'
        rows = stock_rows(db)
        prices = dict(db.execute(select(Product.id, Product.price_vnd)).all())
        matches = [p for p in rows if f' {normalize(p.sku)} ' in f' {q} ']
        if len(matches)==1:
            p = matches[0]
            price = prices[p.id]
            return f'{p.sku} · {p.name}\nĐơn giá {price:,} ₫ · Giá trị tồn {p.qty*price:,} ₫'
        if re.search(r'\b[a-z]+\d+\b',q) or 'don gia' in q or len(matches)>1:
            return 'Hãy nhập một mã sản phẩm đang hoạt động để xem đơn giá.'
        if 'kho' in q or 'tong' in q:
            total = sum(prices[p.id]*p.qty for p in rows)
            return f'Giá trị toàn kho theo đơn giá hiện tại · {total:,} ₫'
        return 'Hãy nhập mã sản phẩm hoặc hỏi “Giá trị toàn kho”.'
    if 'kiem ke' in q and ('cho duyet' in q or 'dang dem' in q or 'dang mo' in q) and 'lich su' not in q:
        if 'count' not in chat_grants(user):
            return 'Bạn chưa có quyền xem phiếu kiểm kê.'
        lines = []
        for c in db.scalars(select(CountSession).options(selectinload(CountSession.lines))
                            .where(CountSession.status=='OPEN').order_by(CountSession.created_at.desc())):
            done = sum(x.actual is not None for x in c.lines)
            ready = done == len(c.lines)
            if ('cho duyet' in q and not ready) or ('dang dem' in q and ready):
                continue
            lines.append(f"• {c.code} · {done}/{len(c.lines)} dòng · {'Chờ duyệt' if ready else 'Đang đếm'}")
        return '\n'.join([f'{len(lines)} phiếu kiểm kê phù hợp.']+lines[:15])
    return None


def staff(db):
    users = db.scalars(select(User).options(selectinload(User.access))
                       .where(User.role == 'NHAN_VIEN').order_by(User.active.desc(), User.username)).all()
    lines = [f'{sum(u.active for u in users)}/{len(users)} tài khoản nhân viên đang hoạt động.']
    for u in users:
        rights = ', '.join(LABEL[k] for k in chat_grants(u)) or 'chỉ tra cứu'
        status = 'hoạt động' if u.active else 'đã khóa'
        lines.append(f'• {u.full_name} (@{u.username}) · {status} · {rights}')
    return '\n'.join(lines)


def locations(db):
    return {p.id: f'{p.zone} / {p.shelf} / {p.bin}' for p in db.scalars(
        select(Location).order_by(Location.zone, Location.shelf, Location.bin))}


def capacity_answer(db,q,history):
    # Match before generic stock totals. "o" can mean either ô or ở.
    q=' '.join({'dc':'duoc','dk':'duoc','ko':'khong','bn':'bao nhieu',
                'sp':'san pham','bnhiu':'bao nhieu'}.get(w,w) for w in q.split())
    prior=history[-1].reply if history else ''
    continuing=prior.startswith('Chỗ trống · ')
    if re.search(r'\b(lich su|da nhap|da xuat|nhan vien|tai khoan|bao cao|phan quyen|kiem ke|ton thap|sap het)\b',q):
        return None
    scenario=re.search(r'\bmoi o(?: trong)?(?: co the)?(?: chua| xep| de| dung| duoc| toi da| la)* (\d{1,7}) (thung|kien|hop|cai|san pham|pallet|bo|cuon)\b',q)
    follow=continuing and re.fullmatch(
        r'(?:(?:con|the) )?(?:khu \w+|ke \w+|o dau|vi tri nao|o nao|xem tiep|chi tiet)(?: thi sao| nua)?',q)
    vacancies=re.search(r'\b(?:kho|ke|vi tri|o|cho|khu|khu [a-z]|ke [a-z]+\d+) (?:nao )?(?:van |dang )?con trong\b|\b(?:con trong (?:cho|o|vi tri|ke) nao|con (?:vi tri|o|ke|cho) nao trong|cho trong o dau)\b',q)
    strong=vacancies or re.search(r'\b(suc chua|lap day|con cho|du cho|cho trong|o trong nao|o nao trong|vi tri trong|ke trong|kho (?:da |con )?day|'
                     r'(?:xep|chua|de|nhan|chat|bo) (?:duoc |co the |vua )?(?:them|bao nhieu|may|duoc bao nhieu)|'
                     r'(?:o|ke|vi tri) (?:nao )?(?:con |dang )?trong$|bao nhieu o trong|con trong bao nhieu|bao nhieu (?:hang|do|san pham|kien|thung) nua)\b',q)
    candidate=re.search(r'\b(trong|chua|cho|xep|day|nhan them|o da dung|con lai bao nhieu o)\b',q)
    if not (scenario or follow or strong or (candidate and classify(q)=='capacity')):
        return None
    if not strong and not scenario and not follow and re.search(r'\b(trong kho|trong kien|san pham trong|o trong khu|o trong ke)\b',q):
        return None

    zone=re.search(r'\bkhu ([a-z0-9]+)\b',q)
    shelf=re.search(r'\bke ([a-z]+\d+|\d+)\b',q)
    zone=zone[1] if zone and zone[1] not in ('nao','vuc','con','trong') else None
    shelf=shelf[1] if shelf else None
    if continuing and not (zone or shelf) and (scenario or follow) and 'toan kho' not in q:
        scope=normalize(prior.splitlines()[0])
        old_zone=re.search(r'\bkhu (\w+)',scope)
        old_shelf=re.search(r'\bke (\w+)',scope)
        zone=old_zone[1] if old_zone else None
        shelf=old_shelf[1] if old_shelf else None
    def matches(value,kind,code):
        return not code or normalize(value) in (code,kind+' '+code)
    places=[loc for loc in db.scalars(select(Location).order_by(Location.zone,Location.shelf,Location.bin))
            if matches(loc.zone,'khu',zone) and matches(loc.shelf,'ke',shelf)]
    if not places:
        return 'Chưa tìm thấy vị trí trong phạm vi này. Hãy kiểm tra tên khu hoặc mã kệ.'
    used=set(db.scalars(select(Stock.location_id).where(Stock.quantity>0)))
    free=[x for x in places if x.id not in used]
    scope=' / '.join(s for s in ('Khu '+zone.upper() if zone else '', 'Kệ '+shelf.upper() if shelf else '') if s) or 'Toàn kho'
    n=len(free)
    occupied=len(places)-n
    percent=f'{occupied/len(places):.1%}'.replace('.',',')
    lines=['Chỗ trống · '+scope,
           f'Còn {n}/{len(places)} ô trống. {occupied} ô đã có hàng ({percent} số ô).']
    for loc in free[:6]:
        lines.append(f'• {loc.zone} / {loc.shelf} / {loc.bin}')
    if n>6:
        lines.append(f'Còn {n-6} ô trống khác. Hỏi theo từng khu để xem chi tiết.')
    if vacancies and not scenario and not re.search(r'\b(chua|xep|them|du|dinh muc)\b',q):
        return '\n'.join(lines)
    if scenario:
        size=int(scenario[1])
        unit={'thung':'thùng','kien':'kiện','hop':'hộp','cai':'cái','san pham':'sản phẩm',
              'pallet':'pallet','bo':'bộ','cuon':'cuộn'}[scenario[2]]
        lines.append(f'Theo giả định của bạn, {n} ô trống × {size} {unit}/ô = {n*size} {unit}. Chỉ tính các ô trống.')
    else:
        lines.append('Chưa có định mức sức chứa từng ô nên chưa thể tính chính xác số sản phẩm xếp thêm.')
        if free:
            lines.append('Bạn có thể hỏi tiếp “Nếu mỗi ô trống chứa 20 thùng thì sao?”')
    lines.append('Ô đã có hàng vẫn có thể còn chỗ.')
    return '\n'.join(lines)


def layout(db):
    places = locations(db)
    used = select(Stock.location_id).where(Stock.quantity > 0)
    occupied = set(db.scalars(used))
    free = [v for k, v in places.items() if k not in occupied]
    n = func.count(func.distinct(Stock.location_id))
    spread = db.execute(select(Product.sku, Product.name, n).join(Stock)
                        .where(Product.active.is_(True), Stock.quantity > 0)
                        .group_by(Product.id).having(n > 1).order_by(n.desc(), Product.sku).limit(5))
    lines = [f'{len(free)}/{len(places)} ô chưa có tồn kho.']
    lines.extend(f'• {p}' for p in free[:3])
    for sku, name, count in spread:
        lines.append(f'• {sku} · {name} nằm ở {count} ô. Cân nhắc gom các kiện cùng lô.')
    lines.append('Kiểm tra sức chứa và điều kiện bảo quản trước khi chuyển. Ưu tiên hàng xuất thường xuyên gần lối lấy hàng.')
    return '\n'.join(lines)


def timeline(db, user, product, package, page, focus):
    grants = chat_grants(user)
    if focus:
        if focus not in grants:
            return f'Bạn chưa có quyền xem lịch sử {LABEL[focus]}.'
        grants = [focus]
    admin = user.role == 'ADMIN'
    allowed = [LABEL[k] for k in grants if k != 'reports']
    if not allowed:
        return 'Bạn chưa có quyền xem lịch sử nghiệp vụ. Bạn vẫn có thể hỏi vị trí và số lượng hiện có.'
    places = locations(db)
    packages = dict(db.execute(select(Package.id, Package.code).where(Package.product_id == product.id)).all())
    actors = {}
    events = []

    def scope(stmt, line):
        stmt = stmt.where(line.product_id == product.id)
        return stmt.where(line.package_id == package.id) if package else stmt

    def add(at, ref, actor, pid, action):
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        at = at.astimezone(VN)
        detail = f'{at:%d/%m/%Y %H:%M:%S} · {action}'
        if pid and not package:
            detail += f' · kiện {packages.get(pid, "?")}'
        detail += f' · {ref}'
        if admin:
            if actor not in actors:
                u = db.get(User, actor)
                actors[actor] = f'{u.full_name} (@{u.username})' if u else 'không rõ'
            detail += f' · {actors[actor]}'
        events.append((at, detail))

    kinds = {'IN': ('in', 'Nhập'), 'OUT': ('out', 'Xuất'), 'ADJUST': ('count', 'Điều chỉnh')}
    actions = [key for key, (grant, _) in kinds.items() if grant in grants]
    movements = select(StockMovement).where(StockMovement.action.in_(actions)).order_by(StockMovement.id)
    first_in = None
    for m in db.scalars(scope(movements, StockMovement)):
        label = kinds[m.action][1]
        add(m.created_at, m.reference, m.user_id, m.package_id,
            f'{label} {m.delta:+} {product.unit.lower()} tại {places[m.location_id]}')
        if m.action == 'IN' and (not first_in or events[-1][0] < first_in[0]):
            first_in = events[-1]

    # Each transfer has two ledger entries. Use its original line to keep both endpoints together.
    if 'transfer' in grants:
        stmt = select(Transfer, TransferItem).join(TransferItem)
        for t, item in db.execute(scope(stmt, TransferItem)):
            add(t.created_at, t.code, t.created_by, item.package_id,
                f'Chuyển {item.quantity} {product.unit.lower()} từ {places[item.from_location_id]} → {places[item.to_location_id]}')
    if 'count' in grants:
        stmt = select(CountSession, CountLine).join(CountLine)
        for c, line in db.execute(scope(stmt, CountLine)):
            actual = line.actual if line.actual is not None else 'chưa đếm'
            add(c.created_at, c.code, c.created_by, line.package_id,
                f'Mở kiểm kê tại {places[line.location_id]} (sổ {line.expected}, thực đếm {actual})')

    events.sort(key=lambda entry: entry[0])
    title = f'Kiện {package.code}' if package else product.sku
    lines = [f'{title} · {product.name} · Lịch sử (UTC+7)']
    if not package:
        lines.append('Gồm mọi lô của mã này. Hỏi theo mã kiện để theo dõi riêng.')
    if focus:
        lines.append(f'Đang lọc theo nghiệp vụ {LABEL[focus]}.')
    if admin:
        lines.append('Tên hiển thị là tài khoản ghi phiếu, có thể khác người trực tiếp xếp hàng.')
    else:
        lines.append('Chỉ hiện ' + ', '.join(allowed) + '. Tên người thao tác chỉ dành cho quản trị viên.')
    if 'in' in grants:
        lines.append('Lần nhập đầu tiên ghi nhận · ' + first_in[1] if first_in else 'Chưa có phiếu nhập cho mã này.')
    if not events:
        return '\n'.join(lines + ['Không có giao dịch trong phạm vi được xem.'])
    pages = (len(events) + 11) // 12
    page = min(page, pages)
    lines.append(f'{len(events)} sự kiện · mới nhất trước · trang {page}/{pages}')
    lines.extend('• ' + detail for _, detail in events[::-1][(page-1)*12:page*12])
    if page < pages:
        kind = ' ' + LABEL[focus] if focus else ''
        lines.append(f'Gõ “Lịch sử{kind} {title} trang {page+1}” để xem tiếp.')
    return '\n'.join(lines)


def lookup(db, user, q, history):
    decision = access_answer(db,user,q)
    if decision is not None:
        return decision
    if re.fullmatch(r'(?:(?:trong|toan) )?kho (?:hien )?(?:co|con|dang co) (?:bao nhieu|may|bn) (?:loai |ma )?(?:san pham|mat hang|sp|kien hang)',q):
        from backend.assistant import answer
        return answer(db,'Tổng quan kho')
    if q in ('trong kho con gi','kho con gi','trong kho co gi'):
        q='danh sach san pham'
    operations=operational_answer(db,user,q)
    if operations is not None:return operations
    space=capacity_answer(db,q,history)
    if space is not None:return space
    if re.fullmatch(r'(?:kho )?con .+ (?:khong|ko|k)',q):
        q='san pham '+re.sub(r' (?:nao )?(khong|ko|k)$','',q.split('con ',1)[1])
    if history and re.fullmatch(r'(?:con|cai|chiec|loai) .+ (?:ay|do|kia)',q):
        q='san pham '+q.split(' ',1)[1].rsplit(' ',1)[0]
    trace = bool(TRACE.search(q) or re.search(r'\b(ai da|ai la nguoi|ai vua|nguoi nhap|nguoi xuat|doi qua|chuyen qua|chuyen luc|dich chuyen|duoc doi|tung o|ke dau|nhap ngay|xuat ngay|nhap luc|xuat luc)\b', q))
    if history and q in ('ai lam', 'con ai', 'ai vay', 'ai de', 'con dieu chuyen', 'con xuat kho', 'con nhap kho'):
        trace = True
    if re.search(r'\b(nhan vien|nhan su|tai khoan|nguoi dung|phan quyen|thu kho|danh sach nv|cac nv|nhan cong|employees|staff|users)\b', q) and not (
            trace and 'ai' in q.split()):
        return staff(db) if user.role == 'ADMIN' else 'Chỉ quản trị viên được xem danh sách nhân viên và phân quyền.'
    if not trace and re.search(r'\b(lich su phieu|nhat ky|nguoi lap phieu|nguoi thao tac)\b', q):
        return 'Hãy hỏi “Lịch sử” kèm mã sản phẩm hoặc mã kiện để xem nghiệp vụ theo quyền.'
    if re.search(r'\b(phan bo|bo tri|sap xep|quy hoach)\b', q) and 'kho' in q:
        return layout(db)
    # Resolve short category names and follow-ups against the live catalogue.
    q=re.sub(r'\bngoai vy\b','ngoai vi',q)
    short=re.sub(r'^(?:con |nhom |danh muc )| (?:thi sao|trang \d+)$','',q)
    if not trace and 2 <= len(short.split()) <= 6 and not re.search(r'\d',short):
        titles=[normalize(name) for name in db.scalars(select(Category.name))]
        if any(' '+short+' ' in ' '+title+' ' for title in titles):
            q='san pham '+q.replace('danh muc ','')
    listing = re.search(r'\b(san pham|mat hang|danh sach|liet ke|hien co|dang co|co nhung|con hang)\b', q)
    if q in ('kho co gi', 'co hang gi', 'kho co nhung gi'):
        listing = True
    if not trace and (not listing or re.search(
            r'\b(sap het|het hang|thap|nguong|nhap|xuat|top|ban chay|bao nhieu|tong quan|phan tich|kiem ke)\b', q)):
        return None

    page_match = re.search(r'\btrang (\d{1,6})\b', q)
    page = max(1, int(page_match[1])) if page_match else 1
    q = re.sub(r'\btrang \d+\b', '', q).strip()
    rows = stock_rows(db)
    packages = db.scalars(select(Package).where(Package.active.is_(True))).all()

    def by_code(text):
        def contains(code):
            return f' {normalize(code)} ' in f' {text} '
        matches = [k for k in packages if contains(k.code)]
        pkg = max(matches, key=lambda k: len(k.code), default=None)
        if pkg:
            return [p for p in rows if p.id == pkg.product_id], pkg
        return [p for p in rows if contains(p.sku)], None

    products, pkg = by_code(q)
    explicit = bool(products or pkg)
    if not explicit:
        clean = TRACE.sub(' ', q)
        clean = re.sub(r'\b(san pham|mat hang|danh sach|liet ke|kiem tra|nhan vien|'
                       r'cho toi|trong kho|hien tai|hien co|dang co|con hang|danh muc|'
                       r'dieu chuyen|kiem ke|nhap kho|xuat kho|vi tri|bao gio|'
                       r'nguoi nao|thoi gian|tu ke|tu o|tat ca|ke nao|san pham nay)\b', ' ', clean)
        ignore = ('cac co hay giup minh toi tim xem hoi muon biet ve cua ma nhom loai nhung gi nao la '
                  'hang kho o dau nay do no ay da duoc ai nguoi de dat luc vao khi ngay thang nam gio '
                  'dung roi r no ay kia the truoc day va sau den di doi sang chuyen nhap xuat ra sao kien cho qua con the thi tung lam vay')
        words = set(clean.split()) - set(ignore.split())
        # Keep both terms of 'gia dụng' when removing filler verbs like 'dùng'.
        if ' gia dung ' in ' '+clean+' ':
            words.update(('gia','dung'))
        if words:
            categories = dict(db.execute(select(Product.id, Category.name).join(Category)).all())
            grouped = [p for p in rows if words <= set(normalize(categories[p.id]).split())]
            products = grouped or [p for p in rows if words <= set(normalize(p.name+' '+categories[p.id]).split())]
        elif trace and history:
            # History identifies a subject only. Fetch all facts and rights afresh.
            for turn in reversed(history):
                previous = turn.reply.split(' · ', 1)[0].split('\n', 1)[0]
                products, pkg = by_code(normalize(previous))
                if products or pkg:break
        elif not trace:
            products = rows
    if trace:
        if len(products) == 1:
            patterns = {'in': r'\bnhap\b', 'out': r'\bxuat\b',
                        'transfer': r'\b(chuyen|doi di|doi den|di doi|duoc doi)\b',
                        'count': r'\b(kiem ke|dieu chinh)\b'}
            requested = [key for key, pattern in patterns.items() if re.search(pattern, q)]
            focus = requested[0] if len(requested) == 1 and not re.search(
                r'\b(chu trinh|trai qua|hanh trinh|vong doi|toan bo|truy xuat)\b', q) else None
            return timeline(db, user, products[0], pkg, page, focus)
        if not products:
            return 'Chưa xác định được mặt hàng. Hãy nhập “Lịch sử” kèm mã sản phẩm hoặc mã kiện.'
    elif explicit and len(products) == 1 and not pkg:
        return describe(db, products[0])
    elif pkg:
        return None
    elif 'con hang' in q:
        products = [p for p in products if p.qty > 0]
    if not products:
        return 'Không tìm thấy sản phẩm phù hợp trong kho. Hãy thử tên ngắn hơn hoặc mã sản phẩm.'
    if len(products) == 1:
        return describe(db, products[0])
    pages = (len(products)+11)//12
    page = min(page, pages)
    lines = [f'{len(products)} loại sản phẩm · trang {page}/{pages}']
    lines.extend(f'• {p.sku} · {p.name} — {p.qty:,} {p.unit.lower()}' for p in products[(page-1)*12:page*12])
    if page < pages:
        lines.append(f'Lặp lại câu hỏi kèm “trang {page+1}” để xem tiếp.')
    lines.append('Nhập “Lịch sử” kèm một mã để xem từng giao dịch.')
    return '\n'.join(lines)


def operational_answer(db,user,q):
    from backend.workflows import spaces,work_list
    from datetime import datetime
    if re.search(r'con chua|suc chua|xep them|de them|chua them|xep o dau|cat o dau|de o dau|con cho|chua duoc',q):
        rows=spaces(db)
        if rows:
            codes=[p.sku for p in db.scalars(select(Product)) if ' '+normalize(p.sku)+' ' in ' '+q+' ']
            if len(codes)>1:return 'Hãy chọn một mã để kiểm tra sức chứa.'
            if not codes and re.search(r'\b[a-z]+\d+\b',q):return 'Chưa xác định được mã hàng. Hãy kiểm tra lại SKU.'
            if codes:
                rows=[r for r in rows if r['sku']==codes[0]]
                if not rows:return 'Chưa đặt định mức cho '+codes[0]+'. Chưa thể tính số lượng chứa thêm.'
            elif 'suc chua' not in q:return 'Bạn muốn xếp mã sản phẩm nào? Hãy gửi kèm SKU.'
            rows.sort(key=lambda r:r['limit']-r['used'],reverse=True)
            lines=['Chỉ tính các ô đã đặt định mức.']
            if codes:
                remaining=sum(x['limit']-x['used'] for x in rows)
                lines.insert(0,f"{codes[0]} · Còn chứa {remaining} {rows[0]['unit']}.")
                wanted=re.search(r'\b(\d{1,9})\b',q)
                if wanted and int(wanted[1])>remaining:lines.append('Không đủ chỗ theo định mức đã biết.')
            return '\n'.join(lines+[f"• {x['label']} · {x['sku']} còn {x['limit']-x['used']} {x['unit']}" for x in rows[:6]])
    if re.search(r'nhiem vu|viec cua toi|cong viec|don cho duyet|viec duoc giao',q):
        rows=[x for x in work_list(db,user) if x['status'] in ('OPEN','ACTIVE','REVIEW') and
              ('cua toi' not in q or x['mine']) and ('cho duyet' not in q or x['status']=='REVIEW')]
        state={'OPEN':'Mới','ACTIVE':'Đang làm','REVIEW':'Chờ duyệt'}
        return '\n'.join([f'{len(rows)} việc chưa hoàn tất.']+[f"• #{x['id']} {x['title']} · {state[x['status']]} {x['owner']}" for x in rows[:8]])
    if re.search(r'hieu suat nhan vien|thong ke theo nhan vien|ai lam nhieu',q):
        if user.role!='ADMIN':return 'Chỉ quản trị viên được xem thống kê nhân viên.'
        pairs=db.execute(select(User.full_name,func.count(StockMovement.id)).join(StockMovement,User.id==StockMovement.user_id)
            .where(StockMovement.created_at>=datetime.now(timezone.utc)-timedelta(days=30)).group_by(User.id)
            .order_by(func.count(StockMovement.id).desc()).limit(10))
        return '\n'.join(['Dòng biến động 30 ngày theo tài khoản ghi nhận. Một lần chuyển có hai dòng.']+[f'• {name} · {n}' for name,n in pairs])
    if re.search(r'goi y nhap hang|can mua them|de xuat dat hang|nhap bu',q):
        if 'reports' not in chat_grants(user):return 'Bạn chưa có quyền xem báo cáo.'
        needs=[f'• {x.sku} · thêm {x.min_stock-x.qty} {x.unit}' for x in stock_rows(db) if x.min_stock>x.qty]
        return '\n'.join(['Nháp nhập bù tới ngưỡng tối thiểu. Chưa trừ đơn đang chờ, chưa ghi phiếu.']+(needs[:10] or ['Không có mã dưới ngưỡng.']))
