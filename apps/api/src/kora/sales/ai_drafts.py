"""Facture ou devis depuis une phrase (lot 7H) : demandes, exécution par le worker et
création du brouillon de vente.

Mêmes garanties que la saisie en langage naturel (7G, `accounting/ai_guided.py`) :
module « Assistant IA » activé et moteur prêt, quotas partagés des propositions IA,
appel externe hors de toute transaction, audit sans le texte (longueur seulement),
historique propre à chaque personne. L'IA ne voit que la phrase, les noms des clients
actifs et les libellés des taux de taxe actifs (aucun montant, aucun solde, aucune
donnée d'un autre dossier).

« Créer le brouillon » passe par `sales.service.create_document` : brouillon jamais
émis, numéroté ni envoyé, avec les seules valeurs contrôlées par Kora (`result`). Une
seule fois par proposition (`applied_at`, ligne verrouillée) ; un second clic renvoie
le même brouillon.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from kora.accounting.entries import Actor
from kora.ai import claude, provider, sales_drafting
from kora.ai.guided_drafting import DraftRejected, Option
from kora.ai.proposals import disabled, reserve
from kora.audit.service import record_event
from kora.core.config import get_settings
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.exports.document import currency_decimals
from kora.models.accounting import TaxRate
from kora.models.ai import AiSalesDraft, ProposalStatus
from kora.models.common import utcnow
from kora.models.identity import Company
from kora.models.partners import Partner
from kora.sales import service as sales
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module

logger = logging.getLogger(__name__)

MAX_TOKENS = 1024
HISTORY = 20
# Une demande sans réponse au-delà de ce délai est présentée comme perdue (worker
# interrompu) : la personne la renvoie.
STALE_AFTER = timedelta(minutes=10)


def request(
    session: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ip_address: str | None,
    text: str,
) -> AiSalesDraft:
    settings = get_settings()
    if not provider.enabled(settings):
        raise disabled()
    require_enabled_module(session, company_id, Module.AI)
    require_enabled_module(session, company_id, Module.SALES)
    cleaned = " ".join(text.split())
    if not cleaned:
        raise BusinessRuleError("La phrase est vide.")
    if len(cleaned) > sales_drafting.MAX_TEXT:
        raise BusinessRuleError(f"La phrase dépasse {sales_drafting.MAX_TEXT} caractères.")
    reserve(company_id, user_id)
    row = AiSalesDraft(
        tenant_id=company_id,
        text=cleaned,
        status=ProposalStatus.PENDING,
        requested_by_user_id=user_id,
    )
    session.add(row)
    session.flush()
    record_event(
        session,
        action="ai_sales_draft.requested",
        entity_type="ai_sales_draft",
        entity_id=row.id,
        # La phrase reste dans la table du dossier ; l'audit n'en garde que la taille.
        payload={"longueur": len(cleaned)},
        actor_user_id=user_id,
        ip_address=ip_address,
    )
    session.commit()
    return row


def history(session: Session, company_id: uuid.UUID, user_id: uuid.UUID) -> list[AiSalesDraft]:
    """Dernières demandes de la personne dans ce dossier (les plus récentes d'abord)."""
    return list(
        session.execute(
            select(AiSalesDraft)
            .where(
                AiSalesDraft.tenant_id == company_id,
                AiSalesDraft.requested_by_user_id == user_id,
            )
            .order_by(AiSalesDraft.created_at.desc(), AiSalesDraft.id)
            .limit(HISTORY)
        ).scalars()
    )


def get(
    session: Session,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    draft_id: uuid.UUID,
    *,
    lock: bool = False,
) -> AiSalesDraft:
    query = select(AiSalesDraft).where(
        AiSalesDraft.id == draft_id,
        AiSalesDraft.tenant_id == company_id,
        AiSalesDraft.requested_by_user_id == user_id,
    )
    row = session.execute(query.with_for_update() if lock else query).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Demande introuvable.")
    return row


def is_stale(row: AiSalesDraft) -> bool:
    return row.status == ProposalStatus.PENDING and row.created_at < utcnow() - STALE_AFTER


# --- « Créer le brouillon »


def _line_data(line: dict[str, Any]) -> sales.LineData:
    return sales.LineData(
        label=str(line["label"]),
        quantity=int(line["quantity"]),
        unit_price_ht=int(line["unit_price_ht"]),
        tax_rate_id=uuid.UUID(str(line["tax_rate_id"])),
    )


def apply(session: Session, actor: Actor, draft_id: uuid.UUID) -> tuple[AiSalesDraft, uuid.UUID]:
    """Crée le brouillon de vente proposé, une seule fois. Renvoie la proposition et
    l'identifiant du brouillon (le même à chaque appel). Refusé (409) si la
    proposition n'est pas complète : la personne passe alors par le formulaire."""
    row = get(session, actor.company_id, actor.user_id, draft_id, lock=True)
    if row.applied_at is not None:
        session.rollback()
        if row.document_id is None:  # impossible depuis l'écriture en un seul commit
            raise ConflictError("Le brouillon de cette proposition est introuvable.")
        return row, row.document_id
    result = row.result
    if row.status != ProposalStatus.SUCCEEDED or result is None:
        session.rollback()
        raise ConflictError("La proposition n'est pas prête.")
    if not result.get("complete"):
        session.rollback()
        raise ConflictError(
            "La proposition est incomplète : complétez-la dans le formulaire de création."
        )
    partner_id = uuid.UUID(str(result["partner_id"]))
    partner = session.get(Partner, partner_id)
    if partner is None or partner.tenant_id != actor.company_id or not partner.is_client:
        session.rollback()
        raise ConflictError("Le client proposé n'est plus un client du dossier.")
    document_id = uuid.uuid4()
    data = sales.DocumentData(
        document_id=document_id,
        doc_kind=str(result["doc_kind"]),
        partner_id=partner_id,
        lines=tuple(_line_data(line) for line in result["lines"]),
        due_on=date.fromisoformat(str(result["due_on"])) if result.get("due_on") else None,
    )
    # Marquée appliquée, avec l'identifiant du brouillon fixé d'avance, dans la même
    # transaction que sa création : `create_document` valide le tout d'un seul commit ;
    # en cas de refus, rien n'est gardé. Aucun état intermédiaire possible.
    row.applied_at = utcnow()
    row.applied_by_user_id = actor.user_id
    row.document_id = document_id
    record_event(
        session,
        action="ai_sales_draft.applied",
        entity_type="ai_sales_draft",
        entity_id=row.id,
        payload={"lignes": len(data.lines), "type": data.doc_kind},
        actor_user_id=actor.user_id,
        ip_address=actor.ctx.ip_address,
    )
    document = sales.create_document(session, actor, data)
    session.refresh(row)
    return row, document.id


# --- Exécution par le worker


def lists(session: Session, company_id: uuid.UUID) -> sales_drafting.Lists:
    """Listes fermées proposées à l'IA : clients actifs et taux de taxe actifs ce jour."""
    today = utcnow().date()
    partners = session.execute(
        select(Partner.id, Partner.name)
        .where(
            Partner.tenant_id == company_id,
            Partner.is_client.is_(True),
            Partner.is_active.is_(True),
        )
        .order_by(Partner.name, Partner.id)
        .limit(sales_drafting.MAX_CLIENTS)
    ).all()
    rates = session.execute(
        select(TaxRate)
        .where(
            TaxRate.tenant_id == company_id,
            TaxRate.valid_from <= today,
            or_(TaxRate.valid_to.is_(None), TaxRate.valid_to >= today),
        )
        .order_by(TaxRate.code, TaxRate.valid_from)
        .limit(sales_drafting.MAX_TAXES)
    ).scalars()
    clients = [
        Option(id=pid, number=str(i), label=name, sense="CLIENT")
        for i, (pid, name) in enumerate(partners, start=1)
    ]
    taxes = [
        Option(id=r.id, number=r.code, label=f"{r.label} ({_percent(r.rate_basis_points)} %)")
        for r in rates
    ]
    return sales_drafting.Lists.bounded(clients, taxes)


def _percent(basis_points: int) -> str:
    """Taux du dossier affiché en pourcentage (1800 → « 18 », 1250 → « 12,5 »), sans
    flottant."""
    whole, rest = divmod(basis_points, 100)
    return f"{whole},{rest:02d}".rstrip("0").rstrip(",") if rest else str(whole)


def _finish(
    session: Session,
    draft_id: uuid.UUID,
    *,
    result: dict[str, Any] | None = None,
    structured: claude.Structured[sales_drafting.SalesDraft] | None = None,
    error_code: str | None = None,
) -> None:
    row = session.execute(
        select(AiSalesDraft).where(AiSalesDraft.id == draft_id).with_for_update()
    ).scalar_one_or_none()
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    row.completed_at = utcnow()
    if structured is not None:
        row.model = structured.model
        row.input_tokens = structured.input_tokens
        row.output_tokens = structured.output_tokens
    if result is None:
        row.status = ProposalStatus.FAILED
        row.error_code = error_code or "error"
    else:
        row.status = ProposalStatus.SUCCEEDED
        row.result = result
    session.commit()
    logger.info(
        "Facture depuis une phrase terminée",
        extra={"demande": str(draft_id), "statut": row.status, "code": row.error_code},
    )


def perform(session: Session, draft_id: uuid.UUID) -> None:
    """Exécutée par le worker, la session étant liée au tenant de la demande."""
    settings = get_settings()
    row = session.get(AiSalesDraft, draft_id)
    if row is None or row.status != ProposalStatus.PENDING:
        session.rollback()
        return
    company_id, text = row.tenant_id, row.text
    if not provider.ready(settings):
        session.rollback()
        _finish(session, draft_id, error_code="disabled")
        return
    company = session.get(Company, company_id)
    try:
        decimals = currency_decimals(company.currency if company is not None else "")
    except BusinessRuleError:
        session.rollback()
        _finish(session, draft_id, error_code="unsupported_currency")
        return
    choices = lists(session, company_id)
    today = utcnow().date()
    session.rollback()  # rien n'est verrouillé pendant l'appel externe
    try:
        structured = provider.structured(
            system=sales_drafting.SYSTEM,
            user=sales_drafting.user_prompt(text, lists=choices),
            schema=sales_drafting.SalesDraft,
            max_tokens=MAX_TOKENS,
        )
    except claude.ClaudeError as exc:
        _finish(session, draft_id, error_code=exc.code)
        return
    try:
        result = sales_drafting.check(
            structured.value, text=text, lists=choices, decimals=decimals, today=today
        )
    except DraftRejected as exc:
        _finish(session, draft_id, structured=structured, error_code=exc.code)
        return
    _finish(session, draft_id, result=result, structured=structured)
