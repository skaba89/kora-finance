# Kora Finance — capacités activables par client

## Objectif et périmètre

Suite au benchmark Tiime/Pennylane : simplifier les parcours par profil et
commercialiser les modules séparément. Adapter chaque module aux pays (GNF,
SYSCOHADA, Mobile Money, connectivité réduite), avec une identité visuelle Kora
inspirée de Tiime. Ne pas copier une police propriétaire ni des actifs de marque.

Le lot M1 ajoute le catalogue pur `kora.tenancy.modules` et le calcul des états.
Il ne modifie pas encore le comportement de production. Aucun écran ou abonnement
fictif ; aucun module indisponible ne peut être accordé par le moteur. Les six
capacités déjà livrées conservent leur valeur par défaut active. Une capacité
nouvellement livrée doit recevoir une décision explicite d'activation par défaut.

Le lot M2 stocke les choix explicites par dossier, avec une révision optimiste
(0 pour un choix absent), une isolation RLS et un événement d'audit atomique.
La désactivation d'un prérequis conserve les choix de ses dépendants. Seul un
administrateur plateforme actif peut modifier la configuration interne. Aucun
endpoint public ni garde métier ne consomme encore ces choix.

Le lot M3a prépare l'administration : annuaire minimal paginé des entreprises,
contrôle du droit plateforme en base, contexte dédié et instantané cohérent des
choix, révisions et dépendances du catalogue. L'état configuré est distinct des
droits métier effectivement appliqués. Les routes HTTP et contrats générés sont
livrés séparément en M3b.

M3b expose l'annuaire, la configuration et la mutation sur `/platform/module-clients`,
ainsi que la lecture des capacités configurées sur `/companies/{company_id}/module-capabilities`.
Les routes plateforme ne donnent aucun accès comptable. La mutation exige une
révision attendue et une valeur booléenne stricte. Les états restent informatifs
tant que M4 ne contrôle pas les autorisations métier.

M4a applique la garde serveur au prévisionnel : calcul, export PDF/Excel,
lecture et modification des paramètres, création d'instantanés. Un prérequis
trésorerie désactivé bloque également ces opérations. Les instantanés existants
et leur comparaison au réalisé restent consultables par les rôles autorisés.
Le contrôle est effectué à chaque nouvelle requête, après le RBAC ; une opération
déjà autorisée peut se terminer. Aucun worker ne produit ces prévisions.
Les autres modules restent informatifs jusqu'à leurs lots M4 dédiés.

M4b distingue la synchronisation hors connexion de la saisie interactive :
la Server Action fixe le marqueur interne `X-Kora-Offline-Sync` sur chacun
de ses appels (libre et guidé). Le serveur vérifie le module après le RBAC,
avant même un rejeu idempotent. La préparation d'un nouvel instantané local
vérifie également les capacités. Une réponse 403 conserve le brouillon dans
la file locale en état rejeté, relançable après réactivation. Les écritures
ordinaires restent autorisées selon le RBAC ; le marqueur distingue le parcours,
ce n'est pas un mécanisme d'authentification ni une preuve de connectivité.
Un client API qui utilise la saisie interactive conserve ses droits comptables.

M4c2 suspend les nouvelles relances automatiques lorsque Ventes est désactivé,
y compris lors d'une exécution du worker déjà enfilée. La politique est conservée
et reprend à la réactivation ; son activation explicite est refusée tant que le
module est inactif, mais sa désactivation reste possible. L'historique et le
recouvrement manuel des créances existantes restent accessibles selon le RBAC.
Les emails de relances déjà enregistrées poursuivent leur traitement normal.

## Règles impératives

M4d1 distingue les nouvelles opérations de trésorerie (création de comptes,
mouvements autonomes, virements et imports de relevés), soumises à la garde
Trésorerie, de la consultation et du rapprochement des relevés historiques.
Les règlements commerciaux existants et les écritures comptables restent
accessibles selon leurs droits métier ; aucun historique n'est supprimé.

- Séparer disponibilité produit, droit d'abonnement, choix administratif et RBAC.
- La décision serveur doit être appliquée aux API, actions, workers, exports et
  synchronisations offline. Masquer un menu ne constitue pas un contrôle d'accès.
- Un administrateur plateforme configure les capacités, sans lire les données
  comptables du client ni se substituer à son rôle métier.
