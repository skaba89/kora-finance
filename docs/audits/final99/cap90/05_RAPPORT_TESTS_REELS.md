# 05 — Rapport des tests réels

- **Date** : 17 décembre 2026 — **SHA** : `01f5357` (main) — **CI** : run 50132719765

## Résultats de `main` (extraits du journal CI)

| Suite | Commande | Résultat |
|---|---|---|
| API | `uv run pytest` (CI) | **2 468 passed** en 2 622 s ; couverture **91,51 %** |
| Web | `npx vitest run` | **307 passed** |
| E2E | Playwright desktop + Pixel 5 | **196 passed, 14 skipped**, 0 échec (8,0 min) |
| SCA | `pip-audit`, `npm audit` | 0 vulnérabilité |
| Restauration synthétique | PostgreSQL + pièces chiffrées | succès |

## Tests exécutés localement pendant la campagne

| Lot | Commande | Résultat |
|---|---|---|
| L16a | `pytest tests/test_l16_exports_asynchrones.py` | 9/9 |
| L16a | suites de non-régression (exports, quotas, isolation, garde-fous, migrations, permissions, planificateur, worker) | 872 réussis, 1 échec (test instable L16, corrigé : retrait de la fixture `mailbox`, appel explicite de `jobs.run_job`) ; suites non relancées en totalité après la correction, la CI de #509 fait foi |
| L16a | `alembic upgrade head && downgrade 0067 && upgrade head && alembic check` | OK, aucune opération en attente |
| L16a | `ruff check`, `ruff format --check`, `mypy` | propres |
| L16b | `vitest lib/export-jobs.test.ts`, `tsc --noEmit`, `eslint` | 6/6, OK, OK |
| F20 | `vitest lib/module-profiles.test.ts`, `eslint` | 5/5, OK |

## Les 14 tests E2E ignorés

Tous du type « ordinateur uniquement » sur des consoles d'administration plateforme (abonnements, licences, suivi des démos, facturation), inventoriés dans `docs/E2E_SKIPS.md`. Aucun ne couvre le parcours de démonstration D01–D10.

## Limitations

- E2E de L16b non exécuté localement (mémoire) : la CI de #510 fait foi.
- Aucun test sur téléphone physique, aucun test de charge sur pile dimensionnée.
