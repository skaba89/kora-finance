# 01 — Audit initial FINAL99 (15 décembre 2026)

Référence : `main` **`c1beea3`** (fusion de la PR #493). Les constats ci-dessous ont été relevés
le 15 décembre 2026 par des commandes réelles, listées au §6. Rien n'est déclaré sans preuve.
Ce document ne certifie aucune conformité réglementaire.

## 1. Dépôt et intégration

| Contrôle | Résultat |
|---|---|
| `main` | `c1beea3`. CI « CI » **success**, run 49501920389, 9/9 jobs verts. |
| Migrations | 59 révisions Alembic, tête unique `0059` (`accounting_import_jobs`). |
| PR ouvertes | Une seule : **#492** (L1b, écrans du dossier de financement). Elle était en conflit après la fusion de #493 : conflits documentaires seulement (`worklog.md`, `CLAUDE.md`). Ils ont été résolus par une fusion de `main` (commit `b87733b`, sans réécriture d'historique) ; la CI est relancée. |
| PR fusionnées les 14 et 15 décembre | #487 à #491 et #493. #491 et #493 ont été fusionnées par le responsable du dépôt. |
| Worktrees | 17 worktrees locaux, voir `05_COORDINATION_MULTI_AGENTS.md`. Aucun n'a été modifié ni supprimé, à l'exception de `kora-wt-docs` (cette session) et `kora-wt-final99` (créé pour ces livrables). |

## 2. Tests (CI de `main` `c1beea3`)

| Suite | Résultat | Remarque |
|---|---|---|
| API pytest | **2 227 réussis**, 0 échec, en 48 min 35 s | Couverture **91,38 %**, seuil bloquant 90 % (`pyproject.toml`) |
| Web vitest | **291 réussis** sur 61 fichiers | Couverture web **non mesurée** |
| E2E Playwright (ordinateur + mobile) | **184 réussis**, 0 échec, 14 ignorés | Les 14 ignorés sont inventoriés dans `docs/E2E_SKIPS.md` : administration réservée à l'ordinateur |
| Contrat OpenAPI/TS | À jour | |
| Restauration synthétique (PostgreSQL + pièces chiffrées) | Réussie | Exécutée en CI, pas en production |
| Secrets (gitleaks) | Aucune fuite | |
| SCA | pip-audit : aucune vulnérabilité connue. npm audit : 0 vulnérabilité sur un périmètre, **1 de gravité faible** sur un autre. | Le seuil bloquant n'est pas atteint |

## 3. Environnements (lecture seule)

| Environnement | Contrôle | Résultat |
|---|---|---|
| Production `kora-finance.com` | `GET /health/ready` | 200 en 0,13 s ; HSTS 1 an ; CSP stricte **sauf** `'unsafe-inline'` (scripts et styles) |
| Démonstration `demo.kora-finance.com` | `GET /health/ready` | 200 en 0,20 s |

Aucune action n'a été faite sur ces environnements : pas de déploiement, pas de migration,
pas d'écriture de données.

## 4. Rapports existants repris

- `docs/AUDIT_MATURITE_20261214.md` : 88/100 sur l'ancienne grille à dix dimensions.
- `docs/DEMO_20261221_QUALIFICATION.md` : GO démonstration consigné (#488).
- `docs/RESTORE_DRILL.md`, `docs/TESTS_CHARGE.md`, `docs/WCAG_PARCOURS_CRITIQUES.md`,
  `docs/DOSSIER_EXPERT_COMPTABLE.md`, `docs/securite/AUDIT_C12A_20261207.md`.

La grille FINAL99 (§9 du programme) pondère autrement. La note qu'elle donne n'est **pas
comparable** au 88 du 14 décembre : voir `03_MATRICE_MATURITE.md`.

## 5. Constats prioritaires

| ID | Constat | Priorité |
|---|---|---|
| F-01 | Plan de reprise jamais exécuté sur la production ; seule la restauration synthétique de la CI est prouvée | P0 |
| F-02 | VPS de production partagé avec d'autres projets : deux saturations le 14 décembre (A-14-1) | P0 |
| F-03 | Aucune revue par un expert-comptable guinéen des règles marquées « à valider » | P0 (vente) |
| F-04 | Pas de protection de branche (GitHub Pro requis sur un dépôt privé) : `main` a été rouge deux fois après une fusion | P1 |
| F-05 | Achats sans bons de commande ; budgets sans engagements, sans alertes ni workflow d'approbation | P1 |
| F-06 | Exports synchrones (quotas KF-13), pas d'export asynchrone | P2 |
| F-07 | Couverture web non mesurée | P2 |
| F-08 | Données analytiques : pas de modèle historisé, de lignage ni de réconciliation source-cible automatisés, au-delà du précontrôle des imports | P2 |
| F-09 | CSP avec `'unsafe-inline'` | P2 |
| F-10 | Montants ventes et achats en `integer` JSON et non en `Money` chaîne (R-13-4) | P1 (contrat, après le 21 décembre) |

## 6. Commandes exécutées

```
git fetch origin ; git worktree list ; git log origin/main --oneline -12
gh pr list --state open --json number,title,isDraft,headRefName,mergeable
gh run list --branch main --limit 3
gh run view 49501920389 --json jobs ; gh run view 49501920389 --log | grep passed/coverage/vulnerab
ls apps/api/alembic/versions | wc -l
curl -s -o /dev/null -w '%{http_code}' https://kora-finance.com/health/ready (idem démo)
curl -sI https://kora-finance.com/connexion   # en-têtes de sécurité
cd kora-wt-docs && git merge origin/main      # PR #492 ; make web-typecheck ; make web-test (297 réussis)
```
