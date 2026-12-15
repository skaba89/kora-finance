# 05 — Coordination multi-agents

La matrice ci-dessous liste les worktrees présents sur le poste le 15 décembre 2026
(`git worktree list`). Règle : on ne modifie, ne réinitialise et ne supprime aucun worktree
qui n'appartient pas à la session en cours.

| Worktree | Branche | Propriétaire | Statut |
|---|---|---|---|
| `kora-finance` (principal) | `docs/worklog-recette-20261125` | Session d'origine | Non touché ; `apps/web/recette-locale/` non suivi conservé |
| `kora-wt-docs` | `feat/l1b-ecrans-financement` | **Claude Code, cette session** | PR #492, `main` intégré (`b87733b`) |
| `kora-wt-final99` | `docs/final99-audit` | **Claude Code, cette session** | Ces livrables |
| `kora-wt-7a` | `feat/kora-7a-lecture-pieces-ia` | Session antérieure | Non touché |
| `kora-wt-ci` | `ci/budget-api-pytest` | Session antérieure | Non touché |
| `kora-wt-comptes-ia` | `fix/ia-suggestions-comptes` | Session antérieure | Non touché |
| `kora-wt-e2efix` | `fix/e2e-menu-mobile` | Session antérieure | Non touché |
| `kora-wt-ia` | `ux/lecture-ia-presentation` | Session antérieure | Non touché |
| `kora-wt-integ` | HEAD détachée `001dcd2` | Session antérieure | Non touché |
| `kora-wt-lignes` | `feat/graphiques-premium` | Session antérieure | Non touché |
| `kora-wt-login-v2` | `docs/worklog-deploiement-20261202` | Session antérieure | Non touché |
| `kora-wt-p05c`, `kora-wt-p07c` | `wip/p05c-integration`, `wip/p07c-integration` | Session antérieure | Non touchés |
| `kora-wt-p09c`, `kora-wt-p14`, `kora-wt-p15` | `fix/p09c-…`, `fix/p14-…`, `fix/p15-…` | Session antérieure | Non touchés |
| `kora-wt-ux` | `ux/premium-6a-identite` | Session antérieure | Non touché |

Aucun autre agent (Codex, Cursor) n'a de PR ouverte à cette date. Le nettoyage des worktrees
dont la branche est déjà fusionnée est **proposé**, pas fait : il demande l'accord du
responsable.

## Fichiers partagés : un seul intégrateur

Ces fichiers ne sont modifiés que par l'intégrateur, dans l'ordre de fusion :

- `apps/api/alembic/versions/` : un numéro par lot, attribué au moment de la fusion. Tête
  actuelle : `0059`.
- `apps/api/openapi.json` et `apps/web/src/lib/api/schema.ts` : régénérés par
  `./scripts/check-contract.sh --write` après chaque fusion d'API.
- `apps/web/src/lib/i18n/fr.ts` et `en.ts`, `CLAUDE.md`, `worklog.md` : risque de conflit
  élevé, comme l'a montré la #492 aujourd'hui. Il est résolu par fusion de `main`, jamais par
  `--force`.
- `apps/web/src/proxy.ts` et `lib/company-navigation.ts`.

## Propriété par chantier

Un lot ne touche que :

- ses modules (`accounting/<domaine>_*.py`, `app/[lang]/(app)/dossiers/[companyId]/<écran>/`) ;
- ses tests ;
- les fichiers partagés de la liste ci-dessus, par l'intégrateur.

Deux lots ne partagent jamais une migration.
