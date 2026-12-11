# Audit consolidé — 11 décembre 2026

Référence : `main` = `c490ab6` (Merge PR #421). Revue documentaire et
lecture de code depuis un bac à sable d'exécution : **aucun accès VPS**,
aucune donnée de production, aucun déploiement. Ce document n'est pas une
certification ASVS, comptable ou d'exploitation.

CI de référence : run
[48763232984](https://github.com/skaba89/kora-finance/actions/runs/48763232984)
— **9/9 jobs verts** (secrets, périmètre, contrat, API, web, restauration
synthétique, E2E, SCA, résultat), créé le 11 décembre 2026 à 11:23 Europe/Paris.

## Verdict

| Décision | Statut |
|---|---|
| GO démonstration fictive (DEMO isolée, données synthétiques) | **Conditionnel** — parcours D01–D10 et pile DEMO encore à qualifier (`docs/DEMO_20261221_QUALIFICATION.md`) |
| GO pilote clients réels | **NO-GO** tant que PROD-1 (preuves VPS), MFA admin effectif, revue expert-comptable et PRA réel ne sont pas clos |
| Commercialisation générale | **NO-GO** — grille tarifaire non publiée sans GO (D10), connecteurs MoMo/banques absents, dossier de financement partageable absent |

Le socle n'est plus celui de l'audit du 26 octobre 2026 (NO-GO produit). Les
phases 0–4 sont livrées et testées ; la maturité documentaire précédente
(93/100 au 30 novembre) reste la dernière note figée — **non recalculée ici**
faute de nouvelle grille de scoring homogène, mais le périmètre produit a
nettement progressé en décembre.

## Méthode et limites

- Inventaire des audits antérieurs (`AUDIT_GLOBAL.md`, suivis KF, C12-A).
- État des phases via `CLAUDE.md`, `docs/PLAN.md`, migrations Alembic (0051),
  modules `apps/api/src/kora/*`.
- Vérification CI GitHub sur le SHA courant.
- Exploration ciblée (imports, IA, financement, commercial, CSP/MFA/PRA).
- Pas de pentest dynamique, pas de charge, pas d'inspection VPS.

## Cartographie produit (11 décembre 2026)

| Domaine | État | Preuve / limite |
|---|---|---|
| Auth, MFA, refresh, emails | Livré | Outbox transactionnelle (#254/#259) ; MFA admin **désactivé par défaut** (`platform_admin_require_mfa=false`) |
| Multi-tenant / RLS / RBAC | Livré | FORCE RLS + tests d'isolation automatiques |
| Comptabilité SYSCOHADA + TFT | Livré | Affectations CSV ; **revue expert ONECCA ouverte** (`docs/DOSSIER_EXPERT_COMPTABLE.md`) |
| Trésorerie / MoMo étiqueté / rapprochement / prévisionnel | Livré | Pas de connecteur opérateur réel |
| Ventes / achats / relances / acomptes / DSO | Livré | Imputation multi-comptes et WhatsApp encore hors périmètre |
| Import CSV/FEC/XLSX | Livré jusqu'à confirmation | Précontrôle + staging + **confirm → brouillons DRAFT** (`import_confirm.py`) ; pas de validation automatique |
| Modularité / licences / quotas | Livré (cycle minimal) | Quotas en mode **observation** (D1) ; licence expirée **ne coupe pas** les données (D2) |
| Facturation abonnements | Livré (C02) | Paiements **manuels** uniquement (D5) ; pas de PSP |
| Budgets / analytique / immobilisations | Livré (décembre) | Amortissements / cessions à valider par expert |
| Fiscalité / paie | Moteur versionné | Sources marquées ; simulation CNSS tant que non confirmée (D11) |
| Lecture assistée IA (7A + UI pièces) | Livré, **off by default** | Suggestions jamais appliquées à la comptabilité |
| Dossier de financement partageable | **Absent** (pack interne partiel) | Pas de partage révocable HTTP |
| Espace cabinet multi-dossiers | Partiel | Portefeuille et parcours complets encore incomplets |
| Photos hors connexion (2g3b) | Ouvert | `docs/PLAN.md` |

## Registre KF historique — état au 11/12/2026

| ID | Sujet | État |
|---|---|---|
| KF-01…KF-13, KF-17, KF-18, KF-20, KF-22, KF-23 | Intégrité, secrets, MFA, snapshots, backups, deploy, SCA, outbox… | **Corrigés / livrés** (suivis 9–30 nov. + outbox) |
| KF-14 | CSP `script-src 'unsafe-inline'` | **Ouvert (P2)** — compromis Next Cache Components |
| KF-15 / KF-16 | TFT / règles fiscales | TFT livré ; **signature expert-comptable ouverte** |
| KF-19 | Devises hors GNF | Residual / P2 |
| KF-21 | Accessibilité / 3G | Preuves partielles ; objectif WCAG dans Excellence 99 |
| KF-10 PRA | Restore drill CI | **Synthétique seulement** (`production_pra_validated: False`) |

Constats décembre C12-A (**corrigés** dans #402) : origines Server Actions hors
aperçu ; redirection ouverte via caractères de contrôle.

## Risques résiduels prioritaires

| Priorité | Item | Action |
|---|---|---|
| P0 ops | **PROD-1** — preuves VPS (release, santé, isolation DEMO/PROD, SMTP, alertes) | Opérateur ; registre `docs/QUALIFICATION_PRODUCTION_20261203.md` |
| P0 ops | MFA admin plateforme réellement exigé en déploiement | `KORA_PLATFORM_ADMIN_REQUIRE_MFA=true` + preuve |
| P0 ops | PRA réel isolé (pas seulement CI) | Drill autorisé hors production |
| P0 métier | Revue expert-comptable guinéen (ONECCA) | `docs/DOSSIER_EXPERT_COMPTABLE.md` |
| P1 | Gel fonctionnalités **16 décembre** puis qualification DEMO 17–20 | `docs/DECISIONS_PRODUIT_20261207.md` D7 |
| P1 | Protection de branche `main` | Permission opérateur (jamais sans GO) |
| P1 | ~~Dérive doc PLAN/CLAUDE vs import confirm + UI IA~~ | **Corrigé** (alignement docs du 11/12) |
| P2 | CSP sans `unsafe-inline` | Nonces / Report-Only |
| P2 | Phase 6 partage financement ; 2g3b photos offline | Feuille de route |
| P3 | Connecteurs MoMo/banques, PSP, multi-pays OHADA | Contrats + expert |

## Score et pilotage

| Dimension | Lecture |
|---|---|
| Qualité logicielle | CI 9/9 sur `c490ab6` ; 51 migrations ; ~182 fichiers de tests API ; 41 vitest ; 37 E2E |
| Sécurité applicative | Socle solide (RLS, BFF, crypto pièces, SCA CI) ; résidus CSP, MFA admin off, PRA non validé en prod |
| Maturité documentaire figée | **93/100** (30 nov.) — non réévaluée ici ; Excellence 99 vise 99 **sous preuves** avant le 21/12 |
| Prochaine action | Qualifier DEMO (D01–D10) + collecter PROD-1 ; **ne pas** ouvrir de clients réels sans revue expert |

## Limites explicites

- Aucun hôte de production inspecté.
- Le score 93/100 n'est pas une mesure de conformité réglementaire.
- Un GO démonstration du 21 décembre n'autorise ni production clients ni publication
  de la grille tarifaire.
