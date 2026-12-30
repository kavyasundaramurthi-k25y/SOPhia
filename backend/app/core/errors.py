"""Domain errors mapped to HTTP responses by a central handler in main.py."""


class SophiaError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(SophiaError):
    status_code = 404
    code = "not_found"


class ValidationFailed(SophiaError):
    status_code = 422
    code = "validation_failed"


class PermissionDenied(SophiaError):
    status_code = 403
    code = "forbidden"


class PasswordChangeRequired(SophiaError):
    status_code = 403
    code = "password_change_required"


class AuthenticationFailed(SophiaError):
    status_code = 401
    code = "unauthenticated"


class UnsupportedFile(SophiaError):
    status_code = 415
    code = "unsupported_file"


class FileTooLarge(SophiaError):
    status_code = 413
    code = "file_too_large"


class RateLimited(SophiaError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, message: str, *, retry_after: int = 60):
        super().__init__(message, details={"retry_after_s": retry_after})
        self.headers = {"Retry-After": str(retry_after)}


class Conflict(SophiaError):
    status_code = 409
    code = "conflict"


class ServiceUnavailable(SophiaError):
    status_code = 503
    code = "service_unavailable"
