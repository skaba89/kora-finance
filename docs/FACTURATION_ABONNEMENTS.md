# Facturation des abonnements Kora (C02-A)

DSIG facture les dossiers clients pour leur abonnement Kora Finance. Ce lot
couvre l'émission, la saisie des paiements reçus, les reçus, les impayés et les
indicateurs. **Aucun paiement en ligne** (décision D5) : un paiement est la
saisie d'un règlement déjà reçu.

## Périmètre

| Élément | Règle |
|---|---|
| Tables | `subscription_invoices`, `subscription_payments`, `subscription_billing_counters` (migration 0050). Ce sont des tables plateforme sans `tenant_id` ni RLS, comme `demo_requests`. |
| Accès | Administration plateforme uniquement (`require_platform_admin`, avec MFA selon `KORA_PLATFORM_ADMIN_REQUIRE_MFA`). Le dirigeant du dossier facturé n'y a pas accès. |
| Numérotation | `KF-AAAA-NNNNNN` pour les factures, `RC-AAAA-NNNNNN` pour les reçus. Les numéros se suivent sans trou, par année. Le compteur est incrémenté dans la transaction d'émission, et un rollback libère le numéro. |
| Montants | Entiers GNF (`BIGINT`), transmis en chaînes. TTC = HT + TVA, vérifié par une contrainte. |
| TVA | Le taux est **toujours saisi** (points de base, 0 accepté) : il n'y a pas de taux par défaut. Le régime de TVA de DSIG reste à confirmer. |
| Paiements | Modes : virement, espèces, chèque, Mobile Money. La référence est obligatoire, sauf pour les espèces. Un paiement n'est jamais daté dans le futur ni avant l'émission. Il ne dépasse jamais le reste dû : le trop-perçu est refusé (422). Les paiements sont immuables, sans UPDATE ni DELETE pour le runtime. |
| Idempotence | Chaque saisie porte une clé. La même clé avec les mêmes données renvoie le même paiement (`replayed: true`). La même clé avec d'autres données donne 409. |
| Annulation | Possible seulement sans paiement, avec un motif de 10 à 500 caractères. Le numéro reste consommé et la facture n'est jamais supprimée. Une seconde annulation donne 409. |
| États | `ISSUED`, `PARTIALLY_PAID`, `OVERDUE` (échéance dépassée avec un reste dû), `PAID`, `CANCELLED`. L'état est calculé à une date et n'est pas stocké. |
| Indicateurs | Ils sont calculés à une date `as_of` (voir ci-dessous). |
| PDF | Facture et reçu (A4, DejaVu), sans cache, avec audit `*.exported` et quota d'exports par utilisateur. |
| Audit | `subscription_invoice.issued`, `.cancelled`, `.exported` ; `subscription_payment.recorded`, `.exported`. |

Indicateurs à la date `as_of` :

- **MRR facturé** : somme exacte des montants HT divisés par la durée en mois, sur les factures non annulées qui couvrent `as_of`, arrondie à l'unité inférieure.
- **ARR** : 12 × MRR exact.
- **Clients actifs** : dossiers ayant une facture non annulée qui couvre `as_of`.
- **Encours TTC** : reste dû des factures non annulées.
- **Impayés échus** : montant et nombre de factures échues avec un reste dû.
- **Encaissé du mois** : paiements reçus entre le 1er du mois et `as_of`.

## À valider par DSIG et par un expert-comptable guinéen

- Le régime de TVA de DSIG et le taux à appliquer.
- Les mentions légales obligatoires d'une facture : le PDF l'indique.
- Les identifiants légaux de DSIG (RCCM, NIF), à renseigner dans `KORA_BILLING_ISSUER_IDENTIFIERS`. Tant qu'ils manquent, le PDF le signale.
- La comptabilisation de ces factures dans la comptabilité de DSIG : elle est hors périmètre, et aucune écriture n'est produite.
- Les prix : saisis au cas par cas (D4). La grille D10 n'est pas codée.

## Limites connues

- Le formulaire d'émission ne propose que les 200 premiers dossiers de l'annuaire (tri alphabétique).
- Il n'y a ni relance automatique, ni avoir, ni remboursement : un trop-perçu est refusé.
