from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime
from typing import Optional
import os
import time
from app.database.session import get_optional_db
from app.core.config import settings
from app.services.prediction_service import resolve_backend_path

router = APIRouter()


@router.get("")
@router.get("/")
def health_check(db: Optional[Session] = Depends(get_optional_db)):
    start = time.perf_counter()
    status = "ok"

    # Check DB
    db_status = "ok"
    if db is None:
        db_status = "error"
        status = "degraded"
    else:
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"
            status = "degraded"

    # Check artifacts
    model_exists = os.path.exists(resolve_backend_path(settings.MODEL_PATH))
    vectorizer_exists = os.path.exists(resolve_backend_path(settings.VECTORIZER_PATH))

    if not model_exists or not vectorizer_exists:
        status = "degraded"

    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

    return {
        "status": status,
        "database": db_status,
        "model": "ok" if model_exists else "missing",
        "vectorizer": "ok" if vectorizer_exists else "missing",
        "response_time_ms": elapsed_ms,
        "timestamp": datetime.utcnow().isoformat()
    }
