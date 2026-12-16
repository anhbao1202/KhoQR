"""Local Vietnamese intent retrieval. All answers come from read-only inventory queries."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from backend.dashboard import ZONE
from math import log, sqrt
import re
import unicodedata

from sqlalchemy import func, select

from backend.models import Location, Package, Product, Receipt, Stock, StockMovement, Unit


def normalize(text):
    raw = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ' '.join(re.findall('[a-z0-9]+', ''.join(c for c in raw if not unicodedata.combining(c))))


EXAMPLES = {
    'capacity': [
        'Kho còn để được bao nhiêu sản phẩm nữa', 'Kho có thể xếp thêm bao nhiêu đồ',
        'Sức chứa còn lại của kho', 'Nhà kho còn chỗ chứa hàng không',
        'Còn trống bao nhiêu ô', 'Ô nào chưa có hàng', 'Kho đã đầy chưa',
        'Vị trí nào đang trống', 'Kệ nào còn chỗ', 'Kho chứa thêm được mấy kiện',
        'Xếp vừa thêm bao nhiêu thùng', 'Tỷ lệ lấp đầy kho', 'Còn chỗ để hàng ở đâu',
        'Khu nào còn ô trống', 'Còn bao nhiêu vị trí trống', 'Diện tích trống còn lại',
        'Kho còn đủ chỗ nhập thêm hàng không', 'Kho còn bao nhiêu chỗ',
        'Tìm ô trống để xếp hàng', 'Kho có bao nhiêu ô đã dùng',
        'Kho còn nhận thêm được bao nhiêu hàng', 'Kho còn bao nhiêu phần trăm trống'],
    'low': ['Hàng nào sắp hết', 'Cảnh báo tồn kho', 'Sản phẩm dưới ngưỡng tối thiểu',
            'Mặt hàng nào cần nhập thêm', 'Hàng tồn thấp', 'Cần bổ sung gì', 'Hàng sắp hết'],
    'empty': ['Mặt hàng nào đã hết', 'Đã hết hàng', 'Tồn bằng 0', 'Không còn hàng'],
    'summary': ['Tổng quan kho', 'Kho có bao nhiêu sản phẩm', 'Tổng tồn kho', 'Tồn kho theo đơn vị',
                'Kho có bao nhiêu kiện hàng', 'Tóm tắt kho', 'Thống kê kho hàng'],
    'activity': ['Nhập xuất tháng này', 'Hôm nay nhập bao nhiêu phiếu', 'Xuất kho tháng trước',
                 'Tháng này nhập và xuất bao nhiêu', 'Biến động kho hôm nay', 'Phiếu nhập xuất'],
    'top': ['Mặt hàng xuất nhiều nhất', 'Top sản phẩm xuất kho', 'Hàng bán chạy nhất',
            'Sản phẩm được xuất nhiều nhất tháng này'],
    'help': ['Xin chào', 'Trợ giúp', 'Bạn làm được gì', 'Hướng dẫn sử dụng'],
}


def terms(text):
    words = normalize(text).split()
    return Counter(words + [a+' '+b for a,b in zip(words,words[1:])])


# Cosine nearest neighbour over word and bigram TF-IDF vectors.
_CORPUS = [(key,terms(example)) for key,examples in EXAMPLES.items() for example in examples]
_DF = Counter(word for _,doc in _CORPUS for word in doc)


def vector(doc):
    weights = {t:n*(1+log((1+len(_CORPUS))/(1+_DF[t]))) for t,n in doc.items()}
    norm = sqrt(sum(w*w for w in weights.values())) or 1
    return {t:w/norm for t,w in weights.items()}


_INDEX = [(key,vector(doc)) for key,doc in _CORPUS]


def classify(text):
    query = vector(terms(text))
    score,intent = max((sum(v*query.get(t,0) for t,v in doc.items()),key) for key,doc in _INDEX)
    return intent if score >= 0.35 else None


def stock_rows(db):
    return db.execute(
        select(Product.id,Product.sku,Product.name,Product.min_stock,Unit.name.label('unit'),
               func.coalesce(func.sum(Stock.quantity),0).label('qty'))
        .join(Unit,Unit.id==Product.unit_id).outerjoin(Stock,Stock.product_id==Product.id)
        .where(Product.active.is_(True)).group_by(Product.id,Unit.name).order_by(Product.sku)
    ).all()


def period(q):
    now = datetime.now(ZONE)
    month = now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    if 'hom nay' in q or 'hom qua' in q:
        start = now.replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=int('hom qua' in q))
        return start,start+timedelta(days=1),start.strftime('%d/%m/%Y')
    if 'thang truoc' in q:
        start = (month-timedelta(days=1)).replace(day=1)
        return start,month,start.strftime('%m/%Y')
    return month,(month+timedelta(days=32)).replace(day=1),month.strftime('%m/%Y')


def activity(db,q,top,product=None):
    start,end,title = period(q)
    start,end = start.astimezone(timezone.utc),end.astimezone(timezone.utc)
    if top:
        total = func.sum(-StockMovement.delta).label('total')
        rows = db.execute(select(Product.sku,Product.name,Unit.name,total)
            .select_from(StockMovement).join(Product,Product.id==StockMovement.product_id)
            .join(Unit,Unit.id==Product.unit_id)
            .where(StockMovement.action=='OUT',StockMovement.created_at>=start,StockMovement.created_at<end)
            .group_by(Product.id,Unit.name).order_by(total.desc(),Product.sku).limit(5)).all()
        if not rows:
            return f'Chưa có lượt xuất kho trong kỳ {title}.'
        return f'Xuất nhiều nhất · {title} (theo số lượng)\n'+'\n'.join(
            f'{i}. {sku} · {name} — {qty:,} {unit.lower()}' for i,(sku,name,unit,qty) in enumerate(rows,1))
    query = select(StockMovement.action,func.count(),func.sum(StockMovement.delta)).where(
        StockMovement.created_at>=start,StockMovement.created_at<end,StockMovement.action.in_(['IN','OUT']))
    if product:
        query = query.where(StockMovement.product_id==product.id)
    values = {k:(n,abs(v)) for k,n,v in db.execute(query.group_by(StockMovement.action))}
    incoming,outgoing = (values.get(kind,(0,0)) for kind in ('IN','OUT'))
    if product:
        return (f'{product.sku} · {product.name} · {title}\n'
                f'Nhập {incoming[1]:,} {product.unit.lower()} · Xuất {outgoing[1]:,} {product.unit.lower()}')
    receipts = dict(db.execute(select(Receipt.kind,func.count()).where(
        Receipt.created_at>=start,Receipt.created_at<end).group_by(Receipt.kind)).all())
    return (f'Nhập xuất · {title}\nNhập {receipts.get("IN",0)} phiếu ({incoming[0]} lượt)'
            f'\nXuất {receipts.get("OUT",0)} phiếu ({outgoing[0]} lượt)'
            '\nMỗi dòng hàng trên phiếu được tính là một lượt.')


def describe(db,product):
    places = db.execute(select(Location.zone,Location.shelf,Location.bin,Stock.quantity,Package.code)
        .select_from(Stock).join(Location,Location.id==Stock.location_id)
        .outerjoin(Package,Package.id==Stock.package_id)
        .where(Stock.product_id==product.id,Stock.quantity>0).order_by(Location.id)).all()
    lines = [f'{product.sku} · {product.name}',f'Còn {product.qty:,} {product.unit.lower()} · Ngưỡng tối thiểu {product.min_stock}']
    for zone,shelf,bin_name,qty,code in places[:10]:
        lines.append(f'• {zone} / {shelf} / {bin_name} — {qty:,} ({code or "hàng rời"})')
    if len(places)>10:
        lines.append(f'Còn {len(places)-10} dòng khác trong mục Tồn kho.')
    return '\n'.join(lines)


HELP = ('Tôi có thể tra tồn và vị trí theo mã hoặc tên sản phẩm, liệt kê hàng sắp hết, '
        'thống kê nhập xuất và tìm hàng xuất nhiều. Thử hỏi “Tổng quan kho” hoặc “Chuột còn bao nhiêu?”.')


REPORT_DENIED = 'Bạn cần quyền báo cáo để xem thống kê giao dịch.'


def answer(db,question,*,allow_reports=False):
    q = normalize(question)
    if not q:
        return HELP
    if re.search(r'\b(xoa|sua|tao phieu|cap nhat|duyet|doi mat khau|dieu chuyen|ghi nhan|(?:nhap|xuat)(?: kho| them)? \d+)\b',q):
        return 'Tôi chỉ tra cứu. Không có dữ liệu nào được thay đổi. Hãy dùng màn hình nghiệp vụ để lập phiếu.'
    if re.search(r'\b(thang \d+|nam \d+|tuan|quy|ngay \d+|nam nay|nam truoc)\b',q):
        return 'Tôi hỗ trợ hôm nay, hôm qua, tháng này và tháng trước. Bạn muốn xem kỳ nào?'
    if q in ('hang ton kho','ton kho','tong ton','tong quan','thong ke'):
        intent='summary'
    elif re.search(r'\b(sap het|duoi nguong|can nhap|ton thap|can bo sung|canh bao)\b',q):
        intent='low'
    elif 'het hang' in q or 'ton bang 0' in q:
        intent='empty'
    elif 'nhieu nhat' in q or 'ban chay' in q or 'top' in q.split():
        intent='top' if 'xuat' in q or 'ban chay' in q else None
    elif 'nhap' in q.split() or 'xuat' in q.split():
        intent='activity'
    else:
        intent=classify(q)
    if intent in ('activity', 'top') and not allow_reports:
        return REPORT_DENIED
    # Recognize full package codes, including scanned and hyphenated ones.
    packages = db.execute(select(Package.id,Package.code,Product.name,Unit.name.label('unit'))
        .select_from(Package).join(Product,Product.id==Package.product_id)
        .join(Unit,Unit.id==Product.unit_id)
        .where(Package.active.is_(True),Product.active.is_(True))).all()
    package=next((p for p in packages if normalize(p.code) and f' {normalize(p.code)} ' in f' {q} '),None)
    if package:
        place=db.execute(select(Stock.quantity,Location.zone,Location.shelf,Location.bin)
            .select_from(Stock).join(Location,Stock.location_id==Location.id)
            .where(Stock.package_id==package.id,Stock.quantity>0)).first()
        if not place:
            return f'Kiện {package.code} · {package.name} hiện không có hàng tồn.'
        return (f'Kiện {package.code} · {package.name} — {place.quantity:,} {package.unit.lower()}\n'
                f'{place.zone} / {place.shelf} / {place.bin}')
    rows=stock_rows(db)
    matches=[p for p in rows if normalize(p.sku) and f' {normalize(p.sku)} ' in f' {q} ']
    if not matches:
        ignore = ('cho toi hoi xem kiem tra tim cuu ton kho con bao nhieu cai o dau vi tri nao ma san pham '
                  'hang gi la cua trong co va dang hien tai ke duoc xin hay so luong')
        if intent=='activity':
            ignore+=' nhap xuat thang nay truoc hom qua da'
        keywords=set(q.split())-set(ignore.split())
        if keywords:
            matches=[p for p in rows if keywords.issubset(set(normalize(p.name).split()))]
    if len(matches)==1:
        if intent=='activity':
            return activity(db,q,False,matches[0])
        return describe(db,matches[0])
    if len(matches)>1:
        return f'Tìm thấy {len(matches)} sản phẩm. Nhập mã để xem vị trí.\n'+'\n'.join(
            f'• {p.sku} · {p.name} — {p.qty:,} {p.unit.lower()}' for p in matches[:10])
    if re.search(r'\b[a-z]+\d+\b',q):
        return 'Không tìm thấy mã sản phẩm đang hoạt động. Hãy kiểm tra lại mã hoặc nhập tên sản phẩm.'
    if intent=='activity' and keywords-set('thong tin phieu luot bien dong tong hop du lieu ngay the nhung tinh hinh cao'.split()):
        return 'Chưa xác định được sản phẩm. Hãy thử mã sản phẩm hoặc hỏi “Nhập xuất tháng này”.'
    if intent in ('activity','top'):
        return activity(db,q,intent=='top')
    if intent in ('low','empty'):
        low=[p for p in rows if (p.qty==0 if intent=='empty' else p.qty<=p.min_stock)]
        low.sort(key=lambda p:p.qty-p.min_stock)
        status='đã hết' if intent=='empty' else 'ở mức tối thiểu hoặc thấp hơn'
        lines=[f'{len(low)} sản phẩm {status}.']
        for p in low[:12]:
            lines.append(f'• {p.sku} · {p.name} — còn {p.qty}/{p.min_stock} {p.unit.lower()}')
        if len(low)>12:
            lines.append(f'Còn {len(low)-12} mã khác. Xem chi tiết ở Tồn kho.')
        return '\n'.join(lines)
    if intent=='summary':
        totals=defaultdict(int)
        for p in rows:
            totals[p.unit]+=p.qty
        packages=db.scalar(select(func.count()).select_from(Package))
        low=sum(p.qty<=p.min_stock for p in rows)
        return (f'{len(rows)} loại sản phẩm · {packages} kiện hàng · {low} mã cần chú ý.\n'
                + ' · '.join(f'{n:,} {unit.lower()}' for unit,n in sorted(totals.items())))
    return HELP
