"""API routes. They only translate HTTP to service calls."""

from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Request, Response, UploadFile

from app import telemetry
from app.api.models import AnswerRequest, ErrorResponse, GenerateRequest, SessionView
from app.config import get_settings
from app.errors import FileTooLarge
from app.service import SessionService, Upload

ERRORS = {code: {"model": ErrorResponse, "description": text} for code, text in {
    400: "Bad input, e.g. not a job description or no extractable text", 404: "Session not found",
    409: "Not allowed in the current state", 413: "File too large", 415: "Unsupported file type",
    422: "Invalid request data", 429: "Rate limit exceeded", 503: "The LLM service is unavailable"}.items()}

router = APIRouter(prefix="/api", responses=ERRORS)

MEDIA_TYPES = {"pdf": "application/pdf",
               "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def service(request: Request) -> SessionService:
    return request.app.state.service


async def read_upload(upload: UploadFile | None) -> Upload | None:
    """Read at most one byte over the limit, so a huge file cannot fill memory."""
    if upload is None or not upload.filename:
        return None
    limit = get_settings().max_file_bytes
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise FileTooLarge(f"The file is larger than {limit // (1024 * 1024)} MB.")
    return upload.filename, data


@router.get("/health", tags=["system"], summary="Is the server alive?")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/metrics", tags=["system"], summary="Latency, tokens, cost and error rate per agent and path")
async def read_metrics() -> dict:
    return await telemetry.metrics()


@router.post("/sessions", status_code=201, tags=["sessions"],
             summary="Start a session (with a CV file = Path B, without = Path A)")
async def create_session(
    request: Request,
    job_description: Annotated[str | None, Form(description="Pasted job description")] = None,
    jd_file: Annotated[UploadFile | None, File(description="Or the job description as a file")] = None,
    cv_file: Annotated[UploadFile | None, File(description="Your CV: PDF, DOCX, TXT or MD")] = None,
) -> SessionView:
    return await service(request).create(job_description, await read_upload(jd_file),
                                         await read_upload(cv_file))


@router.get("/sessions/{session_id}", tags=["sessions"], summary="Read the session state")
async def read_session(request: Request, session_id: str) -> SessionView:
    return await service(request).view(session_id)


@router.post("/sessions/{session_id}/answers", tags=["interview"], summary="Answer the current question")
async def send_answer(request: Request, session_id: str, body: AnswerRequest) -> SessionView:
    return await service(request).answer(session_id, body.answer, body.finish)


@router.post("/sessions/{session_id}/generate", status_code=201, tags=["cv"],
             summary="Approve the profile and generate the CV")
async def generate(request: Request, session_id: str, body: GenerateRequest) -> SessionView:
    return await service(request).generate(session_id, body.profile)


@router.post("/sessions/{session_id}/retry", tags=["sessions"], summary="Retry after a failed step")
async def retry(request: Request, session_id: str) -> SessionView:
    return await service(request).retry(session_id)


@router.get("/sessions/{session_id}/files/{kind}", tags=["cv"], summary="Download the CV",
            response_class=Response)
async def download(request: Request, session_id: str, kind: Literal["pdf", "docx"],
                   template: str = "classic") -> Response:
    content = await service(request).file(session_id, kind, template)
    return Response(content, media_type=MEDIA_TYPES[kind],
                    headers={"Content-Disposition": f'attachment; filename="cv.{kind}"'})


@router.delete("/sessions/{session_id}", status_code=204, tags=["sessions"],
               summary="Delete the session and all its data")
async def delete_session(request: Request, session_id: str) -> None:
    await service(request).delete(session_id)
