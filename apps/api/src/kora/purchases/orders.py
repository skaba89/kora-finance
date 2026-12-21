"""Bons de commande fournisseurs et circuit d'approbation (L03).

Cycle : brouillon libre (modifiable, supprimable, jamais numéroté) → soumis (numéro
BC définitif, contenu figé) → approuvé ou refusé ; un bon soumis ou approuvé peut
être annulé avec un motif. Un bon approuvé devient une facture fournisseur en
brouillon, rattachée au bon ; la facture suit ensuite son propre cycle (émission,
paiement, comptabilisation explicite).

Règles :
- un bon de commande n'écrit **jamais** en comptabilité : c'est un engagement, pas
  une charge ; seule la facture, émise puis comptabilisée par le comptable, en crée ;
- approbation réservée à la permission `purchases:approve` (dirigeant, administrateur
  de cabinet) ; la personne qui a soumis ne peut pas approuver son propre bon tant
  qu'une autre personne du dossier peut le faire (séparation des tâches) ; seule à
  pouvoir approuver, elle le peut, et l'approbation est marquée `self_approved` et
  tracée dans l'audit ;
- refus : motif obligatoire ; un bon refusé est définitif (un nouveau bon se crée) ;
- annulation refusée si une facture issue du bon est encore vivante (brouillon ou
  émise) : la facture s'annule ou se supprime d'abord ;
- un bon entièrement facturé (factures vivantes ≥ total TTC) n'en produit plus ;
- montants recalculés depuis les lignes, taux datés re-résolus à chaque mutation ;
- la base double ces règles (contraintes et déclencheurs, migration 0060).

L04 (``purchases/budgets.py``) : un bon peut se rattacher à un budget de charges (V07)
du même exercice ; l'approbation au-delà du disponible (budget - réalisé - engagé)
exige une justification
(`over_budget`) ; au-delà du seuil de double validation de la règle datée en vigueur
à la date du bon, l'auto-validation est refusée même sans autre approbateur.

À valider par un expert-comptable guinéen : seuils d'approbation par montant et
circuit à plusieurs niveaux.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kora.accounting.entries import Actor
from kora.accounting.limits import MAX_LINE_AMOUNT, amounts_exceeding
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.models.common import utcnow
from kora.models.identity import Company, CompanyMembership, FirmMembership
from kora.models.organization import FiscalYear, FiscalYearStatus
from kora.models.partners import Partner
from kora.models.purchases import (
    PURCHASE_ORDER_SEQUENCE_KIND,
    PurchaseDocKind,
    PurchaseDocStatus,
    PurchaseDocument,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
)
from kora.models.sales import (
    MAX_LINES_PER_DOCUMENT,
    DocumentSequence,
    compute_line_ht,
    compute_line_tax,
)
from kora.purchases import budgets
from kora.purchases import service as invoices
from kora.purchases.service import LineData
from kora.tenancy.module_config import require_enabled_module
from kora.tenancy.modules import Module
from kora.tenancy.permissions import Permission, permissions_for
from kora.tenancy.roles import Role

_EDITABLE_FIELDS = ("order_date", "expected_on", "notes", "reference", "budget_id")
# Factures qui comptent comme facturation d'un bon (une facture annulée ne compte plus).
_LIVE_INVOICE_STATUSES = (PurchaseDocStatus.DRAFT.value, PurchaseDocStatus.ISSUED.value)


@dataclass(frozen=True)
class OrderData:
    partner_id: uuid.UUID
    lines: tuple[LineData, ...]
    order_date: date | None = None
    expected_on: date | None = None
    notes: str | None = None
    reference: str | None = None
    budget_id: uuid.UUID | None = None


@dataclass(frozen=True)
class Invoicing:
    """Factures vivantes issues d'un bon : nombre et total TTC."""

    count: int
    total_ttc: int


def _clean(value: str | None) -> str | None:
    return value.strip() if value and value.strip() else None


