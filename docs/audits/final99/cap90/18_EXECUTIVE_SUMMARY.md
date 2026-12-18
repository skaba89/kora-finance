# 18 — Synthèse exécutive CAP 90

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357` (CI verte : 2 468 tests API, couverture 91,51 % ; 307 web ; 196 E2E, 14 ignorés documentés ; 0 vulnérabilité)

## Résultat

- **Score vérifié : 79/100** (inchangé à l'instant de la rédaction), **80/100 à la fusion de #509/#510**.
- **90/100 n'est pas atteint** : 11 points dépendent de preuves externes (PRA réel, expert-comptable, pentest, mesures en recette, décisions commerciales). Aucun point n'a été gonflé.

## Livré pendant la campagne

| PR | Chantier | État |
|---|---|---|
| #508 | L08 engagements budgétaires dans le pilotage | Fusionnée |
| #509 | F01 exports asynchrones (API, worker, migration 0068) | CI en cours |
| #510 | F02 écran des exports préparés | CI en cours (empilée sur #509) |
| #511 | F20 MakitiPlus retiré des profils prédéfinis | CI en cours |

## Respect des contraintes

Démo `7667d75` intacte ; aucune action en production ; aucune donnée réelle ; aucune API payante ; aucune interconnexion MakitiPlus ; aucun test modifié pour masquer un échec ; IA désactivée par défaut ; quotas en observation.

## Décisions attendues pour viser 90 puis 95

1. Autoriser un PRA réel sur une pile jetable (coût éventuel).
2. Mandater l'expert-comptable guinéen (cessions, affectations, TVA).
3. Fournir la spécification de génération de la passerelle DSIG.
4. Fournir une clé Claude et un budget pour l'évaluation réelle.
5. Décider pentest, tarifs, PSP et CGV.

## Mise à jour du 18 décembre 2026

- **Score vérifié : 80/100.** #509, #510, #511 et #512 sont fusionnées. La CI de `main` est verte au commit `767532b`, puis au commit `e0db0f6` après la fusion de #510.
- **En cours** : #513 mesure la couverture web en CI (lignes 21,8 %, seuil de non-régression) ; #514 ajoute le recouvrement (DSO) au pilotage.
- **Les décisions attendues restent celles listées plus haut** : elles portent l'essentiel des 10 points qui séparent encore de 90.
