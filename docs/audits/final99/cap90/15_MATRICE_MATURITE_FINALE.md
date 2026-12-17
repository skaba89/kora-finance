# 15 — Matrice de maturité finale (grille FINAL99)

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357`, CI run 50132719765 verte
- Règle : un point n'est attribué que sur code fusionné avec CI verte, mesure ou recette datée.

| Axe | Barème | Référence (79) | CAP 90 vérifié | Justification | Ce qui manque |
|---|---:|---:|---:|---|---|
| Fonctionnalités financières | 25 | 23 | **23** | L08 fusionné (engagements dans le pilotage) : complète un manque déjà partiellement compté | Cessions finales (expert), cockpit DAF complet |
| Intégrité comptable | 15 | 13 | **13** | Inchangé | Revue de l'expert-comptable |
| Sécurité et multi-tenant | 15 | 13 | **13** | Inchangé | CSP, pentest |
| Qualité logicielle et tests | 10 | 8 | **8** | 2 468 / 307 / 196 tests, couverture API 91,51 % | Couverture web mesurée, porte de fusion |
| UI/UX | 10 | 8 | **8** | Inchangé | Audit WCAG externe, téléphone réel |
| Data Engineering | 7 | 4 | **4** | Exports asynchrones **non encore fusionnés** (#509, #510) | +1 à la fusion ; historisation, lignage |
| Infrastructure | 8 | 4 | **4** | Inchangé | PRA réel, test d'alerte, hôte dédié |
| Performance | 5 | 3 | **3** | Aucune mesure nouvelle | Mesure en recette, import 100k |
| IA | 2 | 2 | **2** | Inchangé | Évaluation réelle |
| Commercial | 3 | 1 | **1** | Inchangé | Tarifs, PSP, CGV |
| **Total** | **100** | **79** | **79** | | |

**Score vérifié : 79/100.** Il passera à 80 à la fusion de #509 et #510 avec CI verte (mise à jour à faire dans ce document à ce moment).

## Pourquoi 90 n'est pas atteignable sur preuve aujourd'hui

Les 11 points manquants dépendent surtout de preuves externes : PRA réel (+3 à 4), expert-comptable (+2), pentest et CSP (+1 à 2), mesures de performance en recette (+2), décisions commerciales (+2). Le code seul peut encore apporter environ +3 à +4 (data, cockpit, couverture web). Annoncer 90 sans ces preuves serait artificiel.
