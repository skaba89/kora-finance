"""Ouverture des connexions vers la passerelle IA DSIG.

Par défaut, le certificat https de la passerelle est vérifié avec les autorités du
système. `KORA_AI_GATEWAY_CA_FILE` désigne une autorité interne (PEM) à laquelle faire
confiance À LA PLACE : cas d'un lien privé chiffré entre Kora et la passerelle (relais
local, certificat interne), sans exposition sur internet. La vérification du nom d'hôte
et de la chaîne reste entière ; aucune option ne la désactive.
"""

import ssl
import urllib.request
from functools import cache

from kora.core.config import get_settings


@cache
def _context(cafile: str) -> ssl.SSLContext:
    # Contexte client par défaut : TLS ≥ 1.2, nom d'hôte vérifié, certificat exigé.
    return ssl.create_default_context(cafile=cafile)


def gateway_opener(*handlers: urllib.request.BaseHandler) -> urllib.request.OpenerDirector:
    """Ouvreur urllib pour la passerelle, avec l'autorité interne si elle est configurée."""
    cafile = get_settings().ai_gateway_ca_file
    if not cafile:
        return urllib.request.build_opener(*handlers)
    return urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_context(cafile)), *handlers
    )