- Authentification, isolation RLS, audit et accès au support restent hors catalogue.
- Une désactivation ne purge jamais les écritures, pièces, factures ou historiques.
  Définir la consultation historique, les dettes et traitements en cours avant
  d'autoriser le changement ; ne jamais bloquer l'intégrité des opérations liées.
- Distinguer la comptabilité visible des fondations comptables nécessaires aux
  achats, ventes et trésorerie. Auditer ces dépendances avant tout filtrage RBAC.
- L'offline ne doit jamais accepter une synchronisation avec un droit révoqué.
  Les brouillons locaux restent récupérables par leur propriétaire autorisé.

## Plan de livraison

1. M1 : catalogue, états, dépendances, tests purs ; aucune garde active.
2. M2 : persistance versionnée par tenant, migration additive Alembic, RLS,
   contraintes, concurrence, audit et tests croisés ; aucun changement d'accès.
3. M3 : API d'administration plateforme séparée de l'accès comptable, lecture
   des capacités effectives par tenant, contrats OpenAPI/TypeScript générés.
4. M4 : inventaire des routes, services et workers ; enforcement progressif,
   consultation historique et dépendances métier ; tests d'isolement et régression.
5. M5 : écran FR/EN Super Admin, simulation puis confirmation de changement,
   menus et dashboard dynamiques, état synchronisé sur mobile.
6. M6 : profils et offres commerciales, quotas, essais, expiration, paiements
   d'abonnement via prestataires autorisés ; aucune intégration simulée.
7. M7 : nouvelles capacités (OCR/GED, dépenses, actifs, analytique, fiscalité,
   cabinet, financement, IA, MakitiPlus), chacune avec ses tests et sa recette.

Toute activation repose sur des capacités réellement disponibles et validées.
Les paramètres de pays, le style et les fonctions sont configurables séparément.

## M4c1 — Documents commerciaux

Contrôle de la création de nouveaux devis et factures (ventes et achats)
au niveau des services, y compris la conversion d'un devis en facture.
Les documents déjà créés restent consultables et traitables ; les avoirs
correctifs restent autorisés selon les règles métier et le RBAC. Les règlements,
la comptabilisation, les remboursements et les annulations ne sont pas bloqués
afin de préserver les obligations existantes. Les fonctions annexes feront
l'objet d'un inventaire distinct avant toute restriction.

## M5a — Administration plateforme (PR #159)

Écran FR/EN intégré dans main : annuaire paginé, sélection du dossier, états
configurés, dépendances, confirmation de désactivation et révision optimiste.
Accès réservé au SUPER_ADMIN actif ; aucune nouvelle migration. La CI #371
est verte. La configuration seule ne garantit pas le blocage de toutes les
opérations : les gardes M4 restent progressives et les historiques préservés.

## Prochain lot — Portail SaaS

- M5b : recette des droits plateforme, isolation et retour au dossier métier ;
  simulation des conséquences et indication de la couverture effective M4.
- M6a : cadrer les offres et licences indépendamment des choix administratifs,
  sans tarif fictif ni mutation des droits existants.
- M6b : persistance versionnée, audit des changements, expiration et essais,
  migrations additives et contrats générés.
- M6c : interface de gestion et supervision, puis paiement réel après sélection
  et validation du prestataire adapté au marché guinéen.

Aucune donnée comptable ni identité client supplémentaire n'est exposée à la
plateforme sans besoin explicite et validation du périmètre.

## M5b — accueil plateforme

Accueil FR/EN réservé aux administrateurs plateforme, total réel des dossiers
via l'annuaire existant, accès à la configuration des modules. Aucun indicateur
commercial fictif ni accès aux données comptables. Recette de refus desktop/mobile
étendue à l'accueil ; recette positive et CI requises avant mise en production.

## M6a1 — définition versionnée des offres

Moteur pur `kora.tenancy.offers.OfferVersion` : code, version positive et ensemble
immuable de capacités livrées, prérequis inclus. Aucun tarif ni offre attribuée
par défaut ; aucun changement de module, de RBAC ou de données existantes.
La composition d'une offre n'est pas une autorisation métier. Le prochain lot
modélisera licences, essais et expiration avant persistance et audit M6b.

## M6a2 — périodes de licence

