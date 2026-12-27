import json
import os
from ipaddress import IPv6Address, ip_address, ip_network
from typing import Annotated

from fastapi import Depends, Request

from second_brain.application.services import Services
from second_brain.domain.access import LoginRequired, ReadOnlyDemo
from second_brain.shared.config import Settings


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


SettingsDep = Annotated[Settings, Depends(_settings)]
ServicesDep = Annotated[Services, Depends(_services)]


def require_access(request: Request, settings: SettingsDep) -> None:
    """Protege todas as rotas do diário."""
    if settings.demo_mode:
        if request.method != "GET" and request.url.path != "/api/ask":
            raise ReadOnlyDemo
    elif not request.session.get("authenticated"):
        raise LoginRequired


def _visitor_address(value: str) -> str:
    """Uma conexão IPv6 recebe uma rede /64 inteira, então a rede conta como um só visitante."""
    address = ip_address(value)
    if not isinstance(address, IPv6Address):
        return value
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    return str(ip_network((address, 64), strict=False))


def client_ip(request: Request) -> str:
    """Nunca usa X-Forwarded-For, que o visitante pode forjar."""
    if "AWS_LAMBDA_FUNCTION_NAME" not in os.environ:
        return request.client.host if request.client else "unknown"
    try:
        # O Lambda Web Adapter repassa aqui o contexto montado pela AWS.
        context = json.loads(request.headers["x-amzn-request-context"])
        return _visitor_address(context["http"]["sourceIp"])
    except (KeyError, TypeError, ValueError):
        return "unknown"
