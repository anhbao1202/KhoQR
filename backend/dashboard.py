"""Dashboard projections. Dates refer to the local warehouse day (UTC+7)."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from math import ceil

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from backend.models import (Category, CountLine, CountSession, Location, Package,
                            Product, Stock, StockMovement, Transfer, TransferItem, User)
from backend.security import permissions_for

ZONE = timezone(timedelta(hours=7))
DAY = timedelta(days=1)


def local(at):
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone(ZONE)


def chart_range(today, span, start, end):
    if span == 'custom':
        if not start or not end or start.year < 2 or start > end or end > today or (end-start).days > 365:
            raise HTTPException(422, 'Chọn tối đa 366 ngày, kết thúc không sau hôm nay.')
    elif span in ('6m', '12m'):
        end = today
        start = today.replace(day=1)
        for _ in range(int(span[:-1])-1):
            start = (start-DAY).replace(day=1)
    else:
        start, end = today-(int(span)-1)*DAY, today
    step = 'month' if (end-start).days >= 62 else 'week' if (end-start).days >= 14 else 'day'
    keys = {}
    day = start
    while day <= end:
        key = day.replace(day=1) if step == 'month' else day-((day-start).days % 7)*DAY if step == 'week' else day
        keys[day] = key
        day += DAY
    return keys, step


def overview(db, user, span, start, end, metric, unit, sku):
    now = datetime.now(ZONE)
    today = now.date()
    month = today.replace(day=1)
    prev = (month-DAY).replace(day=1)
    keys, step = chart_range(today, span, start, end)
    grants = set(permissions_for(user))
    admin = user.role == 'ADMIN'
    reports = 'reports' in grants
    counts = 'count' in grants
    inbound, outbound = reports or 'in' in grants, reports or 'out' in grants
    products = {p.id:p for p in db.scalars(select(Product).options(joinedload(Product.unit))
                .where(Product.active.is_(True)).order_by(Product.sku))}
    categories = dict(db.execute(select(Category.id, Category.name)).all())
    places = {}
    for loc in db.scalars(select(Location).order_by(Location.zone, Location.shelf, Location.bin)):
        places[loc.id] = dict(id=loc.id, zone=loc.zone, label=f'{loc.zone} / {loc.shelf} / {loc.bin}',
                              items=[], status='empty')
    total = Counter()
    for s in db.scalars(select(Stock).where(Stock.quantity > 0)):
        cell = places[s.location_id]
        cell['status'] = 'used'
        p = products.get(s.product_id)
        if p:
            total[p.id] += s.quantity
            cell['items'].append(f'{p.sku} · {p.name} · {s.quantity} {p.unit.name}')
        else:
            cell['items'].append('Hàng đã ẩn')
    units, values = Counter(), Counter()
    low, alerts = [], []
    for p in products.values():
        qty = total[p.id]
        units[p.unit.name] += qty
        if admin:
            values[categories[p.category_id]] += qty*p.price_vnd
        if qty <= p.min_stock:
            low.append(dict(sku=p.sku, name=p.name, quantity=qty, min_stock=p.min_stock))
            alerts.append(dict(level=0 if not qty else 1, name=p.name, sku=p.sku,
                               detail=f'{qty} / {p.min_stock} {p.unit.name}', page='map'))
    if unit not in units:
        unit = units.most_common(1)[0][0] if units else ''
    selected = next((p for p in products.values() if p.sku == sku), None)
    if not selected and products:
        selected = next(iter(products.values()))
    data = dict(product_count=len(products), package_count=db.scalar(select(func.count(Package.id))
                .where(Package.active.is_(True))), stock_total=sum(total.values()), stock_by_unit=units,
                low_stock=low, low_stock_count=len(low), cells=list(places.values()),
                used=sum(bool(x['items']) for x in places.values()), admin=admin, reports=reports,
                inbound=inbound, outbound=outbound, alerts=alerts, unit=unit, step=step,
                catalog=[dict(sku=p.sku, name=p.name, image_url='/media/'+p.image_path if p.image_path else None) for p in products.values()])
    if admin:
        data.update(value=sum(values.values()), categories=dict(values.most_common()))
    if counts:
        counted=expected=discrepancies=0
        pending = 0
        for c in db.scalars(select(CountSession).options(joinedload(CountSession.lines))
                            .where(CountSession.status == 'OPEN')).unique():
            cell = places[c.location_id]
            ready = all(x.actual is not None for x in c.lines)
            pending += int(ready)
            diff = sum(x.actual is not None and x.expected != x.actual for x in c.lines)
            expected+=len(c.lines)
            counted+=sum(x.actual is not None for x in c.lines)
            discrepancies+=diff
            cell['status'] = 'diff' if diff else 'check'
            alerts.append(dict(level=0 if diff else 3, name=cell['label'], sku=c.code, page='count',
                               detail=f'{diff} dòng lệch' if diff else 'Chờ duyệt' if ready else 'Đang đếm'))
        data['pending'] = pending
        data['progress']=dict(done=counted,total=expected,diff=discrepancies)

    # Restrict ledger data before aggregation, including user identities.
    actions = []
    if inbound:
        actions.append('IN')
    if outbound:
        actions.append('OUT')
    if counts or reports:
        actions.append('ADJUST')
    if reports:
        actions.extend(['TRANSFER_IN','TRANSFER_OUT'])
    cutoff = min(min(keys.values()), prev, today-89*DAY)
    since = datetime.combine(cutoff, datetime.min.time(), ZONE).astimezone(timezone.utc)
    moves = db.scalars(select(StockMovement).where(StockMovement.action.in_(actions),
                       StockMovement.created_at >= since).order_by(StockMovement.created_at.desc(),
                                                                  StockMovement.id.desc()))
    buckets = {key:dict(month=key.isoformat(), label=key.strftime('%m/%y' if step=='month' else '%d/%m'),
                        nhap=0, xuat=0) for key in keys.values()}
    trend = defaultdict(Counter)
    seen, top, current, previous, deltas = set(), Counter(), Counter(), Counter(), Counter()
    demand, days = Counter(), defaultdict(set)
    if outbound:
        # Last issue and observation window must not depend on chart filters.
        history = db.execute(select(StockMovement.product_id, func.min(StockMovement.created_at),
                                    func.max(StockMovement.created_at))
                             .where(StockMovement.action == 'OUT',
                                    StockMovement.created_at <= now.astimezone(timezone.utc))
                             .group_by(StockMovement.product_id))
        history = {pid:(local(first).date(),local(last).date()) for pid,first,last in history}
    recent = []
    names = dict(db.execute(select(User.id, User.full_name)).all()) if admin else {}

    def event(at, action, p, qty, ref, actor, location):
        recent.append(dict(created_at=local(at).isoformat(), action=action, sku=p.sku, name=p.name,
                           delta=qty, unit=p.unit.name, reference=ref, actor=names.get(actor,''), location=location))

    daily=defaultdict(Counter)
    personal={key:[] for key in ('IN','OUT') if not admin and key.lower() in grants}
    for m in moves:
        p = products.get(m.product_id)
        if not p:
            continue
        stamp = local(m.created_at)
        day = stamp.date()
        if stamp > now:
            continue
        if reports and p == selected:
            deltas[day] += m.delta
        if admin and day==today and m.action in ('IN','OUT','TRANSFER_OUT','ADJUST'):
            daily[m.user_id][m.action]+=1
        if m.action in personal and m.user_id==user.id and day==today:
            personal[m.action].append(dict(sku=p.sku,name=p.name,qty=abs(m.delta),unit=p.unit.name,
                location=places[m.location_id]['label'],time=stamp.strftime('%H:%M'),code=m.reference))
        if m.action.startswith('TRANSFER'):
            continue
        if len(recent) < 10 and (m.action != 'ADJUST' or counts):
            event(m.created_at, m.action, p, m.delta, m.reference, m.user_id, places[m.location_id]['label'])
        if m.action not in ('IN','OUT'):
            continue
        kind = 'nhap' if m.action == 'IN' else 'xuat'
        trend[kind][day] += 1
        if day >= month:
            current[kind] += 1
            current[kind+'qty'] += abs(m.delta)
        elif day >= prev and (stamp-datetime.combine(prev,datetime.min.time(),ZONE)
                              <= now-datetime.combine(month,datetime.min.time(),ZONE)):
            previous[kind] += 1
        if kind == 'xuat':
            if today-30*DAY <= day < today:
                demand[p.id] += abs(m.delta)
                days[p.id].add(day)
        if day not in keys:
            continue
        bucket = buckets[keys[day]]
        if kind == 'xuat' and p.unit.name == unit:
            top[p.id] += abs(m.delta)
        if metric == 'quantity' and p.unit.name != unit:
            continue
        if metric == 'receipts':
            if (kind,m.reference) in seen:
                continue
            seen.add((kind,m.reference))
        bucket[kind] += abs(m.delta) if metric == 'quantity' else 1

    if 'transfer' in grants or reports:
        rows = db.execute(select(Transfer, TransferItem).join(TransferItem)
                          .order_by(Transfer.created_at.desc(), Transfer.id.desc()).limit(10))
        for t, line in rows:
            if line.product_id in products:
                event(t.created_at, 'TRANSFER', products[line.product_id], line.quantity, t.code, t.created_by,
                      places[line.from_location_id]['label']+' → '+places[line.to_location_id]['label'])
    data['recent'] = sorted(recent, key=lambda r:r['created_at'], reverse=True)[:10]
    for visible, key, field in [(inbound,'nhap','incoming'),(outbound,'xuat','outgoing')]:
        if visible:
            data[field+'_trend'] = [trend[key][today-i*DAY] for i in range(6,-1,-1)]
            data[field+'_entries'] = current[key]
            data[field+'_previous'] = previous[key]
            data[field+'_month'] = current[key+'qty']
    if reports and selected:
        balance = total[selected.id]
        for day, delta in deltas.items():
            if day > max(keys):
                balance -= delta
        for day, key in reversed(keys.items()):
            buckets[key].setdefault('balance', balance)
            balance -= deltas[day]
        data.update(selected=selected.sku, selected_unit=selected.unit.name)
    data['chart'] = list(buckets.values()) if inbound or outbound else []
    notes = [f'{len(low)} mã chạm hoặc dưới ngưỡng tồn.', f"{len(places)-data['used']} ô chưa có hàng."]
    if counts:
        notes.append(f'{pending} phiếu đã đếm đủ, chờ duyệt.')
    if outbound:
        data['top'] = [dict(sku=products[k].sku,name=products[k].name,qty=v) for k,v in top.most_common(5)]
        forecast = []
        for p in products.values():
            if not total[p.id]:
                continue
            first, last = history.get(p.id,(today,None))
            if len(days[p.id]) >= 3 and first <= today-30*DAY:
                remaining = ceil(total[p.id]*30/demand[p.id])
                forecast.append((remaining,p.sku,demand[p.id]))
                if remaining <= 7:
                    alerts.append(dict(level=1, name=p.name, sku=p.sku, page='map', detail=f'Còn khoảng {remaining} ngày'))
            if last and (today-last).days >= 30:
                alerts.append(dict(level=2,name=p.name,sku=p.sku,page='map',
                                   detail=f'{(today-last).days} ngày chưa xuất'))
        if forecast:
            remaining, code, qty = min(forecast)
            notes.append(f'{code} còn khoảng {remaining} ngày nếu giữ tốc độ xuất {qty} đơn vị/30 ngày.')
        else:
            notes.append('Chưa đủ lịch sử để dự báo.')
        data['forecast'] = sorted(forecast)
    alerts.sort(key=lambda a:a['level'])
    if alerts:
        notes.append(f"Ưu tiên kiểm tra {alerts[0]['sku']} · {alerts[0]['detail']}.")
    if not alerts:
        notes.append('Chưa có cảnh báo cần xử lý.')
    if alerts and alerts[0]['page']=='count' and alerts[0]['level']==0:
        notes.append('Đếm lại tại ô có chênh lệch và đối chiếu phiếu gần nhất.')
    data['notes'] = notes
    if admin:
        data['operator_activity']=[dict(name=names.get(uid,'—'),lines=dict(lines))
            for uid,lines in sorted(daily.items(),key=lambda x:-sum(x[1].values()))]
    if not admin:
        from backend.jobs import profile
        job=profile(dict(role=user.role,permissions=list(grants),job=user.assignment.job if user.assignment else None))['key']
        stats=[('Mã sản phẩm',len(products)),('Ô có hàng',data['used']),('Ô trống',len(places)-data['used'])]
        if job=='audit' and counts:
            stats=[('Dòng đã đếm',f'{counted}/{expected}'),('Dòng lệch',discrepancies),('Chờ duyệt',pending)]
        if job=='lookup':
            stats[1]=('Kiện hàng',data['package_count'])
        direction={'receiving':'IN','shipping':'OUT'}.get(job)
        if direction in personal:
            lines=personal[direction]
            stats[:2]=[('Phiếu tôi lập hôm nay',len({r['code'] for r in lines})),('Dòng hàng',len(lines))]
            if direction=='OUT':stats[2]=('Mã cần bổ sung',len(low))
            data['my_lines']=lines[:6]
        data['staff_stats']=stats
    return data
