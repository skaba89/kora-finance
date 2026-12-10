# Recette Kora Finance et DSIG AI Gateway

Le scénario `apps/api/tests/p04_gateway_pilot.py` est lancé explicitement
dans une pile Docker de test. Brancher un conteneur Gateway avec Tesseract
sur le réseau isolé de la pile, sous l’alias `dsig-kora-p04-gateway` et sur le
port 8000. Provisionner une clé synthétique avec `documents:write`. Conserver
les services PostgreSQL, Redis et stockage objets de la pile de test Kora.

Depuis la racine du dépôt Kora, après démarrage des dépendances de test et
préparation des migrations et buckets de test selon le Makefile, exécuter
la commande avec `KORA_P04_GATEWAY_KEY` fournie dans l’environnement.

```bash
docker compose -p dsig-kora-p04-local --profile tools run --rm \
  -e KORA_P04_GATEWAY_KEY api-tools pytest -q -rs \
  tests/p04_gateway_pilot.py tests/test_ai_lecture_pieces.py \
  tests/test_ai_passerelle_suggestions.py
```

Le pilote dépose une facture scannée au format PNG sur une écriture en
brouillon. Il vérifie le refus avec la lecture désactivée, l’idempotence du
dépôt, la date et le montant lus par OCR, l’isolation entre dossiers, la
lecture d’un résultat acquis lors d’une indisponibilité, et le contenu du
brouillon après traitement. Le worker est déclenché par le harnais de tests.
Les suites de non-régression de la passerelle emploient des doublures.
Le rapprochement HT/TVA/TTC, la détection métier des doublons et la
validation humaine du dossier restent à qualifier.
