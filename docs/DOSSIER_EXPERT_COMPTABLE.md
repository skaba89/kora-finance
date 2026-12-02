# Dossier de revue — expert-comptable guinéen

Date de préparation : 2026-12-02 · Destinataire : expert-comptable inscrit à
l'ONECCA Guinée · Objet : valider, corriger ou refuser chaque règle comptable et
fiscale de Kora Finance avant l'ouverture à des clients réels (KF-15, KF-16).

Ce dossier **ne remplace pas** `docs/ARBITRAGE_COMPTABLE.md`, qui justifie les
choix de méthode : il les présente sous forme de grille à décider, point par
point. Aucune règle n'est présentée comme validée tant que la colonne
« Décision » n'est pas remplie et le procès-verbal (§ 4) signé.

## 1. Comment examiner Kora

1. **Démonstration** : dossier fictif « Djouma Distribution SARL » (Conakry,
   GNF, exercice 2026, 74 écritures validées, trois comptes financiers), créé par
   `make seed` (voir `docs/DEMO.md`). Compte conseillé pour la revue :
   `comptable@demo.kora.gn` (rôle comptable) ; `directeur@demo.kora.gn` pour la
   clôture.
2. **Écrans à parcourir** : plan comptable, saisie libre et saisie guidée,
   balance, grand livre, lettrage, bilan, compte de résultat, tableau des flux,
   factures et avoirs (PDF), tableau de bord, clôture puis réouverture.
3. **Référentiels lisibles sans l'application** (CSV séparés par `;`, dans
   `apps/api/src/kora/accounting/data/`) :

| Fichier | Contenu |
|---|---|
| `syscohada_revise_2017.csv` | Plan de comptes préchargé dans chaque dossier |
| `etats_syscohada_2017.csv` | Postes et formules du bilan et du compte de résultat |
| `etats_affectations_2017.csv` | Affectation des comptes aux postes (préfixe le plus long, sens du solde, colonne `note`) |
| `tft_syscohada_2017.csv`, `tft_affectations_2017.csv` | Lignes du tableau des flux et classement des contreparties |
| `saisie_guidee_v1.csv` | Natures de recettes et dépenses de la saisie guidée → compte |

Une correction d'un référentiel ne demande pas de modifier le code de calcul :
le fichier est versionné et chaque changement est testé.

## 2. Grille de revue

Décision : **V** validé · **C** à corriger (préciser) · **R** refusé · **NA** sans objet.

### A. Plan comptable et journaux

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| A1 | Nomenclature SYSCOHADA révisé 2017 préchargée (`syscohada_revise_2017.csv`) | La nomenclature est-elle complète et à jour pour une PME guinéenne ? Comptes manquants ou obsolètes ? | |
| A2 | Journaux par défaut : AC (achats), VT (ventes), BQ (banque), CA (caisse), MM (Mobile Money), OD (opérations diverses), AN (à-nouveaux) | Liste et codes adaptés à la pratique guinéenne ? | |
| A3 | Imputation **refusée** sur un compte qui a des sous-comptes (compte de regroupement) | Règle acceptée ? | |
| A4 | Comptes lettrables = **classe 4** uniquement | Faut-il en ajouter (ex. 47x, 58x) ou en retirer ? | |

### B. Écritures et saisie guidée

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| B1 | Brouillon libre → validation = numérotation sans trou par journal et exercice, écriture **immuable** ; correction uniquement par contre-passation | Conforme aux exigences de tenue (AUDCIF) ? | |
| B2 | Saisie guidée : 7 opérations (vente encaissée, facture client, règlement client, dépense payée, facture fournisseur, règlement fournisseur, virement interne) ; l'écriture est construite par le serveur | Les schémas d'écriture produits sont-ils corrects ? (voir l'aperçu dans l'application) | |
| B3 | Correspondances nature → compte (`saisie_guidee_v1.csv`) : ventes 701/702/705/706/707, achats 601/602/604/605, 618, 622, 624, 625, 627, 628, 631, 632, 638, 641 | Chaque compte est-il le bon ? Points signalés dans le fichier : fournitures **604 ou 605** selon le suivi en stock ; impôts **641 ou 645** ; assurance **sans TVA** | |
| B4 | TVA de la saisie guidée : montant saisi **TTC**, HT arrondi à l'unité la plus proche, TVA = complément ; comptes **4431** (TVA facturée) et **4452** (TVA récupérable) | Méthode de calcul et comptes corrects ? | |
| B5 | Journal choisi : VT/AC pour les factures ; BQ, MM ou CA selon le compte de trésorerie | Correct ? | |
| B6 | Virement interne enregistré **sans compte de virements internes 585** (débit d'un compte de trésorerie, crédit de l'autre) | Faut-il passer par 585 ? | |

### C. Lettrage, clôture et réouverture

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| C1 | Lettrage automatique **uniquement** quand la référence de pièce est identique ; sinon lettrage manuel | Acceptable ? | |
| C2 | À-nouveaux datés du **1er jour** de l'exercice suivant, générés pour les soldes des classes 1 à 5 | Correct ? | |
| C3 | Résultat de l'exercice reporté en **131** (bénéfice) ou **139** (perte), **sans affectation** automatique | Correct ? L'affectation doit-elle être proposée ? | |
| C4 | Réouverture d'un exercice clôturé : **contre-passation** des à-nouveaux (jamais de suppression) ; réservée au dirigeant et à l'administrateur de cabinet | Admissible ? Conditions à ajouter ? | |
| C5 | Exercice de 12 mois au plus, sans chevauchement ; année civile proposée par défaut | Correct ? Cas du premier exercice (plus long) à prévoir ? | |

