# 01 — Baseline et inventaire (CAP 99 agentique) — 21 décembre 2026

Relevé fait en lecture seule par Claude Code. Une preuve historique ne vaut pas pour le
candidat : chaque ligne indique sa source et sa date.

## Dépôts

| Élément | Valeur au 21-12 | Source |
|---|---|---|
| Kora `main` au départ | `460fd134` (#528 F05d) | `git ls-remote`, matin |
| Kora `main` après la vague P01 | `adcd041b` (#548, #529, #551, #547) | `git log origin/main`, 12 h 44 UTC |
| CI de `main` | `3333360d` : verte (run 50792362005) ; `1f4fbf25` : annulée (remplacée) ; `47c95abf` et `adcd041b` : en cours au moment du relevé | `gh run list -b main` |
| Protection de `main` | `protected=false`, 0 ruleset | API GitHub (lecture) |
| Gateway DSIG `main` | `a5e71bb` (#201) ; le SHA audité `eca39c2f` est son ancêtre | `git log` |
| Issues Kora ouvertes | #352 à #359 (KFG-V07 à V14), non requalifiées dans cette vague | `gh issue list` |

## Score

Le dernier score vérifié reste **81/100** (`cap90-phase2/23_MATRICE_MATURITE_FINALE.md`,
référence `25a306b8`). Il n'est **pas** recalculé ici : #527, #528, #529, #547, #551 sont
fusionnées depuis, et le recalcul exige une CI verte sur le SHA de `main` qui les contient
(rapport 14, vague suivante). Seul gain attendu et justifiable à ce stade : la ligne
« Catalogue de données, dictionnaire des KPI » de l'axe Data, livrée par #529.

## Ressources du VPS OVH (hôte de développement et de production Kora)

| Mesure | Valeur | Conséquence |
|---|---|---|
| Disque `/` | 96 Go, 81 Go utilisés (84 %), 16 Go libres | pas de nouvelle pile complète, nettoyage à arbitrer |
| Mémoire | 11,4 Gio, ~3,1 Gio disponibles | une seule pile de test à la fois ; suites lourdes (API sur PostgreSQL, E2E, build Next) laissées à la CI |

## Vérifications faites localement (vague P01 et A01/A02)

| Contrôle | Résultat |
|---|---|
| `npm ci`, lint, `typecheck`, Vitest (65 fichiers, 333 tests) sous `node:24-bookworm-slim` | OK (#551) |
| `uv lock --check`, ruff, format, mypy (533 fichiers) avec mypy 2.5 | OK après correction d'un retour `Any` (#550) |
| Gateway : 1 374 tests hors intégration, ruff, bandit, SDK TypeScript (25 tests) | OK (dsig-ai-gateway#203) |
| Kora A02 : 42 tests ciblés + 13 tests du client Claude, ruff, mypy (539 fichiers) | OK (#552) ; suite complète en CI |
| `make e2e`, `make api-test` complets | **non exécutés en local** (mémoire) : preuve = CI du SHA |

## Constats nouveaux

1. Les PR pip de Dependabot ne modifiaient que `pyproject.toml` : avec `uv sync --frozen`,
   leur CI verte testait les **anciennes** versions. #546 (`types-boto3[s3]==1.45.3`) est
   même insoluble (`types-boto3-s3` 1.45 inexistant sur PyPI). Corrigé par #550, qui
   régénère `uv.lock`.
2. #539 (TypeScript 7) : incompatible avec `openapi-typescript` 7.13 (pair `^5.x`) ;
   fermée, règle Dependabot ajoutée par #548.
3. Deux agents opèrent avec le même compte : doublon #548/#549. Voir le rapport 04.

## Non relevé (accès ou autorisation requis)

- Production Kora OVH : images, digests, migrations, sauvegardes : lecture seule à faire
  avec accord (`docker ps`, `/health/ready`, `backup status`), sans afficher l'environnement.
- Contabo (dsig-ai-node-01) : `ollama list/ps`, digests, registre et liste blanche
  réellement servis, mémoire : accès non confirmé, runbook dans le rapport 07.
