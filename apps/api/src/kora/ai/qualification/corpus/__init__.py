"""Corpus A11 : au moins 120 cas fictifs répartis sur les neuf schémas du registre."""

from kora.ai.qualification.adapters import Case
from kora.ai.qualification.corpus import (
    guidee,
    pieces,
    pieces_questions,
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
    *pieces_questions.CASES,
]
