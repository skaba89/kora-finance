"""C07-A/C08-A : moteur fiscal et de paie guinéen versionné (calculs purs)."""

from dataclasses import replace
from datetime import date

import pytest

from kora.fiscal.payroll import compute_payslip
from kora.fiscal.rules import (
    RULES,
    NoRuleError,
    RuleNotUsableError,
    RuleStatus,
    apply_rate,
    ensure_usable,
    progressive,
    rule_at,
)
from kora.fiscal.taxes import CompanySize, IsCategory, corporate_tax, minimum_tax, vat_amount

ON = date(2026, 12, 1)
RTS = rule_at("RTS_BAREME", ON).brackets


@pytest.mark.parametrize(
    ("base", "expected"),
    [
        (0, 0),
        (1_000_000, 0),  # tranche 0 %
        (1_000_001, 0),  # 1 × 5 % = 0,05 → 0
        (1_000_020, 1),  # 20 × 5 % = 1
        (3_000_000, 100_000),  # 2 000 000 × 5 %
        (5_000_000, 260_000),  # 100 000 + 2 000 000 × 8 %
        (10_000_000, 760_000),  # 260 000 + 5 000 000 × 10 %
        (20_000_000, 2_260_000),  # 760 000 + 10 000 000 × 15 %
        (20_000_001, 2_260_000),  # + 1 × 20 % = 0,2 → arrondi au franc inférieur
        (20_000_010, 2_260_002),  # + 10 × 20 % = 2
    ],
)
def test_bareme_rts_par_tranches(base: int, expected: int) -> None:
    assert progressive(base, RTS) == expected


def test_bulletin_2_000_000_simulation() -> None:
    # Assiette CNSS = 2 000 000 (sous le plafond de 2 500 000).
    # CNSS salariale 5 % = 100 000 ; patronale 18 % = 360 000.
    # RTS sur 1 900 000 : 900 000 × 5 % = 45 000.
    # VF 6 % × 2 000 000 = 120 000.
    # Net = 2 000 000 - 100 000 - 45 000 = 1 855 000.
    # Coût employeur = 2 000 000 + 360 000 + 120 000 = 2 480 000.
    slip = compute_payslip(2_000_000, ON, allow_secondary=True)
    assert (slip.cnss_base, slip.cnss_employee, slip.cnss_employer) == (2_000_000, 100_000, 360_000)
    assert (slip.rts_base, slip.rts, slip.vf) == (1_900_000, 45_000, 120_000)
    assert (slip.net, slip.employer_cost) == (1_855_000, 2_480_000)
    assert slip.simulation is True
    assert {ref.code for ref in slip.rules_used} == {
        "CNSS_SALARIE",
        "CNSS_EMPLOYEUR",
        "CNSS_PLAFOND",
        "RTS_BAREME",
        "VF_TAUX",
    }


def test_bulletin_15_000_000_plafond_cnss() -> None:
    # Assiette CNSS plafonnée à 2 500 000 : salariale 125 000, patronale 450 000.
    # RTS sur 14 875 000 : 760 000 + (14 875 000 - 10 000 000) × 15 % = 760 000 + 731 250
    #   = 1 491 250.
    # VF 6 % × 15 000 000 = 900 000.
    # Net = 15 000 000 - 125 000 - 1 491 250 = 13 383 750.
    # Coût employeur = 15 000 000 + 450 000 + 900 000 = 16 350 000.
    slip = compute_payslip(15_000_000, ON, allow_secondary=True)
    assert (slip.cnss_base, slip.cnss_employee, slip.cnss_employer) == (2_500_000, 125_000, 450_000)
    assert (slip.rts_base, slip.rts, slip.vf) == (14_875_000, 1_491_250, 900_000)
    assert (slip.net, slip.employer_cost) == (13_383_750, 16_350_000)