def format_order_number(fiscal_year_start: date, number: int) -> str:
    """Numéro d'affichage : BC-année-00042, sur le modèle FACH/AVF des achats."""
    return f"BC-{fiscal_year_start.year}-{number:05d}"


# --- Lectures


def get_order(
    session: Session, company_id: uuid.UUID, order_id: uuid.UUID
) -> tuple[PurchaseOrder, list[PurchaseOrderLine]]:
    order = session.execute(
        select(PurchaseOrder).where(
            PurchaseOrder.id == order_id, PurchaseOrder.tenant_id == company_id
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Bon de commande introuvable dans ce dossier.")
    lines = list(
        session.execute(
            select(PurchaseOrderLine)
            .where(
                PurchaseOrderLine.tenant_id == company_id, PurchaseOrderLine.order_id == order.id
            )
            .order_by(PurchaseOrderLine.line_no)
        ).scalars()
    )
    return order, lines


def list_orders(
    session: Session,
    company_id: uuid.UUID,
    *,
    status: str | None = None,
    partner_id: uuid.UUID | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[PurchaseOrder], int]:
    query = select(PurchaseOrder).where(PurchaseOrder.tenant_id == company_id)
    count = (
        select(func.count()).select_from(PurchaseOrder).where(PurchaseOrder.tenant_id == company_id)
    )
    if status is not None:
        query = query.where(PurchaseOrder.status == status)
        count = count.where(PurchaseOrder.status == status)
    if partner_id is not None:
        query = query.where(PurchaseOrder.partner_id == partner_id)
        count = count.where(PurchaseOrder.partner_id == partner_id)
    if search and search.strip():
        needle = search.strip().lower()
        tier_ids = select(Partner.id).where(
            Partner.tenant_id == company_id,
            func.lower(Partner.name).like("%" + needle + "%"),
        )
        clauses: list[ColumnElement[bool]] = [PurchaseOrder.partner_id.in_(tier_ids)]
        if needle.isdigit():
            clauses.append(PurchaseOrder.number == int(needle))
        combined = or_(*clauses)
        query = query.where(combined)
        count = count.where(combined)
    total = int(session.execute(count).scalar_one())
    items = list(
        session.execute(
            query.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def invoicing_for(
    session: Session, company_id: uuid.UUID, order_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Invoicing]:
    """Factures vivantes (brouillon ou émise) issues de chaque bon : une requête."""
    if not order_ids:
        return {}
    rows = session.execute(
        select(
            PurchaseDocument.purchase_order_id,
            func.count(),
            func.coalesce(func.sum(PurchaseDocument.total_ttc), 0),
        )
        .where(
            PurchaseDocument.tenant_id == company_id,
            PurchaseDocument.purchase_order_id.in_(order_ids),
            PurchaseDocument.status.in_(_LIVE_INVOICE_STATUSES),
        )
        .group_by(PurchaseDocument.purchase_order_id)
    ).all()
    return {
        row[0]: Invoicing(count=int(row[1]), total_ttc=int(row[2]))
        for row in rows
        if row[0] is not None
    }


def order_invoices(
    session: Session, company_id: uuid.UUID, order_id: uuid.UUID
) -> list[PurchaseDocument]:
    """Toutes les factures issues du bon, annulées comprises (traçabilité)."""
    return list(
        session.execute(
            select(PurchaseDocument)
            .where(
                PurchaseDocument.tenant_id == company_id,
                PurchaseDocument.purchase_order_id == order_id,
            )
            .order_by(PurchaseDocument.created_at, PurchaseDocument.id)
        ).scalars()
    )


# --- Contrôles internes


def _lock_order(session: Session, company_id: uuid.UUID, order_id: uuid.UUID) -> PurchaseOrder:
    order = session.execute(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == order_id, PurchaseOrder.tenant_id == company_id)
        .with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Bon de commande introuvable dans ce dossier.")
    return order


def _require_status(order: PurchaseOrder, *allowed: PurchaseOrderStatus, action: str) -> None:
    if order.status not in {s.value for s in allowed}:
        raise ConflictError(f"Impossible de {action} un bon de commande au statut {order.status}.")


def _supplier(session: Session, company_id: uuid.UUID, partner_id: uuid.UUID) -> Partner:
    partner = session.execute(
        select(Partner).where(Partner.id == partner_id, Partner.tenant_id == company_id)
    ).scalar_one_or_none()
    if partner is None:
        raise NotFoundError("Tier introuvable dans ce dossier.")
    if not partner.is_supplier:
        raise BusinessRuleError(
            "Ce tier n'est pas un fournisseur : cochez « fournisseur » sur sa fiche."
        )
    if not partner.is_active:
        raise BusinessRuleError("Le tier est désactivé : réactivez-le avant de commander.")
    return partner


def _order_year(session: Session, company_id: uuid.UUID, day: date) -> FiscalYear:
    """Exercice ouvert couvrant la date du bon. Une période verrouillée n'empêche pas
    de commander : le bon n'écrit rien en comptabilité."""
    fiscal_year = session.execute(
        select(FiscalYear).where(
            FiscalYear.tenant_id == company_id,
            FiscalYear.start_date <= day,
            FiscalYear.end_date >= day,
        )
    ).scalar_one_or_none()
    if fiscal_year is None:
        raise BusinessRuleError(f"Aucun exercice ne couvre le {day:%d/%m/%Y}.")
    if fiscal_year.status != FiscalYearStatus.OPEN:
        raise BusinessRuleError(f"L'exercice qui couvre le {day:%d/%m/%Y} est clôturé.")
    return fiscal_year


def _check_dates(order_date: date, expected_on: date | None) -> None:
    if expected_on is not None and expected_on < order_date:
        raise BusinessRuleError("La livraison prévue ne peut pas précéder la date du bon.")


def _check_line_amount(index: int, line_ttc: int) -> None:
    """Refuse une ligne au-delà du plafond comptable (P02)."""
    if amounts_exceeding({"ttc": line_ttc}):
        raise BusinessRuleError(
            f"Le montant de la ligne {index} dépasse le plafond admis "
            f"({MAX_LINE_AMOUNT} unités) : vérifiez la quantité et le prix."
        )


def _write_lines(
    session: Session,
    company_id: uuid.UUID,
    order: PurchaseOrder,
    data_lines: tuple[LineData, ...],
    *,
    day: date,
) -> list[PurchaseOrderLine]:
    """Remplace les lignes d'un brouillon et recalcule les montants (mêmes règles
    que les factures fournisseurs)."""
    if not data_lines:
        raise BusinessRuleError("Un bon de commande comporte au moins une ligne.")
    if len(data_lines) > MAX_LINES_PER_DOCUMENT:
        raise BusinessRuleError(
            f"Un bon de commande comporte au plus {MAX_LINES_PER_DOCUMENT} lignes."
        )
    for stale in list(
        session.execute(
            select(PurchaseOrderLine).where(
                PurchaseOrderLine.tenant_id == company_id, PurchaseOrderLine.order_id == order.id
            )
        ).scalars()
    ):
        session.delete(stale)
    session.flush()
    lines: list[PurchaseOrderLine] = []
    total_ht = 0
    total_tax = 0
    for index, data in enumerate(data_lines, start=1):
        label = _clean(data.label)
        if label is None:
            raise BusinessRuleError(f"La désignation de la ligne {index} est vide.")
        if data.quantity <= 0:
            raise BusinessRuleError(f"La quantité de la ligne {index} doit être positive.")
        if data.unit_price_ht < 0:
            raise BusinessRuleError(
                f"Le prix unitaire de la ligne {index} ne peut pas être négatif."
            )
        if not 0 <= data.discount_bp <= 10_000:
            raise BusinessRuleError(f"La remise de la ligne {index} doit être entre 0 et 100 %.")
        if data.tax_rate_id is not None and data.tax_exempt_reason is not None:
            raise BusinessRuleError(
                f"La ligne {index} porte un taux et un motif d'exonération : "
                "l'un ou l'autre, pas les deux."
            )
        tax_bp: int | None = None
        if data.tax_rate_id is not None:
            tax_bp = invoices._tax_rate(session, company_id, data.tax_rate_id, day)
        elif _clean(data.tax_exempt_reason) is None:
            raise BusinessRuleError(
                f"La ligne {index} doit porter un taux de taxe ou un motif d'exonération."
            )
        line_ht = compute_line_ht(data.quantity, data.unit_price_ht, data.discount_bp)
        line_tax = compute_line_tax(line_ht, tax_bp) if tax_bp is not None else 0
        _check_line_amount(index, line_ht + line_tax)
        line = PurchaseOrderLine(
            id=uuid.uuid4(),
            tenant_id=company_id,
            order_id=order.id,
            line_no=index,
            label=label,
            quantity=data.quantity,
            unit_price_ht=data.unit_price_ht,
            discount_bp=data.discount_bp,
            tax_rate_id=data.tax_rate_id,
            tax_bp_snapshot=tax_bp,
            tax_exempt_reason=_clean(data.tax_exempt_reason),
            line_ht=line_ht,
            line_tax=line_tax,
            line_ttc=line_ht + line_tax,
        )
        session.add(line)
        lines.append(line)
        total_ht += line_ht
        total_tax += line_tax
    order.total_ht = total_ht
    order.total_tax = total_tax
    order.total_ttc = total_ht + total_tax
    if amounts_exceeding({"total": order.total_ttc}):
        raise BusinessRuleError(
            f"Le total TTC du bon dépasse le plafond admis ({MAX_LINE_AMOUNT} unités)."
        )
    return lines


def _next_order_number(session: Session, company_id: uuid.UUID, fiscal_year_id: uuid.UUID) -> int:
    """Compteur BC verrouillé (même protocole que les factures) : un ROLLBACK le
    restaure, aucun trou."""
    session.execute(
        pg_insert(DocumentSequence)
        .values(
            tenant_id=company_id,
            doc_kind=PURCHASE_ORDER_SEQUENCE_KIND,
            fiscal_year_id=fiscal_year_id,
        )
        .on_conflict_do_nothing()
    )
    sequence = session.execute(
        select(DocumentSequence)
        .where(
            DocumentSequence.tenant_id == company_id,
            DocumentSequence.doc_kind == PURCHASE_ORDER_SEQUENCE_KIND,
            DocumentSequence.fiscal_year_id == fiscal_year_id,
        )
        .with_for_update()
    ).scalar_one()
    sequence.last_number += 1
    return sequence.last_number


_APPROVER_ROLES = tuple(
    role.value for role in Role if Permission.PURCHASES_APPROVE in permissions_for(role)
)


def other_approver_exists(
    session: Session, company_id: uuid.UUID, excluding_user_id: uuid.UUID
) -> bool:
    """Une autre personne que `excluding_user_id` peut-elle approuver ? Membres
    directs du dossier au rôle approbateur, puis administrateurs du cabinet
    gestionnaire (dont le rattachement direct éventuel ne retire pas ce droit)."""
    direct = session.execute(
        select(CompanyMembership.id)
        .where(
            CompanyMembership.company_id == company_id,
            CompanyMembership.user_id != excluding_user_id,
            CompanyMembership.role.in_(_APPROVER_ROLES),
        )
        .limit(1)
    ).scalar_one_or_none()
    if direct is not None:
        return True
    if Role.CABINET_ADMIN.value not in _APPROVER_ROLES:
        return False
    # Un administrateur de cabinet rattaché directement au dossier avec un autre rôle
    # prend ce rôle direct (tenancy.access.resolve_role) : il n'est pas compté.
    direct_members = select(CompanyMembership.user_id).where(
        CompanyMembership.company_id == company_id
    )
    firm_admin = session.execute(
        select(FirmMembership.id)
        .join(Company, Company.firm_id == FirmMembership.firm_id)
        .where(
            Company.id == company_id,
            FirmMembership.role == Role.CABINET_ADMIN.value,
            FirmMembership.user_id != excluding_user_id,
            FirmMembership.user_id.not_in(direct_members),
        )
        .limit(1)
    ).scalar_one_or_none()
    return firm_admin is not None


def _audit(
    session: Session, actor: Actor, action: str, order_id: uuid.UUID, payload: dict[str, object]
) -> None:
    record_event(
        session,
        action=action,
        entity_type="purchase_order",
        entity_id=order_id,
        payload=payload,
        actor_user_id=actor.user_id,
        ip_address=actor.ctx.ip_address,
    )


# --- Mutations


def create_order(session: Session, actor: Actor, data: OrderData) -> PurchaseOrder:
    require_enabled_module(session, actor.company_id, Module.PURCHASES)
    partner = _supplier(session, actor.company_id, data.partner_id)
    company = session.get_one(Company, actor.company_id)
    order_date = data.order_date or utcnow().date()
    _check_dates(order_date, data.expected_on)
    fiscal_year = _order_year(session, actor.company_id, order_date)
    if data.budget_id is not None:
        budgets.check_order_budget(session, actor.company_id, data.budget_id, fiscal_year.id)
    order = PurchaseOrder(
        id=uuid.uuid4(),
        tenant_id=actor.company_id,
        fiscal_year_id=fiscal_year.id,
        status=PurchaseOrderStatus.DRAFT.value,
        partner_id=partner.id,
        order_date=order_date,
        expected_on=data.expected_on,
        reference=_clean(data.reference),
        notes=_clean(data.notes),
        currency=company.currency,
        created_by_user_id=actor.user_id,
        budget_id=data.budget_id,
    )
    session.add(order)
    session.flush()
    _write_lines(session, actor.company_id, order, data.lines, day=order_date)
    _audit(
        session,
        actor,
        "purchase_order.created",
        order.id,
        {"tier": partner.name, "total_ttc": order.total_ttc},
    )
    session.commit()
    return order


def update_draft(
    session: Session, actor: Actor, order_id: uuid.UUID, changes: dict[str, object]
) -> PurchaseOrder:
    if not changes:
        raise BusinessRuleError("Aucune modification fournie.")
    order = _lock_order(session, actor.company_id, order_id)
    _require_status(order, PurchaseOrderStatus.DRAFT, action="modifier")
    unknown = set(changes) - set(_EDITABLE_FIELDS) - {"lines"}
    if unknown:
        raise BusinessRuleError(f"Champs inconnus ou non modifiables : {sorted(unknown)}.")
    changed: list[str] = []
    for field_name in _EDITABLE_FIELDS:
        if field_name not in changes:
            continue
        raw = changes[field_name]
        value = _clean(raw) if isinstance(raw, str) else raw
        if field_name == "order_date" and value is None:
            raise BusinessRuleError("La date du bon est obligatoire.")
        if getattr(order, field_name) != value:
            setattr(order, field_name, value)
            changed.append(field_name)
    _check_dates(order.order_date, order.expected_on)
    if "order_date" in changed:
        order.fiscal_year_id = _order_year(session, actor.company_id, order.order_date).id
    if order.budget_id is not None and ("order_date" in changed or "budget_id" in changed):
        budgets.check_order_budget(session, actor.company_id, order.budget_id, order.fiscal_year_id)
    if "lines" in changes or "order_date" in changed:
        if "lines" in changes:
            raw_lines = changes["lines"]
            data_lines = tuple(raw_lines) if isinstance(raw_lines, (list, tuple)) else ()
        else:
            _, current = get_order(session, actor.company_id, order.id)
            data_lines = tuple(
                LineData(
                    label=line.label,
                    quantity=line.quantity,
                    unit_price_ht=line.unit_price_ht,
                    discount_bp=line.discount_bp,
                    tax_rate_id=line.tax_rate_id,
                    tax_exempt_reason=line.tax_exempt_reason,
                )
                for line in current
            )
        # Les taux datés qui font foi sont ceux actifs à la date du bon.
        _write_lines(session, actor.company_id, order, data_lines, day=order.order_date)
        if "lines" in changes:
            changed.append("lines")
    _audit(session, actor, "purchase_order.updated", order.id, {"champs": changed or ["aucun"]})
    session.commit()
    return order


def delete_draft(session: Session, actor: Actor, order_id: uuid.UUID) -> None:
    order = _lock_order(session, actor.company_id, order_id)
    _require_status(order, PurchaseOrderStatus.DRAFT, action="supprimer")
    total_ttc = order.total_ttc
    session.delete(order)
    _audit(session, actor, "purchase_order.deleted", order_id, {"total_ttc": total_ttc})
    session.commit()


def submit_order(session: Session, actor: Actor, order_id: uuid.UUID) -> PurchaseOrder:
    """Soumission à l'approbation : numéro BC définitif, contenu figé."""
    order = _lock_order(session, actor.company_id, order_id)
    _require_status(order, PurchaseOrderStatus.DRAFT, action="soumettre")
    partner = _supplier(session, actor.company_id, order.partner_id)
    fiscal_year = _order_year(session, actor.company_id, order.order_date)
    _, lines = get_order(session, actor.company_id, order.id)
    if not lines:
        raise BusinessRuleError("Un bon de commande comporte au moins une ligne.")
    if order.total_ttc <= 0:
        raise BusinessRuleError("Un bon de commande d'un montant nul ne peut pas être soumis.")
    number = _next_order_number(session, actor.company_id, fiscal_year.id)
    order.fiscal_year_id = fiscal_year.id
    order.number = number
    order.status = PurchaseOrderStatus.SUBMITTED.value
    order.submitted_by_user_id = actor.user_id
    order.submitted_at = utcnow()
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        raise ConflictError("Conflit d'unicité sur le numéro du bon de commande.") from exc
    _audit(
        session,
        actor,
        "purchase_order.submitted",
        order.id,
        {
            "numero": format_order_number(fiscal_year.start_date, number),
            "tier": partner.name,
            "total_ttc": order.total_ttc,
        },
    )
    session.commit()
    return order


def approve_order(
    session: Session, actor: Actor, order_id: uuid.UUID, comment: str | None = None
) -> PurchaseOrder:
    order = _lock_order(session, actor.company_id, order_id)
    _require_status(order, PurchaseOrderStatus.SUBMITTED, action="approuver")
    self_approved = order.submitted_by_user_id == actor.user_id
    if self_approved and other_approver_exists(session, actor.company_id, actor.user_id):
        raise BusinessRuleError(
            "Vous avez soumis ce bon : une autre personne habilitée du dossier doit "
            "l'approuver (séparation des tâches)."
        )
    rules = budgets.effective_rules(session, actor.company_id, order.order_date)
    threshold = rules.dual_approval_threshold_ttc
    if self_approved and threshold is not None and order.total_ttc >= threshold:
        raise BusinessRuleError(
            f"Ce bon atteint le seuil de double validation ({threshold} {order.currency} TTC) : "
            "une autre personne habilitée doit l'approuver. Rattachez un second approbateur "
            "au dossier."
        )
    cleaned_comment = _clean(comment)
    over_budget = False
    budget_payload: dict[str, object] = {}
    if order.budget_id is not None:
        budget = budgets.lock_budget_commitment(session, actor.company_id, order.budget_id)
        # Réalisé (grand livre) + engagé des autres bons approuvés + ce bon.
        projected = budget.actual + budget.committed + order.total_ht
        over_budget = projected > budget.amount
        budget_payload = {
            "budget_compte": budget.account_number,
            "consomme_apres_ht": projected,
            "budget_ht": budget.amount,
        }
        if over_budget and cleaned_comment is None:
            raise BusinessRuleError(
                f"Ce bon porte le budget du compte {budget.account_number} à {projected} "
                f"{order.currency} HT (réalisé et engagé) pour {budget.amount} prévus : "
                "justifiez l'approbation par un commentaire."
            )
    order.status = PurchaseOrderStatus.APPROVED.value
    order.decided_by_user_id = actor.user_id
    order.decided_at = utcnow()
    order.decision_comment = cleaned_comment
    order.self_approved = self_approved
    order.over_budget = over_budget
    _audit(
        session,
        actor,
        "purchase_order.approved",
        order.id,
        {
            "total_ttc": order.total_ttc,
            "auto_validation": self_approved,
            "depassement_budget": over_budget,
            **budget_payload,
        },
    )
    session.commit()
    return order


def reject_order(session: Session, actor: Actor, order_id: uuid.UUID, reason: str) -> PurchaseOrder:
    cleaned = _clean(reason)
    if cleaned is None:
        raise BusinessRuleError("Le motif du refus est obligatoire.")
    order = _lock_order(session, actor.company_id, order_id)
    _require_status(order, PurchaseOrderStatus.SUBMITTED, action="refuser")
    order.status = PurchaseOrderStatus.REJECTED.value
    order.decided_by_user_id = actor.user_id
    order.decided_at = utcnow()
    order.decision_comment = cleaned
    _audit(session, actor, "purchase_order.rejected", order.id, {"motif": cleaned})
    session.commit()
    return order


def cancel_order(session: Session, actor: Actor, order_id: uuid.UUID, reason: str) -> PurchaseOrder:
    cleaned = _clean(reason)
    if cleaned is None:
        raise BusinessRuleError("Le motif de l'annulation est obligatoire.")
    order = _lock_order(session, actor.company_id, order_id)
    _require_status(
        order, PurchaseOrderStatus.SUBMITTED, PurchaseOrderStatus.APPROVED, action="annuler"
    )
    if invoicing_for(session, actor.company_id, [order.id]).get(order.id):
        raise ConflictError(
            "Une facture issue de ce bon est encore en cours (brouillon ou émise) : "
            "supprimez-la ou annulez-la avant d'annuler le bon."
        )
    order.status = PurchaseOrderStatus.CANCELLED.value
    order.cancelled_by_user_id = actor.user_id
    order.cancelled_at = utcnow()
    order.cancel_reason = cleaned
    _audit(session, actor, "purchase_order.cancelled", order.id, {"motif": cleaned})
    session.commit()
    return order


def invoice_order(session: Session, actor: Actor, order_id: uuid.UUID) -> PurchaseDocument:
    """Facture fournisseur en brouillon reprenant les lignes du bon approuvé. Le bon
    reste verrouillé jusqu'au commit de la facture : deux facturations simultanées se
    sérialisent et la seconde voit la première."""
    order = _lock_order(session, actor.company_id, order_id)
    _require_status(order, PurchaseOrderStatus.APPROVED, action="facturer")
    already = invoicing_for(session, actor.company_id, [order.id]).get(order.id)
    if already is not None and already.total_ttc >= order.total_ttc:
        raise ConflictError(
            "Ce bon est déjà entièrement facturé : modifiez ou supprimez la facture existante."
        )
    _, lines = get_order(session, actor.company_id, order.id)
    fiscal_year = session.get_one(FiscalYear, order.fiscal_year_id)
    number = format_order_number(fiscal_year.start_date, order.number or 0)
    return invoices.create_document(
        session,
        actor,
        invoices.DocumentData(
            doc_kind=PurchaseDocKind.SUPPLIER_INVOICE.value,
            partner_id=order.partner_id,
            lines=tuple(
                LineData(
                    label=line.label,
                    quantity=line.quantity,
                    unit_price_ht=line.unit_price_ht,
                    discount_bp=line.discount_bp,
                    tax_rate_id=line.tax_rate_id,
                    tax_exempt_reason=line.tax_exempt_reason,
                )
                for line in lines
            ),
            notes=f"Issue du bon de commande {number}.",
            purchase_order_id=order.id,
        ),
    )
