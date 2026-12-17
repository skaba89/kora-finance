# 11 — Rapport sécurité (F15)

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357`

## Vérifié

| Contrôle | Résultat |
|---|---|
| SCA (`pip-audit`, `npm audit`) | 0 vulnérabilité connue |
| gitleaks | vert sur toutes les PR de la campagne |
| RLS forcée sur toute table tenant | test automatique ; `export_jobs` couverte |
| Isolation inter-tenant de toute route | `test_isolation_tenants.py` ; routes `export-jobs` couvertes |
| Exports asynchrones | fichier chiffré au repos, accès au seul demandeur, droits relus à l'exécution, quota fail-closed |
| MakitiPlus | aucune interconnexion ; retiré du profil « commerce » (#511) |

## Ouvert

| Id | Constat | Gravité | Statut |
|---|---|---|---|
| S-1 | CSP avec `'unsafe-inline'` (scripts, styles) | Moyenne | PARTIEL — dépend des nonces avec Cache Components |
| S-2 | Aucun test d'intrusion externe | Moyenne | NON TESTÉ — prestataire à mandater (dépense) |

Ce rapport est un **contrôle interne**, pas un pentest.
