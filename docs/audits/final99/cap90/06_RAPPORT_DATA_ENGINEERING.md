# 06 — Rapport Data Engineering

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357` ; PR #509, #510

## Livré dans la campagne : exports asynchrones (F01, F02)

| Élément | Contenu | Preuve |
|---|---|---|
| Table `export_jobs` (migration 0068) | RLS forcée, `kora_app` limité à `SELECT, INSERT` et `UPDATE` sur les seules colonnes d'état ; aucune suppression ; paramètres immuables ; cohérence d'état imposée par `CHECK` | Test « la base interdit la suppression et la modification des paramètres » ; `alembic check` |
| Worker | Tâche `run_export_job` (sans réessai, 15 min max), relecture des droits et de l'archivage au démarrage, fichier chiffré AES-256-GCM dans le stockage S3, clé enveloppée en base | Test bout en bout : mêmes lignes que l'export synchrone, contenu chiffré au repos |
| Limites | 3 tâches actives par personne ; tâche perdue après 30 min ; quota d'exports partagé avec l'export synchrone (KF-13) ; conservation 24 h puis purge horaire | Tests « 3 max + tâche perdue », « quota partagé », « purge » |
| Confidentialité | Consultation et téléchargement réservés à la personne qui a demandé l'export (404 sinon) ; chaque génération et téléchargement audité | Test « accès réservé au demandeur » |
| Écran (L16b) | Bouton « Préparer en arrière-plan », page « Exports préparés » avec rafraîchissement automatique, relais BFF du fichier | vitest 6/6 ; E2E ajouté (CI #510) |

Rétrocompatibilité : l'export synchrone existant est inchangé ; le contrat OpenAPI ne fait qu'ajouter des routes.

## Toujours manquant

- Modèle analytique historisé (F06) : MANQUANT.
- Lignage explicite source → écriture → état (F07) : PARTIEL (l'audit chaîné et les lots d'import tracent l'origine, sans vue de lignage).
- Import de 100 000 lignes (F08) : NON TESTÉ, faute de budget de ressources hors production.

## Limitations

Aucun test de volumétrie des exports asynchrones (taille maximale réelle d'un grand livre).
