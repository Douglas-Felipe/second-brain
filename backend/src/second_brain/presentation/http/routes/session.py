from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from second_brain.domain.access import ReadOnlyDemo
from second_brain.presentation.http.dependencies import ServicesDep, SettingsDep, client_ip

router = APIRouter(prefix="/api")


class LoginInput(BaseModel):
    password: str = Field(max_length=1000)


@router.post("/login", status_code=204)
def login(body: LoginInput, request: Request, services: ServicesDep, settings: SettingsDep) -> None:
    if settings.demo_mode:
        raise ReadOnlyDemo
    services.login.log_in(body.password, client_ip(request))
    request.session["authenticated"] = True


@router.post("/logout", status_code=204)
def logout(request: Request) -> None:
    request.session.clear()


@router.get("/session")
def session_status(request: Request, settings: SettingsDep) -> dict[str, bool]:
    return {
        "authenticated": bool(request.session.get("authenticated")),
        "demo": settings.demo_mode,
    }
