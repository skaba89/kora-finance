# KFG — Programme Excellence 99

Jalon commercial : 21 décembre 2026. Cible 99/100 sous réserve de preuves.
Ce programme ne certifie ni la conformité réglementaire ni une supériorité concurrentielle.

## Chantiers

| ID | Périmètre | Critères de recette |
| --- | --- | --- |
| IDENTITY | Connexion, MFA TOTP et QR d'enrôlement | Connexion FR/EN, clair/sombre, QR local, confirmation TOTP, codes de secours, refus du rejeu, absence de secrets dans les logs |
| COCKPIT | Dirigeant, comptable, cabinet | KPI issus des services autorisés, périmètre et date visibles, aucun accès supplémentaire, états vides et erreurs explicites |
| CONTROL | Modules, offres, licences, quotas | Application atomique des profils, dépendances, conflits 409, audit, limites transactionnelles et préservation de l'historique |
| FINANCE | Budgets, analytique, immobilisations | API et UI, montants exacts, séparation des dossiers, tests de clôture et rapprochement avec le grand livre |
| DOCUMENTS | PDF et XLSX | Identité officielle, période et devise, totaux concordants, export autorisé, audit, aucune fuite de données |
| MOBILE | Responsive et réseau intermittent | Largeurs 360/390/768/1024/1440/1920, clavier et tactile, état de synchronisation visible, reprise sans doublon |

## Différenciation à valider auprès des prospects

- SYSCOHADA révisé, GNF et adaptation progressive aux marchés OHADA.
- Parcours caisse, banque et mobile money sans prétendre à des intégrations directes non livrées.
- Brouillons hors connexion, synchronisation idempotente et récupération explicite.
- Configuration des fonctionnalités par dossier sans suppression des données.
- Pilotage financier et dossier de financement avec validation humaine.

## Règles d'industrialisation

Les modules non qualifiés restent indisponibles. Les contrats OpenAPI et TypeScript
sont vérifiés par le générateur officiel. Une seule chaîne de migration Alembic.
Aucun contournement RBAC/RLS, MFA ou des règles comptables. Aucune fusion avec CI
en échec, aucune mise en production sans décision explicite.

## Indicateurs cibles à mesurer

- 100 % des contrôles obligatoires réussis sur le candidat.
- Zéro incident bloquant, fuite inter-dossier ou double écriture dans les scénarios qualifiés.
- WCAG 2.2 AA comme objectif, audit clavier et automatisé sur les parcours critiques.
- LCP <= 2,5 s, INP <= 200 ms, CLS <= 0,1 en conditions représentatives à documenter.
- Restauration réelle isolée et RPO/RTO mesurés ; aucune valeur revendiquée sans preuve.
- Comparaison concurrentielle par parcours, date, offre et marché ; résultats non présumés.

## Jalons

6–11 décembre : prioriser fonctionnalités utilisables de bout en bout.
12–16 décembre : recette, corrections, gel proposé le 16.
17–20 décembre : déploiement DEMO isolé et répétitions selon DEMO_20261221_QUALIFICATION.md.
21 décembre : présentation conditionnée au GO démonstration.

Les fonctionnalités inachevées restent dans la roadmap, pas dans les promesses commerciales.
Le score documentaire précédent n'est pas augmenté sans audit consolidé.
