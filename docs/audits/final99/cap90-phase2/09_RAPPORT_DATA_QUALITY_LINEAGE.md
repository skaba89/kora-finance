# 09 — Data quality et lignage (P2-08)

| Champ | Valeur |
|---|---|
| Date | 19 décembre 2026 |
| SHA | `main` `d562de8` (#523 fusionnée), CI run 50431623821 verte |
| PR | #523 |
| Responsable | Claude VPS |

## Livré

`GET /api/v1/companies/{id}/integrity?fiscal_year_id=` et section « Intégrité des données de l'exercice » de la page Revue automatique. Lecture seule, instantané REPEATABLE READ, permission `EntriesRead`, aucune correction automatique.

| Contrôle | Invariant revérifié | Sources (lignage) | Déjà imposé à l'écriture par |
|---|---|---|---|
| `balanced_entries` | écriture validée équilibrée, non nulle | journal_entries, journal_lines | déclencheur différé |
| `line_amounts` | ligne positive, d'un seul côté | journal_entries, journal_lines | contrainte `ck_journal_lines_one_side` |
| `entry_dates` | date dans l'exercice | journal_entries, fiscal_years | service + déclencheur |
| `numbering` | 1..n sans trou ni doublon, compteur à jour | journal_entries, journals, journal_sequences | séquence verrouillée |
| `trial_balance` | balance de l'exercice équilibrée | journal_entries, journal_lines | conséquence des précédents |
| `lettering` | lettrages compensés | letterings, lettering_lines, journal_lines | déclencheur différé |

## Preuves

| Test | Type | Résultat |
|---|---|---|
| `test_p2_08_integrite.py` (6 tests) : dossier sain ; falsifications avec droits propriétaire (ligne modifiée, date hors exercice, trou de numérotation) ; ligne à double sens dans une transaction annulée ; isolation (404, aucune fuite) | réel (PostgreSQL de CI) | 6/6 |
| `integrity-section.test.tsx` (Vitest) | unitaire | 2/2 |
| `e2e/revue.spec.ts` : 6 contrôles réussis sur un dossier sain | E2E ordinateur + mobile | vert |
| Couverture | | `integrity.py` 95 %, route 100 %, total 91,47 % |

## Limites

- Pas d'historique : le contrôle est calculé à la demande. L'historisation planifiée demande une table (migration) : plan soumis au propriétaire.
- Catalogue de données et dictionnaire des KPI : non commencés.
- Les anomalies ne sont pas reproductibles par l'application (la base les refuse) : seules des interventions directes en base ou des restaurations incomplètes peuvent les produire.

## Score

Aucun point attribué à ce stade : le manque « historisation, lignage, contrôles qualité planifiés » n'est comblé qu'en partie (lignage et contrôles oui, historique et planification non).
