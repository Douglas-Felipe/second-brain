import os

from fastapi import Depends, FastAPI
from starlette.middleware.sessions import SessionMiddleware

from second_brain.application.asking.assistant import Assistant
from second_brain.application.services import Services
from second_brain.presentation.http.dependencies import require_access
from second_brain.presentation.http.errors import add_error_handlers
from second_brain.presentation.http.interface import Interface
from second_brain.presentation.http.middleware import ErrorMiddleware, FlushMiddleware
from second_brain.presentation.http.routes import budget, entries, events, session
from second_brain.presentation.http.routes.ask import create_ask_router
from second_brain.shared.config import Settings

SESSION_SECONDS = 30 * 24 * 3600


def create_app(settings: Settings, services: Services) -> FastAPI:
    app = FastAPI(
        title="Segundo cérebro",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # A telemetria do FastAPI registra mensagens de exceção, que podem conter o diário.
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )
    app.state.settings = settings
    app.state.services = services
    if services.assistant is None:
        app.include_router(events.router)
    else:
        _add_diary(app, settings, services.assistant)
    app.add_middleware(ErrorMiddleware)
    if "AWS_LAMBDA_FUNCTION_NAME" in os.environ:
        app.add_middleware(FlushMiddleware)
    add_error_handlers(app)

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # Por último, porque responde a qualquer caminho.
    if settings.static_dir and services.assistant is not None:
        app.mount("/", Interface(directory=settings.static_dir, html=True))
    return app


def _add_diary(app: FastAPI, settings: Settings, assistant: Assistant) -> None:
    app.include_router(session.router)
    for router in (entries.router, create_ask_router(assistant), budget.router):
        app.include_router(router, dependencies=[Depends(require_access)])
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_key,
        max_age=SESSION_SECONDS,
        same_site="strict",
        https_only=True,
    )
