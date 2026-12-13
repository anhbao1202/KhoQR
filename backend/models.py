from datetime import datetime, timezone
from sqlalchemy import (Column, Integer, String, ForeignKey, DateTime, Boolean,
                        CheckConstraint, Index, UniqueConstraint, Text)
from sqlalchemy.orm import relationship
from backend.database import Base

def now():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__='users'
    id=Column(Integer, primary_key=True)
    username=Column(String(60), unique=True, nullable=False)
    password_hash=Column(String(300), nullable=False)
    full_name=Column(String(150), nullable=False)
    role=Column(String(20), nullable=False, default='NHAN_VIEN')
    active=Column(Boolean, default=True, nullable=False)
    created_at=Column(DateTime(timezone=True), default=now, nullable=False)

class Category(Base):
    __tablename__='categories'
    id=Column(Integer, primary_key=True)
    name=Column(String(120), unique=True, nullable=False)

class Unit(Base):
    __tablename__='units'
    id=Column(Integer, primary_key=True)
    name=Column(String(40), unique=True, nullable=False)

class Product(Base):
    __tablename__='products'
    id=Column(Integer, primary_key=True)
    sku=Column(String(60), unique=True, nullable=False)
    name=Column(String(200), nullable=False)
    category_id=Column(Integer, ForeignKey('categories.id', ondelete='RESTRICT'), nullable=False)
    unit_id=Column(Integer, ForeignKey('units.id', ondelete='RESTRICT'), nullable=False)
    min_stock=Column(Integer, nullable=False, default=5)
    price_vnd=Column(Integer, nullable=False, default=0)
    description=Column(Text, default='')
    image_path=Column(String(250))
    active=Column(Boolean, default=True, nullable=False)
    created_at=Column(DateTime(timezone=True), default=now, nullable=False)
    category=relationship('Category')
    unit=relationship('Unit')
    __table_args__=(CheckConstraint('min_stock>=0'), CheckConstraint('price_vnd>=0'))

class Location(Base):
    __tablename__='locations'
    id=Column(Integer, primary_key=True)
    zone=Column(String(60), nullable=False)
    shelf=Column(String(60), nullable=False)
    bin=Column(String(60), nullable=False)
    __table_args__=(UniqueConstraint('zone','shelf','bin',name='uq_location'),)

class Package(Base):
    __tablename__='packages'
    id=Column(Integer, primary_key=True)
    code=Column(String(60), unique=True, nullable=False)
    product_id=Column(Integer, ForeignKey('products.id', ondelete='RESTRICT'), nullable=False)
    description=Column(String(250), default='')
    active=Column(Boolean, nullable=False, default=True)
    product=relationship('Product')

class QRCode(Base):
    __tablename__='qr_codes'
    id=Column(Integer, primary_key=True)
    code=Column(String(110), unique=True, nullable=False)
    product_id=Column(Integer, ForeignKey('products.id',ondelete='RESTRICT'), unique=True)
    package_id=Column(Integer, ForeignKey('packages.id',ondelete='RESTRICT'), unique=True)
    __table_args__=(CheckConstraint('(product_id IS NOT NULL AND package_id IS NULL) OR (product_id IS NULL AND package_id IS NOT NULL)', name='ck_qr_target'),)

class Stock(Base):
    __tablename__='stocks'
    id=Column(Integer, primary_key=True)
    product_id=Column(Integer, ForeignKey('products.id',ondelete='RESTRICT'), nullable=False)
    location_id=Column(Integer, ForeignKey('locations.id',ondelete='RESTRICT'), nullable=False)
    package_id=Column(Integer, ForeignKey('packages.id',ondelete='RESTRICT'))
    quantity=Column(Integer, nullable=False, default=0)
    __table_args__=(CheckConstraint('quantity>=0',name='ck_stock_nonnegative'),
       Index('uq_stock_loose','product_id','location_id',unique=True,sqlite_where=(Column('package_id',Integer).is_(None))),
       Index('uq_stock_package','package_id',unique=True,sqlite_where=(Column('package_id',Integer).is_not(None))))

class Receipt(Base):
    __tablename__='receipts'
    id=Column(Integer, primary_key=True)
    kind=Column(String(10),nullable=False)
    code=Column(String(60),unique=True,nullable=False)
    note=Column(String(400),default='')
    created_by=Column(Integer, ForeignKey('users.id',ondelete='RESTRICT'),nullable=False)
    created_at=Column(DateTime(timezone=True),default=now,nullable=False)
    items=relationship('ReceiptItem',cascade='all, delete-orphan')

