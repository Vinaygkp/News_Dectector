from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from typing import Optional
import json
import subprocess
import os
import threading
from app.database.session import get_optional_db
from app.models.model_metrics import ModelMetrics
from app.models.model_version import ModelVersion
from app.core.config import settings
from app.core.logging import get_logger
from app.services.prediction_service import resolve_backend_path

logger = get_logger("truthlens.routes.model")
router = APIRouter()


def _load_metrics_from_file() -> list:
    metrics_path = resolve_backend_path(settings.METRICS_PATH)
    if not os.path.exists(metrics_path):
        return []
    try:
        with open(metrics_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return [
            {
                "model_name": name,
                "accuracy": vals.get("accuracy"),
                "precision_score": vals.get("precision"),
                "recall_score": vals.get("recall"),
                "f1_score": vals.get("f1"),
            }
            for name, vals in raw.items()
            if isinstance(vals, dict)
        ]
    except Exception as e:
        logger.warning(f"Failed to read metrics.json fallback: {e}")
        return []


@router.get("/metrics")
def get_metrics(db: Optional[Session] = Depends(get_optional_db)):
    if db is not None:
        try:
            metrics = db.query(ModelMetrics).order_by(ModelMetrics.created_at.desc()).all()
            if metrics:
                return metrics
        except Exception as e:
            logger.warning(f"DB metrics query failed, falling back to metrics.json: {e}")
    return _load_metrics_from_file()


@router.get("/info")
def get_info(db: Optional[Session] = Depends(get_optional_db)):
    version_info = None
    if db is not None:
        try:
            version_info = db.query(ModelVersion).order_by(ModelVersion.created_at.desc()).first()
        except Exception as e:
            logger.warning(f"DB model_version query failed: {e}")
    return {
        "model_name": settings.MODEL_NAME,
        "model_path": settings.MODEL_PATH,
        "vectorizer_path": settings.VECTORIZER_PATH,
        "version_info": version_info
    }

def run_training_script():
    script_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "scripts", "train_model.py")
    subprocess.run(["python", script_path])

@router.post("/admin/retrain")
def retrain_model(x_admin_key: Optional[str] = Header(None)):
    if x_admin_key != settings.ADMIN_RETRAIN_KEY:
        raise HTTPException(status_code=403, detail="Invalid admin key")
    
    thread = threading.Thread(target=run_training_script)
    thread.start()
    return {"status": "retraining_started"}
