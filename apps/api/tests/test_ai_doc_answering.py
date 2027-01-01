"""Questions sur les pièces (A09) : choix des mots, passages et contrôle de la réponse.
Tests sans base ni réseau."""

import uuid

from kora.ai import doc_answering as da
from kora.ai import dsig_structured

BAIL = (
    "CONTRAT DE BAIL COMMERCIAL entre la SCI Kaloum et Djouma Distribution SARL. "
    "Article 4 - Durée : le bail est consenti pour une durée de 3 ans. "
    "Article 7 - Préavis : chaque partie peut résilier le bail moyennant un préavis "
    "de trois mois notifié par lettre recommandée. "
    "Article 9 - Loyer : le loyer mensuel est fixé à 4 500 000 GNF payable d'avance."
)


def _doc(text: str = BAIL, name: str = "bail.pdf") -> da.Document:
    return da.Document(attachment_id=uuid.uuid4(), entry_id=uuid.uuid4(), filename=name, text=text)


def test_mots_sans_accents_ni_mots_vides() -> None:
    assert da.terms("Que dit le bail sur le préavis ?") == ["bail", "preavis"]


def test_mots_bornes_et_sans_doublon() -> None:
    question = " ".join(f"mot{i} mot{i}" for i in range(20))
    words = da.terms(question)
    assert len(words) == da.MAX_TERMS
    assert len(set(words)) == len(words)


def test_question_sans_mot_utile() -> None:
    assert da.terms("Qu'est-ce que c'est ?") == []


def test_requete_plein_texte_par_prefixe() -> None:
    assert da.tsquery(["bail", "preavis"]) == "bail:* | preavis:*"


def test_fold_garde_la_longueur() -> None:
    texte = "Préavis à Conakry — Œuvre"
    assert len(da.fold(texte)) == len(texte)
    assert da.fold(texte).startswith("preavis a conakry")


def test_passages_autour_des_mots_avec_reference() -> None:
    found = da.excerpts([_doc()], ["preavis"])
    assert found
    assert found[0].ref == "E1"
    assert "Préavis" in found[0].text
    assert len(found[0].text) <= da.MAX_EXCERPT + 4


def test_passages_bornes_en_nombre() -> None:
    long = " ".join(f"bloc {i} : bail et préavis. " + "x" * 600 for i in range(10))
    docs = [_doc(long, f"p{i}.pdf") for i in range(8)]
    found = da.excerpts(docs, ["bail", "preavis"])
    assert len(found) <= da.MAX_EXCERPTS
    assert [e.ref for e in found] == [f"E{i + 1}" for i in range(len(found))]
    # jamais plus de 2 passages par pièce, jamais plus de 5 pièces
    per_doc: dict[uuid.UUID, int] = {}
    for e in found:
        per_doc[e.attachment_id] = per_doc.get(e.attachment_id, 0) + 1
    assert max(per_doc.values()) <= da.EXCERPTS_PER_DOCUMENT
    assert len(per_doc) <= da.MAX_DOCUMENTS


def test_consigne_contient_la_question_et_les_extraits_seulement() -> None:
    found = da.excerpts([_doc()], ["preavis"])
    prompt = da.user_prompt("Quel préavis ?", found)
    assert "<question>" in prompt
    assert 'ref="E1"' in prompt
    assert "bail.pdf" in prompt


def test_reponse_citee_reprise() -> None:
    found = da.excerpts([_doc()], ["preavis"])
    value = da.DocAnswer(
        answerable=True,
        answer="Le préavis est de trois mois, par lettre recommandée.",
        citations=["E1"],
    )
    result = da.check(value, found)
    assert result["answer"].startswith("Le préavis")
    assert result["citations"][0]["filename"] == "bail.pdf"
    assert result["citations"][0]["attachment_id"] == str(found[0].attachment_id)
    assert result["checks"] == []


def test_citation_inconnue_retiree() -> None:
    found = da.excerpts([_doc()], ["preavis"])
    value = da.DocAnswer(answerable=True, answer="Trois mois.", citations=["E1", "E9"])
    result = da.check(value, found)
    assert [c["ref"] for c in result["citations"]] == ["E1"]
    assert "citation_inconnue_retiree" in result["checks"]


def test_reponse_sans_source_ecartee() -> None:
    found = da.excerpts([_doc()], ["preavis"])
    value = da.DocAnswer(answerable=True, answer="Trois mois.", citations=["E7"])
    result = da.check(value, found)
    assert result["answer"] is None
    assert "reponse_sans_source" in result["checks"]


def test_chiffre_absent_des_extraits_ecarte() -> None:
    found = da.excerpts([_doc()], ["loyer"])
    value = da.DocAnswer(answerable=True, answer="Le loyer est de 5 000 000 GNF.", citations=["E1"])
    result = da.check(value, found)
    assert result["answer"] is None
    assert "chiffre_non_trouve" in result["checks"]


def test_chiffre_present_accepte() -> None:
    found = da.excerpts([_doc()], ["loyer"])
    value = da.DocAnswer(
        answerable=True, answer="Le loyer mensuel est de 4 500 000 GNF.", citations=["E1"]
    )
    assert da.check(value, found)["answer"] == "Le loyer mensuel est de 4 500 000 GNF."


def test_pas_de_reponse() -> None:
    found = da.excerpts([_doc()], ["preavis"])
    value = da.DocAnswer(answerable=False, answer="", citations=[])
    assert da.check(value, found) == {
        "answer": None,
        "citations": [],
        "checks": ["pas_de_reponse"],
    }


def test_rien_trouve_sans_appel() -> None:
    assert da.excerpts([], ["preavis"]) == []
    assert da.nothing()["checks"] == ["rien_trouve"]


def test_schema_enregistre_pour_la_passerelle() -> None:
    assert dsig_structured.schema_ref(da.DocAnswer) == ("kora.doc_answer", 1)
    schema = dsig_structured.json_schema(da.DocAnswer)
    assert schema["additionalProperties"] is False


PREAVIS = "Article 7 - Préavis : chaque partie peut résilier le bail avec un préavis de trois mois."


def test_nombre_en_lettres_dans_la_piece_accepte_en_chiffres() -> None:
    # Essai réel du 01-01 : « trois mois » dans le bail, « 3 mois » dans la réponse.
    found = da.excerpts([_doc(PREAVIS)], ["preavis"])
    value = da.DocAnswer(answerable=True, answer="Le préavis est de 3 mois.", citations=["E1"])
    result = da.check(value, found)
    assert result["answer"] == "Le préavis est de 3 mois."
    assert result["checks"] == []


def test_nombre_en_lettres_ne_couvre_pas_un_autre_chiffre() -> None:
    found = da.excerpts([_doc(PREAVIS)], ["preavis"])
    value = da.DocAnswer(answerable=True, answer="Le préavis est de 6 mois.", citations=["E1"])
    result = da.check(value, found)
    assert result["answer"] is None
    assert "chiffre_non_trouve" in result["checks"]


def test_mot_contenant_un_nombre_ignore() -> None:
    # « sixième », « dixième » ou « trentaine » ne valent pas 6, 10 ou 30.
    text = "Le préavis est indiqué au dixième alinéa, pour une trentaine de jours."
    found = da.excerpts([_doc(text)], ["preavis"])
    value = da.DocAnswer(answerable=True, answer="Le préavis est de 30 jours.", citations=["E1"])
    assert da.check(value, found)["answer"] is None
