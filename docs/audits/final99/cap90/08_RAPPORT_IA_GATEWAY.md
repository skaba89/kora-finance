# 08 — Rapport passerelle IA (F10)

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357`
- **Statut F10 : BLOQUÉ**

## État constaté dans le code

| Fonction | Fournisseur | Fichier | Activation |
|---|---|---|---|
| Lecture de pièces (OCR) | Passerelle DSIG, `POST /v1/documents/extract` | `kora/ai/gateway.py` | Désactivée par défaut |
| Génération (lots 7B–7F) | API Claude, sortie structurée validée par Pydantic | `kora/ai/claude.py` | Désactivée par défaut (`ai_claude_enabled`) |

Garanties existantes : clé jamais journalisée ; nom de fichier de l'utilisateur jamais transmis ; réponse refusée si non conforme au schéma (jamais « réparée ») ; erreurs converties en codes stables ; aucune écriture validée par l'IA.

## Pourquoi F10 est bloqué

Une abstraction « fournisseur de génération » derrière la passerelle DSIG exige le contrat de son API de génération (route, format, authentification, quotas, modèles qualifiés). **Aucune spécification n'existe dans le dépôt.** L'inventer violerait « ne pas activer un modèle non qualifié » et pourrait produire un code incompatible.

## Ce qui est demandé

La spécification de l'API de génération de la passerelle DSIG (ou la confirmation qu'elle n'existe pas encore). Dès réception : interface `Provider` commune, Claude et DSIG comme implémentations, choix par configuration, désactivé par défaut, même jeu d'évaluation.

## Interdits respectés

Aucun appel payant, aucun SQL généré par un modèle exécuté, aucune activation de modèle.
