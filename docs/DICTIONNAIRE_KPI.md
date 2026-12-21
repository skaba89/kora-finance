# Dictionnaire des indicateurs (KPI)

Référence unique des indicateurs affichés par Kora : définition, formule, source dans le
code, route d'API, permission et écran. Règles communes :

- calculs sur les **écritures validées** seulement (les brouillons ne sont que comptés),
  sauf mention contraire ;
- montants en **entiers** (unités mineures de la devise du dossier), transmis en chaînes
  (`Money`) ; taux en **points de base** (10 000 = 100 %) ; durées en jours entiers ;
- aucun regroupement de comptes n'est codé dans l'interface : il vient du code serveur
  cité, ou du référentiel des états (`accounting/data/etats_*.csv`) ;
- colonne « Validation » : **EC** = regroupement ou règle à valider par un
  expert-comptable guinéen ; **Pilotage** = signal de gestion, pas une règle comptable.

Ce dictionnaire est **vérifié par la CI** (`apps/api/tests/test_dictionnaire_kpi.py`) :
- chaque fichier source cité existe ;
- chaque route citée existe dans l'API ;
- une permission citée sur la même ligne qu'une route est bien exigée par cette route ;
- le catalogue des questions IA est exactement l'énumération `Metric`.

Le catalogue des tables est dans [`CATALOGUE_DONNEES.md`](CATALOGUE_DONNEES.md) ; le
lignage des contrôles d'intégrité dans
[`09_RAPPORT_DATA_QUALITY_LINEAGE.md`](audits/final99/cap90-phase2/09_RAPPORT_DATA_QUALITY_LINEAGE.md).

## Tableau de bord du dossier

Source : `apps/api/src/kora/accounting/dashboard.py` — route `GET /companies/{id}/dashboard`,
permission `entries:read`, écran `/dossiers/{id}`.

| Indicateur | Définition et formule | Validation |
|---|---|---|
| Trésorerie disponible | Solde des comptes 52 (banques), 53 (établissements financiers), 55 (monnaie électronique / Mobile Money) et 57 (caisse) | EC |
| Chiffre d'affaires | Comptes 70, crédit − débit, sur la période | EC |
| Charges / produits | Classe 6 débit − crédit ; classe 7 crédit − débit | EC |
| Résultat provisoire | Crédit − débit des classes 6, 7 et 8, avant écritures d'inventaire (amortissements, provisions, stocks) | EC |
| Clients à encaisser | Solde débiteur net des comptes 41 | EC |
| Fournisseurs à payer | Solde créditeur net des comptes 40 | EC |
| Brouillons | Nombre d'écritures non validées (non comptées dans les montants) | — |

## Pilotage (cockpit DAF)

Source de l'assemblage : `apps/web/src/lib/steering.ts` (présentation, aucun calcul
financier hors comparaisons BigInt) ; écran `/dossiers/{id}`, panneau « Pilotage ». Un
indicateur dont la lecture échoue ou n'est pas autorisée est masqué, jamais estimé.

| Indicateur | Définition et formule | Source et route | Permission | Validation |
|---|---|---|---|---|
| Budgets conformes | Rythme de chaque budget de charges : dépassé (réalisé > budget annuel), en avance (réalisé > budget au prorata linéaire en jours), conforme | `accounting/budget_pacing.py`, `GET /budget-actuals` (+ `/monthly`) | `entries:read` | Pilotage (prorata sans saisonnalité) |
| Budgets sous le seuil d'engagement | Engagé HT des bons de commande approuvés + réalisé, comparé au budget ; alerte au seuil (80 % par défaut) | `purchases/budgets.py`, `GET /purchase-budget-commitments` | `purchases:read` | EC |
| Recouvrement (DSO) | `encours × N ÷ facturé(N)`, borné à N (90 jours par défaut), arrondi au plus proche ; encours = balance âgée clients (TTC − affectations − avoirs) ; part échue en points de base | `sales/collections.py`, `GET /receivables/kpis` | `sales:read` | Pilotage |
| Dettes fournisseurs (DPO) | Même formule que le DSO sur les achats : `encours × N ÷ acheté(N)`, borné à N ; part échue | `purchases/kpis.py`, `GET /payables/kpis` | `purchases:read` | Pilotage (sans qualification des délais légaux) |
| Marge commerciale | Poste SYSCOHADA **XA = TA − RA − RB** (ventes de marchandises − achats de marchandises − variation de stocks) ; part des ventes de marchandises au pour mille tronqué | `accounting/statements.py`, `GET /financial-statements/indicators` | `entries:read` | EC (affectations des comptes aux postes) |
| Besoin en fonds de roulement | **BK − DP** : total actif circulant − total passif circulant du bilan ; négatif = ressource en fonds de roulement | idem | `entries:read` | EC |
| Lignes ventilées | Lignes de charges et produits ventilées / total, exercice courant | `GET /analytics/lines` | `entries:read` | — |
| Immobilisations | Nombre et base amortissable (coût − valeur résiduelle) par devise | `GET /fixed-assets/summary` | `entries:read` | EC |

