# 15 — Matrice de maturité au 2 janvier 2027

- **Référence** : production `2c8a992` (déployée le 02-01-2027 à 17h22 UTC), `main` avec la
  PR #634 ; chaque PR avec 9/9 contrôles sur son SHA de tête.
- **Règle inchangée** (voir `14_MATRICE_MATURITE_CAP99.md`) : un point n'est attribué que
  sur du code fusionné avec CI verte, une mesure datée ou une recette datée.
- Changement de contexte depuis le 27-12 : Kora est **en production** avec l'IA DSIG
  (Contabo) active dans le dossier du dirigeant ; A09, A11 et A12 sont livrés et déployés.

| Axe | Barème | 27 déc. | 2 janv. | Preuve du changement | Ce qui manque encore |
|---|---:|---:|---:|---|---|
| Fonctionnalités financières | 25 | 24 | 24 | — (alerte de fin d'exercice #626, numéro complet #628/#631/#632 : corrections, pas un manque de la grille) | Cessions : validation expert-comptable |
| Intégrité comptable | 15 | 13 | 13 | — | Revue de l'expert-comptable ; dette P02 |
| Sécurité et multi-tenant | 15 | 13 | 13 | — | CSP (décision), pentest |
| Qualité logicielle | 10 | 8 | 8 | Couverture web **mesurée** par la CI sur `2c8a992` (run 53331001299) : lignes 50,35 %, instructions 49,59 %, branches 37,78 % (23,8 % le 27-12). Aucun point : la grille ne fixait pas de seuil, et nous n'en fixons pas un après avoir vu la mesure | Seuil fixé **à l'avance** : +1 à 60 % des lignes, +2 à 70 %, mesurés par la CI |
| UI/UX | 10 | 8 | 8 | — | Audit WCAG externe, téléphone réel |
| Data Engineering | 7 | 7 | 7 | — | — |
| Infrastructure | 8 | 4 | **6** | **Test d'alerte réel** : défaut trouvé (aucune alerte ne partait), corrigé (#634), e-mail reçu le 02-01 ; **restauration réelle** d'une sauvegarde de production depuis le S3 réel, chronométrée (12,1 s), identique à la production (`docs/PRA_REEL_20270102.md`) | PRA complet sur hôte neuf (pièces, DNS, clés séquestrées), copie hors site indépendante |
| Performance | 5 | 3 | 3 | — | Mesures en recette, import de 100 000 lignes |
| IA | 2 | 2 | 2 | Axe au maximum. Fait nouveau non compté : première qualification réelle A11 (qwen3:8b), qui a révélé 0/25 pièces entièrement justes, corrigé à 12/25 sur les mêmes réponses (#633) | Qualification complète des 135 cas ; vraies pièces |
| Commercial | 3 | 1 | 1 | — | Tarifs, PSP, CGV |
| **Total** | **100** | **83** | **85** | | |

**Score vérifié au 2 janvier 2027 : 85/100. Verdict : pas de GO (seuil 90 non atteint).**

## Pour atteindre 90 (+5)

| Action | Axe | Gain possible | Ce qu'il faut |
|---|---|---:|---|
| Porter la couverture web de 50 % à 60 % puis 70 % des lignes (composants synchrones) | Qualité | +1 à +2 | rien (CI) |
| Import de 100 000 lignes et mesures de charge dans un job CI dédié | Performance | +2 | rien (CI, pas le VPS partagé) |
| PRA complet sur un hôte de recette (pièces comprises) | Infrastructure | +2 | un hôte de recette (dépense ou machine disponible) |
| Revue par un expert-comptable guinéen | Intégrité, Fonctionnalités | +3 au plus | un expert (décision, coût) |
| Décision CSP, pentest | Sécurité | +2 | décision, prestataire |

Les deux premières lignes ne demandent aucun accès ni dépense : elles sont les prochaines.
