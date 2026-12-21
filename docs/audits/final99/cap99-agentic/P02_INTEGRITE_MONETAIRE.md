# P02 — Intégrité monétaire : relevé du 21-12 et plan de résorption

Base : `main` à `a0ddcec` (CI 9/9 verte).

## Règles du dépôt

- Montants en entiers, en unités mineures, avec la devise sur chaque ligne (`BIGINT` en base).
- Dans l'API, les montants circulent en **chaînes de chiffres** (`Money`, `SignedMoney`), décision du 2026-10-24.
  La raison : JavaScript arrondit sans prévenir au-delà de 2^53 − 1.

## Constat

| Contrôle | Résultat |
|---|---|
| `float` sur un montant, côté API (`src/kora`) | aucun (les seuls `float` sont des délais, des scores OCR et des dimensions de PDF) |
| Montant en `number` (flottant) dans le contrat OpenAPI | aucun |
| Montants en chaîne dans le contrat | plus de 100 champs |
| **Montants en entier JSON dans le contrat** | **58 champs** : ventes, achats, règlements, remboursements, affectations, échéanciers, balance âgée, indicateurs de recouvrement, seuils de trésorerie |
| Côté web, saisie vers ces champs | protégée : `integerAmountInput` / `safeIntegerAmount` refusent les nombres au-delà de 2^53 − 1, ainsi que les exposants, signes et décimales |
| Côté web, réponses de ces champs | **non protégées** : `JSON.parse` arrondit en silence un montant supérieur à 2^53 − 1 avant que `formatMoney` ne le reçoive |

**Exposition.** Le seuil de 2^53 − 1 unités mineures représente environ 9 × 10^15 GNF.
Il est hors de portée d'une PME, mais la règle du projet n'admet aucune exception.
Le défaut est donc qualifié de **dette de contrat**, pas d'incident.

## Garde-fou livré (P02a)

Le test `apps/api/tests/test_p02_montants_contrat.py` lit le contrat généré par l'application et vérifie :

- qu'aucun nouveau champ de montant n'est un entier JSON ;
- que la liste héritée ne fait que décroître : un champ migré doit en être retiré ;
- qu'aucun montant n'est un flottant ;
- que le filtre reconnaît bien les montants en chaîne (plus de 100 champs).

Le filtre exclut :

- les taux en points de base (`*_bp`, `*_bp_snapshot`) ;
- les compteurs ;
- les totaux de pagination.

## Résorption proposée

Les changements suivants modifient le contrat : régénération d'`openapi.json` et de `schema.ts`, puis adaptation du web.

| Lot | Champs | Écrans touchés |
|---|---|---|
| P02b ✅ (36 champs, PR ventes) | ventes : documents, lignes, règlements, affectations, remboursements, indicateurs, balance âgée, débiteurs, échéanciers clients | `/ventes/*` |
| P02c ✅ | achats : documents, lignes, règlements, affectations, remboursements, balance âgée fournisseurs | `/achats/*` |
| P02d ✅ (avec P02c) | seuils de prévision de trésorerie | `/tresorerie/previsions` |

Chaque lot passe le champ en `Money`, adapte la lecture côté web (`formatMoney` et `sumAmounts` acceptent déjà des chaînes et des `BigInt`), retire les champs de la liste héritée et garde l'E2E vert.

## Reste à couvrir dans P02

Ces points sont à traiter dans des PR courtes, avec des tests de valeurs limites :

- l'arrondi HT + TVA = TTC ;
- l'imputation multi-comptes ;
- l'extourne ;
- la clôture ;
- les exports Excel (Decimal).

Toute règle fiscale ou comptable reste **à valider par un expert-comptable guinéen**.

## P02b — ventes (21-12)

- 36 champs passent en `Money`. Les soldes restants (`outstanding_ttc`), qui ne sont pas bornés à zéro, passent en `SignedMoney`.
- Les entrées acceptent toujours un entier ou une chaîne (`_parse_money`) : compatibilité ascendante.
- Côté web :
  - `formatMoney` accepte une chaîne de chiffres et refuse toute autre chaîne (`RangeError`) ;
  - les comparaisons se font en `BigInt` ;
  - les actions envoient des chaînes.
- La saisie reste bornée à 2^53 − 1 (`integerAmountInput`) : c'est le prochain point à lever, avec une saisie en chaîne de bout en bout.

## P02c et P02d — achats et seuils de trésorerie (21-12)

- Les 23 derniers champs passent en `Money`, et en `SignedMoney` pour le solde restant d'une facture fournisseur.
- La liste héritée du garde-fou est **vide** : plus aucun montant n'est un entier JSON dans l'API.
- Seuils de trésorerie : la saisie passe par `integerAmountInput` au lieu de `Number()`.
  `Number()` acceptait « 1e3 » ou « 0x10 » comme seuil. Un seuil critique laissé vide vaut toujours 0.

## P02e — valeurs limites des lignes (21-12)

**Défaut corrigé.** `compute_line_ht` et `compute_line_tax` calculaient avec la précision par défaut de `Decimal`, soit 28 chiffres significatifs. Au-delà de cette taille, le produit quantité × prix × remise était arrondi et `quantize` levait `InvalidOperation`, ce qui donnait une erreur 500. Ces calculs tournent désormais avec 80 chiffres : l'arrondi comptable final est le seul arrondi.

**Plafond.** Une facture de vente, une facture d'achat ou un bon de commande est refusé (422) dès la saisie si une ligne ou le total TTC dépasse `MAX_LINE_AMOUNT`, soit 10^13 unités. C'est le plafond déjà appliqué aux lignes d'écriture. Sans ce plafond, le document aurait été accepté puis :
- impossible à comptabiliser ;
- ou en échec à l'écriture d'une colonne `BIGINT`.

**Tests** (`test_p02_valeurs_limites.py`) :
- propriétés Hypothesis : HT exact jusqu'à 10^24 × 10^24 ; TVA exacte et écart de l'arrondi d'au plus une demi-unité ;
- le cas qui levait l'erreur ;
- plafond inclusif ;
- facture au plafond acceptée, une unité au-delà refusée ;
- total au-delà du plafond refusé alors que chaque ligne passe.

**À valider par un expert-comptable guinéen** : l'arrondi demi-unité vers le haut, ligne par ligne, puis sommé (règle inchangée et déjà documentée).
