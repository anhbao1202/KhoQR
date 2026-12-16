"""Local conversation. The model receives text only, never a DB session or tools."""
from functools import lru_cache
from threading import Lock
import logging
import re
from datetime import datetime, timedelta, timezone
from sqlalchemy import select,func
from backend.models import StockMovement
from backend.assistant import answer, normalize, stock_rows, HELP, REPORT_DENIED
from backend.database import ROOT
from backend.dashboard import ZONE
from backend.warehouse_chat import lookup, chat_grants

MODEL=ROOT/'.venv/models/qwen2.5-1.5b-instruct-q4_k_m.gguf'
lock=Lock()


@lru_cache(maxsize=1)
def model():
    from llama_cpp import Llama
    return Llama(model_path=str(MODEL),n_threads=4,n_ctx=3072,verbose=False)


def chat_reply(question,history,facts):
    if not MODEL.is_file():
        return facts or 'Chưa có mô hình hội thoại trên máy. '+HELP
    if not lock.acquire(timeout=10):
        return facts or 'Trợ lý đang bận, bạn thử lại sau vài giây nhé.'
    try:
        system=('Bạn là trợ lý KhoQR. Chỉ dùng tiếng Việt, không trộn ngôn ngữ khác, trả lời ngắn trong 3 câu. '
                'Bạn chỉ đọc kho, không thay đổi dữ liệu. Không tự bịa số liệu. '
                'Nếu chưa có dữ liệu cần thiết, hãy hỏi lại. Không lặp lại câu hỏi.')
        messages=[dict(role='system',content=system)]
        # Prior answers may contain data from grants since revoked.
        context = ' / '.join(turn.question[:180] for turn in history[-3:])
        prompt = f'Câu hỏi trước: {context}\nCâu hỏi hiện tại: {question}' if context else question
        if facts:
            prompt+='\nDữ liệu KhoQR vừa tính: '+facts[:700]+'\nHãy nhận xét và đề xuất việc cần làm, không lặp bảng dữ liệu.'
        messages.append(dict(role='user',content=prompt))
        result=model().create_chat_completion(messages=messages,max_tokens=190,temperature=0.28,repeat_penalty=1.12)
        response=result['choices'][0]['message']['content'].strip()
        if not response or re.search(r'[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]',response):
            return facts or 'Bạn muốn tìm mặt hàng, vị trí trống hay tra lịch sử nhập xuất?'
        if facts and (re.search(r'\d',response) or result['choices'][0]['finish_reason']=='length'):
            return facts
        return facts+'\n\nGợi ý AI: '+response if facts else response
    except Exception:
        logging.exception('Local inference failed')
        return facts or 'Chưa chạy được mô hình cục bộ. '+HELP
    finally:
        lock.release()


def compare_periods(db):
    now=datetime.now(ZONE)
    start=now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    prev=(start-timedelta(days=1)).replace(day=1)
    span=min(now-start,start-prev)
    def counts(begin):
        begin=begin.astimezone(timezone.utc)
        return dict(db.execute(select(StockMovement.action,func.count()).where(
            StockMovement.created_at>=begin,StockMovement.created_at<begin+span,
            StockMovement.action.in_(['IN','OUT'])).group_by(StockMovement.action)).all())
    current,previous=counts(start),counts(prev)
    lines=[f'So sánh cùng kỳ từ đầu tháng {start:%m/%Y} với {prev:%m/%Y} ({span.days} ngày {span.seconds//3600} giờ).']
    for key,title in [('IN','Nhập'),('OUT','Xuất')]:
        n,b=current.get(key,0),previous.get(key,0)
        change='không đổi' if n==b else ('tăng' if n>b else 'giảm')+f' {abs(n-b)} lượt'
        lines.append(f'{title}: {n} lượt so với {b} lượt, {change}.')
    lines.append('Mỗi lượt là một dòng hàng. Muốn đánh giá nhu cầu, hãy so thêm số lượng xuất theo từng mã.')
    return '\n'.join(lines)


