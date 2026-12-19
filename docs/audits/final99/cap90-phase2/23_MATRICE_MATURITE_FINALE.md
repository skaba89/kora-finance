# 23 — Matrice de maturité (phase 2) — 19 décembre 2026

- **Référence** : `main` `25a306b8`, CI run 50441435470 entièrement verte (API 2 521 tests, couverture 91,44 %).
- Règle inchangée : un point n'est attribué que sur code fusionné avec CI verte, mesure ou recette datée.

| Axe | Barème | 18 déc. | 19 déc. | Preuve | Ce qui manque encore |
|---|---:|---:|---:|---|---|
| Fonctionnalités financières | 25 | 23 | 23 | — | Imputation multi-comptes, cessions finales (expert), cockpit marge/BFR |
| Intégrité comptable | 15 | 13 | 13 | — | Revue de l'expert-comptable |
| Sécurité et multi-tenant | 15 | 13 | 13 | — | CSP (décision), pentest |
| Qualité logicielle | 10 | 8 | 8 | Suite API 46 → 12 min (#522), sans retrait | Couverture web (21,8 %) |
| UI/UX | 10 | 8 | 8 | — | Audit WCAG externe, téléphone réel |
| Data Engineering | 7 | 5 | **6** | Contrôle d'intégrité avec lignage (#523) ; historique en ajout seul et passage hebdomadaire (#525) : le manque « historisation, lignage, contrôles qualité planifiés » est comblé | Catalogue de données, dictionnaire des KPI |
| Infrastructure | 8 | 4 | 4 | — | PRA réel, test d'alerte |
| Performance | 5 | 3 | 3 | — | Mesures en recette, import 100k |
| IA | 2 | 2 | 2 | — | Évaluation réelle |
| Commercial | 3 | 1 | 1 | — | Tarifs, PSP, CGV |
| **Total** | **100** | **80** | **81** | | |

**Score vérifié au 19 décembre : 81/100.** Le passage hebdomadaire est désactivé par défaut : le point est attribué au code livré et testé, pas à une exploitation en production (rien n'est déployé).
