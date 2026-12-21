"""P02 — valeurs limites des montants de ligne (ventes, achats, bons de commande).

- Le calcul HT / TVA est exact pour toute valeur entière : il ne dépend plus de la
  précision par défaut de Decimal (28 chiffres), qui arrondissait les produits longs
  et levait `InvalidOperation` (erreur 500).
- Un document dont une ligne ou le total TTC dépasse le plafond comptable
  (MAX_LINE_AMOUNT, celui des lignes d'écriture) est refusé dès la saisie (422), au lieu
  d'échouer plus tard en base (dépassement de BIGINT) ou à la comptabilisation.
"""

from fractions import Fraction

from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from kora.accounting.limits import MAX_LINE_AMOUNT, amounts_exceeding
from kora.models.sales import compute_line_ht, compute_line_tax
from tests.test_sales import MakeCompany, Sales, _creer_tier, _creer_tva, _dossier


def _arrondi_comptable(value: Fraction) -> int:
    """Arrondi au plus proche, demi-unité vers +∞ (valeurs positives)."""
    return int(value + Fraction(1, 2)) if value >= 0 else -int(-value + Fraction(1, 2))


@given(
    quantity=st.integers(min_value=1, max_value=10**24),
    price=st.integers(min_value=0, max_value=10**24),
    discount=st.integers(min_value=0, max_value=10_000),
)
def test_ht_exact_quelle_que_soit_la_taille(quantity: int, price: int, discount: int) -> None:
    attendu = _arrondi_comptable(Fraction(quantity * price * (10_000 - discount), 1000 * 10_000))
    assert compute_line_ht(quantity, price, discount) == attendu


@given(
    line_ht=st.integers(min_value=0, max_value=10**30),
    tax_bp=st.integers(min_value=0, max_value=10_000),
)
def test_tva_exacte_et_ttc_egal_ht_plus_tva(line_ht: int, tax_bp: int) -> None:
    tva = compute_line_tax(line_ht, tax_bp)
    assert tva == _arrondi_comptable(Fraction(line_ht * tax_bp, 10_000))
    # TTC = HT + TVA par construction : la TVA arrondie ne s'écarte jamais de plus
    # d'une demi-unité du produit exact.
    assert abs(Fraction(tva) - Fraction(line_ht * tax_bp, 10_000)) <= Fraction(1, 2)


def test_cas_qui_levait_invalid_operation() -> None:
    # 123 456 789 012 345 678 millièmes × 987 654 321 098 765 : 33 chiffres.
    assert (
        compute_line_ht(123_456_789_012_345_678, 987_654_321_098_765)
        == (123_456_789_012_345_678 * 987_654_321_098_765 + 500) // 1000
    )


def test_plafond_inclusif() -> None:
    assert amounts_exceeding({"ttc": MAX_LINE_AMOUNT, "zero": 0}) == []
    assert amounts_exceeding({"ttc": MAX_LINE_AMOUNT + 1, "negatif": -1}) == ["ttc", "negatif"]


def _ligne(quantity: int, price: int, tva: str | None = None) -> dict[str, object]:
    line: dict[str, object] = {"label": "Ligne", "quantity": quantity, "unit_price_ht": price}
    if tva is None:
        line["tax_exempt_reason"] = "Exonéré"
    else:
        line["tax_rate_id"] = tva
    return line


def test_facture_au_plafond_acceptee_au_dela_refusee(
    client: TestClient, make_company: MakeCompany
) -> None:
    company = _dossier(make_company)
    sales = Sales(client, company)
    partner = _creer_tier(client, company)

    au_plafond = sales.create(
        {"doc_kind": "invoice", "partner_id": partner, "lines": [_ligne(1000, MAX_LINE_AMOUNT)]}
    )
    assert au_plafond.status_code == 201, au_plafond.text
    assert au_plafond.json()["total_ttc"] == str(MAX_LINE_AMOUNT)

    # Une unité de plus : refus métier, jamais une erreur 500 ni un stockage hors BIGINT.
    for quantity, price in [(1000, MAX_LINE_AMOUNT + 1), (10**18, 10**18)]:
        response = sales.create(
            {"doc_kind": "invoice", "partner_id": partner, "lines": [_ligne(quantity, price)]}
        )
        assert response.status_code == 422, response.text
        assert "plafond" in response.json()["detail"]


def test_total_au_dela_du_plafond_refuse(client: TestClient, make_company: MakeCompany) -> None:
    company = _dossier(make_company)
    sales = Sales(client, company)
    tva = _creer_tva(client, company)
    # Chaque ligne tient sous le plafond, TVA comprise, mais pas leur somme.
    prix = MAX_LINE_AMOUNT // 2
    response = sales.create(
        {
            "doc_kind": "invoice",
            "partner_id": _creer_tier(client, company),
            "lines": [_ligne(1000, prix, tva), _ligne(1000, prix, tva)],
        }
    )
    assert response.status_code == 422, response.text
    assert "total TTC" in response.json()["detail"]
