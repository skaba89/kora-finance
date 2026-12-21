# P06 — Data engineering (FINAL99, 21-12)

## État de départ

- **#529 (fusionnée)** : catalogue des 98 tables généré depuis les modèles et vérifié par la CI (`docs/CATALOGUE_DONNEES.md`) ; dictionnaire des KPI écrit à la main (`docs/DICTIONNAIRE_KPI.md`).
- Le lignage des contrôles d'intégrité est documenté dans `09_RAPPORT_DATA_QUALITY_LINEAGE.md` (phase 2). Six contrôles, avec échantillons et historique en ajout seul.

## Livré dans ce lot

| Contrôle | Test | Ce qui fait échouer la CI |
|---|---|---|
| Dictionnaire des KPI fidèle au code | `test_dictionnaire_kpi.py` (4 tests) | un fichier source cité disparu ; une route citée absente ; une permission citée différente de celle qu'exige la route ; un code de question IA ajouté ou retiré sans mise à jour |
| Registre Alembic complet | `test_registre_alembic.py` (2 tests) | un module de `kora.models` absent de `kora/db/models.py` (cas `IntegrityRun` de #529) ; un modèle SQLAlchemy déclaré hors de `kora/models/` |

**Preuve que les tests mordent.** Chaque test a d'abord été vérifié en introduisant volontairement une erreur, puis tout a été remis en état :
- une permission fausse, un fichier renommé, une route renommée et un code IA faux dans le dictionnaire : chaque erreur fait échouer au moins un test ;
- un module retiré du registre : échec.

## Reste à faire (non livré)

- **Marts finance en lecture seule.** Vues SQL dédiées pour l'analyse, sur les écritures validées et sous RLS. Elles exigent une migration et une décision d'usage : qui les lit, et par quel rôle PostgreSQL. **Rien n'est créé sans cette décision.** Les agrégats existants (`accounting/reports.py`, `dashboard.py`, `statements.py`) restent la source unique.
- **Lignage par indicateur.** Le dictionnaire cite la source de chaque indicateur, mais aucun graphe table → indicateur n'est généré. On peut le dériver des requêtes SQLAlchemy de chaque module cité.
- **Validation expert-comptable.** Les regroupements marqués « EC » dans le dictionnaire restent à faire valider par un expert-comptable guinéen.
