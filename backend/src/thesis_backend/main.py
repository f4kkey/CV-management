import logging
import sys

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from thesis_backend.services.extraction import shutdown
from thesis_backend.api.health import router as health_router
from thesis_backend.api.auth import require_recruitment_staff, router as auth_router
from thesis_backend.api.admin import router as administration_router
from thesis_backend.api.review import router as review_router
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
from thesis_backend.api.overview import router as overview_router
from thesis_backend.bootstrap_accounts import create_default_accounts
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
    create_default_accounts()
    yield
    logger.info("Stopping %s", settings.app_name)
    shutdown()

app = FastAPI(
    title=settings.app_name,
    debug=settings.app_debug,
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validate_request(request: Request, error: RequestValidationError):
    if request.method == "POST" and request.url.path.rstrip("/") in {"/api/auth/login", "/api/admin/users"}:
        return JSONResponse(
            {"detail": "Enter a valid username and password."}, status_code=422,
        )
    return await request_validation_exception_handler(request, error)

@app.middleware("http")
async def prevent_api_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(administration_router, prefix="/api")
app.include_router(review_router, prefix="/api")
workspace = APIRouter(prefix="/api", dependencies=[Depends(require_recruitment_staff)])
for router in (
    extractions_router, candidates_router, document_router, jobs_router, applications_router,
    job_applications_router, candidate_applications_router, disposition_reasons_router, overview_router,
):
    workspace.include_router(router)
app.include_router(workspace)
