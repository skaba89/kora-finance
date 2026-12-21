"""Indicateurs des dettes fournisseurs (F05b) : encours, part échue, DPO.

Symétrique des indicateurs de recouvrement clients (`kora.sales.collections`,
lot B-4), appliqué aux factures d'achat. Tout est **calculé en lecture** au
jour demandé, à partir des seules sources de vérité existantes (factures
fournisseurs émises 4F, affectations de décaissements, avoirs partiels émis) :
aucune table, aucun flottant — parts en points de base (10 000 = 100 %),
durées en jours entiers.

Définitions :

- **Encours fournisseurs** : somme des soldes restants dus des factures
  fournisseurs émises, exactement le total de l'échéancier fournisseurs
  (`payments.payables_aging`).
- **Encours échu** : part de cet encours dont l'échéance est passée.
- **DPO (Days Payable Outstanding)** en jours d'achats : proportion de
  l'encours couverte par les achats facturés des N derniers jours —
  `encours × N ÷ acheté(N)`, borné à N, arithmétique entière arrondie au plus
  proche. Même formule que le DSO, pour que les deux se comparent.

Le DPO mesure un délai de paiement observé ; il ne qualifie pas sa conformité
aux délais légaux ou contractuels (à valider par un expert-comptable guinéen).
"""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.models.purchases import PurchaseDocKind, PurchaseDocStatus, PurchaseDocument
from kora.purchases.payments import outstanding_for_documents

DEFAULT_LOOKBACK_DAYS = 90


@dataclass(frozen=True)
class PayablesKpis:
    """Les indicateurs des dettes fournisseurs au jour demandé."""

    as_of: date
    lookback_days: int
    outstanding_ttc: int
    overdue_ttc: int
    overdue_share_bp: int  # part échue en points de base (10 000 = 100 %)
    dpo_days: int  # jours d'achats, borné à la fenêtre
    purchased_ttc: int  # factures fournisseurs émises sur la fenêtre


def _bp(numerateur: int, denominateur: int) -> int:
    """Part entière en points de base, arrondie au plus proche."""
    if denominateur <= 0:
        return 0
    return (numerateur * 10_000 + denominateur // 2) // denominateur


def payables_kpis(
    session: Session,
    company_id: uuid.UUID,
    as_of: date,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
) -> PayablesKpis:
    """Les indicateurs au {as_of}, fenêtre de mesure {lookback_days} jours.

    Soldes calculés comme l'échéancier fournisseurs : les deux ne peuvent pas
    diverger."""
    invoices = list(
        session.execute(
            select(PurchaseDocument).where(
                PurchaseDocument.tenant_id == company_id,
                PurchaseDocument.doc_kind == PurchaseDocKind.SUPPLIER_INVOICE.value,
                PurchaseDocument.status == PurchaseDocStatus.ISSUED.value,
            )
        ).scalars()
    )
    lettres = outstanding_for_documents(session, company_id, [i.id for i in invoices])

    encours = 0
    echu = 0
    for invoice in invoices:
        solde = invoice.total_ttc - lettres.get(invoice.id, 0)
        if solde <= 0:
            continue
        encours += solde
        if invoice.due_on is not None and invoice.due_on < as_of:
            echu += solde

    depuis = as_of - timedelta(days=lookback_days)
    achete = int(
        session.execute(
            select(func.coalesce(func.sum(PurchaseDocument.total_ttc), 0)).where(
                PurchaseDocument.tenant_id == company_id,
                PurchaseDocument.doc_kind == PurchaseDocKind.SUPPLIER_INVOICE.value,
                PurchaseDocument.status == PurchaseDocStatus.ISSUED.value,
                PurchaseDocument.issued_on >= depuis,
                PurchaseDocument.issued_on <= as_of,
            )
        ).scalar_one()
    )
    dpo = min((encours * lookback_days + achete // 2) // achete, lookback_days) if achete > 0 else 0
    return PayablesKpis(
        as_of=as_of,
        lookback_days=lookback_days,
        outstanding_ttc=encours,
        overdue_ttc=echu,
        overdue_share_bp=_bp(echu, encours),
        dpo_days=dpo,
        purchased_ttc=achete,
    )
