# 13 — Rapport PRA (F17)

- **Date** : 17 décembre 2026 — **Statut F17 : BLOQUÉ (autorisation)**

| Élément | Statut | Preuve |
|---|---|---|
| Restauration **synthétique** (PostgreSQL + pièces chiffrées) | Vérifiée à chaque CI | Job « Restauration synthétique », vert sur `01f5357` et sur #509/#510 |
| Sauvegarde quotidienne chiffrée, bucket dédié, supervision | Déclarée et contrôlée en CI (KF-09, KF-12, KF-23) | `scripts/check-supervision.py`, `check-deploy-versioning.py` |
| **PRA réel** : restauration d'une vraie sauvegarde sur un serveur vierge, RTO/RPO chronométrés | **NON TESTÉ** | — |
| Test d'alerte email de bout en bout | NON TESTÉ | — |

La restauration synthétique de CI **n'est pas** un PRA : elle prouve que la procédure fonctionne sur des données de test, pas que la sauvegarde de production est restaurable dans un délai connu.

## Ce qui est demandé

Autorisation d'une pile **jetable** isolée (hôte temporaire, coût éventuel), accès en lecture à une sauvegarde de production par la personne responsable, et une fenêtre d'exécution. Aucune action sur la production sans cet accord.
