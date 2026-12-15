# 11 — Sauvegarde et restauration

## Prouvé

| Élément | Preuve |
|---|---|
| Sauvegarde quotidienne `pg_dump`, chiffrée par l'application et vérifiée par relecture | `deploy/vps/backup.sh`, KF-09 |
| Bucket et clé dédiés, sans droit de suppression | KF-09 |
| Contrôles de taille, de chemin et de signature `PGDMP` avant restauration | KF-23 |
| Sauvegarde pré-migration imposée à chaque déploiement, retour automatique en cas d'échec | KF-11 |
| Supervision : fraîcheur des sauvegardes (26 h), sonde externe toutes les 5 min, alerte en cas d'échec | KF-12 |
| Restauration synthétique (PostgreSQL + pièces chiffrées : données, déclencheurs et RLS identiques) | Job CI « Restauration synthétique », PASS sur `c1beea3` ; `docs/RESTORE_DRILL.md` |
| Sauvegarde de la démo avant sa bascule du 14 déc., signature vérifiée | `AUDIT_MATURITE_20261214.md` §5 |

## Non prouvé : ce qui bloque le GO production des futures releases majeures

| ID | Élément | Statut |
|---|---|---|
| B-1 | Restauration d'une **vraie** sauvegarde de production sur une pile **jetable et isolée**, avec temps mesuré (RTO) et écart de données (RPO) | NOT RUN |
| B-2 | Test d'alerte email contrôlé (KF-12) | NOT RUN |
| B-3 | Fournisseur confirmé : **Backblaze B2**. Un bucket pour les pièces, un bucket dédié pour les sauvegardes (`docs/DEPLOIEMENT.md`, `deploy/vps/env.example`). Restauration depuis B2 non exercée (voir B-1). | Vérifié, documentation seulement |

Aucune restauration n'a été exécutée en production, ni ne doit l'être. B-1 demande l'accord
du responsable : il faut lire le bucket de sauvegarde, puis créer et détruire un hôte jetable,
ce qui peut avoir un coût.
