from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from app.schemas.prediction import PredictRequest, PredictResponse
from app.services.prediction_service import prediction_service
from app.services.verification_service import verify_claim_against_news
from app.database.session import get_optional_db
from app.models.prediction import Prediction
from app.core.logging import get_logger

logger = get_logger("truthlens.routes.prediction")
router = APIRouter()


@router.post("", response_model=PredictResponse)
@router.post("/", response_model=PredictResponse)
async def predict(request: PredictRequest, db: Optional[Session] = Depends(get_optional_db)):
    try:
        result = prediction_service.predict(request.headline or "", request.content or "")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Prediction inference failed: {exc}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to run prediction model. Please try again."
        )

    # Real-time source & claim verification against recent news
    try:
        evidence = await verify_claim_against_news(
            db=db,
            headline=request.headline or "",
            content=request.content or "",
            ml_prediction=result.get("prediction", "REAL"),
            ml_confidence=float(result.get("confidence") or 0.0),
        )
        result["evidence_verification"] = evidence
        result["final_verdict"] = evidence.get("final_verdict", "UNVERIFIED")
    except Exception as ver_err:
        logger.warning(f"Evidence verification skipped: {ver_err}")
        result["evidence_verification"] = None
        result["final_verdict"] = "UNVERIFIED"

    if db is not None:
        try:
            db_pred = Prediction(
                headline=request.headline,
                content=request.content,
                prediction=result.get("prediction"),
                confidence=result.get("confidence"),
                model_name=result.get("model_name"),
                processing_time_ms=result.get("processing_time_ms")
            )
            db.add(db_pred)
            db.commit()
        except Exception as db_err:
            logger.warning(f"Failed to persist prediction to database (returning prediction anyway): {db_err}")
            try:
                db.rollback()
            except Exception:
                pass

    result["disclaimer"] = (
        "ML classification reflects learned linguistic patterns and does not represent factual probability. "
        "Evidence-based assessment reflects corroboration or contradiction found in available recent news sources."
    )
    return PredictResponse(**result)