### D. États financiers (bilan et compte de résultat)

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| D1 | États calculés sur écritures **validées** uniquement ; à-nouveaux toujours dans l'ouverture | Correct ? | |
| D2 | **Affectation de chaque compte aux postes** (`etats_affectations_2017.csv`, colonne `note`) | Revue ligne à ligne demandée — c'est le point le plus important | |
| D3 | Comptes **13** non affectés présentés en **CJ** (résultat) | Correct ? | |
| D4 | Présentation : balance à 6 colonnes, bilan et compte de résultat du système normal | Le système minimal de trésorerie (SMT) doit-il être proposé aux très petites entreprises ? | |
| D5 | Notes annexes : non livrées à ce jour (plan de livraison dans `ARBITRAGE_COMPTABLE.md` § 2) | Quelles notes sont indispensables pour une première offre ? | |

### E. Tableau des flux de trésorerie (méthode directe)

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| E1 | Méthode **directe** ; trésorerie = toute la classe 5 ; flux classés par contrepartie (`tft_affectations_2017.csv`) | Méthode acceptée ? La méthode indirecte est-elle exigée ? | |
| E2 | **Charges financières payées (67x, 631) en flux opérationnels** | Classement à confirmer (signalé dans le mémoire) | |
| E3 | Emprunts : encaissements et remboursements **présentés séparément** | Correct ? | |
| E4 | Écarts de conversion (478/479) en « autres » | Acceptable tant que le multi-devises n'existe pas ? | |

### F. Fiscalité

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| F1 | Aucun taux codé en dur : taux de TVA et taxes **paramétrables par dossier, datés**, marqués « à vérifier auprès de la DGI » ; la démonstration utilise TVA 18 % | Taux en vigueur et dates d'effet à confirmer ; autres taxes à prévoir ? | |
| F2 | Kora **ne calcule pas** l'impôt sur les résultats ni le minimum forfaitaire : il enregistre les écritures constatées (comptes 891/895) | Position acceptable pour une première offre ? | |
| F3 | Format de déclaration de TVA : **non produit** | Quels états préparatoires sont attendus par la DGI ? | |

### G. Factures, avoirs et ventes

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| G1 | Mentions figées à l'émission : raison sociale, adresse, RCCM et NIF de l'émetteur ; NIU/NCC et RCCM du client ; HT/TVA/TTC en GNF ; référence de l'exercice. Une facture ou un avoir **refuse d'être émis** sans ces mentions | Liste des mentions obligatoires complète ? (montant en lettres, conditions de paiement, pénalités…) | |
| G2 | Numérotation **sans trou** des factures et avoirs (ex. `FAC-2026-00001`) ; devis numérotés à l'envoi | Conforme ? | |
| G3 | Ligne **exonérée** : motif obligatoire, affiché sur le PDF | Libellé de motif exigé (article du CGI) ? | |
| G4 | Comptabilisation des ventes et achats, acomptes, avances, trop-perçus et remboursements | Schémas d'écriture corrects ? (à examiner sur la démonstration) | |

### H. Tableau de bord

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| H1 | Trésorerie = comptes **52, 53, 55, 57** ; chiffre d'affaires = **70** ; charges = **classe 6** ; résultat provisoire = **classes 6 à 8** (avant inventaire) ; clients = **41**, fournisseurs = **40** | Regroupements pertinents pour un dirigeant ? | |

### I. Pièces justificatives et conservation

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| I1 | Pièce d'une écriture validée **non retirable**, jamais modifiée, stockée chiffrée | Conforme ? | |
| I2 | Durée de conservation affichée : 10 ans **sous réserve** du texte applicable | Durée légale exacte et texte de référence ? | |
| I3 | Ajout d'une pièce à une écriture d'un exercice **clôturé** : autorisé aujourd'hui | Faut-il l'interdire ? | |

### J. Trésorerie, Mobile Money et imports

| # | Règle appliquée par Kora | Question à l'expert | Décision / commentaire |
|---|---|---|---|
| J1 | Import de relevés bancaires (OFX/CSV) et Mobile Money étiqueté ; rapprochement assisté, **confirmation humaine** obligatoire | Traitement comptable des frais Mobile Money (631) correct ? | |
| J2 | Import **FEC** (format français) proposé aux cabinets | Pertinent pour les cabinets guinéens ? Autre format d'échange à prévoir ? | |

## 3. Questions générales

1. Kora peut-il être présenté comme **conforme au SYSCOHADA révisé** une fois
   les corrections de cette grille faites, et sous quelle formulation exacte ?
2. Quelles réserves doivent figurer dans les conditions générales (« outil
   d'aide à la tenue, ne remplace pas l'expert-comptable », etc.) ?
3. L'expert accepte-t-il d'être cité comme référent de validation, ou de
   participer au pilote avec un ou deux cabinets ?

## 4. Procès-verbal de validation (modèle)

> Je soussigné(e) ……………………………, expert-comptable inscrit(e) à l'ONECCA Guinée
> sous le n° ……………, déclare avoir examiné les règles comptables et fiscales de
> Kora Finance listées dans le présent dossier (version du ……………, commit
> ……………).
>
> - Points validés : ……………
> - Points à corriger avant mise en service : ……………
> - Points refusés : ……………
> - Réserves : ……………
>
> Fait à ……………, le ……………   Signature et cachet :

Après signature : reporter chaque décision dans la grille, ouvrir une PR par
correction de référentiel (diff visible, tests verts), puis mettre à jour
`CLAUDE.md` (section « À valider par un expert-comptable guinéen ») et
`worklog.md`.
