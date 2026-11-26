import logging
import sys

from fastapi import FastAPI
from contextlib import asynccontextmanager
from thesis_backend.services.extraction import shutdown
from thesis_backend.api.health import router as health_router
from thesis_backend.config import settings
from thesis_backend.api.applications import (
    candidate_router as candidate_applications_router,
    job_router as job_applications_router,
    reason_router as disposition_reasons_router,
    router as applications_router,
)
from thesis_backend.api.extractions import router as extractions_router
from thesis_backend.api.candidates import (
    document_router,
    router as candidates_router,
)
from thesis_backend.api.jobs import router as jobs_router
from thesis_backend.services.object_storage import initialize_bucket

performance_logger = logging.getLogger("thesis_backend.performance")
performance_logger.handlers.clear()
performance_handler = logging.StreamHandler(sys.stdout)
performance_handler.setFormatter(
    logging.Formatter("%(asctime)s %(levelname)s %(message)s")
)
performance_logger.addHandler(performance_handler)
performance_logger.setLevel(logging.INFO)
performance_logger.propagate = False

logger = logging.getLogger("uvicorn.error")

@asynccontextmanager
async def lifespan(app: FastAPI):
    performance_logger.disabled = False
    logger.info("Starting %s", settings.app_name)
    initialize_bucket()
    yield
    logger.info("Stopping %s", settings.app_name)
    shutdown()

app = FastAPI(
    title=settings.app_name,
    debug=settings.app_debug,
    lifespan=lifespan,
)

app.include_router(health_router, prefix="/api")
app.include_router(extractions_router, prefix="/api")
app.include_router(candidates_router, prefix="/api")
app.include_router(document_router, prefix="/api")
app.include_router(jobs_router, prefix="/api")
app.include_router(applications_router, prefix="/api")
app.include_router(job_applications_router, prefix="/api")
app.include_router(candidate_applications_router, prefix="/api")
app.include_router(disposition_reasons_router, prefix="/api")
