from sqlalchemy.orm import sessionmaker
from app.database.connection import engine

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        try:
            db.close()
        except Exception:
            pass

def get_optional_db():
    db = None
    try:
        db = SessionLocal()
    except Exception:
        db = None
    try:
        yield db
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:
                pass

