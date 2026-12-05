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


class AuthenticationFailed(SophiaError):
    status_code = 401
    code = "unauthenticated"


class UnsupportedFile(SophiaError):
    status_code = 415
    code = "unsupported_file"


class FileTooLarge(SophiaError):
    status_code = 413
    code = "file_too_large"


class ServiceUnavailable(SophiaError):
    status_code = 503
    code = "service_unavailable"
