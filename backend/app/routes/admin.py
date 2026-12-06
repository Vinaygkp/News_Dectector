import json
import os
import shutil
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.database.session import get_optional_db
from app.models.live_news_cache import LiveNewsCache
from app.models.model_version import ModelVersion
from app.models.news_dataset import NewsDataset
from app.models.prediction import Prediction
from app.models.system_tracking import DatasetVersion, IngestionLog
from app.services import news_service
from app.services.prediction_service import prediction_service, resolve_backend_path

logger = get_logger("truthlens.routes.admin")
router = APIRouter()


def require_admin_key(x_admin_key: Optional[str] = Header(None)):
    if not x_admin_key or x_admin_key != settings.ADMIN_RETRAIN_KEY:
        raise HTTPException(status_code=403, detail="Invalid or missing admin key")


class VerifiedSampleRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=500)
    text: str = Field(..., min_length=20, max_length=20000)
    label: int = Field(..., ge=0, le=1)  # 0 = REAL, 1 = FAKE
    subject: Optional[str] = "Verified"
    source_dataset: str = Field(..., min_length=2, max_length=50)


@router.get("/overview", dependencies=[Depends(require_admin_key)])
def get_admin_overview(db: Optional[Session] = Depends(get_optional_db)):
    total_articles = 0
    user_submissions = 0
    verified_samples = 0
    latest_update = news_service.get_last_updated_timestamp(db)
    failed_logs = []
    recent_logs = []
    dataset_version = None
    model_version = None

    if db is not None:
        try:
            total_articles = db.query(LiveNewsCache).count()
            user_submissions = db.query(Prediction).count()
            verified_samples = db.query(NewsDataset).count()

            dv = db.query(DatasetVersion).order_by(desc(DatasetVersion.id)).first()
            if dv:
                dataset_version = {
                    "version": dv.version,
                    "total_samples": dv.total_samples,
                    "unique_samples": dv.unique_samples,
                    "real_count": dv.real_count,
                    "fake_count": dv.fake_count,
                    "created_at": dv.created_at.isoformat() if dv.created_at else None,
                }

            mv = db.query(ModelVersion).order_by(desc(ModelVersion.id)).first()
            if mv:
                model_version = {
                    "model_name": mv.model_name,
                    "version": mv.version,
                    "training_date": mv.training_date.isoformat() if mv.training_date else None,
                    "dataset_size": mv.dataset_size,
                }

            failed_rows = (
                db.query(IngestionLog)
                .filter(IngestionLog.status == "failed")
                .order_by(desc(IngestionLog.created_at))
                .limit(10)
                .all()
            )
            failed_logs = [
                {
                    "id": l.id,
                    "source": l.source,
                    "error_message": l.error_message,
                    "created_at": l.created_at.isoformat() if l.created_at else None,
                }
                for l in failed_rows
            ]

            recent_rows = db.query(IngestionLog).order_by(desc(IngestionLog.created_at)).limit(10).all()
            recent_logs = [
                {
                    "id": l.id,
                    "source": l.source,
                    "status": l.status,
                    "fetched": l.articles_fetched,
                    "inserted": l.articles_inserted,
                    "duplicates_skipped": l.duplicates_skipped,
                    "duration_ms": l.duration_ms,
                    "created_at": l.created_at.isoformat() if l.created_at else None,
                }
                for l in recent_rows
            ]
        except Exception as e:
            logger.warning(f"Admin overview DB query warning: {e}")

    metrics_summary = {}
    metrics_path = resolve_backend_path(settings.METRICS_PATH)
    if os.path.exists(metrics_path):
        try:
            with open(metrics_path, "r", encoding="utf-8") as f:
                metrics_summary = json.load(f)
        except Exception:
            pass

    meta = {}
    meta_path = resolve_backend_path("app/ml/artifacts/model_metadata.json")
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            pass

    return {
        "total_news_articles": total_articles,
        "latest_data_update": latest_update,
        "verified_training_samples": verified_samples or meta.get("dataset_size", 0),
        "user_submissions_count": user_submissions,
        "dataset_version": dataset_version or {"version": meta.get("version", "1.0"), "unique_samples": meta.get("dataset_size", 0)},
        "model_version": model_version or {"model_name": meta.get("model_name", settings.MODEL_NAME), "version": meta.get("version", "1.0")},
        "rollback_available": bool(meta.get("rollback_available", False)),
        "model_evaluation": metrics_summary,
        "failed_update_logs": failed_logs,
        "recent_ingestion_logs": recent_logs,
    }


@router.post("/dataset/sample", dependencies=[Depends(require_admin_key)])
def add_verified_training_sample(sample: VerifiedSampleRequest, db: Optional[Session] = Depends(get_optional_db)):
    if db is None:
        raise HTTPException(status_code=503, detail="Database unavailable; cannot store verified training sample.")
    existing = db.query(NewsDataset).filter(NewsDataset.title == sample.title.strip()).first()
    if existing:
        raise HTTPException(status_code=409, detail="A training sample with this exact title already exists.")

    row = NewsDataset(
        title=sample.title.strip(),
        text=sample.text.strip(),
        subject=(sample.subject or "Verified").strip(),
        date=datetime.utcnow().strftime("%Y-%m-%d"),
        label=sample.label,
        source_dataset=sample.source_dataset.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "status": "added",
        "id": row.id,
        "label": "REAL" if row.label == 0 else "FAKE",
        "source_dataset": row.source_dataset,
    }


@router.post("/news/refresh", dependencies=[Depends(require_admin_key)])
async def admin_refresh_news(db: Optional[Session] = Depends(get_optional_db)):
    return await news_service.refresh_live_news(db)


@router.post("/model/rollback", dependencies=[Depends(require_admin_key)])
def rollback_model():
    model_p = resolve_backend_path(settings.MODEL_PATH)
    artifacts_dir = os.path.dirname(model_p)
    rollback_dir = os.path.join(artifacts_dir, "rollback")
    if not os.path.exists(os.path.join(rollback_dir, "model.pkl")):
        raise HTTPException(status_code=404, detail="No rollback model snapshot found.")

    for fname in ["model.pkl", "vectorizer.pkl", "all_models.pkl", "metrics.json", "model_metadata.json"]:
        src = os.path.join(rollback_dir, fname)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(artifacts_dir, fname))

    prediction_service.reload_artifacts()
    return {"status": "rolled_back", "model_name": prediction_service.model_name}
