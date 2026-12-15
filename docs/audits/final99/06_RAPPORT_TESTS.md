# 06 — Rapport des tests réellement exécutés

## CI de `main` `c1beea3`

Run GitHub Actions 49501920389, le 15 décembre 2026.

| Job | Statut | Détail |
|---|---|---|
| API (ruff, mypy, pytest) | PASS | 2 227 réussis, 0 échec ; couverture 91,38 % (seuil 90 %) |
| Web (eslint, tsc, vitest, build) | PASS | 291 tests sur 61 fichiers |
| E2E (pile complète + Playwright) | PASS | 184 réussis, **14 SKIP** (`docs/E2E_SKIPS.md`), 0 échec |
| Contrat d'API à jour | PASS | |
| Restauration synthétique | PASS | PostgreSQL et pièces chiffrées |
| SCA (pip-audit, npm audit, SBOM) | PASS | 1 vulnérabilité npm de gravité faible |
| Secrets (gitleaks) | PASS | |
| Périmètre modifié | PASS | |
| Résultat | PASS | |

## Tests locaux de la session (worktree `kora-wt-docs`, branche L1b + `main`)

| Commande | Résultat |
|---|---|
| `make web-typecheck` | PASS |
| `make web-test` | PASS, 297 tests |
| CI de la PR #492 après la fusion de `main` | En cours au moment de la rédaction |

## Lots du 15 décembre (L2, #493, fusionné)

| Vérification | Résultat |
|---|---|
| Tests L2 | 6/6 PASS |
| Tests ciblés (import, migrations aller-retour, isolation, permissions, garde-fous, worker) | 708 PASS |
| E2E `imports.spec.ts` | 10/10 PASS, ordinateur et mobile |

## NOT RUN

| Mesure | Statut |
|---|---|
| Couverture web | NOT RUN |
| Charge sur l'infrastructure de production ou de recette | NOT RUN |
| Import réel de 100 000 lignes chronométré | NOT RUN |
| Test d'intrusion externe | NOT RUN |
| PRA en production | NOT RUN |
| Audit WCAG externe | NOT RUN |

## Intégrité et réconciliation financière couvertes

Ces invariants sont imposés par la base et couverts en CI :

- équilibre débit/crédit par déclencheur ;
- immuabilité des écritures validées ;
- numérotation sans trou ;
- verrou d'exercice (KF-03) ;
- instantanés REPEATABLE READ des rapports (KF-05) ;
- XI = produits − charges ;
- chaque compte du plan est affecté à un poste.

Aucun test n'a été supprimé ni désactivé, et aucun seuil n'a été abaissé.
