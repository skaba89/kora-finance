# 12 — Rapport performance (F08, F09)

- **Date** : 17 décembre 2026

| Mesure | Environnement | Résultat | Statut |
|---|---|---|---|
| k6, lecture seule, 20 VU, 2 min | Poste local Docker, `69a4ca5` (25 nov.) | 3 057 requêtes, 0 erreur ; p95 352 ms ; p99 656 ms | Référence locale (`docs/TESTS_CHARGE.md`) |
| k6 sur infrastructure cible | — | — | NON TESTÉ |
| Import de 100 000 lignes | — | — | NON TESTÉ |
| Exports lourds | — | Déportés en tâche de fond (F01) : la requête HTTP ne porte plus le rendu | Effet non mesuré |

Aucune mesure nouvelle dans cette campagne : la consigne interdit le test 100k sur la production ou le VPS partagé sans autorisation et budget, et le poste local n'a pas la mémoire disponible pendant les CI.
