"""Application entry point: wiring, error format and request logging. No business logic."""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app import telemetry
from app.api.routes import router
from app.api.security import check_rate_limit
from app.config import get_settings
from app.errors import AppError
from app.graph import build_graph
from app.llm import LLMError
from app.service import SessionService
from app.store import open_checkpointer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("app")
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


def error_response(status: int, code: str, message: str, **extra) -> JSONResponse:
    """Every error has the same shape: {"error": {"code", "message"}}."""
    return JSONResponse({"error": {"code": code, "message": message, **extra}}, status_code=status)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the database once at startup and close it at shutdown."""
    async with open_checkpointer() as (checkpointer, pool):
        await telemetry.setup(pool)
        app.state.service = SessionService(build_graph(checkpointer), checkpointer)
        logger.info("started storage=%s", "postgres" if pool else "memory")
        yield
        telemetry.shutdown()       # send any traces still waiting


def create_app() -> FastAPI:
    app = FastAPI(title="AI CV Builder & Optimizer", version="1.0.0", lifespan=lifespan,
                  description="Builds or tailors a CV with five agents, without inventing facts.")

    @app.middleware("http")
    async def protect_and_log(request: Request, call_next):
        request_id, started = uuid.uuid4().hex[:8], time.perf_counter()
        try:
            if request.method in ("POST", "DELETE"):
                check_rate_limit(request.client.host if request.client else "unknown")
                # refuse oversized uploads before reading them (two files plus form overhead)
                if int(request.headers.get("content-length") or 0) > 2 * get_settings().max_file_bytes + 100_000:
                    return error_response(413, "file_too_large", "The upload is too large.")
            response = await call_next(request)
        except AppError as error:
            response = error_response(error.status_code, error.code, error.message)
        # session ids work like passwords, so only a short prefix is logged
        path = "/".join(p[:8] if len(p) == 36 else p for p in request.url.path.split("/"))
        logger.info("request id=%s %s %s status=%d ms=%d", request_id, request.method, path,
                    response.status_code, (time.perf_counter() - started) * 1000)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(AppError)
    async def app_error(_: Request, error: AppError):
        return error_response(error.status_code, error.code, error.message)

    @app.exception_handler(LLMError)
    async def llm_error(_: Request, error: LLMError):
        extra = {"session_id": error.session_id} if hasattr(error, "session_id") else {}
        return error_response(503, "llm_unavailable",
                              "The AI service is busy or unavailable. Please retry in a minute.", **extra)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError):
        # name the bad fields only: echoing the values back could expose personal data
        fields = ", ".join(".".join(str(p) for p in e["loc"][1:]) for e in error.errors())
        return error_response(422, "validation_error", f"Invalid request data: {fields}")

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException):
        return error_response(error.status_code, "http_error", str(error.detail))

    @app.exception_handler(Exception)
    async def unexpected(_: Request, error: Exception):
        logger.error("unhandled_error type=%s", type(error).__name__)   # no message: may hold CV text
        return error_response(500, "internal_error", "Something went wrong on our side.")

    app.include_router(router)
    if FRONTEND.exists():   # the website is served by the same app, so there is one URL to deploy
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    return app


app = create_app()
