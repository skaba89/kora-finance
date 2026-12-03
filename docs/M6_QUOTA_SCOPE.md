# M6-Q1b — Contrat de conception des quotas

Politique validée : plafonds de dossiers actifs et collaborateurs par version d'offre, NULL illimité, écritures comptables illimitées, aucune restriction supplémentaire de lecture. Les anciens clients restent illimités.

Le modèle actuel lie la licence au dossier, alors que le cabinet possède plusieurs dossiers. Ne pas déduire un abonnement de l'ensemble des dossiers accessibles à un utilisateur. Introduire un périmètre commercial explicite avant tout enforcement multi-dossiers. Définir le rattachement PME/cabinet et le traitement des invitations et réactivations avant activation.

Persistance : migration additive, plafonds entiers non négatifs ou NULL, version d'offre immuable, publication auditée. Aucun backfill imposant un plafond. Le verrou du périmètre commercial doit sérialiser comptage et création, y compris les chemins indirects. Les dossiers archivés ne comptent pas ; la réactivation doit vérifier le quota. Ne jamais supprimer des données comptables pour satisfaire un plafond.

Recette : zéro, limite exacte, dépassement existant, NULL, 20 créations concurrentes, rollback, changement de licence, invitations, isolation, historique consultable. Ne pas modifier le RBAC ni les règles RLS. Tarification et paiement hors lot.

Document de conception uniquement ; aucune activation. La migration sera réalisée après validation de la PR 274 et vérification de la tête Alembic.
