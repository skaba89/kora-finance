"""Moteur IA réellement utilisé, pour informer avant tout envoi (aucune donnée de dossier).

Les écrans de l'assistant annoncent à qui les données sont transmises : Claude
(Anthropic, sous-traitant) ou le modèle local de la passerelle DSIG. Un texte figé sur
« Claude » serait faux en mode dsig ; l'écran lit donc le moteur ici.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kora.ai import provider
from kora.api.v1.common import TENANT_ERRORS
from kora.auth.deps import CurrentUser
from kora.core.config import get_settings

router = APIRouter(tags=["assistant IA"])


class AiEngineOut(BaseModel):
    engine: Literal["claude", "dsig", "disabled"] = Field(
        description="Moteur des propositions IA ; disabled = aucune génération possible"
    )


@router.get("/ai/engine", responses=TENANT_ERRORS)
def ai_engine(user: CurrentUser) -> AiEngineOut:
    """Réservé aux personnes connectées ; ne révèle ni clé, ni URL, ni réglage de dossier."""
    settings = get_settings()
    if not provider.enabled(settings):
        return AiEngineOut(engine="disabled")
    return AiEngineOut(engine="claude" if settings.ai_structured_provider == "claude" else "dsig")
