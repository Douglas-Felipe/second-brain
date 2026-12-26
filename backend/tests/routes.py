from fastapi.routing import APIRoute


def api_requests(app, skip):
    """Todas as rotas em /api, como pares (método, caminho preenchido)."""
    found = []
    pending = list(app.routes)
    while pending:
        route = pending.pop()
        if hasattr(route, "original_router"):
            pending.extend(route.original_router.routes)
        elif isinstance(route, APIRoute):
            if route.path.startswith("/api") and route.path not in skip:
                path = route.path.replace("{entry_id}", "1")
                found += [(method, path) for method in route.methods - {"HEAD", "OPTIONS"}]
        else:
            assert not getattr(route, "path", "").startswith("/api"), "rota não verificada"
    return found
