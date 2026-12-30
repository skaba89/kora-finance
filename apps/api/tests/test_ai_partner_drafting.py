"""Assistant IA 7I — contrôles déterministes de la fiche tiers proposée (module pur,
sans base ni réseau)."""

from typing import Any

import pytest

from kora.ai import partner_drafting
from kora.ai.guided_drafting import DraftRejected
from kora.ai.partner_drafting import PartnerDraft, check, name_key, phone_key, user_prompt

TEXTE = (
    "Mamadou Bah — Directeur commercial\n"
    "SOCIÉTÉ GUINÉENNE DE NÉGOCE SARL\n"
    "Quartier Almamya, Kaloum, Conakry, Guinée\n"
    "Tél. : +224 622 12 34 56 — m.bah@sgn-guinee.com\n"
    "NIF : 123456789 2Z — RCCM : GN.TCC.2021.B.01234\n"
    "Notre fournisseur de ciment"
)


def _draft(**fields: Any) -> PartnerDraft:
    value: dict[str, Any] = {
        "answerable": True,
        "name": "SOCIÉTÉ GUINÉENNE DE NÉGOCE SARL",
        "kind": "FOURNISSEUR",
        "contact_name": "Mamadou Bah",
        "phone": "+224 622 12 34 56",
        "email": "m.bah@sgn-guinee.com",
        "address": "Quartier Almamya, Kaloum, Conakry, Guinée",
        "tax_id": "123456789 2Z",
        "rccm": "GN.TCC.2021.B.01234",
        "understood_as": "Fournisseur de ciment à Conakry.",
    }
    value.update(fields)
    return PartnerDraft(**value)


def test_cas_nominal_toutes_les_valeurs_reprises() -> None:
    result = check(_draft(), text=TEXTE)
    assert result == {
        "name": "SOCIÉTÉ GUINÉENNE DE NÉGOCE SARL",
        "is_client": False,
        "is_supplier": True,
        "contact_name": "Mamadou Bah",
        "phone": "+224 622 12 34 56",
        "email": "m.bah@sgn-guinee.com",
        "address": "Quartier Almamya, Kaloum, Conakry, Guinée",
        "tax_id": "123456789 2Z",
        "rccm": "GN.TCC.2021.B.01234",
        "understood_as": "Fournisseur de ciment à Conakry.",
        "checks": [],
        "duplicates": [],
    }


def test_comparaison_sans_casse_ni_accents_ni_espaces() -> None:
    result = check(
        _draft(
            name="Societe guineenne  de negoce SARL",
            tax_id="1234567892z",
            rccm="gn tcc 2021 b 01234",
        ),
        text=TEXTE,
    )
    assert result["name"] == "Societe guineenne de negoce SARL"
    assert result["tax_id"] == "1234567892z"
    assert result["rccm"] == "gn tcc 2021 b 01234"
    assert result["checks"] == []


def test_valeurs_absentes_du_texte_non_reprises() -> None:
    result = check(
        _draft(
            name="Ciments de Guinée",
            contact_name="Alpha Diallo",
            address="Matoto, Conakry",
            tax_id="999999999",
            rccm="GN.TCC.2020.A.99999",
        ),
        text=TEXTE,
    )
    assert [result[k] for k in ("name", "contact_name", "address", "tax_id", "rccm")] == [None] * 5
    assert result["checks"] == [
        "nom_non_repris",
        "nom_a_saisir",
        "contact_non_repris",
        "adresse_non_repris",
        "nif_non_repris",
        "rccm_non_repris",
    ]


def test_email_invalide_ou_invente_non_repris() -> None:
    assert check(_draft(email="m.bah@sgn"), text=TEXTE)["checks"] == ["email_non_repris"]
    result = check(_draft(email="contact@sgn-guinee.com"), text=TEXTE)
    assert (result["email"], result["checks"]) == (None, ["email_non_repris"])
    assert (
        check(_draft(email="M.Bah@SGN-guinee.com"), text=TEXTE)["email"] == "m.bah@sgn-guinee.com"
    )


