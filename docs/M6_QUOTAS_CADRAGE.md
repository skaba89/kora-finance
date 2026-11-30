# M6-quotas — cadrage du prochain sous-lot commercial (avant tout code)

Statut : **cadrage** — ce document prépare le sous-lot « quotas » annoncé par le
suivi du 30 novembre 2026 ; il n'implémente rien et ne fixe aucun tarif. La
sémantique métier retenue ici devra être validée avant l'ouverture du lot de
code. Référence du cycle commercial existant : `AUDIT_SUIVI_20261130.md`
(attribution → essai → activation essai→payé → suspension/réactivation →
renouvellement, moteur #241 + écran #255, outbox durable #254).

## 1. Problème à couvrir

Aujourd'hui, une période de licence (`CommercialLicensePeriod`) autorise un
client de module à utiliser le service, mais **rien ne borne l'usage** : le
nombre de dossiers (sociétés), de membres de cabinet ou de volumes d'écritures
n'est limité par aucune règle métier. Pour une offre commerciale maîtrisée
(sans encore de tarification ni de PSP, toujours bloqués métier), le sous-lot
« quotas » consiste à donner à l'exploitation un moyen **lisible et opposable**
de borner l'usage par client, tout en restant toujours révocable côté
plateforme.

## 2. Options de conception

| Option | Idée | Avantages | Risques / limites |
|---|---|---|---|
| **A — plafonds portés par l'offre** (recommandée) | `CommercialOfferVersion` reçoit des colonnes de plafond **nullables** (`max_companies`, `max_members`…) : `NULL` = illimité | un seul lieu de vérité par offre ; évolutif par nouvelle version d'offre (le modèle est déjà versionné) ; aucune donnée à porter par licence | exige une migration et un écran de gestion côté console plateforme |
| B — plafonds portés par la licence individuelle | chaque `CommercialLicensePeriod` porte ses propres plafonds | granularité fine par client | duplication : mille licences à corriger à chaque changement de politique ; risque de dérive entre licences d'une même offre |
| C — pas de plafond dur, alerte d'exploitation seule | un rapport signale les usages hors bornes | zéro refus métier, aucune friction | rien n'est opposable : le quota n'existe pas juridiquement |

Recommandation : **option A**, avec des colonnes `NULL` par défaut (aucun
changement de comportement tant que l'exploitation ne renseigne pas les
plafonds) — l'option B peut servir de raffinement ultérieur si un client
négocie une exception.

## 3. Garanties attendues du lot de code

1. **Refus métier explicite** : dépasser un plafond renseigné refuse l'opération
   (création de dossier, ajout de membre) avec une erreur métier claire
   (422/409, message FR/EN), jamais un crash ni une coupure d'accès aux données
   déjà créées (les dossiers existants restent intacts et consultables).
2. **Audit** : chaque refus pour dépassement est journalisé
   (`commercial.quota_exceeded`, payload avec plafond et valeur observée), dans
   la chaîne d'audit existante.
3. **Lisibilité** : l'écran licences (console plateforme) affiche les plafonds
   de l'offre et l'usage courant du client ; l'écran du client annonce son
   plafond avant le refus (aucune surprise).
4. **Discipline maison préservée** : montants et volumes en entiers
   (`BIGINT`/`int`), aucune mutation des migrations fusionnées, RLS/RBAC/MFA
   intouchables, contrat OpenAPI régénéré par le lot lui-même (un seul lot
   contrat par tour de PRs), tests négatifs HTTP pour chaque plafond.
5. **Idempotence de l'exploitation** : resserrer ou relâcher un plafond est
   une opération plateforme réversible, journalisée (`commercial.quota_updated`).

## 4. Découpage proposé (PRs indépendantes, tour suivant)

| Sous-lot | Contenu | Contrat |
|---|---|---|
| Q1 — moteur | migration (colonnes plafond sur l'offre), service de vérification, audit | aucune route |
| Q2 — HTTP | refus sur création de dossier / ajout de membre, lecture des plafonds | **lot contrat exclusif du tour** |
| Q3 — écrans | affichage des plafonds et usages (console plateforme + espace client) | aucun changement de contrat |

## 5. Questions ouvertes pour l'opérateur (décision avant Q1)

- **Portée des plafonds** : dossiers actifs seulement, ou aussi membres de
  cabinet ? Volumes d'écritures (journal) ?
- **Seuils de départ** : aucune valeur n'est posée ici ; ils relèvent de la
  politique commerciale, à renseigner dans les données de recette uniquement.
- **Grâce** : tolérance à N dossiers de plus avant refus (fenêtre de
  régularisation) ou refus strict ?

## 6. Hors périmètre

Tarifs, facturation, PSP, relances de paiement : restent **bloqués métier**
(SAAS-1). MoMo (MOMO-1) reste interdit sans contrat opérateur. Ce cadrage ne
préjuge d'aucun de ces points.
