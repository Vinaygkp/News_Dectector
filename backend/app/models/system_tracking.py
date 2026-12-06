from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func
from app.database.connection import Base


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    version = Column(String(30), nullable=False)
    total_samples = Column(Integer, nullable=False, default=0)
    unique_samples = Column(Integer, nullable=False, default=0)
    real_count = Column(Integer, nullable=False, default=0)
    fake_count = Column(Integer, nullable=False, default=0)
    sources_summary = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.now())


class IngestionLog(Base):
    __tablename__ = "ingestion_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(100), nullable=False)
    status = Column(String(30), nullable=False)  # 'success' or 'failed'
    articles_fetched = Column(Integer, nullable=False, default=0)
    articles_inserted = Column(Integer, nullable=False, default=0)
    duplicates_skipped = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=func.now())