Modèle pur immuable lié au dossier et à une version d'offre. Dates civiles
explicites, début inclus et fin exclue ; états planifié, essai, actif, suspendu
et expiré. L'expiration prime sur la suspension hors période. Le renouvellement
est représenté par une nouvelle période ; aucun paiement ni contrôle de droits.
M6b devra garantir références, non-chevauchement, historique et audit en base.

## M6b1 — stockage des offres

Migration additive 0028 : table globale des versions commerciales, clé composée
code/version, modules non vides et sans NULL. Lecture seule pour kora_app jusqu'au
service de publication audité ; aucune offre initiale ni licence attribuée.
La validation catalogue reste indispensable à la publication. M6b2 ajoutera
le service de publication et les contraintes de périodes de licence sous RLS.

## M6b2a — stockage des périodes de licence

Migration additive 0029, référence composée à une offre, isolation RLS forcée,
contrainte GiST de non-chevauchement par dossier (fin exclue). Le runtime reste
en lecture seule avant le service audité ; aucun abonnement initial. Le statut
commercial ne modifie pas les permissions métier. Publication et attribution
par service contrôlé restent à livrer.

## M6b2b — publication des offres

Migration 0030 : droit INSERT uniquement pour le runtime, UPDATE et DELETE
restent révoqués. Service interne réservé à un administrateur plateforme actif
sans contexte tenant ; validation du modèle commercial, conflit de version et
audit atomique. Aucun endpoint, tarif, licence ou changement de droits métier.

## C03 — publication et première attribution par HTTP (2026-12-27)

Jusqu'ici, seule la commande de recette `seed_platform_recette` publiait une offre ou
ouvrait une première période : l'administration ne pouvait donc pas vendre.
`POST /platform/commercial-offers` publie une version (modules livrés avec leurs
prérequis, plafonds facultatifs, `null` = illimité). Elle ne porte **aucun prix** : la
grille D10 n'est pas validée. Republier la même version donne un 409, et une
correction passe par une version suivante. `POST /platform/module-clients/{id}/licenses`
ouvre une période d'essai ou payée sur une version publiée, avec un motif audité
(`commercial.license_created`, en plus de `commercial.license_assigned`). Les refus
d'attribution :
- 404 : dossier ou version inconnus ;
- 409 : chevauchement, dont le double envoi ;
- 422 : début dans le passé (même règle que le renouvellement) ou fin non postérieure.

Aucun module n'est activé, aucun paiement n'est constaté, aucune durée d'essai n'est
imposée. Les deux routes sont réservées à un administrateur plateforme actif, avec la
2FA si `KORA_PLATFORM_ADMIN_REQUIRE_MFA` est vrai. Preuves :
`tests/test_c03_offres_licences_http.py`.

## D2-a — alertes d'expiration de licence (2026-12-28)

Plan validé par l'utilisateur le 27-12 (`kora-d2-alertes-expiration`). Aucune fonction
`SECURITY DEFINER`, aucun contournement de la RLS : même modèle que les relances
automatiques.

- **Balayage quotidien** (`scan_license_expiry`), enfilé par le planificateur une fois par
  jour à partir de 06 h UTC (heure de Conakry). Les dossiers actifs sont lus dans
  `companies` (hors RLS), puis une tâche `check_license_expiry` par dossier lie son tenant.
