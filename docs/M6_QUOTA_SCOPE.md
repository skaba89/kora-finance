# M6-Q1b — Contrat de conception des quotas

Politique validée : plafonds de dossiers actifs et collaborateurs par version d'offre, NULL illimité, écritures comptables illimitées, aucune restriction supplémentaire de lecture. Les anciens clients restent illimités.

Le modèle actuel lie la licence au dossier, alors que le cabinet possède plusieurs dossiers. Ne pas déduire un abonnement de l'ensemble des dossiers accessibles à un utilisateur. Introduire un périmètre commercial explicite avant tout enforcement multi-dossiers. Définir le rattachement PME/cabinet et le traitement des invitations et réactivations avant activation.

Persistance : migration additive, plafonds entiers non négatifs ou NULL, version d'offre immuable, publication auditée. Aucun backfill imposant un plafond. Le verrou du périmètre commercial doit sérialiser comptage et création, y compris les chemins indirects. Les dossiers archivés ne comptent pas ; la réactivation doit vérifier le quota. Ne jamais supprimer des données comptables pour satisfaire un plafond.

Recette : zéro, limite exacte, dépassement existant, NULL, 20 créations concurrentes, rollback, changement de licence, invitations, isolation, historique consultable. Ne pas modifier le RBAC ni les règles RLS. Tarification et paiement hors lot.

Document de conception uniquement ; aucune activation. La migration sera réalisée après validation de la PR 274 et vérification de la tête Alembic.


## Mise en œuvre (P05-C, migration 0055)

- **Abonnement de périmètre** (`commercial_scope_subscriptions`) : un cabinet ou une entreprise,
  une version d'offre, des dates (fin exclue). Au plus un abonnement ouvert par titulaire et par date.
- **Rattachement explicite** (`commercial_scope_attachments`) : au plus un périmètre actif par
  dossier. Deux chemins seulement : l'administration plateforme, ou la création d'un dossier *dans*
  un cabinet dont l'abonnement est en vigueur. Les dossiers créés avant l'abonnement ne sont ni
  rattachés ni comptés d'office ; un dossier créé hors cabinet n'est rattaché à rien.
- **Historique** (`commercial_scope_events`) en ajout seul : qui, quand, motif, chiffres.
- **Contrôle** à la création, au rattachement et à la réactivation, selon
  `KORA_COMMERCIAL_QUOTA_MODE` (`observe` par défaut). Un abonnement échu ou clos, comme une licence
  échue, n'impose aucun plafond. Un changement d'offre est toujours permis, avec alerte.
- **Licences par dossier** : inchangées, y compris le quota de collaborateurs. Le chiffre de
  collaborateurs d'un périmètre (membres du cabinet, ou collaborateurs du dossier titulaire) est
  indicatif et n'entraîne aucun refus.
- **Archivage** : lecture seule imposée par `get_tenant` à toute méthode d'écriture, et par
  `bind_active_dossier` aux tâches du worker. Exceptions figées par un test : réactiver, retirer un
  membre, annuler une invitation. La purge de rétention des imports expirés (fichiers source
  temporaires, jamais des écritures comptables) continue sur un dossier archivé.

### Ordre de verrouillage (unique)

1. abonnement de périmètre, 2. société, 3. tête d'une seule chaîne d'audit.

Les verrous plus anciens (quota de collaborateurs, dirigeants, modules, facturation) prennent la
société puis l'audit : ils respectent cet ordre. Ne jamais verrouiller, ni référencer par une
insertion, un abonnement après avoir verrouillé une société.

### Confidentialité

Le dirigeant d'un dossier de cabinet voit que son dossier relève de l'abonnement du cabinet, jamais
les chiffres de celui-ci ; le journal d'audit du dossier ne les contient pas non plus.
