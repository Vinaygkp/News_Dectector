from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Optional
from app.database.session import get_optional_db
from app.schemas.dashboard import DashboardResponse
from app.services import analytics_service
from app.core.logging import get_logger

logger = get_logger("truthlens.routes.dashboard")
router = APIRouter()


def _empty_dashboard() -> dict:
    return {
        "stats": {
            "total_analyses": 0,
            "real_count": 0,
            "fake_count": 0,
            "avg_confidence": None,
            "real_percentage": 0.0,
            "fake_percentage": 0.0,
        },
        "prediction_distribution": [],
        "activity_over_time": [],
        "confidence_distribution": [{"range": f"{i*10}-{(i+1)*10}%", "count": 0} for i in range(10)],
        "model_performance": [],
    }


@router.get("", response_model=DashboardResponse)
@router.get("/", response_model=DashboardResponse)
def get_dashboard(db: Optional[Session] = Depends(get_optional_db)):
    if db is None:
        return _empty_dashboard()
    try:
        return {
            "stats": analytics_service.get_dashboard_stats(db),
            "prediction_distribution": analytics_service.get_prediction_distribution(db),
            "activity_over_time": analytics_service.get_activity_over_time(db),
            "confidence_distribution": analytics_service.get_confidence_distribution(db),
            "model_performance": analytics_service.get_model_performance(db)
        }
    except Exception as e:
        logger.warning(f"Dashboard DB query failed, returning empty dashboard: {e}")
        return _empty_dashboard()
