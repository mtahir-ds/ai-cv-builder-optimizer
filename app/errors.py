"""Errors that are the user's to fix. Each carries the HTTP status the API will return."""


class AppError(Exception):
    """Base class. `message` is safe to show to the user: it never contains CV text."""

    status_code = 400
    code = "bad_request"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidInput(AppError):
    code = "invalid_input"


class FileTooLarge(AppError):
    status_code = 413
    code = "file_too_large"


class UnsupportedFile(AppError):
    status_code = 415
    code = "unsupported_file_type"


class NoExtractableText(AppError):
    code = "no_extractable_text"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    """The action is not allowed in the session's current state."""

    status_code = 409
    code = "conflict"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"