## Recouvrement et dettes (écrans Ventes et Achats)

| Indicateur | Définition et formule | Source |
|---|---|---|
| Balance âgée clients | Soldes restants dus par tranche de retard au jour demandé | `sales/collections.py`, `GET /receivables/aging` |
| Taux de recouvrement | Encaissements nets des remboursements ÷ facturé sur la fenêtre, en points de base | `GET /receivables/kpis` |
| Top débiteurs | Cinq tiers au plus fort solde restant dû, avec leur retard maximum | `GET /receivables/kpis` |
| Échéancier fournisseurs | Soldes fournisseurs par échéance | `GET /payables/aging` |

## États financiers et trésorerie

| Indicateur | Définition | Source | Validation |
|---|---|---|---|
| Postes du bilan et du compte de résultat | Comptes affectés aux postes par préfixe le plus long et sens du solde ; totaux par formules ; comptes non affectés signalés | `accounting/statements.py` + `etats_syscohada_2017.csv`, `etats_affectations_2017.csv` | EC |
| Chiffre d'affaires (XB), valeur ajoutée (XC)… | Formules du référentiel (`XB = TA + TB + TC + TD`…) | idem | EC |
| Tableau des flux de trésorerie | Méthode directe : flux réels de la classe 5 classés par contrepartie ; contrôle de cohérence avec le solde réel | `accounting/cashflows.py`, `GET /cash-flow-statement` | EC |
| Prévisionnel 30/60/90 jours | Trésorerie projetée à partir des échéances clients et fournisseurs | `GET /cashflow/forecast` (`treasury:read`) | Pilotage |

## Qualité des données

| Indicateur | Définition | Source |
|---|---|---|
| Contrôles d'intégrité | Six contrôles (écritures équilibrées, montants des lignes, dates dans l'exercice, numérotation sans trou, balance équilibrée, lettrage équilibré), avec échantillons et lignage ; historique en ajout seul | `accounting/integrity.py`, `GET /integrity`, `GET`/`POST /integrity/runs` |
| Revue automatique du dossier | Sept contrôles déterministes en lecture seule (constats codés, gravité) | `accounting/review.py`, `GET /review` |

## Questions en langage naturel (assistant IA)

L'IA choisit un indicateur dans ce catalogue fermé sans voir aucun montant ; Kora
calcule la réponse sur les écritures validées (`ai/questions.py`, `Metric`).

| Code | Définition |
|---|---|
| `TRESORERIE` | Trésorerie disponible à une date (comptes 52, 53, 55, 57) |
| `CHIFFRE_AFFAIRES` | Chiffre d'affaires d'une période (comptes 70) |
| `PRODUITS` / `CHARGES` | Classe 7 / classe 6 sur une période |
| `RESULTAT` | Résultat provisoire d'une période (classes 6 à 8) |
| `CREANCES_CLIENTS` / `DETTES_FOURNISSEURS` | Soldes nets des comptes 41 / 40 à une date |
| `SOLDE_COMPTE` / `MOUVEMENTS_COMPTE` | Solde à une date / mouvements d'une période d'un préfixe de compte |
