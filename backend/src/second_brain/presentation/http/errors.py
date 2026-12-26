"""Traduz exceções em respostas HTTP, sempre com uma mensagem que a pessoa entende."""

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from second_brain.domain.access import (
    LoginRequired,
    ReadOnlyDemo,
    TooManyAttempts,
    WrongPassword,
)
from second_brain.domain.conversation import ConversationNotFound
from second_brain.domain.entry import EntryChanged, EntryNotFound, InvalidText

RESPONSES: dict[type[Exception], tuple[int, str]] = {
    LoginRequired: (401, "Entre para continuar."),
    WrongPassword: (401, "Senha incorreta."),
    ReadOnlyDemo: (403, "A demonstração é somente leitura."),
    EntryNotFound: (404, "Anotação não encontrada."),
    ConversationNotFound: (404, "Conversa não encontrada."),
    EntryChanged: (
        409,
        "Esta anotação mudou em outro lugar. Copie o que escreveu, cancele e edite a versão nova.",
    ),
    TooManyAttempts: (429, "Muitas tentativas. Espere 15 minutos e tente de novo."),
}


def _message(status: int, message: str) -> JSONResponse:
    return JSONResponse({"message": message}, status_code=status)


def _known_error(request: Request, error: Exception) -> JSONResponse:
    return _message(*RESPONSES[type(error)])


def _validation_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)  # noqa: S101
    first = error.errors()[0]
    cause = first.get("ctx", {}).get("error")
    if isinstance(cause, InvalidText):
        return _message(422, str(cause))
    field = first["loc"][-1] if first["loc"] else "dados"
    return _message(422, f"Valor inválido em {field}." if isinstance(field, str) else "Inválido.")


def _http_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # noqa: S101
    return _message(error.status_code, str(error.detail))


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    for error in RESPONSES:
        app.add_exception_handler(error, _known_error)
