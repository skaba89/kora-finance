"""Dossier de financement partageable (phase 6, lot L1).

Un **paquet** fige, à une date, quatre documents lus sous un même instantané
(KF-05) : synthèse de financement (PDF), états financiers (PDF), tableau des flux
de trésorerie (PDF) et balance générale (Excel). Ils sont chiffrés dans le stockage
objet (clé par objet, empreinte SHA-256 vérifiée à chaque lecture) et ne sont
jamais recalculés : le tiers consulte exactement ce que le dirigeant a généré.

Un **lien** donne à un tiers (banque, institution de microfinance, investisseur)
un accès en lecture seule à un paquet, sans compte : seule l'empreinte du jeton est
conservée, l'expiration est obligatoire (90 jours au plus) et la révocation est
définitive. Chaque consultation est journalisée (`funding_share_accesses`).

Un lien inconnu, expiré, révoqué, ou dont le dossier a désactivé le module, reçoit
la même réponse : l'API ne révèle pas lequel de ces états s'applique.
"""

import hashlib
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.accounting.funding_document import funding_document
from kora.accounting.reports import resolve_period
from kora.accounting.statements import compute
from kora.audit.service import record_event
from kora.auth.one_time import new_token, token_hash
from kora.auth.service import RequestContext
from kora.core.errors import BusinessRuleError, ConflictError, InvalidLinkError, NotFoundError
from kora.db.snapshot import lecture_instantanee
from kora.db.tenant import bind_tenant
from kora.exports import builders, pdf, xlsx
from kora.exports.document import Document
from kora.exports.service import MAX_PDF_ROWS, MEDIA_TYPES, _check_quota, _slug
from kora.models.common import utcnow
from kora.models.funding import (
    FundingDocumentKind,
    FundingPack,
    FundingPackDocument,
    FundingShareAccess,
    FundingShareLink,
)
from kora.models.identity import Company
from kora.storage import objects
from kora.tenancy.module_config import effective_modules
from kora.tenancy.modules import Module, ModuleStatus

logger = logging.getLogger(__name__)

MAX_LINK_DAYS = 90
DEFAULT_LINK_DAYS = 30
# Liens actifs (ni expirés ni révoqués) par dossier : borne l'exposition.
MAX_ACTIVE_LINKS = 50
INVALID_LINK = "Ce lien de consultation est invalide, expiré ou révoqué."

_FORMATS: dict[FundingDocumentKind, str] = {
    FundingDocumentKind.SYNTHESE: "pdf",
    FundingDocumentKind.ETATS_FINANCIERS: "pdf",
    FundingDocumentKind.TFT: "pdf",
    FundingDocumentKind.BALANCE: "xlsx",
}
_ORDER = list(FundingDocumentKind)


def storage_key(company_id: uuid.UUID, pack_id: uuid.UUID, kind: FundingDocumentKind) -> str:
    return f"funding/{company_id}/{pack_id}/{kind.value}"


@dataclass(frozen=True)
class _Rendered:
    kind: FundingDocumentKind
    content: bytes
    filename: str
    media_type: str


@dataclass(frozen=True)
class CreatedLink:
    link: FundingShareLink
    # Transmis une seule fois : seule l'empreinte est conservée.
    token: str


@dataclass(frozen=True)
class LinkSummary:
    link: FundingShareLink
    access_count: int
    last_access_at: datetime | None


@dataclass(frozen=True)
class SharedPack:
    company_name: str
    recipient: str
    pack: FundingPack
    expires_at: datetime
    documents: list[FundingPackDocument]


def _render_pdf(document: Document) -> bytes:
    rows = sum(len(section.rows) for section in document.sections)
    if rows > MAX_PDF_ROWS:
        raise BusinessRuleError(
            f"{rows} lignes : trop volumineux pour un dossier de financement. Réduisez la période."
        )
    return pdf.render(document)


