# 07 — Rapport Data Quality

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357`

## Contrôles en place (vérifiés en CI)

| Contrôle | Où | Nature |
|---|---|---|
| Équilibre, immuabilité, numérotation sans trou | Déclencheurs PostgreSQL | Bloquant |
| Appartenance au dossier | Clés étrangères composites `(tenant_id, id)` + RLS | Bloquant |
| Précontrôle des imports (5D1–5D2c) | Service d'import, staging | Rapport avant confirmation |
| Cohérence d'état des exports asynchrones | `CHECK status_coherent` (0068) | Bloquant |
| Comptes non affectés aux états | `statements.py` | Signalés, jamais ignorés |
| Journal d'audit chaîné SHA-256 | `audit/` | Vérifiable |

## Manques

- Aucun contrôle qualité **planifié** sur les données existantes (tableau de bord de qualité) : MANQUANT.
- Aucune vue de lignage : MANQUANT.
- Les règles d'affectation et de regroupement restent « à valider par un expert-comptable guinéen ».

## Commandes

Aucune commande spécifique à la qualité de données n'a été lancée dans cette campagne ; les preuves sont celles de la suite API de `main` (2 468 tests).
