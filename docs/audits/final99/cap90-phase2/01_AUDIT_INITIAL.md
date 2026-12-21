# 01 — Audit initial CAP 90 phase 2

| Champ | Valeur |
|---|---|
| Date | 18 décembre 2026, 16 h 30 UTC |
| Environnement | VPS OVH partagé (lecture seule), GitHub `skaba89/kora-finance` |
| SHA de référence | `main` `1d140d3` (#517 fusionnée) |
| Responsable | Agent Claude Code (session VPS) |
| Commandes | `git fetch`, `git worktree list`, `git for-each-ref`, `gh pr list`, `gh pr checks 519`, `gh run view`, `docker inspect` (lecture), `free`, `df`, `/proc/loadavg` |

## État du dépôt

- `main` = `1d140d3`. CI de `main` (run 50324295324) : 7 jobs verts, **API (ruff, mypy, pytest) encore en cours** au moment de l'audit.
- PR ouvertes : **une seule, #519** (F05c, DPO dans le pilotage), branche `feat/f05c-dpo-pilotage`, dernier commit `a4caa9a2` (fusion de `main`, 16 h 01 UTC) : 7 contrôles verts, API en cours, aucun conflit (`UNSTABLE` = contrôle en attente).
- PR fusionnées depuis la référence : #507 à #518 (exports asynchrones, écran des exports, MakitiPlus retiré du profil commerce, couverture web, DSO, DPO API, délai CI API 90 min).
- Dernière migration : `20261217_0068_exports_asynchrones`.

## Agents actifs

| Indice | Constat | Conséquence |
|---|---|---|
| Branche `feat/f05c-dpo-pilotage` | Poussée à 16 h 01 UTC par un autre poste (fuseau +01:00) | Le cockpit DAF (F05 / P2-06) et #519 appartiennent à cet agent : **non touchés** |
| Worktrees `kora-wt-*` de la campagne CAP 90 | Absents de ce serveur | Ils sont sur un autre poste ; aucune vue locale sur leur état |
| Worktrees de ce serveur (`kora-wt/p05…p18`, `kora-lot-*`) | Branches de campagnes antérieures, toutes fusionnées ou abandonnées | Non modifiés |

## Environnements protégés (lecture seule)

| Environnement | Référence constatée | Démarré |
|---|---|---|
| Production `kora` | image `kora-api:a3d7fea` | 14-12 09:40 UTC |
| Présentation du 21-12 `kora-demo` | images `kora-demo-api:7667d75`, `kora-demo-web:7667d75`, passerelle `dsig-ai-gateway:local` | 14-12 16:26 UTC |

Aucune commande n'a été exécutée dans ces conteneurs ni sur leurs bases.

## Ressources du serveur partagé

RAM 11,4 Gio dont 3,7 Gio disponibles ; disque 20 Go libres (80 %) ; charge 1,7. Le serveur héberge aussi la production et la démonstration de Gestion Scolaire Pro (présentation du 26-12), MineFleet, Tender360 et la passerelle IA. **Conséquence : les suites lourdes (2 489 tests API, E2E complets) sont laissées à la CI GitHub ; seules des exécutions ciblées et bridées sont faites ici.**

## Constats techniques

- CSP : `script-src 'self' 'unsafe-inline'` et `style-src 'self' 'unsafe-inline'` (`apps/web/src/proxy.ts`), verrouillé par `e2e/securite.spec.ts`.
- E2E ignorés : 4 sites `test.skip` « ordinateur uniquement » (`docs/E2E_SKIPS.md`), dont 8 tests de `administration-licences` en mobile ; aucun `fixme`.
- IA : Claude désactivé par défaut (`KORA_AI_CLAUDE_ENABLED`), passerelle DSIG utilisée pour la lecture des pièces seulement.
- MakitiPlus : retiré du profil commerce (#511) ; identifiant technique inactif conservé.