def respond(db,question,history,user):
    q=normalize(question)
    q=re.sub(r'\blich su(?: cua)? (?:no|ma nay|san pham nay)\b','lich su',q)
    q=re.sub(r'\b(?:trc|truoc) day (?:no )?(?:nam |duoc dat )?o dau\b','lich su',q)
    q=re.sub(r'\b(?:ai nhap no vao|ai nhap no)\b','ai nhap',q)
    q=re.sub(r'\b(?:ls|lich suuu)\b','lich su',q)
    if q in ('xin chao','chao','hello','hi','ban la ai','chao ban'):
        return 'Chào bạn! Mình là trợ lý KhoQR. Bạn muốn tra mặt hàng hay xem tình hình kho?'
    if q in ('tro giup','huong dan','ban lam duoc gi','help'):
        return HELP
    if history and re.fullmatch(r'(?:xem )?trang [0-9]{1,6}',q):
        previous=history[-1].reply.splitlines()
        if previous and 'Lịch sử (UTC+7)' in previous[0]:
            subject=previous[0].split(' · ')[0]
            focus=next((line.removeprefix('Đang lọc theo nghiệp vụ ') for line in previous if line.startswith('Đang lọc theo nghiệp vụ ')), '')
            q=normalize(f'Lịch sử {focus} {subject} {q}')
        elif previous and 'loại sản phẩm · trang' in previous[0]:
            base=next((normalize(turn.question) for turn in reversed(history)
                       if not re.fullmatch(r'(?:xem )?trang \d+',normalize(turn.question))), '')
            if not base:
                return 'Hãy nhắc lại nhóm sản phẩm kèm số trang cần xem.'
            q=re.sub(r'\btrang \d+\b','',base).strip()+' '+q
    result = lookup(db,user,q,history)
    if result is not None:
        return result
    reports = 'reports' in chat_grants(user)
    # Follow up a selected item without mixing context across sessions.
    if history and re.search(r'\b(no|ma nay|hang nay|san pham do|o dau|con bao nhieu|thang truoc|hom qua|phan tich them)\b',q):
        last=history[-1]
        first=last.reply.split(' · ')[0]
        if first.startswith('Kiện ') and re.fullmatch(r'(?:(?:no|kien nay|kien do) )?(?:o dau|con bao nhieu|con may cai)',q):
            question=first+' '+question
        elif any(p.sku==first for p in stock_rows(db)) and not re.search(r'\b[a-z]+\d+\b',q):
            question=first+' '+question
            if ('thang truoc' in q or 'hom qua' in q) and 'xuat' not in q and 'nhap' not in q:
                question+=' nhập xuất'
        elif q in ('con thang truoc','thang truoc thi sao','con hom qua','hom qua thi sao') and 'Nhập xuất' in last.reply:
            question='Nhập xuất '+q
    facts=answer(db,question,allow_reports=reports)
    if facts == REPORT_DENIED:
        return facts
    if facts.startswith('Tôi chỉ tra cứu'):
        return facts
    if re.search(r'\b(phan tich|so sanh|danh gia|goi y|de xuat|tu van)\b',q):
        if 'thang' in q or 'nhap xuat' in q or 'xu huong' in q:
            return compare_periods(db) if reports else REPORT_DENIED
        if 'ton kho' in q or 'sap het' in q or q in ('phan tich','phan tich kho','phan tich them'):
            rows=stock_rows(db)
            low=[p for p in rows if p.qty<=p.min_stock]
            empty=sum(p.qty==0 for p in low)
            lines=[f'{len(low)}/{len(rows)} mã chạm hoặc dưới ngưỡng, trong đó {empty} mã hết hàng.']
            for p in sorted(low,key=lambda p:p.qty/max(1,p.min_stock))[:10]:
                lines.append(f'• {p.sku} · {p.name}: còn {p.qty}, thiếu {p.min_stock-p.qty} {p.unit.lower()} để đạt ngưỡng.')
            if low:
                lines.append('Ưu tiên kiểm đếm các mã có tỷ lệ tồn thấp nhất. Đối chiếu đơn đang về trước khi đặt thêm.')
            return '\n'.join(lines)
        if facts!=HELP:
            return chat_reply(question,history,facts)
    if facts==HELP:
        if re.search(r'\b(kho|hang|phieu|kiem ke|lich su|bao cao|san pham|luong|nhan su|nguoi lam)\b', q):
            return HELP
        return chat_reply(question,history,'')
    return facts