def _render_all(
    snap: Session, company: Company, fiscal_year_id: uuid.UUID, date_to: date | None
) -> tuple[list[_Rendered], date, date]:
    period = resolve_period(snap, company.id, fiscal_year_id, None, date_to)
    statements = compute(snap, company.id, period.fiscal_year, period.date_to)
    identifiers = " ".join(value for value in (company.rccm or "", company.nif or "") if value)
    try:
        synthese = funding_document(
            statements,
            company_name=company.legal_name,
            identifiers=identifiers,
            currency=company.currency,
            generated_at=utcnow(),
        )
    except ValueError as exc:
        raise BusinessRuleError(str(exc)) from exc
    contents = {
        FundingDocumentKind.SYNTHESE: _render_pdf(synthese),
        FundingDocumentKind.ETATS_FINANCIERS: _render_pdf(
            builders.financial_statements(snap, company, period)
        ),
        FundingDocumentKind.TFT: _render_pdf(builders.cash_flows(snap, company, period)),
        FundingDocumentKind.BALANCE: xlsx.render(builders.trial_balance(snap, company, period)),
    }
    suffix = f"{_slug(company.legal_name)}-{period.date_from:%Y%m%d}-{period.date_to:%Y%m%d}"
    rendered = [
        _Rendered(
            kind,
            contents[kind],
            f"{kind.value}-{suffix}.{_FORMATS[kind]}",
            MEDIA_TYPES[_FORMATS[kind]],
        )
        for kind in _ORDER
    ]
    return rendered, period.date_from, period.date_to


def _purge(keys: Sequence[str]) -> None:
    """Objets d'un paquet non enregistré : un échec est journalisé, jamais masqué."""
    for key in keys:
        try:
            objects.delete(key)
        except (BotoCoreError, ClientError):
            logger.exception("Objet orphelin à purger", extra={"objet": key})


def create_pack(
    session: Session,
    company_id: uuid.UUID,
    *,
    fiscal_year_id: uuid.UUID,
    date_to: date | None,
    actor_user_id: uuid.UUID,
    ctx: RequestContext,
) -> tuple[FundingPack, list[FundingPackDocument]]:
    company = session.get(Company, company_id)
    if company is None:
        raise NotFoundError("Dossier introuvable.")
    # Exercice et date vérifiés avant le quota : une demande invalide ne le consomme pas.
    resolve_period(session, company_id, fiscal_year_id, None, date_to)
    _check_quota(actor_user_id, company_id)
    with lecture_instantanee(company_id) as snap:
        snap_company = snap.scalar(select(Company).where(Company.id == company_id))
        if snap_company is None:
            raise NotFoundError("Dossier introuvable.")
        rendered, date_from, date_end = _render_all(snap, snap_company, fiscal_year_id, date_to)

    pack = FundingPack(
        id=uuid.uuid4(),
        tenant_id=company_id,
        fiscal_year_id=fiscal_year_id,
        date_from=date_from,
        date_to=date_end,
        currency=company.currency,
        created_by_user_id=actor_user_id,
    )
    stored: list[str] = []
    documents: list[FundingPackDocument] = []
    try:
        for item in rendered:
            key = storage_key(company_id, pack.id, item.kind)
            sealed = objects.seal(item.content, key)
            objects.put(key, sealed)
            stored.append(key)
            documents.append(
                FundingPackDocument(
                    tenant_id=company_id,
                    pack_id=pack.id,
                    kind=item.kind.value,
                    filename=item.filename,
                    media_type=item.media_type,
                    size_bytes=len(item.content),
                    sha256=hashlib.sha256(item.content).hexdigest(),
                    storage_key=key,
                    wrapped_key=sealed.wrapped_key,
                )
            )
        session.add(pack)
        session.flush()
        session.add_all(documents)
        session.flush()
        record_event(
            session,
            action="funding.pack_created",
            entity_type="funding_pack",
            entity_id=pack.id,
            payload={
                "exercice": str(fiscal_year_id),
                "du": date_from.isoformat(),
                "au": date_end.isoformat(),
                "documents": [item.kind.value for item in rendered],
            },
            actor_user_id=actor_user_id,
            ip_address=ctx.ip_address,
        )
        session.commit()
    except BaseException:
        session.rollback()
        _purge(stored)
        raise
    return pack, documents


def list_packs(
    session: Session, company_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[tuple[FundingPack, list[FundingPackDocument]]], int]:
    total = session.scalar(
        select(func.count()).select_from(FundingPack).where(FundingPack.tenant_id == company_id)
    )
    packs = list(
        session.scalars(
            select(FundingPack)
            .where(FundingPack.tenant_id == company_id)
            .order_by(FundingPack.created_at.desc(), FundingPack.id)
            .limit(limit)
            .offset(offset)
        )
    )
    by_pack: dict[uuid.UUID, list[FundingPackDocument]] = {pack.id: [] for pack in packs}
    if packs:
        for document in session.scalars(
            select(FundingPackDocument).where(
                FundingPackDocument.tenant_id == company_id,
                FundingPackDocument.pack_id.in_(by_pack),
            )
        ):
            by_pack[document.pack_id].append(document)
    ordered = [
        (pack, sorted(by_pack[pack.id], key=lambda d: _ORDER.index(FundingDocumentKind(d.kind))))
        for pack in packs
    ]
    return ordered, total or 0


