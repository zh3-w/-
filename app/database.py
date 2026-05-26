"""数据库初始化"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import DATABASE_URL
from app.models import Base

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    Base.metadata.create_all(bind=engine)
    # 迁移：为 AuthSession 补充 is_bind 列（SQLite 渐进式加列）
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            conn.execute(text("ALTER TABLE auth_sessions ADD COLUMN is_bind VARCHAR(1) DEFAULT '0'"))
            conn.commit()
    except Exception:
        pass  # 列已存在，忽略


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
