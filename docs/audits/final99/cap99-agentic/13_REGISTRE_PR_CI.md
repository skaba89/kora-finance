# 13 — Registre des PR et de la CI (CAP 99 agentique)

Mis à jour à chaque vague. « Verte » = les 9 contrôles requis réussis sur le SHA de tête
fusionné (`Résultat` = succès), vérifié par `gh pr view --json statusCheckRollup`.

## Vague P01 — 21 décembre 2026

| PR | Objet | Décision | Preuve |
|---|---|---|---|
| #539 | TypeScript 5.9.3 → 7.1.2 (Dependabot) | fermée sans fusion (par Dependabot après #548) | run 50719764396 : `npm ci` ERESOLVE, `openapi-typescript` 7.13 exige `typescript ^5.x` |
| #548 | Règle Dependabot : pas de majeure TypeScript automatique | fusionnée par l'autre agent (`3333360`) | CI verte, run 50792362005 |
| #549 | Même correctif que #548 | fermée, doublon | — |
| #529 | P2-08c catalogue (98 tables) + dictionnaire KPI + `IntegrityRun` au registre Alembic | rebasée sur `3333360` (conflit `worklog.md` : les deux entrées gardées, #527/#528 conservées), catalogue régénéré identique, fusionnée (`1f4fbf2`) | 9/9 verts sur `fc82a13` |
| #547 | Sécurité OCR : redirections refusées, réponses OCR invalides rejetées | 2 commits correctifs ajoutés (ruff PLR0917 → `@override`, format, annotations mypy), fusionnée (`adcd041`) | 9/9 verts sur `98aea9e` |
| #551 | npm regroupé : remplace #530 #532 #534 #535 #537 #538 #544 | fusionnée (`47c95ab`) ; les 7 PR Dependabot fermées avec renvoi | 9/9 verts ; local : `npm ci`, lint, typecheck, Vitest 333/333 |
| #550 | pip regroupé avec `uv.lock` régénéré : remplace #531 #533 #536 #540 #541 #542 #543 #545 | CI en cours ; à fusionner si 9/9 | local : lock vérifié, ruff, mypy 2.5 |
| #546 | `types-boto3[s3]` 1.45.3 | à fermer : contrainte insoluble | `uv lock` : `types-boto3-s3` ≤ 1.44.6 seulement sur PyPI |

## Vague A — 21 décembre 2026

| PR | Objet | État |
|---|---|---|
| dsig-ai-gateway#203 | A01 : `POST /v1/structured`, fermée par défaut | brouillon, revue DSIG demandée (pas de fusion par Claude dans ce dépôt) |
| #552 | A02 : moteur des sorties structurées (`claude` / `dsig` / `disabled`) | brouillon, CI |
