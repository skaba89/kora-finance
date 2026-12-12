# Note expert — cessions d'immobilisations (P18)

**Statut** : à valider par un expert-comptable guinéen (inscrit ONECCA / pratique
SYSCOHADA). Aucune règle ci-dessous n'est appliquée automatiquement au grand livre.

## Livré dans cette tranche (sans migration)

1. **Calcul mécanique** à partir du registre et de l'échéancier linéaire existant :
   périodes écoulées (entières), amortissements cumulés, valeur nette comptable
   (VNA), produit de cession, écart produit − VNA.
2. **Proposition d'écritures** (aperçu HTTP + enregistrement d'une trace d'audit
   `asset.disposal_proposed`) — **jamais auto-postée**, aucun brouillon d'écriture
   créé.
3. Comptes SYSCOHADA **suggérés à titre indicatif** uniquement.

## Points à trancher

| Sujet | Proposition actuelle | Question pour l'expert |
|---|---|---|
| Cession courante vs HAO | Choix utilisateur `current` (654/754) ou `hao` (81/82) | Critères de classement pour une PME guinéenne |
| Contrepartie du produit | Suggestions 52/53/57 (trésorerie) ou 414/485 (créance) | Quand 414 vs 485 ; TVA éventuelle sur la cession |
| Sortie de l'actif | Débit 28x (cumul) + débit 654/81 (VNA) / crédit classe 2 (brute) | Imputation exacte des sous-comptes ; traitement des dépréciations 29x (non modélisées) |
| Prorata temporis | Périodes **complètes** seulement (comme l'échéancier V09c) | Faut-il un prorata jour/mois à la date de cession ? |
| Plus/moins-value | Écart affiché, non comptabilisé à part | Traitement fiscal / report dans le résultat |
| Statut « cédée » | Non persisté (pas de colonne / table) | Faut-il verrouiller le registre après cession ? |

## Hors périmètre P18 tranche 1

- Table `asset_disposals` ou colonnes sur `fixed_assets` (numéro réservé **0054** si besoin ultérieur).
- Création de brouillon d'écriture ou validation.
- QR codes, tableau des flux lié à la cession, TVA sur cession.
