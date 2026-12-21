"""P17 : calcul pur du bulletin simulé, avertissements, aperçu d'écriture équilibré."""

import uuid
from dataclasses import asdict, dataclass
from datetime import date

import pytest

from kora.accounting.setup import reference_chart
from kora.core.errors import BusinessRuleError
from kora.fiscal.payroll import compute_payslip
from kora.payroll import engine
from kora.payroll.proposal import entry_proposal
from kora.payroll.runs import RunTotals, reconcile

MARCH = date(2026, 3, 1)
NO_ID = uuid.UUID(int=0)


@dataclass(frozen=True)
class Contract:
    starts_on: date
    ends_on: date | None = None
    kind: str = "CDI"
    id: uuid.UUID = NO_ID


def test_bulletin_sans_element_egal_au_moteur_existant() -> None:
    figures = engine.compute_slip(3_000_000, engine.ItemTotals(), MARCH)
    reference = compute_payslip(3_000_000, MARCH, allow_secondary=True)
    assert (figures.cnss_employee, figures.cnss_employer) == (125_000, 450_000)
    assert (figures.rts, figures.vf) == (93_750, 180_000)
    assert figures.net == figures.net_payable == reference.net == 2_781_250
    assert figures.employer_cost == reference.employer_cost == 3_630_000


def test_elements_variables_gains_dans_le_brut_retenues_sur_le_net() -> None:
    items = engine.sum_items(
        [
            ("PRIME", 300_000),
            ("INDEMNITE", 150_000),
            ("HEURES_SUPPLEMENTAIRES", 50_000),
            ("ABSENCE", 200_000),
            ("AVANCE", 100_000),
            ("AUTRE_RETENUE", 50_000),
        ]
    )
    assert items == engine.ItemTotals(500_000, 200_000, 100_000, 50_000)
    f = engine.compute_slip(3_000_000, items, MARCH)
    assert f.gross == 3_300_000
    assert (f.cnss_employee, f.rts) == (125_000, 114_000)
    assert f.net_payable == 3_300_000 - 125_000 - 114_000 - 150_000 == 2_911_000
    assert f.employer_cost == 3_300_000 + 450_000 + 198_000 == 3_948_000


def test_brut_negatif_net_negatif_et_mois_sans_regle_refuses() -> None:
    with pytest.raises(BusinessRuleError, match="brut négatif"):
        engine.compute_slip(100, engine.ItemTotals(absences=101), MARCH)
    with pytest.raises(BusinessRuleError, match="net à payer négatif"):
        engine.compute_slip(1_000_000, engine.ItemTotals(advances=950_001), MARCH)
    # 1 000 000 moins 5 % de CNSS, RTS nulle : 950 000 est exactement le maximum récupérable.
    at_limit = engine.compute_slip(1_000_000, engine.ItemTotals(advances=950_000), MARCH)
    assert at_limit.net_payable == 0
    with pytest.raises(BusinessRuleError, match="Aucune règle de paie applicable"):
        engine.compute_slip(1_000_000, engine.ItemTotals(), date(2025, 12, 1))


@pytest.mark.parametrize("bad", [("INCONNU", 1), ("PRIME", 0), ("PRIME", -5), ("PRIME", True)])
def test_element_invalide_refuse(bad: tuple[str, int]) -> None:
    with pytest.raises(ValueError, match="invalide"):
        engine.sum_items([bad])


def test_regles_figees_avec_source_statut_et_valeurs() -> None:
    rules = {r["code"]: r for r in engine.frozen_rules(MARCH)}
    assert set(rules) == {
        "CNSS_SALARIE",
        "CNSS_EMPLOYEUR",
        "CNSS_PLAFOND",
        "RTS_BAREME",
        "VF_TAUX",
    }
    assert rules["CNSS_SALARIE"]["status"] == "sourced_secondary"
    assert rules["CNSS_SALARIE"]["rate_bp"] == 500
    assert rules["RTS_BAREME"]["status"] == "sourced_official"
    assert rules["RTS_BAREME"]["brackets"][0] == {"upper": 1_000_000, "rate_bp": 0}
    assert all(r["source_url"] for r in rules.values())


