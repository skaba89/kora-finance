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

## Mise à jour du 18 décembre 2026

Preuve : `main` `767532b` (contient #509, #511, #512), CI run 50187985557 entièrement verte :
API 2 489 tests, couverture 91,44 % ; web 308 tests ; E2E 196 réussis, 14 ignorés (documentés).
Puis #510 fusionnée (`e0db0f6`) avec sa CI entièrement verte : E2E 198 réussis, 14 ignorés,
0 échec, 0 test instable (test L16b exécuté sur ordinateur et mobile).

| Axe | 17 déc. | 18 déc. | Preuve | Ce qui manque encore |
|---|---:|---:|---|---|
| Data Engineering | 4 | **5** | Exports asynchrones de bout en bout : API, worker, chiffrement, purge, quotas (#509) et écran utilisable (#510), testés en CI | Historisation, lignage, contrôles qualité planifiés |
| Autres axes | 75 | **75** | Inchangés | Voir le tableau ci-dessus |
| **Total** | **79** | **80** | | |

**Score vérifié au 18 décembre : 80/100.**

En cours, sans effet sur la note tant qu'ils ne sont pas fusionnés :

- **#513 (F16)** : la couverture web est désormais mesurée, et elle est basse (lignes 21,8 %), avec un seuil de non-régression. Elle ne justifie aucun point de plus, mais elle supprime le manque « couverture web non mesurée ».
- **#514 (F05a)** : l'indicateur de recouvrement (DSO) entre dans le pilotage. Le cockpit DAF reste incomplet : DPO, marge et BFR manquent.

Anomalie observée : sur #510, deux tests E2E mobiles ont échoué le 17 décembre à l'ouverture du menu du dossier (`openCompanyMenu`), sur des écrans que la PR ne modifiait pas. Ils sont passés au run suivant. Cette instabilité est à surveiller, et elle ne doit pas être masquée.

## Mise à jour du 18 décembre 2026 (après-midi)

Fusionnées avec CI verte : #513 (F16, couverture web mesurée), #514 (F05a, DSO dans le
pilotage), #516 (menu mobile E2E), #517 (F05b, route DPO), #518 (budget du job API), #519 (F05c, DPO dans le pilotage, `9e2bb69`).

| Axe | Matin | Après-midi | Justification |
|---|---:|---:|---|
| Qualité logicielle et tests | 8 | **8** | Couverture web mesurée, mais basse (lignes 22 %) : le manque « non mesurée » disparaît, aucun point n'est justifié |
| Fonctionnalités financières | 23 | **23** | DSO et DPO livrés ; le cockpit DAF reste incomplet sans marge ni BFR, qui exigent une validation comptable |
| Autres axes | 49 | **49** | Inchangés |
| **Total** | **80** | **80** | |

**Score vérifié : 80/100, inchangé.** Les lots fusionnés réduisent les manques sans franchir
de palier justifiable.

Anomalies et traitement :

- **Instabilité E2E mobile** (`openCompanyMenu`, 17-18 déc.) : cause probable corrigée par
  #516 (ouverture du menu décidée par la largeur d'écran, l'appel `isVisible()` n'attendait
  pas). Les runs E2E suivants (#514, #517, #518) sont verts ; à confirmer dans la durée.
- **Job API coupé à 70 min** sans test en échec (run de `main` après #516, run de #517) :
  la suite dure 46 à 68 min. Limite portée à 90 min par #518 ; aucun test retiré.
  L'accélération de la suite (parallélisation) reste à faire.

## Pourquoi 90 n'est pas atteignable sur preuve aujourd'hui

Au 17 décembre, les 11 points manquants dépendaient surtout de preuves externes : PRA réel (+3 à 4), expert-comptable (+2), pentest et CSP (+1 à 2), mesures de performance en recette (+2), décisions commerciales (+2). Le code seul peut encore apporter environ +3 à +4 (data, cockpit, couverture web). Annoncer 90 sans ces preuves serait artificiel.
