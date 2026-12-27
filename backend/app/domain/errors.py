"""One error type for every business rule. REST and MCP both turn it into the same answer."""


class AppError(Exception):
    def __init__(self, code: str, message: str, next_step: str = "", status: int = 400, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_step = next_step
        self.status = status
        self.details = details

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "next_step": self.next_step,
                **self.details}
