"""Only fixed, input-independent messages cross the workspace boundary."""


class Failure(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


def unavailable(code: str = "STORAGE_UNAVAILABLE") -> Failure:
    return Failure(503, code, "Workspace unavailable. Check local storage and retry.")


def missing() -> Failure:
    return Failure(404, "NOT_FOUND", "The requested resource does not exist.")