def _warnings(
    contracts: list[Contract], hired: date, left: date | None = None, base: int = 3_000_000
) -> list[str]:
    active = engine.active_contracts(contracts, hired, left, MARCH)
    figures = engine.compute_slip(base, engine.ItemTotals(), MARCH)
    return engine.slip_warnings(active, hired, left, MARCH, figures)


def test_mois_incomplets_signales_sans_prorata() -> None:
    old = date(2025, 1, 1)
    assert _warnings([Contract(old)], old) == []
    # Dates aux bornes du mois : mois complet, aucun avertissement.
    assert _warnings([Contract(MARCH, date(2026, 3, 31))], MARCH, date(2026, 3, 31)) == []
    mid = date(2026, 3, 16)
    assert _warnings([Contract(mid)], mid) == ["ENTRY_DURING_MONTH"]
    assert _warnings([Contract(old)], old, mid) == ["EXIT_DURING_MONTH"]
    assert _warnings([Contract(old, mid)], old) == ["CONTRACT_PARTIAL_MONTH"]
    assert _warnings([Contract(old, date(2026, 3, 15)), Contract(mid)], old) == [
        "SEVERAL_CONTRACTS"
    ]
    assert _warnings([Contract(old, kind="STAGE")], old, base=500_000) == [
        "CONTRACT_KIND_UNVERIFIED",
        "BELOW_CNSS_FLOOR",
    ]


def test_contrats_actifs_bornes_par_la_presence_du_salarie() -> None:
    contract = Contract(date(2026, 1, 1))
    hired = date(2026, 1, 1)
    assert engine.active_contracts([contract], hired, date(2026, 2, 28), MARCH) == []
    assert engine.active_contracts([contract], hired, MARCH, MARCH) == [contract]
    assert engine.active_contracts([Contract(date(2026, 4, 1))], hired, None, MARCH) == []
    first, second = Contract(hired, date(2026, 3, 10)), Contract(date(2026, 3, 11))
    assert engine.active_contracts([second, first], hired, None, MARCH)[-1] is second


def test_chaque_avertissement_a_un_texte_et_chaque_element_un_libelle() -> None:
    assert set(engine.ITEM_LABELS) == set(engine.ITEM_KINDS)
    assert all(engine.WARNINGS.values())


def _totals(items: engine.ItemTotals, base: int = 3_000_000) -> RunTotals:
    figures = asdict(engine.compute_slip(base, items, MARCH))
    return RunTotals(slips=1, **{k: figures[k] for k in RunTotals.__annotations__ if k != "slips"})


@pytest.mark.parametrize("base", [1, 549_999, 1_000_003, 2_500_001, 7_777_777, 25_000_019])
def test_apercu_d_ecriture_equilibre_et_racines_du_plan(base: int) -> None:
    totals = _totals(engine.ItemTotals(gains=33_333, advances=101, other_deductions=7), base + 200)
    assert all(check.ok for check in reconcile(totals))
    lines = entry_proposal(totals)
    assert sum(x.debit for x in lines) == sum(x.credit for x in lines) == totals.employer_cost
    chart = dict(reference_chart())
    by_code = {x.code: x for x in lines}
    for line in lines:
        assert (line.debit == 0) != (line.credit == 0)
        if line.account_root is not None:
            assert chart[line.account_root] == line.account_label
    assert by_code["OTHER_DEDUCTIONS"].account_root is None  # contrepartie jamais inventée
    assert by_code["NET_PAYABLE"].account_root == "422"


def test_apercu_omet_les_lignes_nulles() -> None:
    codes = {x.code for x in entry_proposal(_totals(engine.ItemTotals()))}
    assert "ADVANCES" not in codes
    assert "OTHER_DEDUCTIONS" not in codes
