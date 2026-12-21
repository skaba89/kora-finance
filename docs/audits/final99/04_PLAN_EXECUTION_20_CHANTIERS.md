# 04 — Plan d'exécution des 20 chantiers

## Règles de calendrier

| Date | Règle |
|---|---|
| Jusqu'au 16 déc. | Avant le gel |
| 16 → 21 déc. | Correctifs de recette et documentation seulement ; la démo qualifiée n'est pas modifiée |
| À partir du 22 déc. | Fusion des lots fonctionnels |

Une branche, un worktree et une PR par lot.

## Statut et prochaine action par chantier

| Chantier | Statut au 15 déc. | Prochaine action | Priorité | Fenêtre |
|---|---|---|---|---|
| L01 Comptabilité générale | Complète, conformité non signée | Transmettre `DOSSIER_EXPERT_COMPTABLE.md` à l'expert ; 2g3b photos hors connexion | P0 / P1 | 2g3b après le 21 |
| L02 Ventes | Complète | Contrat `Money` en chaîne (R-13-4) ; imputation multi-comptes | P1 | après le 21 |
| L03 Achats | Partielle (pas de bons de commande) | Bons de commande et validation, rattachés aux factures fournisseurs | P1 | après le 21 |
| L04 Budgets | Partielle | Engagements (à partir de L03), alertes de dépassement, workflow d'approbation | P1 | après L03 |
| L05 Trésorerie | Complète | Plan de trésorerie mensuel éditable | P2 | après le 21 |
| L06 Immobilisations | Partielle | Cessions en statut final après la note de l'expert | P1 | après la revue de l'expert |
| L07 Analytique | Complète, rapports croisés partiels | Rapports croisés axe × axe | P2 | après le 21 |
| L08 Cockpit | Partielle | Ajouter budget, écarts et alertes au tableau de bord (données réelles uniquement) | P1 | après L04 |
| L09 Data | Partielle | Historisation des agrégats, lignage des imports, contrôles qualité planifiés (worker existant) | P2 | après le 21 |
| L10 IA DSIG | Lecture de pièces livrée, désactivée | L5 : catégorisation et suggestions d'audit **sans modèle de langage**, puis qualification | P3 | après le 21 |
| L11 Design system | Lots Premium en cours | Lots 13B–13E | P2 | après le 21 |
| L12 Responsive/a11y | Recette WCAG interne | Audit externe ; captures sur 4 formats | P2 | après le 21 |
| L13 Connectivité limitée | Saisie hors connexion livrée | 2g3b : photos chiffrées dans IndexedDB, envoyées à la synchronisation, jamais validées hors connexion | P1 | branche en préparation |
| L14 Multi-tenant | Complète (tests automatiques) | Maintenir ; test d'intrusion externe | P0 | continu |
| L15 Abonnements | Licences complètes, quotas en observation | PSP codé mais désactivé, contre un simulateur ; quotas bloquants **seulement** après le GO DSIG | P2 | après le 21 |
| L16 Exports | Synchrones, tracés, quotas | Exports asynchrones par le worker (modèle des tâches L2) | P2 | après le 21 |
| L17 Sécurité | Bonne (voir 07) | CSP sans `unsafe-inline` ; pentest externe | P1 | après le 21 |
| L18 Performance | Référence locale | k6 sur une pile de recette ; import de 100 000 lignes mesuré | P1 | recette |
| L19 Infra OVH | Partielle | PRA réel sur une pile **jetable** isolée ; test d'alerte ; hôte dédié | P0 | autorisation requise |
| L20 Commercialisation | Démo qualifiée | Tarifs (D10), onboarding, guide administrateur, procédure de support | P1 | décisions DSIG |

## Ordre d'intégration

1. #492 (L1b) : CI verte, puis fusion après le 21 décembre ou sur décision du responsable.
2. L13/2g3b. Ce lot touche le front hors connexion et les pièces ; il ne dépend d'aucune migration.
3. L03, puis L04 et L08. Les migrations sont **séquentielles** : 0060, puis 0061, avec un seul
   intégrateur.
4. L09 et L16, réutilisant le modèle de tâches de L2.
5. L10/L5, L15 (désactivés par défaut).

L19 et L20 ne relèvent pas du code. Ils attendent une autorisation, une dépense ou une
décision DSIG.