def test_telephone_valide_et_present() -> None:
    assert check(_draft(phone="622123456"), text=TEXTE)["phone"] == "622123456"
    for invented in ("+224 655 00 00 00", "12 34", "appeler le bureau"):
        result = check(_draft(phone=invented), text=TEXTE)
        assert (result["phone"], result["checks"]) == (None, ["telephone_non_repris"])


def test_type_absent_ou_inconnu_a_choisir() -> None:
    for kind in (None, "PARTENAIRE"):
        result = check(_draft(kind=kind), text=TEXTE)
        assert (result["is_client"], result["is_supplier"]) == (False, False)
        assert result["checks"] == ["type_a_choisir"]
    both = check(_draft(kind="LES_DEUX"), text=TEXTE)
    assert (both["is_client"], both["is_supplier"]) == (True, True)


def test_valeurs_vides_sans_note_sauf_le_nom() -> None:
    result = check(
        _draft(
            name=None,
            contact_name=" ",
            phone=None,
            email=None,
            address=None,
            tax_id=None,
            rccm=None,
        ),
        text=TEXTE,
    )
    assert result["checks"] == ["nom_a_saisir"]


def test_texte_hors_champ_refuse() -> None:
    with pytest.raises(DraftRejected) as exc:
        check(_draft(answerable=False), text="Bonjour, la réunion est reportée.")
    assert exc.value.code == "out_of_scope"


def test_valeurs_tronquees_aux_colonnes() -> None:
    long_name = "A" * 250
    result = check(_draft(name=long_name), text=long_name)
    assert result["name"] == "A" * 200


def test_consigne_et_texte_balise() -> None:
    prompt = user_prompt("Diallo Import\nTél 622 00 00 00")
    assert "<texte>\nDiallo Import\nTél 622 00 00 00\n</texte>" in prompt
    assert "CLIENT, FOURNISSEUR, LES_DEUX" in prompt
    assert "<texte>" in partner_drafting.SYSTEM


def test_cles_de_doublon() -> None:
    assert phone_key("+224 622 12 34 56") == phone_key("622123456") == "22123456"
    assert phone_key("12 34") == ""
    assert name_key("Société  Guinéenne, de Négoce") == name_key("societe guineenne de negoce")


# --- v2 : le dossier lui-même n'est jamais proposé comme nom ni comme contact

DOSSIER = ["Djouma Distribution SARL", "Djouma"]
FACTURE = (
    "Facture n° 2026-118 de Bobo Transport SA, Matoto, Conakry – tél 664 12 34 56 – "
    "NIF 123456789 – à l'attention de Djouma Distribution"
)


def test_v2_contact_egal_au_dossier_ecarte() -> None:
    draft = _draft(
        name="Bobo Transport SA",
        contact_name="Djouma Distribution",
        phone="664 12 34 56",
        email=None,
        address="Matoto, Conakry",
        tax_id="123456789",
        rccm=None,
    )
    result = partner_drafting.drop_own_company(check(draft, text=FACTURE), DOSSIER)
    assert result["name"] == "Bobo Transport SA"
    assert result["contact_name"] is None
    assert "contact_est_le_dossier" in result["checks"]
    assert "nom_est_le_dossier" not in result["checks"]


def test_v2_nom_egal_au_dossier_laisse_a_saisir() -> None:
    draft = _draft(
        name="Djouma Distribution",
        contact_name=None,
        phone=None,
        email=None,
        address=None,
        tax_id=None,
        rccm=None,
    )
    result = partner_drafting.drop_own_company(check(draft, text=FACTURE), DOSSIER)
    assert result["name"] is None
    assert {"nom_est_le_dossier", "nom_a_saisir"} <= set(result["checks"])


def test_v2_nom_proche_mais_different_conserve() -> None:
    assert not partner_drafting.is_own_company("Djouma Transport", DOSSIER)
    assert not partner_drafting.is_own_company("SARL", DOSSIER)
    assert not partner_drafting.is_own_company(None, DOSSIER)
    assert partner_drafting.is_own_company("DJOUMA DISTRIBUTION", DOSSIER)
    assert not partner_drafting.is_own_company("Djouma Distribution", [])
