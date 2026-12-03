# Qualification production — 2026-12-03

Statut : préparation de recette, aucun accès VPS ni déploiement effectué.
Référence CI : https://github.com/skaba89/kora-finance/actions/runs/46954157773.
Les neuf jobs de la dernière tentative sont réussis, dont restauration synthétique.
L'échec initial était un timeout Docker Hub avant restauration. Aucun retry de code nécessaire à ce stade.

## Registre de preuves à compléter par l'opérateur

| Contrôle | Critère | État |
|---|---|---|
| Release | SHA déployé, image et migration concordants | À vérifier sur VPS |
| Santé | API/web sains, worker et scheduler actifs | À vérifier |
| Isolation | projets, volumes, secrets, buckets et domaines DEMO/PROD distincts | À vérifier |
| Réseau | API, Redis, PostgreSQL non publiés | À vérifier |
| MFA | obligation effective pour admin plateforme | À vérifier |
| Sauvegarde | archive récente, contrôle intégrité, stockage distinct | À vérifier |
| PRA | restauration isolée avec données autorisées, RPO/RTO mesurés | À vérifier |
| Outbox | pending ancien et dead surveillés, reprise après panne testée | À vérifier |
| SMTP | réception réelle, SPF/DKIM/DMARC, aucun secret dans preuves | À vérifier |
| Ressources | mémoire, disque, CPU et budgets de tous services | À vérifier |
| Alertes | réception d'une alerte de test autorisée | À vérifier |

## Collecte non destructive

Depuis le répertoire de déploiement déjà configuré, après confirmation du projet :
```sh
git rev-parse HEAD
docker compose ps
docker compose images
docker compose config --services
docker compose stats --no-stream
df -h
systemctl list-timers --all | grep -i kora
```

Ne pas exporter docker inspect ou compose config complet (secrets possibles).
Ne pas lancer de restauration, migration, seed, purge ou redémarrage en production.
Consulter docs/DEPLOIEMENT.md pour les procédures opérateur. Les essais de panne
et de restauration doivent se faire dans un environnement isolé explicitement autorisé.
La CI synthétique ne constitue pas un PRA de production.

## Décision

GO technique CI pour la référence testée. NO-GO qualification production complète
tant que les preuves ci-dessus ne sont pas collectées et approuvées.
