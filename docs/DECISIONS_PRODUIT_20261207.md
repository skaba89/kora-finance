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

## Points qui ne peuvent pas être tranchés par délégation

| Sujet | Pourquoi | Ce qui avance malgré tout |
|---|---|---|
| Règles d'amortissement, cessions, analytique | Validation d'un expert-comptable inscrit requise. | Architecture, propositions d'écritures **désactivées**, dossier de validation préparé. |
| Taux fiscaux, TVA, RTS, CNSS | Sources officielles datées requises ; aucun taux inventé. | Moteur de règles versionné (source, date d'effet, statut) avec règles **non validées inactives**. |
| Grille tarifaire et plafonds par offre | Décision commerciale DSIG. | Quotas en observation (D1), facturation sur devis (D4). |
| Adresse `KORA_SALES_EMAIL` | Adresse réelle de DSIG inconnue. | Notification interne inactive tant qu'elle n'est pas configurée. |
| Contrats Mobile Money / banques | Contrats et accès sandbox opérateurs. | Adaptateurs et simulateurs étiquetés « sandbox ». |
