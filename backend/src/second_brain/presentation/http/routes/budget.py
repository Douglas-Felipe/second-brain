from fastapi import APIRouter

from second_brain.presentation.http.dependencies import ServicesDep

router = APIRouter(prefix="/api")


@router.get("/budget")
def budget(services: ServicesDep) -> dict[str, float | bool]:
    status = services.meter.month_status()
    return {
        "spent_usd": float(status.spent_usd),
        "limit_usd": float(status.limit_usd),
        "ratio": float(status.ratio),
        "exceeded": status.exceeded,
        "has_unknown_costs": status.has_unknown_costs,
    }
