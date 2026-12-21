# 18 — Tests, couverture et durée de CI (P2-16)

| Champ | Valeur |
|---|---|
| Date | 19 décembre 2026 |
| SHA | `main` `d562de8`, CI run 50431623821 verte |
| PR | #522 (fusionnée), #523 |

## Durée du job API

| Mesure | Avant (`main`, run 50314521970) | Après #522 (run 50342266895) |
|---|---:|---:|
| pytest | 2 489 tests, 2 753 s (45 min 53 s) | 2 499 tests, 703 s (11 min 43 s) |
| Job API complet | 47 min | 13 min |
| Couverture API | 91,44 % | 91,45 % |

Cause mesurée : `create_app()` reconstruit ~280 routes FastAPI (~1,2 s sur un cœur bridé) à chaque test. Correction côté tests uniquement : application partagée par combinaison de réglages, `dependency_overrides` vidés avant et après chaque test, garde-fou `test_shared_test_app.py`. Aucun test retiré, aucun seuil modifié. Le délai de 90 min (#518) n'est plus nécessaire comme marge : à réduire dans un lot CI séparé, après plusieurs runs stables.

## État au 19 décembre (`main` `d562de8`)

| Suite | Résultat |
|---|---|
| API | 2 508 réussis, couverture 91,47 % (seuil 90 %) |
| Web (Vitest) | vert ; couverture lignes ~21,8 % (seuil de non-régression, #513) |
| E2E | vert ; skips documentés dans `docs/E2E_SKIPS.md` (console plateforme sur ordinateur uniquement) |

## Reste

- Couverture web : paliers 35 / 50 / 70 % proposés, à mener sur les écrans à risque (montants, permissions), pas en ajoutant des tests sans valeur.
- `pytest-xdist` : plus nécessaire à court terme ; à étudier si la suite repasse au-delà de 20 min.
