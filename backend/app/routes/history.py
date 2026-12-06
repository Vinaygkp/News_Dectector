from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import Optional
from app.database.session import get_optional_db
from app.models.prediction import Prediction
from app.schemas.history import HistoryResponse, HistoryItem
from app.core.logging import get_logger
import math

logger = get_logger("truthlens.routes.history")
router = APIRouter()


@router.get("", response_model=HistoryResponse)
@router.get("/", response_model=HistoryResponse)
def get_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str = "",
    filter: str = "all",
    sort: str = "desc",
    db: Optional[Session] = Depends(get_optional_db)
):
    if db is None:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "pages": 0}
    try:
        query = db.query(Prediction)

        if filter in ["REAL", "FAKE", "real", "fake"]:
            query = query.filter(Prediction.prediction == filter.upper())

        if search:
            search_term = f"%{search}%"
            query = query.filter(
                or_(
                    Prediction.headline.ilike(search_term),
                    Prediction.content.ilike(search_term)
                )
            )

        if sort == "asc":
            query = query.order_by(Prediction.created_at.asc())
        else:
            query = query.order_by(Prediction.created_at.desc())

        total = query.count()
        pages = math.ceil(total / page_size) if total > 0 else 0
        items = query.offset((page - 1) * page_size).limit(page_size).all()

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": pages
        }
    except Exception as e:
        logger.warning(f"History DB query failed: {e}")
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "pages": 0}


@router.get("/{id}", response_model=HistoryItem)
def get_history_item(id: int, db: Optional[Session] = Depends(get_optional_db)):
    if db is None:
        raise HTTPException(status_code=404, detail="Prediction not found")
    try:
        item = db.query(Prediction).filter(Prediction.id == id).first()
    except Exception as e:
        logger.warning(f"History item DB query failed: {e}")
        raise HTTPException(status_code=404, detail="Prediction not found")
    if not item:
        raise HTTPException(status_code=404, detail="Prediction not found")
    return item
