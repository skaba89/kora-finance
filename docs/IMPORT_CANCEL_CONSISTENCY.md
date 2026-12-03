# IMP-1 — Annulation et cohérence PostgreSQL/S3

Audit du 3 décembre 2026. `import_cancel.py` appelle `objects.delete` avant le commit PostgreSQL. Une erreur de commit peut conserver une référence dont l'objet a disparu. Le stockage S3 ne participe pas à la transaction SQL.

## Correction à qualifier

- Conserver le verrou du batch et les refus sur écritures validées.
- Enregistrer une intention de purge durable dans la même transaction que l'annulation, sans effacer l'objet avant commit.
- Consommer cette intention après commit avec retries bornés, idempotence et observabilité. Vérifier la clé canonique et ne jamais supprimer un objet encore référencé.
- Ne pas réutiliser la clé d'un batch annulé lors d'un redépôt.
- Tester panne S3, rollback SQL, crash après commit, double consommation, course confirmation/annulation et isolation inter-tenant.
- Conserver le journal d'audit et la règle de contre-passation.

Ce document ne corrige pas encore le runtime. La migration éventuelle doit être coordonnée avec M6 et la tête Alembic réelle.
