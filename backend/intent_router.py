"""Optional remote classification of unknown stock questions using a closed vocabulary."""
import json
import os
import re
from urllib.request import Request, urlopen

INTENTS={'low':'Sắp hết hàng','summary':'Tổng quan kho','top':'Top xuất kho',
         'slow':'Hàng chậm luân chuyển','forecast':'Dự báo tồn kho',
         'mine':'Quyền của tôi','tasks':'Việc cần làm hôm nay'}
WORDS=set(('kho hang san pham gi sap can ngan gan het nao it nhat nhieu nhap xuat '
           'tinh hinh luc nay hom nay toi minh lam duoc quyen viec uu tien xu ly '
           'con bao lau du duong trong dung ngay so lieu chung tom tat ton cham nam '
           'im ban chay mat loai khong ai nen them chu y thieu sot').split())


def classify_remote(q):
    model=os.getenv('KHOQR_GEMINI_MODEL','')
    key=os.getenv('GEMINI_API_KEY','')
    if not key or not re.fullmatch(r'gemini-[a-zA-Z0-9.-]+',model):
        return None
    words=[w for w in q.split() if w in WORDS]
    if len(words)<3 or not {'kho','hang','ton','quyen','pham'}.intersection(words):
        return None
    prompt='Chọn đúng một mã hoặc none nếu không rõ. '+json.dumps(INTENTS,ensure_ascii=False)+'\\n'+' '.join(words)
    body={'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'temperature':0}}
    request=Request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',
                    json.dumps(body).encode(),{'Content-Type':'application/json','x-goog-api-key':key})
    try:
        with urlopen(request,timeout=5) as response:
            data=json.loads(response.read(65536))
        key=data['candidates'][0]['content']['parts'][-1]['text'].strip()
        return INTENTS.get(key)
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
        return None