- **Paliers** : 30, 7 et 1 jour(s) avant la fin (le plus petit palier qui couvre les jours
  restants : un balayage manqué ne fait pas sauter l'alerte), puis 0 = expirée, pendant
  7 jours au plus (le premier balayage ne réveille pas des licences expirées depuis des mois).
- **Une seule alerte par palier et par période** : table `license_expiry_notices` (migration
  0076, RLS forcée, unicité `(license_id, threshold_days)`), écrite dans la même transaction
  que l'audit `commercial.license_expiry_notified` et l'outbox des emails.
- **Pas d'alerte** pour une période suspendue, ni quand une période suivante commence le jour
  même de la fin (suite déjà programmée).
- **Destinataires** : dirigeants actifs du dossier (gabarit FR/EN) et, si `KORA_SALES_EMAIL`
  est renseigné, copie interne à DSIG (identifiant du dossier, offre).
- **Aucun prix, aucun montant, aucun effet sur les droits** : une licence expirée ne coupe
  toujours rien (décision D2), le message le rappelle.

### D2-b — bandeau dans l'application

- `GET /api/v1/companies/{id}/license-standing` (lecture `company:read`, sous RLS) :
  `status` (none, scheduled, trial, active, suspended, expired), dernier jour couvert,
  jours restants et `banner`. Le serveur décide de l'affichage : essai en cours, suspension,
  abonnement qui finit dans 30 jours ou moins, licence expirée — jamais quand une période
  suivante est déjà programmée. Aucun prix.
- Le layout du dossier affiche le bandeau (FR/EN), masquable pour la journée dans l'onglet
  (`sessionStorage`, clé datée par dossier) ; il rappelle que les données restent accessibles.

### D2-c — échéances dans la console DSIG

- `GET /api/v1/platform/license-overview` (administration plateforme, MFA comme les autres
  routes `platform`) : pour chaque dossier, statut, type, dernier jour couvert, jours
  restants et `expiring`. Chaque dossier est lu tenant lié puis le contexte plateforme est
  rétabli : pas de `SECURITY DEFINER`, pas de prix.
- `expiring=true` : fin dans 30 jours ou moins, ou expirée depuis moins de 30 jours, sans
  période suivante programmée ni suspension ; filtre appliqué par le serveur sur tous les
  dossiers actifs, les plus urgents en tête. Une requête par dossier : acceptable pour
  quelques centaines de dossiers, à revoir au-delà.
- Écran `/administration/licences` : date de fin et statut sous chaque dossier (description
  du lien), badge « Expire bientôt », filtre Tous / Expire bientôt conservé dans l'URL.

Le plan D2 est terminé.

## V09c — livraison du module Immobilisations (2026-12-07)

`assets` passe à `released=True` avec `default_enabled=False` (décision explicite,
§ politique ci-dessus) : aucun dossier existant ne change d'état, l'administration
plateforme active le module dossier par dossier. Routes `/companies/{id}/fixed-assets`
(registre paginé, synthèse par devise, échéancier, création) et export de
l'échéancier gardés par `require_enabled_module` après le RBAC ; écran
`/dossiers/{id}/immobilisations` et lien de navigation visibles seulement si le
serveur déclare le module actif. Aucune écriture comptable : calcul linéaire en
périodes complètes, sans prorata temporis — méthode à valider par un
expert-comptable guinéen avant toute communication commerciale (la page
publique garde « En préparation »).
## L15b — demandes de démonstration

Données plateforme, hors dossier client et hors catalogue de modules : aucune
licence ni permission n'est créée par une demande. Le suivi est réservé à
l'administration plateforme (`require_platform_admin`), chaque changement de
statut est audité dans la chaîne plateforme.

## V08c — livraison du module Comptabilité analytique (2026-12-07)

`analytics` passe à `released=True` avec `default_enabled=False` (décision
explicite, même politique que V09c) : aucun dossier existant ne change d'état.
`budgets` dépend toujours d'`analytics` et reste non livré au catalogue ; l'écran
Budgets historique n'est pas soumis au module. Routes `/companies/{id}/analytics`
toutes gardées par `require_enabled_module` (403 si inactif), lecture
`entries:read`, création et ventilation `entries:write`.

## P17 — registre des salariés et paie en SIMULATION (2026-12-12)

`payroll` est ajouté au catalogue avec `released=True`, `default_enabled=False` et une
dépendance à `accounting`. Deux permissions dédiées, `payroll:read` et `payroll:manage`,
protègent les salaires : dirigeant, comptable et rôles de cabinet ; jamais le lecteur.
Toutes les routes `/companies/{id}/payroll` passent par le RBAC puis
`require_enabled_module` ; l'écran `/dossiers/{id}/paie` exige les deux.

Tout reste une simulation (décision D11) : documents marqués « SIMULATION — document non
réglementaire », aperçu d'écriture en lecture seule, aucune écriture comptable ni
déclaration. Les conventions suivantes sont **à valider par un expert-comptable guinéen** :
gains (primes, indemnités, heures supplémentaires) entièrement dans le brut, absence saisie
en montant, aucun prorata en cas d'entrée, de sortie ou de changement de contrat en cours de
mois (avertissement), plancher CNSS non appliqué, comptes suggérés (661, 664, 641, 422, 431,
447, 442, 421). Hors périmètre : portail salarié, congés, paie réglementaire. La page
publique garde « En préparation ».
