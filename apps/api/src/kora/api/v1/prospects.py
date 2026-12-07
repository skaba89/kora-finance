"""Demandes de démonstration (L15b) : formulaire public et suivi plateforme."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, EmailStr, Field

from kora import prospects
from kora.api.v1.common import TENANT_ERRORS, WRITE_ERRORS, Limit, Offset, RequestBody
from kora.auth.deps import CurrentUser, DbSession
from kora.core.config import get_settings
from kora.core.errors import ErrorResponse
from kora.core.rate_limit import rate_limit
from kora.worker import tasks
from kora.worker.enqueue import enqueue_best_effort

router = APIRouter(tags=["prospects"])

_demo_limit = rate_limit("demo", lambda: get_settings().demo_requests_per_minute)

Sector = Literal[
    "commerce", "services", "industrie", "mines", "btp", "agriculture",
    "ong", "institution", "cabinet", "autre",
]  # fmt: skip
Size = Literal["1-9", "10-49", "50-249", "250+"]
Status = Literal["NEW", "CONTACTED", "QUALIFIED", "CLOSED"]


class DemoRequestCreate(RequestBody):
    full_name: Annotated[str, Field(min_length=1, max_length=120)]
    company: Annotated[str, Field(min_length=1, max_length=160)]
    job_title: Annotated[str | None, Field(max_length=120)] = None
    email: EmailStr
    phone: Annotated[str | None, Field(max_length=32, pattern=r"^[0-9+()\s.-]*$")] = None
    sector: Sector
    company_size: Size
    need: Annotated[str | None, Field(max_length=2000)] = None
    locale: Literal["fr", "en"] = "fr"
    consent: bool
    # Champ piège : invisible pour un humain, rempli par les robots naïfs.
    website: Annotated[str, Field(max_length=200)] = ""


@router.post(
    "/demo-requests",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_demo_limit)],
    responses={422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
def submit_demo_request(body: DemoRequestCreate, db: DbSession) -> None:
    """Toujours 202 : un robot qui remplit le champ piège ne sait pas qu'il est ignoré."""
    if body.website:
        return
    request_id = prospects.submit(
        db,
        prospects.DemoRequestInput(
            full_name=body.full_name,
            company=body.company,
            job_title=body.job_title,
            email=str(body.email),
            phone=body.phone,
            sector=body.sector,
            company_size=body.company_size,
            need=body.need,
            locale=body.locale,
            consent=body.consent,
        ),
    )
    db.commit()
    # La demande est enregistrée : un échec de file ne l'annule pas (journalisé).
    enqueue_best_effort(tasks.notify_demo_request, str(request_id))
    enqueue_best_effort(tasks.acknowledge_demo_request, str(request_id))


class DemoRequestOut(BaseModel):
    id: uuid.UUID
    full_name: str
    company: str
    job_title: str | None
    email: str
    phone: str | None
    sector: str
    company_size: str
    need: str | None
    locale: str
    status: Status
    created_at: datetime
    status_changed_at: datetime | None


class DemoRequestPageOut(BaseModel):
    items: list[DemoRequestOut]
    total: int
    limit: int
    offset: int


class DemoRequestStatusUpdate(RequestBody):
    status: Status


@router.get("/platform/demo-requests", responses=TENANT_ERRORS)
def list_demo_requests(
    user: CurrentUser,
    db: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
    status_filter: Annotated[Status | None, Query(alias="status")] = None,
) -> DemoRequestPageOut:
    """Suivi des prospects, réservé à l'administration plateforme (MFA selon réglage)."""
    page = prospects.list_requests(db, user.id, status=status_filter, limit=limit, offset=offset)
    return DemoRequestPageOut(
        items=[DemoRequestOut.model_validate(r, from_attributes=True) for r in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.put("/platform/demo-requests/{request_id}/status", responses=WRITE_ERRORS)
def update_demo_request_status(
    user: CurrentUser, db: DbSession, request_id: uuid.UUID, body: DemoRequestStatusUpdate
) -> DemoRequestOut:
    request = prospects.change_status(db, user.id, request_id, body.status)
    db.commit()
    return DemoRequestOut.model_validate(request, from_attributes=True)
