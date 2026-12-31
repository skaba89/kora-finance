"""Qualification des modèles (lot A11) : corpus de cas FICTIFS et outil de mesure.

Chaque cas passe par le vrai chemin Kora : consigne et schéma du module, appel
`provider.structured`, puis contrôle déterministe du module (`check`, `build_proposal`…).
Le dossier utilisé est entièrement inventé (`context`), aucune base n'est lue : l'outil
tourne dans le conteneur api sans toucher aux données du dossier de démonstration.
"""
