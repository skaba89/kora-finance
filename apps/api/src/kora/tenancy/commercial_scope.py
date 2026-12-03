"""Identité commerciale indépendante des autorisations comptables."""

import uuid
from dataclasses import dataclass
from enum import StrEnum


class ScopeKind(StrEnum):
    COMPANY = "company"
    FIRM = "firm"


@dataclass(frozen=True, slots=True, kw_only=True)
class CommercialScope:
    """Le périmètre doit être attribué explicitement par un service autorisé."""

    kind: ScopeKind
    subject_id: uuid.UUID

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ScopeKind):
            raise ValueError("Type de périmètre invalide.")
        if not isinstance(self.subject_id, uuid.UUID) or self.subject_id.int == 0:
            raise ValueError("Identifiant de périmètre invalide.")
