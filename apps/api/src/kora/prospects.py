"""Demandes de démonstration (L15b) : enregistrement public, suivi plateforme.

Aucune donnée de dossier client n'est lue ni écrite. Le formulaire public est
protégé par limitation de débit (route), champ piège et consentement
obligatoire ; l'accusé de réception ne reprend aucune donnée saisie et son
nombre par adresse est borné.
"""

import hashlib
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.audit.service import record_event
from kora.core import quota
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, NotFoundError
from kora.db.tenant import current_tenant
from kora.email import templates
from kora.email.sender import OutgoingEmail
from kora.models.common import utcnow
from kora.models.prospects import DemoRequest, DemoRequestStatus
from kora.tenancy.module_config import require_platform_admin

logger = logging.getLogger(__name__)

SECTORS = (
    "commerce", "services", "industrie", "mines", "btp", "agriculture",
    "ong", "institution", "cabinet", "autre",
)  # fmt: skip
SIZES = ("1-9", "10-49", "50-249", "250+")


@dataclass(frozen=True)
class DemoRequestInput:
    full_name: str
    company: str
    job_title: str | None
    email: str
    phone: str | None
    sector: str
    company_size: str
    need: str | None
    locale: str
    consent: bool


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split()) if "\n" not in value else value.strip()
    return cleaned or None


def submit(session: Session, data: DemoRequestInput) -> uuid.UUID:
    """Enregistre la demande ; l'appelant commit puis met les emails en file."""
    if current_tenant(session) is not None:
        raise RuntimeError("Une demande de démonstration n'appartient à aucun dossier.")
    if not data.consent:
        raise BusinessRuleError("Le consentement est requis pour être recontacté.")
    if data.sector not in SECTORS or data.company_size not in SIZES:
        raise BusinessRuleError("Secteur ou taille d'entreprise invalide.")
    request = DemoRequest(
        full_name=_clean(data.full_name),
        company=_clean(data.company),
        job_title=_clean(data.job_title),
        email=data.email.strip().lower(),
        phone=_clean(data.phone),
        sector=data.sector,
        company_size=data.company_size,
        need=_clean(data.need),
        locale=data.locale if data.locale in ("fr", "en") else "fr",
        consent_at=utcnow(),
    )
    if not request.full_name or not request.company:
        raise BusinessRuleError("Nom et entreprise requis.")
    session.add(request)
    session.flush()
    record_event(
        session,
        action="demo_request.received",
        entity_type="demo_request",
        entity_id=request.id,
        payload={"sector": request.sector, "size": request.company_size},
    )
    return request.id


def prepare_acknowledgement(session: Session, request_id: uuid.UUID) -> OutgoingEmail | None:
    """Accusé de réception borné par adresse et par jour ; sans donnée saisie."""
    request = session.get(DemoRequest, request_id)
    if request is None:
        return None
    limit = get_settings().demo_acknowledgements_per_email_per_day
    # Clé Redis sans adresse en clair (empreinte), comme toute donnée personnelle.
    subject = hashlib.sha256(request.email.encode()).hexdigest()
    if not quota.allowed("demo-ack", subject, limit=limit, window_seconds=quota.DAY):
        logger.info(
            "accusé de démonstration non renvoyé (quota)", extra={"demande": str(request_id)}
        )
        return None
    return templates.render("demo_acknowledgement", request.locale, to=request.email)


def prepare_internal_notice(session: Session, request_id: uuid.UUID) -> OutgoingEmail | None:
    settings = get_settings()
    request = session.get(DemoRequest, request_id)
    if request is None or not settings.sales_email:
        return None
    return templates.render(
        "demo_request_internal",
        "fr",
        to=settings.sales_email,
        url=f"{settings.web_public_url}/administration/prospects",
        full_name=request.full_name,
        company=request.company,
        job_title=request.job_title or "—",
        email=request.email,
        phone=request.phone or "—",
        sector=request.sector,
        company_size=request.company_size,
        locale=request.locale,
        need=request.need or "—",
    )


@dataclass(frozen=True)
class DemoRequestPage:
    items: list[DemoRequest]
    total: int


def list_requests(
    session: Session,
    actor_id: uuid.UUID,
    *,
    status: str | None,
    limit: int,
    offset: int,
) -> DemoRequestPage:
    require_platform_admin(session, actor_id)
    if status is not None and status not in DemoRequestStatus.__members__:
        raise BusinessRuleError("Statut inconnu.")
    query = select(DemoRequest)
    count = select(func.count(DemoRequest.id))
    if status is not None:
        query = query.where(DemoRequest.status == status)
        count = count.where(DemoRequest.status == status)
    items = session.scalars(
        query.order_by(DemoRequest.created_at.desc(), DemoRequest.id).limit(limit).offset(offset)
    ).all()
    return DemoRequestPage(items=list(items), total=int(session.scalar(count) or 0))


def change_status(
    session: Session, actor_id: uuid.UUID, request_id: uuid.UUID, status: str
) -> DemoRequest:
    require_platform_admin(session, actor_id)
    if status not in DemoRequestStatus.__members__:
        raise BusinessRuleError("Statut inconnu.")
    request = session.scalar(
        select(DemoRequest).where(DemoRequest.id == request_id).with_for_update()
    )
    if request is None:
        raise NotFoundError("Demande introuvable.")
    previous = request.status
    if previous != status:
        request.status = status
        request.status_changed_at = utcnow()
        record_event(
            session,
            action="demo_request.status_changed",
            entity_type="demo_request",
            entity_id=request.id,
            actor_user_id=actor_id,
            payload={"from": previous, "to": status},
        )
    return request
