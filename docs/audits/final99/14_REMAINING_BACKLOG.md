# 14 — Backlog restant (priorisé)

## P0 : intégrité, sécurité, résilience

| ID | Élément | Qui | Bloqué par |
|---|---|---|---|
| P0-1 | PRA réel sur une pile jetable (RTO/RPO mesurés) | Agent + responsable | Autorisation et coût éventuel |
| P0-2 | Test d'alerte email contrôlé | Agent | Autorisation (action sur la production) |
| P0-3 | Fin des tests sur le VPS partagé ; à terme, hôte dédié | Responsable | Décision et dépense |
| P0-4 | Revue par l'expert-comptable guinéen (`DOSSIER_EXPERT_COMPTABLE.md`) | DSIG | Expert externe |

## P1 : fonctionnalités financières et parcours

| ID | Élément |
|---|---|
| P1-1 | Fusion de la #492 (L1b) après CI verte |
| P1-2 | L13/2g3b : photos de pièces hors connexion |
| P1-3 | L03 : bons de commande |
| P1-4 | L04 : engagements, alertes, approbation budgétaire |
| P1-5 | L08 : budget et alertes dans le cockpit |
| P1-6 | L06 : cessions en statut final (après l'expert) |
| P1-7 | R-13-4 : `Money` en chaîne pour les ventes et achats (contrat versionné) |
| P1-8 | L17 : CSP sans `unsafe-inline` |
| P1-9 | L18 : mesures de charge et import de 100 000 lignes en recette |
| P1-10 | Décision sur l'entrée de catalogue `makitiplus` : la conserver désactivée, ou la retirer par un lot de contrat versionné |

## P2 : data, UI, qualité

| ID | Élément |
|---|---|
| P2-1 | L09 : historisation, lignage, contrôles qualité planifiés |
| P2-2 | L16 : exports asynchrones |
| P2-3 | Couverture web mesurée (seuil à fixer **sans** baisser ceux existants) |
| P2-4 | L11/L12 : lots 13B–13E, audit WCAG externe |
| P2-5 | Nettoyage, avec accord, des worktrees de branches fusionnées |

## P3 : IA et SaaS, désactivés par défaut

| ID | Élément |
|---|---|
| P3-1 | L10/L5 : catégorisation et suggestions d'audit sans modèle de langage |
| P3-2 | L15 : PSP contre un simulateur, désactivé ; quotas bloquants seulement après le GO DSIG |
