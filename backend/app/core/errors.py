class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: object | None = None):
        super().__init__(message)
        self.message = message
        self.details = details


class Unauthorized(AppError):
    status_code, code = 401, "unauthorized"


class Forbidden(AppError):
    status_code, code = 403, "forbidden"


class NotFound(AppError):
    status_code, code = 404, "not_found"


class Conflict(AppError):
    status_code, code = 409, "conflict"


class Invalid(AppError):
    status_code, code = 422, "validation_error"


class TooLarge(AppError):
    status_code, code = 413, "payload_too_large"


class RateLimited(AppError):
    status_code, code = 429, "rate_limited"
