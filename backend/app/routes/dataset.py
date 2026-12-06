from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Optional
import json
import os
from app.database.session import get_optional_db
from app.services.analytics_service import get_dataset_stats
from app.services.prediction_service import resolve_backend_path
from app.core.logging import get_logger

logger = get_logger("truthlens.routes.dataset")
router = APIRouter()


def _fallback_dataset_stats() -> dict:
    meta_path = resolve_backend_path("app/ml/artifacts/model_metadata.json")
    total = 0
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                total = int(json.load(f).get("dataset_size", 0))
        except Exception:
            pass
    return {"total": total, "real_count": total // 2, "fake_count": total - (total // 2), "source_distribution": {}}


@router.get("/stats")
def get_stats(db: Optional[Session] = Depends(get_optional_db)):
    if db is None:
        return _fallback_dataset_stats()
    try:
        stats = get_dataset_stats(db)
        if stats.get("total", 0) == 0:
            return _fallback_dataset_stats()
        return stats
    except Exception as e:
        logger.warning(f"Dataset stats DB query failed: {e}")
        return _fallback_dataset_stats()
