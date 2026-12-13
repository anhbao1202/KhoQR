import os
import secrets
import hashlib
import hmac
from datetime import datetime, timezone, timedelta
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import User

# PBKDF2-SHA256 uses the standard library; no separate native cryptography wheel.
ITERATIONS=600_000

def hash_password(password):
    if len(password)<8: raise ValueError('Mật khẩu cần ít nhất 8 ký tự')
    salt=secrets.token_bytes(16)
    hashed=hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,ITERATIONS)
    return f'pbkdf2_sha256${ITERATIONS}${salt.hex()}${hashed.hex()}'

def check_password(password,stored):
    try:
        method,itr,salt,encoded=stored.split('$')
        if method!='pbkdf2_sha256': return False
        candidate=hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),bytes.fromhex(salt),int(itr))
        return hmac.compare_digest(candidate,bytes.fromhex(encoded))
    except (ValueError,TypeError): return False

# Provide a stable secret through KHOQR_SECRET in production. Local first run stores
# one secret on disk; never expose the directory to the web.
from pathlib import Path
from backend.database import ROOT
secret_path=ROOT/'data'/'.jwt_secret'
def _get_secret():
    env=os.getenv('KHOQR_SECRET')
    if env: return env
    if secret_path.exists(): return secret_path.read_text(encoding='ascii').strip()
    value=secrets.token_urlsafe(48)
    secret_path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with secret_path.open('x',encoding='ascii') as f: f.write(value)
    except FileExistsError:
        return secret_path.read_text(encoding='ascii').strip()
    return value
JWT_SECRET=_get_secret()
security=HTTPBearer(auto_error=False)

def session_id(user):
    from backend.database import DB_PATH
    return hashlib.sha256((str(DB_PATH)+user.role+user.password_hash).encode()).hexdigest()

def make_token(user):
    return jwt.encode({'sid':session_id(user),'sub':str(user.id),'exp':datetime.now(timezone.utc)+timedelta(hours=12)},JWT_SECRET,algorithm='HS256')

def current_user(credentials:HTTPAuthorizationCredentials=Depends(security),db:Session=Depends(get_db)):
    if not credentials: raise HTTPException(401,'Vui lòng đăng nhập')
    try:
        data=jwt.decode(credentials.credentials,JWT_SECRET,algorithms=['HS256'])
        user=db.get(User,int(data['sub']))
    except (jwt.PyJWTError,KeyError,ValueError,TypeError):
        raise HTTPException(401,'Phiên đăng nhập không hợp lệ hoặc đã hết hạn')
    if not user or not user.active or data.get('sid')!=session_id(user): raise HTTPException(401,'Tài khoản không hoạt động')
    return user

def admin_only(user:User=Depends(current_user)):
    if user.role!='ADMIN': raise HTTPException(403,'Chỉ ADMIN được thao tác')
    return user

def manager(user:User=Depends(current_user)):
    if user.role not in ('ADMIN','QUAN_LY'):
        raise HTTPException(403,'Cần quyền quản lý')
    return user

def operator(user:User=Depends(current_user)):
    if user.role not in ('ADMIN','QUAN_LY','NHAN_VIEN'):
        raise HTTPException(403,'Không có quyền điều chuyển hoặc nhập xuất')
    return user
