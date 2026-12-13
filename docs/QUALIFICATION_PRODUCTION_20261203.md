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

## Vérifications publiques non intrusives — 13 décembre 2026

Depuis l'extérieur, sans accès au serveur ni action sur la production.

| Contrôle | Résultat |
|---|---|
| Certificat TLS `kora.51-75-248-4.sslip.io` | Let's Encrypt (YE2), expire le **24 janv. 2027** |
| En-têtes | HSTS 1 an, `nosniff`, `Referrer-Policy`, CSP stricte hors `'unsafe-inline'` (scripts, styles) |
| Ports 5432, 55432, 6379, 56379, 8000, 8100, 3000, 3100, 3900, 53900 | fermés ou filtrés (une tentative TCP chacun) |
| `/health/live`, `/health/ready` | **307 → `/connexion`** : la sonde KF-12 ne peut pas réussir en mode proxy commun (risque R-13-6, correctif #448) |
| SHA déployé, images, migrations, sauvegardes B2, timers, MFA admin, SMTP/DMARC | **non vérifiés** : accès serveur non autorisé dans cette session |

## Déploiement `a3d7fea` — 13 décembre 2026 (GO utilisateur)

Accès SSH par clé, `~/kora-production/deploy/vps`, procédure `docs/DEPLOIEMENT.md` §4.

| Étape / contrôle | Résultat |
|---|---|
| CI `main` `a3d7fea` | 9/9 |
| `preflight-readonly.sh` avant | 3 anomalies : `kora-freshness.timer` et `kora-probe.timer` **absents** (unités systemd jamais installées), sonde HTTPS en échec (307) |
| Release précédente | `8b57026073f5` (8 déc.) ; MFA admin `KORA_PLATFORM_ADMIN_REQUIRE_MFA=true` |
| Sauvegarde pré-migration imposée | `backups/kora-20261213T212835Z.dump.enc`, envoyée et vérifiée |
| Migrations | appliquées par `migrate` ; `alembic_version` = **0055** (0053→0056→0057→0054→0055) |
| Bascule | api, worker, scheduler, web `healthy` ; `releases.log` : `2026-12-13T21:29:24Z a3d7fea050f4` ; retour arrière disponible vers `8b57026073f5` |
| `/health/live`, `/health/ready`, `/connexion` (public) | **200**, 200 (`{"status":"ok"}`), 200 — R-13-6 levé |
| `preflight-readonly.sh` après | 2 anomalies : timers `kora-freshness` et `kora-probe` absents (supervision KF-12 incomplète) |
| Sauvegarde nocturne | `kora-backup.timer` actif, dernier passage 13 déc. 02:37 UTC |

Incident de session : une commande de vérification a affiché dans la sortie locale l'URL de
connexion du rôle `kora_app`. Aucune diffusion externe, PostgreSQL non exposé ; **rotation du
mot de passe `kora_app` recommandée**.

Reste à faire (autorisation distincte : changement de configuration système) : installer
`kora-freshness` et `kora-probe` (unités systemd fournies dans `deploy/vps/`), puis vérifier
l'alerte email.

## Décision

GO technique CI pour la référence testée. NO-GO qualification production complète
tant que les preuves ci-dessus ne sont pas collectées et approuvées.
