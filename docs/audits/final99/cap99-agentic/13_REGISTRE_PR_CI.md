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

## Vagues A03–A10 et P02/P06 — 21 au 27 décembre 2026

Toutes fusionnées avec 9/9 verts sur le SHA de tête (fusion avec `--match-head-commit`,
cible `main` vérifiée dans la même commande).

| PR | Objet | Fusion |
|---|---|---|
| #550 | pip regroupé, `uv.lock` régénéré | `a0ddcec` |
| #552 | A02 moteur des sorties structurées | `2d11767` |
| #556, #560 | P02 montants du contrat : garde-fou, achats et seuils en chaînes | `0932080`, `b1e5868` |
| #558 | 7F3 relances rédigées par l'IA (désactivées par défaut) | `50c20cd` |
| #565 | P06 dictionnaire des KPI vérifié, registre Alembic | `44d469a` |
| #566, #568, #570, #571 | A03 orchestrateur, outils et propositions, revue API, écran | `5baa80b`, `958d0e4`, `741da9e`, `4812150` |
| #572, #574 | A04 agent pièces, puis correctif mypy de `main` | `1213a5b`, `9fb6d6d` |
| #573 | pypdf 7.4.2 (CVE) | `571f6ab` |
| #575–#578 | A05 rapprochement, A06 recouvrement, A07 rapport DAF, A08 qualité | `8a1c11c`, `3e78bd4`, `9613f03`, `4989f9d` |
| #579–#582 | A10 centre de contrôle (vues, motif de rejet 0074, pause 0075, état et mode dégradé) | `786fc92`, `212ca88`, `7d52556`, `535dd35` |

Incident CI : #581 a d'abord échoué (mypy 2.5 de la CI, retour `Any` dans un test). Le
mypy local 2.4 ne le voyait pas. Correctif ajouté, puis 9/9. Depuis, mypy est vérifié
localement avec le venv qui a la version de la CI.

CI de `main` après la vague : `535dd35`, run 52031746134, verte.
