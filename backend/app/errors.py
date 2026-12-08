from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Erro de negócio devolvido como {"error": {"code", "message"}}."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


_FIELD_MESSAGES = {
    "name": "Informe o nome (de 2 a 80 caracteres).",
    "gift_ideas": "Informe as ideias de presente (até 300 caracteres).",
    "phone": "Informe o WhatsApp com DDD e 9 dígitos.",
    "excluded_ids": "Lista de exclusões inválida.",
}


def _error(status_code: int, code: str, message: str, **extra: object) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content={"error": {"code": code, "message": message, **extra}}
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
        return _error(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for item in exc.errors():
            location = [str(part) for part in item["loc"] if part not in ("body", "query")]
            name = location[0] if location else "body"
            fields[name] = _FIELD_MESSAGES.get(name, "Valor inválido.")
        return _error(422, "VALIDATION_ERROR", "Verifique os campos informados.", fields=fields)
