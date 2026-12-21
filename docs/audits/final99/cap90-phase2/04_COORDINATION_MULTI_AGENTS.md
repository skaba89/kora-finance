# 04 — Coordination multi-agents (phase 2)

À lire par chaque agent avant de démarrer. Une ligne = un verrou de propriété. Modifier ce fichier par PR uniquement.

| Lot | Agent | Branche | Worktree | SHA de départ | Fichiers réservés | Migration | Contrat API | PR | Statut |
|---|---|---|---|---|---|---|---|---|---|
| Audit phase 2 | Claude VPS | `docs/cap90-phase2-*` | VPS `~/kora-wt/p2-docs` | `d562de8` | `docs/audits/final99/cap90-phase2/` | non | non | #520 + suivantes | en cours |
| P2-06 / #519 | Agent F05 (autre poste) | `feat/f05c-dpo-pilotage` | inconnu | — | cockpit, `apps/web/src/**/pilotage*`, `kora/**/cockpit*` | — | oui | #519 | en cours |
| P2-08 | Claude VPS | `feat/p2-08-qualite-donnees` | VPS `~/kora-wt/p2-08` | `1d140d3` | `kora/accounting/integrity.py`, `api/v1/integrity.py`, `components/review/integrity-section.tsx` | non (historique : plan soumis) | ajout seul | #523 | fusionnée |
| P2-15 (CSP) | Claude VPS | — | — | — | `apps/web/src/proxy.ts`, `apps/web/e2e/securite.spec.ts` | non | non | — | **en attente de décision** (voir 17) |
| P2-16 (CI) | Claude VPS | `ci/p2-16-duree-api` | VPS `~/kora-wt/p2-16` | `1d140d3` | `apps/api/tests/conftest.py` | non | non | #522 | fusionnée |

## Intégrateur unique

Migrations Alembic, `apps/api/openapi.json`, types TypeScript générés, CI et dépendances : **une PR à la fois**, rebasée par fusion de `main` (jamais de force-push). Tant que #519 est ouverte, aucun autre lot ne modifie le contrat du cockpit.

## Règles

Pas d'intervention dans la branche d'un autre agent. Pas de force-push ni de `reset --hard`. Suites lourdes en CI ; sur le VPS partagé, une seule exécution bridée à la fois (`--cpus 1`, charge < 8). Démo `kora-demo` et production `kora` : lecture seule.
