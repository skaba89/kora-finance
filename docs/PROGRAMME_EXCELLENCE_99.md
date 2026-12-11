# Programme Excellence 99 — suivi opérationnel

Jalon commercial : **21 décembre 2026**. Cible **99/100 sous preuves**.
Ce document ne certifie ni conformité réglementaire ni superiorité concurrentielle.
Référence G0 : `main` `7642ca1` (11 déc. 2026, Europe/Paris).
CI main : [48857125288](https://github.com/skaba89/kora-finance/actions/runs/48857125288) — succès.
Audit consolidé : `AUDIT_SUIVI_20261211.md`. Cadre produit : `docs/EXCELLENCE_99.md`.

## 1. Verdict G0 (audit initial)

| Contrôle | Résultat |
|---|---|
| git status | Propre sur `main` après fast-forward |
| PR ouvertes | **#425** (D07 gateway, draft, CI verte après correctif mypy `439fbe6`) |
| Alembic | 51 révisions, tête `20261209_0051_attachment_readings` |
| Fichiers tests API `test_*.py` | 182 |
| Vitest | 41 fichiers |
| E2E Playwright | 37 specs |
| Docker local (cet agent) | **Indisponible** — qualification complète via CI |
| Tests E2E skip | Desktop-only (facturation, licences admin, démo) + skip conditionnel vague licences |
| P05–P08 « C » | PR #421–#424 = **briques préparatoires** (`scope_guard`, `periods_overlap`, `normalize_axis_code`, `BudgetDimension`) — **pas** des lots terminés |

### Maturité (grille programme, scores initiaux documentés)

| Dimension | Score initial | Preuve / limite |
|---|---:|---|
| Architecture | 97 | Monorepo BFF + API + worker ; contrat OpenAPI |
| Comptabilité et finance | 95 | Phases 0–4 + TFT ; revue expert ouverte |
| Cybersécurité / multi-tenant | 96 | RLS FORCE, SCA CI ; CSP unsafe-inline ; MFA admin off |
| Tests et qualité | 97 | CI 9 jobs ; plancher couverture 90 % |
| UX/UI | 93 | Premium partiel ; WCAG objectif |
| Finance avancée | 93 | Budgets/analytique/immo livrés partiellement |
| Industrialisation SaaS | 85 | Licences + facturation manuelle ; quotas observe |
| Infrastructure | 72 | Restore drill CI ; PRA prod non validé |
| Conformité | 70 | Simulation fiscale/paie ; signature ONECCA ouverte |
| Commercialisation | 72 | Grille D10 non publiée sans GO |
| **Global arrondi** | **87** | Non recalculé tant que preuves nouvelles non consolidées |

## 2. État des 14 lots

| Lot | État | Preuve code | Reste critique |
|---|---|---|---|
| P05-C Quotas | Partiel | C01-B collaborateurs + usage lecture + stubs scope | Quotas dossiers transactionnels, UI conso, concurrence 20× |
| P06-C Facturation SaaS | Partiel | C02 factures/paiements manuels + preview + overlap stub | Chevauchement à l'émission, relances, portail, ARR/churn |
| P07-C Analytique multi-axes | Partiel | Centres + ventilations + preview + identity stub | Persistance axes, multi-axes, rapports |
| P08-C Budgets multi-dim | Partiel | Budgets/révisions/saisonnalité + catalogue dimensions (`0053`) | Rattachement aux budgets, scénarios, import |
| P09-C Fiscalité GN | Partiel | Moteur règles + revue P09 | UI simulation, calendrier, pas de taux inventés |
| P10-B Cockpits | Partiel | Dashboard + Pilotage L13 + nav permissions | Profils rôles, KPI ciblés |
| P11 Migration Sage/Odoo | Ouvert | Import CSV/FEC/XLSX + confirm DRAFT | Mapping configurable, connecteurs |
| P12 MakitiPlus / DSIG | Ouvert | — | Contrat API, idempotence, validation humaine |
| P13 Kora AI avancé | Partiel | 7A+7A-2 lecture pièces (off by default) | Suggestions comptes, assistant, jamais auto-post |
| P14 UX/conversion | Partiel | Premium lots, landing, démo | WCAG, SEO, parcours conversion |
| P15 Infra/sécu | Partiel | KF ops livrés en dépôt | PROD-1 VPS, charge, MFA admin effectif |
| P16 Industrialisation commerciale | Partiel | Offres/licences/admin | Onboarding, SLA, support |
| P17 RH/paie GN | Partiel | Moteur simulation | Registre, bulletins, portail ; pas de paie officielle |
| P18 Immobilisations cycle | Partiel | Registre + amortissements | Cessions, QR, propositions d'écritures |

## 3. Campagne en cours (11 déc.)

| Lot | Fonctionnalité | Avancement | PR | CI | Tests | Blocage |
|---|---|---:|---|---|---|---|
| G0 | Audit + document de suivi | 100 % | [#428](https://github.com/skaba89/kora-finance/pull/428) | **verte** (docs) | docs | Prête à fusionner |
| P05-C | Quota dossiers + usage | livré code | [#432](https://github.com/skaba89/kora-finance/pull/432) | relance CI | purs + PG isolation | Observe only ; échec précédent = Docker Hub |
| P06-C | Garde chevauchement factures | livré code | [#429](https://github.com/skaba89/kora-finance/pull/429) | relance CI | overlap + C02 adaptés | Échec précédent = timeout Docker Hub |
| P07-C | Persistance axes analytiques | livré code | [#431](https://github.com/skaba89/kora-finance/pull/431) | en cours | HTTP isolation + RBAC | Migration 0052 exclusive ; pas de totaux multi-axes |
| P09-C | UI simulation fiscale | livré code | [#433](https://github.com/skaba89/kora-finance/pull/433) | en cours | API + vitest + E2E | Simulation only ; CGI projet / CNSS secondaire |
| P10-B | Cockpits par profil | livré code | [#430](https://github.com/skaba89/kora-finance/pull/430) | en cours | vitest cockpit + E2E profil | CI locale absente |
| P15 | Preuves VPS / PRA réel | 0 % | — | — | — | **Opérateur / autorisation** |
| KF-15/16 | Signature expert | 0 % | — | — | — | **ONECCA externe** |

## 4. Règles de campagne

- Quotas : mode **observation** par défaut (D1) jusqu'à GO DSIG.
- Pas de paiement réel / prélèvement (D5).
- Pas de fusion sans GO produit (D8).
- Pas de déploiement production sans autorisation explicite.
- Un lot n'est « terminé » que selon §10 du brief (API+UI+tests+CI+permissions).
- Score global **non augmenté** sans preuves CI + recette.

## 5. Prochaines actions

1. Consolider les PR workers P05 / P06 / P07 / P10 dès CI verte.
2. Enchaîner P09 UI simulation (règles déjà versionnées) et P18 cession (sans inventer de règle).
3. Documenter skips E2E et qualification DEMO D01–D10.
4. Collecter PROD-1 dès autorisation opérateur.
