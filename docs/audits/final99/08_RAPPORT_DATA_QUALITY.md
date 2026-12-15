# 08 — Rapport qualité des données et Data Engineering

## Existant vérifié

| Contrôle | Où | Preuve |
|---|---|---|
| Précontrôle des imports : équilibre par écriture, comptes existants et imputables, dates dans l'exercice, doublons | `import_validation.py`, `import_business.py` | Tests API ; E2E `imports.spec.ts` |
| Réconciliation source-cible des imports : rapport de lignes, écritures, total débit et crédit, conservé et paginé | Rapport de précontrôle et résultat des tâches L2 | `test_l2_import_jobs.py` |
| Idempotence : même fichier ⇒ même lot ; synchronisation hors connexion par identifiant d'appareil | `import_service.py`, `lib/offline` | Tests |
| Imports en tout ou rien (confirmation et validation en masse) | `import_confirm.py`, `import_post.py` | Test « tout ou rien » |
| États reproductibles par instantané REPEATABLE READ | `db/snapshot.py` | KF-05 |
| Totaux des exports égaux à ceux des états | `exports/` | Tests d'export |
| Rapprochement bancaire et Mobile Money assisté | `treasury/` | Tests et E2E |

## Manques

| ID | Manque | Proposition (stack existante, sans nouvelle infrastructure) |
|---|---|---|
| D-1 | Pas de modèle analytique historisé : les agrégats sont recalculés à chaque lecture | Instantanés mensuels d'agrégats calculés par le worker Dramatiq, sous RLS |
| D-2 | Pas de lignage explicite écriture → lot d'import → fichier | Le lien `ImportBatchEntry` existe ; l'exposer dans l'écran de l'écriture |
| D-3 | Pas de contrôles qualité planifiés : comptes sans affectation, brouillons anciens, lettrage incomplet | Tâche périodique du worker avec rapport consultable |
| D-4 | Exports synchrones | Exports asynchrones sur le modèle des tâches L2 |

Aucun entrepôt de données ni ETL externe n'est proposé. La charge attendue ne le justifie pas.