def _get_pack(session: Session, company_id: uuid.UUID, pack_id: uuid.UUID) -> FundingPack:
    pack = session.scalar(
        select(FundingPack).where(FundingPack.tenant_id == company_id, FundingPack.id == pack_id)
    )
    if pack is None:
        raise NotFoundError("Dossier de financement introuvable.")
    return pack


def _document(
    session: Session, company_id: uuid.UUID, pack_id: uuid.UUID, kind: FundingDocumentKind
) -> FundingPackDocument:
    document = session.scalar(
        select(FundingPackDocument).where(
            FundingPackDocument.tenant_id == company_id,
            FundingPackDocument.pack_id == pack_id,
            FundingPackDocument.kind == kind.value,
        )
    )
    if document is None:
        raise NotFoundError("Document introuvable.")
    return document


def _read_object(document: FundingPackDocument) -> bytes:
    blob = objects.get(document.storage_key)
    try:
        content = objects.unseal(blob, document.wrapped_key, document.storage_key)
    except objects.CorruptedObjectError:
        content = b""
    if not content or hashlib.sha256(content).hexdigest() != document.sha256:
        logger.error(
            "Document de financement altéré ou illisible",
            extra={"document": str(document.id), "objet": document.storage_key},
        )
        raise ConflictError(
            "Ce document est illisible : son contenu ne correspond plus à l'original. "
            "Signalez-le au support."
        )
    return content


def read_document(
    session: Session, company_id: uuid.UUID, pack_id: uuid.UUID, kind: FundingDocumentKind
) -> tuple[FundingPackDocument, bytes]:
    document = _document(session, company_id, pack_id, kind)
    # La transaction n'est pas gardée ouverte pendant la lecture du stockage.
    session.expunge(document)
    session.rollback()
    return document, _read_object(document)


def _active_links(session: Session, company_id: uuid.UUID, now: datetime) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(FundingShareLink)
            .where(
                FundingShareLink.company_id == company_id,
                FundingShareLink.revoked_at.is_(None),
                FundingShareLink.expires_at > now,
            )
        )
        or 0
    )


def create_link(
    session: Session,
    company_id: uuid.UUID,
    pack_id: uuid.UUID,
    *,
    recipient: str,
    expires_in_days: int,
    actor_user_id: uuid.UUID,
    ctx: RequestContext,
) -> CreatedLink:
    cleaned = " ".join(recipient.split())
    if not cleaned:
        raise BusinessRuleError("Indiquez le destinataire du lien.")
    if not 1 <= expires_in_days <= MAX_LINK_DAYS:
        raise BusinessRuleError(
            f"La durée d'un lien est comprise entre 1 et {MAX_LINK_DAYS} jours."
        )
    # Verrou du dossier : sérialise le comptage des liens actifs et la création.
    session.execute(select(Company.id).where(Company.id == company_id).with_for_update())
    _get_pack(session, company_id, pack_id)
    now = utcnow()
    if _active_links(session, company_id, now) >= MAX_ACTIVE_LINKS:
        raise BusinessRuleError(
            f"Un dossier compte au plus {MAX_ACTIVE_LINKS} liens actifs : révoquez-en un."
        )
    token, digest = new_token()
    link = FundingShareLink(
        company_id=company_id,
        pack_id=pack_id,
        recipient=cleaned,
        token_hash=digest,
        expires_at=now + timedelta(days=expires_in_days),
        created_by_user_id=actor_user_id,
        created_at=now,
    )
    session.add(link)
    session.flush()
    record_event(
        session,
        action="funding.link_created",
        entity_type="funding_share_link",
        entity_id=link.id,
        payload={
            "paquet": str(pack_id),
            "destinataire": cleaned,
            "expire_le": link.expires_at.isoformat(),
        },
        actor_user_id=actor_user_id,
        ip_address=ctx.ip_address,
    )
    session.commit()
    return CreatedLink(link, token)


