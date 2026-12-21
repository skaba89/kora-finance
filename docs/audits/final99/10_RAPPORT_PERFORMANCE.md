# 10 — Rapport performance

## Mesures disponibles

| Mesure | Contexte | Résultat | Source |
|---|---|---|---|
| k6, parcours en lecture seule, 20 VU pendant 2 min | Poste local Docker, `main` `69a4ca5`, 25 nov. | 3 057 requêtes, 0 erreur ; médiane 21 ms, p95 352 ms, p99 656 ms ; balance + états p95 429 ms | `docs/TESTS_CHARGE.md` |
| `/health/ready` en production | 15 déc. | 200 en 0,13 s | curl |
| Suite API complète en CI | 15 déc. | 48 min 35 s | Run 49501920389 |

## Mesures de conception

- Rapports en agrégats SQL : une requête pour le tableau de bord.
- Pagination côté serveur (`DataTable`).
- Imports volumineux en tâche de fond (L2) : plus de délai HTTP dépassé.
- Quotas d'exports (KF-13).
- Budgets mémoire et CPU par conteneur.

## Non mesuré (NOT RUN)

- Charge sur une infrastructure équivalente à la production. Elle ne doit **pas** être lancée
  sur le VPS partagé (A-14-1).
- Durée d'un import réel de 100 000 lignes : précontrôle, confirmation, validation en masse.
- Requêtes N+1 : pas d'outil de détection automatique en CI.

## Prochaine action

Pile de recette isolée (poste ou hôte jetable) : `make up`, `make seed`, `make load`, puis
import de 100 000 lignes chronométré par étape. Les résultats seront consignés ici.
