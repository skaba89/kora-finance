# Décisions produit — 7 décembre 2026

Arbitrages pris par délégation du responsable produit (« mets-toi à ma place »), afin
de débloquer les chantiers sans engager DSIG au-delà de ce qui est réversible. Chaque
décision est **révocable** ; celles qui exigent une compétence ou une source externe
restent ouvertes et sont listées à part.

## Décisions prises

| # | Sujet | Décision | Raison | Révision |
|---|---|---|---|---|
| D1 | Quotas commerciaux (C01) | Mode **observation** par défaut : dépassements journalisés et visibles par l'administration, aucun refus. Mode « refus » activable par offre, seulement après publication des plafonds approuvés. | Aucun client bloqué sur des plafonds non validés ; mesure réelle de la consommation avant de fixer les offres. | Paramètre `KORA_COMMERCIAL_QUOTA_MODE`. |
| D2 | Licence expirée ou suspendue | La licence **ne coupe ni les modules ni les données**. Elle déclenche des alertes (administration DSIG, puis bandeau client). Un passage en lecture seule après délai de grâce reste une décision commerciale future. | Les données comptables appartiennent au client ; pas de restriction commerciale non approuvée. | À revoir avec la grille tarifaire. |
| D3 | Module catalogue `BUDGETS` | Réservé aux **budgets avancés par centre analytique** (C05), dépendant de l'analytique. Le suivi budgétaire par compte reste une fonction de la comptabilité, sans module. | Évite de désactiver une fonction déjà utilisée ; aligne le catalogue sur la feuille de route. | — |
| D4 | Tarifs publics | **« Sur devis »** sur l'accueil. La facturation SaaS (C02) accepte un montant fixé par client par l'administration (devis), sans prix public. | Aucun prix non approuvé publié. | Grille DSIG. |
| D5 | Encaissement des abonnements | **Paiements manuels encadrés** en premier : virement, espèces, chèque, Mobile Money saisi avec sa référence ; reçus et impayés suivis. Aucun prélèvement ni paiement en ligne réel. | Pas de contrat prestataire ; zéro risque financier. | Contrats Mobile Money/banques. |
| D6 | Conservation des demandes de démonstration | **12 mois** sans suite commerciale, puis anonymisation ; paramétrable. | Minimisation des données personnelles. À confirmer par un conseil juridique. | Avis juridique. |
| D7 | Gel des fonctionnalités | **16 décembre** ; 17–20 décembre : qualification, corrections, répétitions ; présentation le 21. | Ne pas exposer la démonstration à une intégration tardive. | — |
| D8 | Fusions | Les PR ne sont fusionnées qu'avec le **GO explicite du responsable produit**, et seulement si la CI est entièrement verte sur leur SHA exact. **Aucun déploiement en production** sans accord explicite séparé. | La délégation d'arbitrage ne vaut pas autorisation permanente de fusion. | — |
| D9 | Démonstration | Entreprise fictive guinéenne « Djouma Distribution SARL », environnement DEMO isolé ; modules non qualifiés présentés comme feuille de route. | Pas de fausse promesse. | — |

## D10 — Grille tarifaire proposée (à publier sur GO explicite)

Prix mensuels hors taxes en francs guinéens, paramétrables dans les versions d'offre.
Paiement annuel : 10 mois facturés pour 12. Essai gratuit de 30 jours sur Essentiel et
PME Pro. Aucune comparaison chiffrée avec un concurrent n'est publiée.

| Offre | Prix mensuel HT | Dossiers | Collaborateurs | Contenu |
|---|---:|---:|---:|---|
| Essentiel | 350 000 GNF | 1 | 3 | Comptabilité SYSCOHADA, ventes, achats, trésorerie, états financiers |
| PME Pro | 850 000 GNF | 1 | 10 | Essentiel + budgets mensuels, prévisions, exports avancés, Pilotage |
| Entreprise | 2 000 000 GNF | 3 | 30 | PME Pro + immobilisations et analytique (sur activation qualifiée), support prioritaire |
| Cabinet comptable | 1 500 000 GNF (10 dossiers) + 120 000 GNF par dossier supplémentaire | 10+ | 15 | Portefeuille multi-dossiers, collaboration client |
| Institution / sur mesure | Sur devis | — | — | Intégrations DSIG, volumes, accompagnement |

Logique : ticket d'entrée accessible à une petite entreprise, écart Essentiel → PME Pro
justifié par le pilotage, offre cabinet au dossier pour faire des cabinets un canal de
distribution. Les plafonds alimentent les quotas en mode observation (D1) ; aucun refus
avant décision. **Publication sur l'accueil : uniquement après GO explicite** (une page
publique indexée est difficile à retirer).

## D11 — Rôle de validation comptable et fiscale

L'analyse technique des règles (SYSCOHADA, CGI, CNSS) est réalisée avec citation des
sources officielles. Elle **ne remplace pas** la signature d'un expert-comptable inscrit à
l'Ordre : les règles sont marquées « source officielle » ou « source secondaire » dans le
moteur, jamais « certifiées ». Les calculs de paie fondés sur une source secondaire
(CNSS) restent en mode simulation tant que la CNSS n'a pas confirmé les taux.

## D12 — Adresse commerciale

`KORA_SALES_EMAIL` = `infos@koro-finance.com`, **confirmée** par le responsable produit le
7 décembre 2026. Le domaine `koro-finance.com` résulte d'une erreur de frappe à
l'enregistrement (le produit s'appelle Kora) ; il est utilisé **provisoirement**. À
prévoir : enregistrer `kora-finance.com`, puis basculer l'adresse et rediriger l'ancien
domaine. L'adresse sera posée dans la configuration de production au prochain
déploiement autorisé.

## Points qui ne peuvent pas être tranchés par délégation

| Sujet | Pourquoi | Ce qui avance malgré tout |
|---|---|---|
| Règles d'amortissement, cessions, analytique | Validation d'un expert-comptable inscrit requise. | Architecture, propositions d'écritures **désactivées**, dossier de validation préparé. |
| Taux fiscaux, TVA, RTS, CNSS | Sources officielles datées requises ; aucun taux inventé. | Moteur de règles versionné (source, date d'effet, statut) avec règles **non validées inactives**. |
| Publication de la grille (D10) | Engagement public. | Grille paramétrée, publication sur GO. |
| Contrats Mobile Money / banques | Contrats et accès sandbox opérateurs. | Adaptateurs et simulateurs étiquetés « sandbox ». |
