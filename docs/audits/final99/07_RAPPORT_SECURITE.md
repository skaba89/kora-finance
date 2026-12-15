# 07 — Rapport de sécurité

## Contrôles en place et prouvés

| Domaine OWASP | Mesure | Preuve |
|---|---|---|
| A01 Contrôle d'accès | RBAC à matrice unique (`tenancy/`) ; dossier inaccessible ⇒ 404 ; RLS PostgreSQL FORCE ; rôle `kora_app` NOBYPASSRLS | `test_isolation_tenants.py` (toutes les routes de `ROUTERS`), `test_toute_table_avec_tenant_id_est_sous_rls` |
| A02 Cryptographie | Objets en AES-256-GCM avec clé par objet enveloppée ; secrets TOTP en Fernet ; jetons stockés en empreinte SHA-256 ; HSTS | `storage/`, tests de chiffrement |
| A03 Injection | SQL paramétré uniquement, garde-fou AST interdisant `text(f"…")` | `tests/test_guardrails.py` |
| A04 Conception | Aucun jeton côté navigateur (BFF, cookies httpOnly) ; jeton de partage dans le fragment d'URL | `proxy.ts`, #492 |
| A05 Configuration | API non exposée (Caddy seul) ; budgets de conteneurs vérifiés en CI | `check-compose-budgets.py` |
| A06 Dépendances | Versions épinglées, pip-audit, npm audit, SBOM, scan d'images | Job SCA, « Scan de sécurité (images) » |
| A07 Authentification | argon2id, 2FA TOTP (réauthentification à l'enrôlement), rotation des refresh tokens avec révocation de famille, limitation de débit | KF-08 |
| A08 Intégrité | Audit chaîné SHA-256 ; déploiement identifié par SHA | `audit/`, KF-11 |
| A09 Journalisation | Audit métier ; supervision et alertes | KF-12 |
| A10 SSRF | Passerelle IA sur une URL configurée, sans URL fournie par l'utilisateur | `ai/gateway.py` |

## Résultats des scans (CI `c1beea3`)

| Outil | Résultat |
|---|---|
| gitleaks | Aucune fuite |
| pip-audit | Aucune vulnérabilité connue |
| npm audit | 0 sur un périmètre ; 1 de gravité **faible** sur un autre (non bloquant) |

SBOM : produit en artefact du job SCA.

## Risques résiduels

| ID | Risque | Gravité | Traitement proposé |
|---|---|---|---|
| S-1 | CSP avec `'unsafe-inline'` pour scripts et styles | Moyenne | Nonces ou empreintes quand Cache Components le permettra |
| S-2 | Pas de test d'intrusion externe | Moyenne | Pentest avant commercialisation |
| S-3 | Hôte de production partagé avec d'autres projets | Élevée (disponibilité, surface) | Hôte dédié |
| S-4 | Pas de protection de branche GitHub | Moyenne | GitHub Pro, ou discipline de fusion sur CI verte |
| S-5 | Incident d'exposition d'URL du 13 décembre | Close (rotation faite) | Surveiller |

Aucune vulnérabilité critique connue. Aucune fuite inter-tenant détectée par les tests.
Aucun secret n'apparaît dans ce rapport.
