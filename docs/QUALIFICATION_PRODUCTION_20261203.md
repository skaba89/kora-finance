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

Suites du même soir (accord utilisateur) :

| Action | Résultat |
|---|---|
| `./install-backup-timer.sh` | 7 unités installées ; `kora-backup` gagne `OnFailure=` (alerte) ; `kora-freshness` (03:45 UTC) et `kora-probe` (5 min) actifs |
| Premier essai | **203/EXEC** : `probe.sh`, `backup-status.sh`, `alert.sh` en `100644` dans Git (aussi `rollback.sh`) → correctif #457 (modes + contrôle CI `check-supervision.py`) ; copie de production réalignée sur `0a3e51b` |
| Essai après correctif | sonde `https://kora.51-75-248-4.sslip.io/health/ready OK` ; dernière sauvegarde 0,3 h ; `preflight-readonly.sh` : **0 anomalie** |
| Rotation `kora_app` | nouveau mot de passe aléatoire (jamais affiché), `ALTER ROLE` puis `.env`, recréation `api`/`worker`/`scheduler` sur `a3d7fea050f4` ; `/health/ready` 200 ; aucun échec d'authentification |
| Alerte email | **non testée** (un essai enverrait un vrai email d'exploitation) ; `KORA_ALERT_EMAIL` renseigné, `KORA_EMAIL_BACKEND=smtp` |

Note : la variable `KORA_DB_APP_PASSWORD` du conteneur `postgres` garde l'ancienne valeur
jusqu'à sa recréation ; elle ne sert qu'à l'initialisation d'un volume vide.

## Domaine `kora-finance.com` — 14 décembre 2026

| Étape | Résultat |
|---|---|
| DNS (LWS) | `A` @ et `www` → `51.75.248.4` ; `AAAA` supprimés ; `MX` (messagerie LWS) inchangé ; propagation vérifiée (1.1.1.1, 8.8.8.8, ns17.lwsdns.com) |
| Proxy commun `~/vps-proxy/sites/kora.caddy` | sauvegarde `.bak-…` ; `kora-finance.com` servi ; `www.kora-finance.com` et `kora.51-75-248-4.sslip.io` → **301** vers `https://kora-finance.com{uri}` ; HTTP → HTTPS 308 |
| Certificat | Let's Encrypt (YE2) `CN=kora-finance.com`, expire le 13 mars 2027 |
| `deploy/vps/.env` | `KORA_DOMAIN=kora-finance.com` (`KORA_PUBLIC_URL` et `KORA_WEB_PUBLIC_URL` en dérivent) ; api, worker, scheduler, web recréés sur `a3d7fea050f4` |
| Contrôles | `/health/ready` 200, `/connexion` 200, sonde `kora-probe` OK sur le nouveau domaine, `preflight-readonly.sh` 0 anomalie, canonique `https://kora-finance.com/fr`, sitemap sur le nouveau domaine |

Effet : sessions ouvertes sur l'ancienne adresse à rouvrir (cookies liés à l'hôte).
Messagerie : envoi par le serveur LWS `mail.kora-finance.com` (465). Enregistrements DNS
présents (vérifiés le 14 déc. sur 1.1.1.1) : SPF `mx a:mail.kora-finance.com … -all`, DKIM
sélecteur `dkim`, DMARC `p=quarantine`. Reste : réception réelle d'un email de l'application
à confirmer (aucun envoi de test déclenché).

## Incident — arrêt de Docker, 14 décembre 2026 09:31 UTC

| Élément | Constat |
|---|---|
| Cause | `dockerd` 29.1.3 **plante** (`panic: nil pointer dereference` dans BuildKit, `llbsolver.filterHistoryEvents`) pendant une compilation d'images de la **pile de démonstration** lancée sur le VPS |
| Effet | arrêt de **tous** les conteneurs du serveur (Kora production, démonstration, autres projets) ; non redémarrés par `restart: unless-stopped` |
| Production Kora | indisponible de **09:31 à 09:42 UTC** (~11 min, 502) ; sonde `kora-probe` en échec puis « de nouveau OK après 2 échec(s) » |
| Données | PostgreSQL arrêté proprement (« database system was shut down at 09:31:30 »), redémarrage sans récupération |
| Rétablissement | `docker compose up -d --wait` sur la **même release** `a3d7fea050f4` ; `/health/ready` 200, `/connexion` 200, `preflight-readonly.sh` : 0 anomalie |
| Non rétabli par Kora | conteneurs des autres projets du serveur (hors périmètre) : signalés à l'exploitant |

Suites (accord de l'utilisateur, même jour) :

| Action | Résultat |
|---|---|
| Redémarrage à l'identique (`docker start`, bases avant applications) des **29** conteneurs arrêtés à 09:31 | tous `running`, `healthy` lorsqu'ils ont un contrôle ; sites publics du proxy en 200 (401/403 attendus sur les sites protégés) |
| Anomalies **antérieures** à l'incident, non modifiées | `rec-geovision.dsig-consulting.com` sans DNS ; conteneur `guinee-logistique-rec` inexistant (502) |
| `/etc/docker/daemon.json` créé : `{"live-restore": true}` | validé par `dockerd --validate`, appliqué par `systemctl reload docker` ; 55 conteneurs actifs avant et après ; Kora 200 |
| Compilations sur le VPS | règle : hors des heures d'usage ; `deploy.sh` compile encore sur le serveur (procédure KF-11) — compiler hors serveur reste à étudier |

Mesures proposées initialement : ne plus compiler d'images sur le VPS pendant les heures
d'usage (ou compiler hors serveur) ; `live-restore: true` dans `/etc/docker/daemon.json` pour que les
conteneurs survivent à un redémarrage du démon ; suivre un correctif de Docker 29.1.x. Note :
`preflight-readonly.sh` est en `100644` dans Git (lancé par `bash`).

## Décision

GO technique CI pour la référence testée. NO-GO qualification production complète
tant que les preuves ci-dessus ne sont pas collectées et approuvées.
