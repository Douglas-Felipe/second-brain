from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AfterValidator, BaseModel, ConfigDict

from second_brain.domain.entry import Entry, Period, validate_entry_text
from second_brain.presentation.http.dependencies import ServicesDep

router = APIRouter(prefix="/api/entries")


class EntryInput(BaseModel):
    text: Annotated[str, AfterValidator(validate_entry_text)]
    entry_date: date


class EntryUpdate(EntryInput):
    version: int


class EntryOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    entry_date: date
    status: str
    version: int
    created_at: datetime
    updated_at: datetime


class EntryPage(BaseModel):
    items: list[EntryOutput]
    total: int


def _sweep_when_opened(services: ServicesDep) -> None:
    """Roda antes da resposta porque o Lambda congela depois dela."""
    services.sweeper.sweep_if_due()


@router.post("", status_code=201, response_model=EntryOutput)
def create_entry(body: EntryInput, services: ServicesDep) -> Entry:
    return services.entries.create(body.text, body.entry_date)


@router.get("", response_model=EntryPage, dependencies=[Depends(_sweep_when_opened)])
def list_entries(
    services: ServicesDep,
    start: date | None = None,
    end: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    items, total = services.entries.page(Period(start, end), limit, offset)
    return {"items": items, "total": total}


@router.get("/{entry_id}", response_model=EntryOutput)
def get_entry(entry_id: int, services: ServicesDep) -> Entry:
    return services.entries.get(entry_id)


@router.put("/{entry_id}", response_model=EntryOutput)
def update_entry(entry_id: int, body: EntryUpdate, services: ServicesDep) -> Entry:
    return services.entries.edit(entry_id, body.text, body.entry_date, body.version)


@router.post("/{entry_id}/retry", response_model=EntryOutput)
def retry_entry(entry_id: int, services: ServicesDep) -> Entry:
    return services.entries.retry(entry_id)


@router.delete("/{entry_id}", status_code=204)
def delete_entry(entry_id: int, services: ServicesDep) -> None:
    services.entries.delete(entry_id)
