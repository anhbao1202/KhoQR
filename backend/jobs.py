"""Job presets drive presentation only. Authorization always uses StaffAccess."""
from typing import Literal

Job = Literal['keeper','receiving','shipping','audit','lookup']
JOBS = {
    'keeper': ('Thủ kho','#087867',['in','out','transfer','count','reports']),
    'receiving': ('Nhân viên nhập kho','#147647',['in']),
    'shipping': ('Nhân viên xuất kho','#b84b10',['out']),
    'audit': ('Nhân viên kiểm kê','#7045b4',['count']),
    'lookup': ('Nhân viên tra cứu','#215fba',[]),
}

def infer(grants):
    for key,(_,_,preset) in JOBS.items():
        if set(grants)==set(preset):
            return key
    return 'keeper'

def profile(user):
    if user.get('role')=='ADMIN':
        return dict(key='admin',title='Quản trị viên',accent='#a4580b')
    grants=user.get('permissions') or []
    key=user.get('job') or infer(grants)
    title,accent,_=JOBS[key]
    prompts={
        'keeper':['Ô nào còn trống?', 'Sắp hết hàng','Tổng quan kho'],
        'receiving':['Ô nào còn trống?', 'Sắp hết hàng','Quyền của tôi'],
        'shipping':['Sắp hết hàng','Top xuất kho' if 'reports' in grants else 'Tổng quan kho','Quyền của tôi'],
        'audit':['Kiểm kê đang đếm','Kiểm kê chờ duyệt','Quyền của tôi'] if 'count' in grants else ['Tổng quan kho','Sắp hết hàng','Quyền của tôi'],
        'lookup':['Các sản phẩm hiện có','Ô nào còn trống?','Quyền của tôi']
    }
    return dict(key=key,title=title,accent=accent,prompts=prompts[key])
