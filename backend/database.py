"""SQLite is accessed only by the FastAPI process."""
import os
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv('KHOQR_DB_PATH', str(ROOT / 'data' / 'quanlykho.db'))).resolve()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f'sqlite:///{DB_PATH.as_posix()}', connect_args={'check_same_thread': False, 'timeout': 20}, future=True)

@event.listens_for(engine, 'connect')
def _configure_sqlite(dbapi_connection, connection_record):
    cur = dbapi_connection.cursor()
    cur.execute('PRAGMA foreign_keys=ON')
    cur.execute('PRAGMA busy_timeout=20000')
    cur.execute('PRAGMA journal_mode=WAL')
    cur.close()

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    from backend import models  # noqa
    import sqlite3
    from datetime import datetime
    if DB_PATH.exists() and DB_PATH.stat().st_size:
        src=sqlite3.connect(DB_PATH.as_uri()+'?mode=ro',uri=True)
        try:
            tables={row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'users' in tables and set(Base.metadata.tables)-tables:
                root=Path(os.getenv('KHOQR_STORAGE',str(ROOT/'storage')))/'backups'
                root.mkdir(parents=True,exist_ok=True)
                dest=sqlite3.connect(root/('before-upgrade-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.db'))
                try:
                    src.backup(dest)
                    if dest.execute('PRAGMA quick_check').fetchone()!=('ok',):
                        raise RuntimeError('Bản sao không hợp lệ. Đã dừng nâng cấp.')
                finally:dest.close()
        finally:src.close()
    Base.metadata.create_all(bind=engine)
