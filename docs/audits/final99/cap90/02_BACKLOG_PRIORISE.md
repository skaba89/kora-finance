# 02 — Backlog priorisé (CAP 90)

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357`
- Priorité : P0 = bloque une note de la grille ou un risque ; P1 = gain de points mesurable ; P2 = confort.
- « Dépendance externe » : élément qui ne peut pas être produit par l'agent seul (autorisation, dépense, expert, matériel).

| Rang | Chantier | Objet | Priorité | Dépendance externe | État |
|---:|---|---|---|---|---|
| 1 | F01 | L16a exports asynchrones (PR #509) | P0 | — | EN COURS (CI) |
| 2 | F02 | L16b écran des exports préparés (PR #510) | P0 | — | EN COURS (CI) |
| 3 | F20 | Retrait de MakitiPlus des profils (PR #511) | P0 | — | EN COURS (CI) |
| 4 | F15 | Sécurité : CSP sans `unsafe-inline`, pentest externe | P0 | Pentest = prestataire (dépense) | PARTIEL |
| 5 | F17 | PRA réel OVH (restauration chronométrée sur serveur vierge) | P0 | Autorisation + coût | BLOQUÉ |
| 6 | F03 | Cessions : statut final et écritures | P1 | Expert-comptable guinéen | BLOQUÉ |
| 7 | F16 | Couverture web mesurée, skips E2E justifiés | P1 | — | PARTIEL |
| 8 | F04 | Type `Money` sur ventes/achats (R-13-4) | P1 | — (contrat versionné) | PARTIEL |
| 9 | F05 | Cockpit DAF : marge, BFR, DSO/DPO | P1 | — | PARTIEL |
| 10 | F09 | Performance : k6 sur pile dimensionnée | P1 | Environnement de recette | PARTIEL |
| 11 | F08 | Import 100 000 lignes | P1 | Budget de ressources | NON TESTÉ |
| 12 | F06 / F07 | Modèle de données analytique, qualité et lignage | P1 | — | MANQUANT / PARTIEL |
| 13 | F12 | Évaluation IA sur modèle réel | P1 | Clé Claude + budget | PARTIEL |
| 14 | F10 | Abstraction de fournisseur IA (passerelle DSIG) | P1 | Spécification DSIG | BLOQUÉ |
| 15 | F11 | Assistant agentique / RAG | P2 | F10, F12 | PARTIEL |
| 16 | F13 / F14 | UI premium, responsive, a11y, téléphone réel | P2 | Téléphone physique | PARTIEL |
| 17 | F18 | Simulateur PSP SaaS | P2 | Choix PSP | PARTIEL |
| 18 | F19 | Qualification commerciale | P2 | Grille tarifaire validée | PARTIEL |

## Règle d'exécution

Les chantiers sont traités l'un après l'autre (mémoire du poste limitée, consigne « ne pas lancer toutes les suites Docker lourdes simultanément »). Un chantier n'est déclaré TERMINÉ qu'après fusion avec une CI entièrement verte.
