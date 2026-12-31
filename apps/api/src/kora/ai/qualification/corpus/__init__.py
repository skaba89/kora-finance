"""Corpus A11 : au moins 120 cas fictifs répartis sur les huit schémas du registre."""

from kora.ai.qualification.adapters import Case
from kora.ai.qualification.corpus import (
    guidee,
    pieces,
    questions,
    relances,
    releves,
    revue,
    tiers,
    ventes,
)

CASES: list[Case] = [
    *pieces.CASES,
    *releves.CASES,
    *questions.CASES,
    *revue.CASES,
    *relances.CASES,
    *guidee.CASES,
    *ventes.CASES,
    *tiers.CASES,
]