class ReceiptItem(Base):
    __tablename__='receipt_items'
    id=Column(Integer, primary_key=True)
    receipt_id=Column(Integer, ForeignKey('receipts.id',ondelete='CASCADE'),nullable=False)
    product_id=Column(Integer, ForeignKey('products.id',ondelete='RESTRICT'),nullable=False)
    location_id=Column(Integer, ForeignKey('locations.id',ondelete='RESTRICT'),nullable=False)
    package_id=Column(Integer, ForeignKey('packages.id',ondelete='RESTRICT'))
    quantity=Column(Integer,nullable=False)
    __table_args__=(CheckConstraint('quantity>0'),)

class Transfer(Base):
    __tablename__='transfers'
    id=Column(Integer, primary_key=True)
    code=Column(String(60),unique=True,nullable=False)
    note=Column(String(400),default='')
    created_by=Column(Integer, ForeignKey('users.id',ondelete='RESTRICT'),nullable=False)
    created_at=Column(DateTime(timezone=True),default=now,nullable=False)
    items=relationship('TransferItem',cascade='all, delete-orphan')

class TransferItem(Base):
    __tablename__='transfer_items'
    id=Column(Integer,primary_key=True)
    transfer_id=Column(Integer,ForeignKey('transfers.id',ondelete='CASCADE'),nullable=False)
    product_id=Column(Integer,ForeignKey('products.id'),nullable=False)
    from_location_id=Column(Integer,ForeignKey('locations.id'),nullable=False)
    to_location_id=Column(Integer,ForeignKey('locations.id'),nullable=False)
    package_id=Column(Integer,ForeignKey('packages.id'))
    quantity=Column(Integer,nullable=False)

class StockMovement(Base):
    __tablename__='stock_movements'
    id=Column(Integer,primary_key=True)
    action=Column(String(20),nullable=False)
    product_id=Column(Integer,ForeignKey('products.id'),nullable=False)
    location_id=Column(Integer,ForeignKey('locations.id'),nullable=False)
    package_id=Column(Integer,ForeignKey('packages.id'))
    delta=Column(Integer,nullable=False)
    reference=Column(String(100),nullable=False)
    user_id=Column(Integer,ForeignKey('users.id'),nullable=False)
    created_at=Column(DateTime(timezone=True),default=now,nullable=False)

class CountSession(Base):
    __tablename__='count_sessions'
    id=Column(Integer,primary_key=True)
    code=Column(String(60),unique=True,nullable=False)
    location_id=Column(Integer,ForeignKey('locations.id'),nullable=False)
    status=Column(String(15),default='OPEN',nullable=False)
    created_by=Column(Integer,ForeignKey('users.id'),nullable=False)
    approved_by=Column(Integer,ForeignKey('users.id'))
    created_at=Column(DateTime(timezone=True),default=now,nullable=False)
    lines=relationship('CountLine',cascade='all, delete-orphan')

class CountLine(Base):
    __tablename__='count_lines'
    id=Column(Integer,primary_key=True)
    count_id=Column(Integer,ForeignKey('count_sessions.id',ondelete='CASCADE'),nullable=False)
    product_id=Column(Integer,ForeignKey('products.id'),nullable=False)
    location_id=Column(Integer,ForeignKey('locations.id'),nullable=False)
    package_id=Column(Integer,ForeignKey('packages.id'))
    expected=Column(Integer,nullable=False)
    actual=Column(Integer)

class AuditLog(Base):
    __tablename__='audit_logs'
    id=Column(Integer,primary_key=True)
    user_id=Column(Integer,ForeignKey('users.id'),nullable=False)
    action=Column(String(70),nullable=False)
    detail=Column(String(800),default='')
    created_at=Column(DateTime(timezone=True),default=now,nullable=False)

class Task(Base):
    __tablename__ = 'tasks'
    id = Column(Integer, primary_key=True)
    title = Column(String(180), nullable=False)
    owner = Column(Integer, ForeignKey('users.id'), nullable=False)
    author = Column(Integer, ForeignKey('users.id'), nullable=False)
    due = Column(DateTime, nullable=False)
    priority = Column(String, default='Thường')
    state = Column(String, default='NEW')
    note = Column(String, default='')
    proof = Column(Text, default='')
    created_at = Column(DateTime, default=now)

class Notice(Base):
    __tablename__ = 'notices'
    id = Column(Integer, primary_key=True)
    recipient = Column(Integer, ForeignKey('users.id'), nullable=False)
    message = Column(String, nullable=False)
    created_at = Column(DateTime, default=now)

class Conversation(Base):
    __tablename__ = 'ai_conversations'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    role = Column(String(20), nullable=False)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now)