def test_plancher_cnss_seulement_sur_option() -> None:
    # Brut 400 000 : sans option, assiette = 400 000 ; avec option, plancher 550 000.
    assert compute_payslip(400_000, ON, allow_secondary=True).cnss_base == 400_000
    floored = compute_payslip(400_000, ON, allow_secondary=True, apply_cnss_floor=True)
    assert (floored.cnss_base, floored.cnss_employee) == (550_000, 27_500)
    assert "CNSS_PLANCHER" in {ref.code for ref in floored.rules_used}


def test_source_secondaire_bloque_le_calcul_reel() -> None:
    with pytest.raises(RuleNotUsableError, match="CNSS_SALARIE"):
        compute_payslip(2_000_000, ON)
    cnss = rule_at("CNSS_SALARIE", ON)
    assert cnss.status is RuleStatus.SOURCED_SECONDARY
    assert ensure_usable(cnss, allow_secondary=True) is True
    # Une validation explicite rend la règle utilisable en calcul réel.
    assert ensure_usable(replace(cnss, validated_by="Expert-comptable X")) is False
    validated = tuple(
        replace(rule, validated_by="Expert-comptable X") if rule.code.startswith("CNSS") else rule
        for rule in RULES
    )
    assert compute_payslip(2_000_000, ON, rules=validated).simulation is False


def test_regle_non_verifiee_jamais_utilisable() -> None:
    branches = rule_at("CNSS_BRANCHES", ON)
    assert branches.status is RuleStatus.UNVERIFIED
    with pytest.raises(RuleNotUsableError):
        ensure_usable(branches, allow_secondary=True)


def test_date_sans_regle_refusee() -> None:
    with pytest.raises(NoRuleError, match="RTS_BAREME"):
        rule_at("RTS_BAREME", date(2025, 12, 31))
    with pytest.raises(NoRuleError):
        compute_payslip(2_000_000, date(2025, 6, 1), allow_secondary=True)
    with pytest.raises(NoRuleError):
        rule_at("TAXE_INCONNUE", ON)


def test_tva_is_imf() -> None:
    assert vat_amount(1_000_000, ON) == 180_000
    assert vat_amount(999, ON) == 179  # 179,82 → 179
    assert vat_amount(1_000_000, ON, zero_rated=True) == 0
    # IS : fraction < 1 000 GNF négligée puis taux selon la catégorie.
    assert corporate_tax(10_000_999, IsCategory.AUTRES, ON) == 2_500_000
    assert corporate_tax(10_000_000, IsCategory.MINIER, ON) == 3_000_000
    assert corporate_tax(10_000_000, IsCategory.TELECOM_BANQUE_ASSURANCE_PETROLE, ON) == 3_500_000
    assert corporate_tax(-5_000_000, IsCategory.AUTRES, ON) == 0
    # IMF : 0,5 % du CA N-1 borné.
    assert minimum_tax(1_000_000_000, CompanySize.MOYENNE, ON) == 10_000_000  # 5 M → minimum
    assert minimum_tax(4_000_000_000, CompanySize.MOYENNE, ON) == 20_000_000  # dans les bornes
    assert minimum_tax(40_000_000_000, CompanySize.MOYENNE, ON) == 100_000_000  # maximum
    assert minimum_tax(1_000_000_000, CompanySize.GRANDE, ON) == 40_000_000
    assert minimum_tax(200_000_000_000, CompanySize.GRANDE, ON) == 500_000_000


def test_entiers_uniquement() -> None:
    with pytest.raises(ValueError, match="entier"):
        compute_payslip(1.5, ON, allow_secondary=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="entier"):
        compute_payslip(-1, ON, allow_secondary=True)
    with pytest.raises(ValueError, match="entiers"):
        apply_rate(100, 1.0)  # type: ignore[arg-type]
    slip = compute_payslip(7_654_321, ON, allow_secondary=True)
    assert all(
        type(value) is int
        for value in (slip.cnss_employee, slip.cnss_employer, slip.rts, slip.vf, slip.net)
    )


def test_registre_coherent() -> None:
    codes = [rule.code for rule in RULES]
    assert len(codes) == len(set(codes))
    for rule in RULES:
        assert rule.sources, rule.code
        assert all(source.url.startswith("https://") for source in rule.sources)
        assert rule.validated_by is None  # aucune validation simulée
