# 02 — Cartographie fonctionnelle (au `c1beea3`)

Les statuts suivent la légende du programme FINAL99 :

- **Complète** : codée, testée en CI et en E2E.
- **Partielle** : une partie du périmètre manque.
- **Simulée** : calcul indicatif, sans valeur réglementaire.
- **Manquante** : absente du code.
- **Non vérifiée** : présente, mais sans preuve d'usage réel.

| Domaine | Fonctionnalité | Statut | Preuve |
|---|---|---|---|
| Comptabilité | Plan SYSCOHADA, journaux, saisie libre et guidée, validation numérotée immuable | Complète | `accounting/entries.py`, déclencheurs PostgreSQL ; tests API et E2E |
| Comptabilité | Balance, grand livre, lettrage, clôture/réouverture, bilan, CR, TFT | Complète, **à valider par un expert-comptable guinéen** | `reports.py`, `statements.py`, `closing.py` |
| Comptabilité | Pièces justificatives chiffrées | Complète | `attachments/` |
| Comptabilité | Saisie hors connexion (2g3a) | Complète | `lib/offline`, `e2e/hors-connexion.spec.ts` |
| Comptabilité | Photos de pièces hors connexion (2g3b) | **Manquante** | `docs/PLAN.md` |
| Import | CSV/FEC/XLSX, précontrôle, staging chiffré, brouillons, annulation | Complète | `import_*.py` |
| Import | Tâches de fond et validation en masse (L2) | Complète (fusionnée le 15 décembre) | #493, migration 0059 |
| Import | Durée mesurée sur 100 000 lignes | **Non vérifiée** | — |
| Ventes | Devis, factures, avoirs sans trou, PDF, règlements, relances, acomptes, balance âgée, DSO | Complète | `sales/` |
| Ventes | Imputation multi-comptes, WhatsApp | Manquante | `CLAUDE.md` phase 4 |
| Achats | Factures fournisseurs, décaissements, échéancier, comptabilisation | Complète | `purchases/` |
| Achats | Bons de commande, circuit de validation | **Manquante** | aucun modèle `PurchaseOrder` |
| Budgets | Création, versions/révisions, phasage, réalisé, écarts, rythme, exports | Complète | `budget_*.py` |
| Budgets | Engagements, alertes, workflow d'approbation | **Manquante** | aucun code `approval/commitment` |
| Trésorerie | Comptes, relevés OFX/CSV, Mobile Money, rapprochement assisté, prévision 30/60/90 | Complète | `treasury/`, `cashflow/` |
| Immobilisations | Acquisition, plan d'amortissement, cessions, exports | Partielle : cessions pas en statut final | `asset_*.py`, `NOTE_EXPERT_CESSIONS_IMMOBILISATIONS.md` |
| Analytique | Centres, axes multiples, répartitions, marge par axe, exports | Complète | `analytic_*.py` (#443) |
| Analytique | Rapports croisés | Partielle | `AUDIT_MATURITE_20261214.md` |
| Pilotage | Tableau de bord sur écritures validées, graphiques interactifs | Complète | `dashboard.py`, #483 |
| Pilotage | Cockpit consolidé avec budget et alertes | Partielle | Indicateurs budget et alertes absents du tableau de bord |
| Financement | Dossier figé, liens expirables et révocables (API) | Complète (#491) | migration 0058 |
| Financement | Écrans et page publique `/partage` | Complète en PR (#492) | non fusionnée |
| Fiscalité, paie | Préparation de déclarations, calcul de paie | **Simulée** | `fiscal/`, `payroll/` ; aucune émission officielle |
| IA | Lecture assistée des pièces via la passerelle DSIG | Complète, **désactivée par défaut** | `ai/`, `RECETTE_GATEWAY_LECTURE_PIECES.md` |
| IA | Catégorisation, audit, questions en langage naturel | Manquante | |
| SaaS | Organisations, cabinets, offres versionnées, licences, suspension, renouvellement | Complète | M6b/M6c |
| SaaS | Quotas | En **observation**, non bloquants (décision DSIG) | `M6_QUOTAS_CADRAGE.md` |
| SaaS | Paiement en ligne (PSP), webhooks, facturation automatique | **Manquante** | facturation manuelle C02 |
| Exports | PDF/Excel synchrones, tracés dans l'audit, quotas | Complète | `exports/` |
| Exports | Exports asynchrones | Manquante | |
| Sécurité | Authentification, 2FA, RBAC, RLS forcée, audit chaîné, chiffrement des objets | Complète | `07_RAPPORT_SECURITE.md` |

## Dépendances entre chantiers

```
L14 (isolation) ─┬─> L01 ─┬─> L02 ─┐
                 │        ├─> L03 ─┼─> L05 ─> L08 cockpit ─> L20
                 │        ├─> L04 budgets (engagements dépendent de L03 commandes)
                 │        ├─> L06, L07 ─> L08
                 │        └─> L09 data (dépend des imports L2) ─> L16 exports asynchrones
L17 sécurité ───> tout ; L19 infra/PRA ───> GO production ; L10 IA ─> après L09 et L17
L15 abonnements ─> L20 commercialisation ; L11/L12 UI ─> L20
```
