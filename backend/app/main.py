from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from sqlalchemy import text
import logging

from app.core.config import settings
from app.core.logging import get_logger
from app.database.connection import Base, engine
from app.routes import health, prediction, history, dashboard, model, dataset, live_news, admin

logger = get_logger("truthlens.startup")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting TruthLens API...")
    
    # Check Database Connection & Initialize Tables
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            logger.info("Database connection successfully established.")
            
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables verified/created successfully.")
    except Exception as e:
        logger.error(f"Database connection/initialization error: {e}")
        
    # Preload ML models into memory at startup
    try:
        from app.services.prediction_service import prediction_service
        prediction_service._load_artifacts()
        logger.info("ML Model artifacts successfully preloaded into memory.")
    except Exception as e:
        logger.warning(f"ML Model preload warning: {e}")

    # Start background scheduled news ingestion
    from app.services.scheduler_service import start_scheduler, stop_scheduler
    start_scheduler()

    yield
    await stop_scheduler()
    logger.info("Shutting down TruthLens API.")


app = FastAPI(
    title="TruthLens API",
    description="Fake News Detection using NLP and Machine Learning",
    version="1.0.0",
    lifespan=lifespan,
    redirect_slashes=False  # Avoids 307 Temporary Redirect issues on trailing slashes
)

# CORS configuration - allow production Vercel frontend, localhost dev origins, and any FRONTEND_URL entries
DEFAULT_ALLOWED_ORIGINS = [
    "https://news-detector.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

env_origins = [
    origin.strip().rstrip("/")
    for origin in settings.FRONTEND_URL.split(",")
    if origin.strip() and origin.strip() != "*"
] if settings.FRONTEND_URL else []

origins = list(dict.fromkeys(DEFAULT_ALLOWED_ORIGINS + env_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception on {request.method} {request.url}: {exc}", exc_info=True)
    headers = {}
    origin = request.headers.get("origin")
    if origin and (origin in origins or origin.endswith(".vercel.app")):
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please try again."},
        headers=headers,
    )


# Mount routers
app.include_router(health.router, prefix="/api/health", tags=["Health"])
app.include_router(prediction.router, prefix="/api/predict", tags=["Prediction"])
app.include_router(history.router, prefix="/api/history", tags=["History"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["Dashboard"])
app.include_router(model.router, prefix="/api/model", tags=["Model"])
app.include_router(dataset.router, prefix="/api/dataset", tags=["Dataset"])
app.include_router(live_news.router, prefix="/api/live-news", tags=["Live News"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])


@app.get("/", tags=["Root"])
def read_root():
    return {
        "status": "TruthLens API is running",
        "version": "1.0.0",
        "docs": "/docs"
    }