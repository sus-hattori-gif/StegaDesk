"""User-facing service errors. Messages never contain secrets, passwords or decoded content."""


class ServiceError(Exception):
    """Raised by services for expected, user-correctable problems.

    code    -- stable machine-readable identifier (used by the UI for translation)
    message -- English fallback text, safe to show and to log
    details -- optional non-sensitive numbers (e.g. capacity) for message formatting
    """

    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def __str__(self) -> str:
        return self.message