def list_links(
    session: Session, company_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[LinkSummary], int]:
    total = session.scalar(
        select(func.count())
        .select_from(FundingShareLink)
        .where(FundingShareLink.company_id == company_id)
    )
    stats = (
        select(
            FundingShareAccess.link_id,
            func.count().label("n"),
            func.max(FundingShareAccess.accessed_at).label("last"),
        )
        .where(FundingShareAccess.tenant_id == company_id)
        .group_by(FundingShareAccess.link_id)
        .subquery()
    )
    rows = session.execute(
        select(FundingShareLink, stats.c.n, stats.c.last)
        .outerjoin(stats, stats.c.link_id == FundingShareLink.id)
        .where(FundingShareLink.company_id == company_id)
        .order_by(FundingShareLink.created_at.desc(), FundingShareLink.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return [LinkSummary(link, n or 0, last) for link, n, last in rows], total or 0


def _get_link(
    session: Session, company_id: uuid.UUID, link_id: uuid.UUID, *, lock: bool = False
) -> FundingShareLink:
    query = select(FundingShareLink).where(
        FundingShareLink.company_id == company_id, FundingShareLink.id == link_id
    )
    link = session.scalar(query.with_for_update() if lock else query)
    if link is None:
        raise NotFoundError("Lien introuvable.")
    return link


def revoke_link(
    session: Session,
    company_id: uuid.UUID,
    link_id: uuid.UUID,
    *,
    actor_user_id: uuid.UUID,
    ctx: RequestContext,
) -> FundingShareLink:
    link = _get_link(session, company_id, link_id, lock=True)
    if link.revoked_at is not None:
        raise ConflictError("Ce lien est déjà révoqué.")
    link.revoked_at = utcnow()
    link.revoked_by_user_id = actor_user_id
    session.flush()
    record_event(
        session,
        action="funding.link_revoked",
        entity_type="funding_share_link",
        entity_id=link.id,
        payload={"paquet": str(link.pack_id), "destinataire": link.recipient},
        actor_user_id=actor_user_id,
        ip_address=ctx.ip_address,
    )
    session.commit()
    return link


def list_accesses(
    session: Session, company_id: uuid.UUID, link_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[FundingShareAccess], int]:
    _get_link(session, company_id, link_id)
    condition = (FundingShareAccess.tenant_id == company_id) & (
        FundingShareAccess.link_id == link_id
    )
    total = session.scalar(select(func.count()).select_from(FundingShareAccess).where(condition))
    accesses = list(
        session.scalars(
            select(FundingShareAccess)
            .where(condition)
            .order_by(FundingShareAccess.accessed_at.desc(), FundingShareAccess.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return accesses, total or 0


# --- Consultation publique (sans compte) ------------------------------------------


def _resolve(session: Session, token: str) -> FundingShareLink:
    """Lien valide et dossier lié au contexte RLS, ou `InvalidLinkError` uniforme."""
    link = session.scalar(
        select(FundingShareLink).where(FundingShareLink.token_hash == token_hash(token))
    )
    if link is None or link.revoked_at is not None or link.expires_at <= utcnow():
        raise InvalidLinkError(INVALID_LINK)
    bind_tenant(session, link.company_id)
    if effective_modules(session, link.company_id)[Module.FUNDING] != ModuleStatus.ENABLED:
        raise InvalidLinkError(INVALID_LINK)
    return link


def _log_access(
    session: Session, link: FundingShareLink, kind: FundingDocumentKind | None, ctx: RequestContext
) -> None:
    session.add(
        FundingShareAccess(
            tenant_id=link.company_id,
            link_id=link.id,
            document_kind=kind.value if kind else None,
            ip_address=(ctx.ip_address or None) and ctx.ip_address[:45],
            user_agent=(ctx.user_agent or None) and ctx.user_agent[:200],
        )
    )
    session.flush()


def consult(session: Session, token: str, ctx: RequestContext) -> SharedPack:
    link = _resolve(session, token)
    pack = _get_pack(session, link.company_id, link.pack_id)
    company = session.get(Company, link.company_id)
    if company is None:
        raise InvalidLinkError(INVALID_LINK)
    documents = sorted(
        session.scalars(
            select(FundingPackDocument).where(
                FundingPackDocument.tenant_id == link.company_id,
                FundingPackDocument.pack_id == pack.id,
            )
        ),
        key=lambda d: _ORDER.index(FundingDocumentKind(d.kind)),
    )
    _log_access(session, link, None, ctx)
    shared = SharedPack(company.legal_name, link.recipient, pack, link.expires_at, documents)
    session.commit()
    return shared


def download(
    session: Session, token: str, kind: FundingDocumentKind, ctx: RequestContext
) -> tuple[FundingPackDocument, bytes]:
    link = _resolve(session, token)
    document = _document(session, link.company_id, link.pack_id, kind)
    _log_access(session, link, kind, ctx)
    session.commit()
    return document, _read_object(document)
