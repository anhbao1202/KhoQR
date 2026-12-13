"""Interactive first-run account creation. Never hard-code admin passwords."""
from getpass import getpass
from sqlalchemy import select
from backend.database import init_db, SessionLocal, DB_PATH
from backend.models import User,Category,Unit,Location
from backend.security import hash_password

def main():
    init_db()
    with SessionLocal() as db:
        for name in ['Thiết bị điện tử','Văn phòng phẩm','Hàng gia dụng','Khác']:
            if not db.scalar(select(Category).where(Category.name==name)):db.add(Category(name=name))
        for name in ['Cái','Hộp','Bộ','Thùng','Kg']:
            if not db.scalar(select(Unit).where(Unit.name==name)):db.add(Unit(name=name))
        if not db.scalar(select(Location).limit(1)):
            db.add(Location(zone='Khu A',shelf='Kệ A01',bin='Ô 01'))
            db.add(Location(zone='Khu A',shelf='Kệ A01',bin='Ô 02'))
            db.add(Location(zone='Khu B',shelf='Kệ B01',bin='Ô 01'))
        db.commit()
        if db.scalar(select(User).where(User.role=='ADMIN')):
            print('Đã có tài khoản ADMIN. Hãy đăng nhập rồi tạo tài khoản qua ứng dụng Desktop.')
            return
        print('== KHỞI TẠO ADMIN KHO QR ==')
        username=input('Tên đăng nhập [admin]: ').strip() or 'admin'
        full=input('Họ tên [Quản trị kho]: ').strip() or 'Quản trị kho'
        while True:
            a=getpass('Mật khẩu (>=8 ký tự): ')
            b=getpass('Nhập lại mật khẩu: ')
            if a!=b:print('Mật khẩu xác nhận không khớp.');continue
            if len(a)<8:print('Mật khẩu quá ngắn.');continue
            break
        db.add(User(username=username,full_name=full,password_hash=hash_password(a),role='ADMIN'))
        db.commit()
        print(f'Đã tạo ADMIN: {username}')
        print('File SQLite tại:',DB_PATH)

if __name__=='__main__':main()
