# Programme Excellence 99 — suivi opérationnel

Jalon commercial : **21 décembre 2026**. Cible **99/100 sous preuves**.
Ce document ne certifie ni conformité réglementaire ni superiorité concurrentielle.
Référence G0 : `main` `7642ca1` (11 déc. 2026, Europe/Paris).
`main` courant : `7f88aab` (merge P08-C #435). Alembic tête : `0053` `budget_dimensions`.
Audit consolidé : `AUDIT_SUIVI_20261211.md`. Cadre produit : `docs/EXCELLENCE_99.md`.

## 1. Verdict G0 (audit initial)

| Contrôle | Résultat |
|---|---|
| git status | Propre sur `main` après fast-forward |
| PR ouvertes | Voir §3 (vague 1 + vague 2) |
| Alembic | Tête `20261211_0053_budget_dimensions` (`0054` réservée, non attribuée) |
| Docker local (cet agent) | **Indisponible** — qualification complète via CI |
| Tests E2E skip | Inventoriés dans `docs/E2E_SKIPS.md` — desktop-only (facturation, licences admin, démo) + skip conditionnel vague licences ; 0 `fixme` / `describe.skip` |
| P05–P08 « C » | Briques préparatoires mergées ; tranches produit en PR / livrées |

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
| P05-C Quotas | Partiel | Usage dossiers observe (#432) | UI conso, enforce (GO DSIG), concurrence 20× |
| P06-C Facturation SaaS | Avancé | C02 + garde chevauchement (#429) + relances UI (vague 2) | Portail, churn, envoi auto interdit |
| P07-C Analytique multi-axes | Avancé | Axes persistés `0052` (#431) | Totaux multi-axes, rapports croisés |
| P08-C Budgets multi-dim | Tranche livrée | Catalogue dimensions `0053` (#435 mergée) | Rattachement budgets, scénarios, import |
| P09-C Fiscalité GN | Avancé | Simulation UI (#433 mergée) + calendrier (#434) | Validation règles ; pas de taux inventés |
| P10-B Cockpits | Livré tranche | Cockpits par profil (#430 mergée) | Recette multi-rôles, KPI cabinet |
| P11 Migration Sage/Odoo | Ouvert | Import CSV/FEC/XLSX + confirm DRAFT | Mapping configurable, connecteurs |
| P12 MakitiPlus / DSIG | Ouvert | — | Contrat API, idempotence, validation humaine |
| P13 Kora AI avancé | En cours | 7A+7A-2 + suggestions comptes (#439, jamais auto) | Assistant ; jamais auto-post |
| P14 UX/conversion | En cours | Premium + WCAG parcours critiques (#441) | SEO, conversion |
| P15 Infra/sécu | Partiel | KF ops + inventaire skips E2E (#437 mergée) | PROD-1 VPS, charge, MFA admin |
| P16 Industrialisation commerciale | Partiel | Offres/licences/admin | Onboarding, SLA, support |
| P17 RH/paie GN | Partiel | Moteur simulation | Registre, bulletins ; pas de paie officielle |
| P18 Immobilisations cycle | En cours | Preview/proposition cession (#436, jamais posté) | Statut cédée (`0054` après expert) |

## 3. Campagne — vague 1 (encore ouverte)

`main` = `7f88aab`. **Aucune migration concurrente** (`0054` non attribuée).

| Lot | Fonctionnalité | Avancement | PR | CI | Tests | Blocage |
|---|---|---:|---|---|---|---|
| G0 | Audit + suivi | 100 % | [#428](https://github.com/skaba89/kora-finance/pull/428) | **mergée** | docs | — |
| P06-C | Garde chevauchement | 100 % tranche | [#429](https://github.com/skaba89/kora-finance/pull/429) | **mergée** | overlap | — |
| P07-C | Axes `0052` | 100 % tranche | [#431](https://github.com/skaba89/kora-finance/pull/431) | **mergée** | HTTP/RBAC | — |
| P10-B | Cockpits profils | 100 % tranche | [#430](https://github.com/skaba89/kora-finance/pull/430) | **mergée** | vitest+E2E | Recette visuelle |
| P09-C | Simulation fiscale UI | 100 % tranche | [#433](https://github.com/skaba89/kora-finance/pull/433) | **mergée** | API+E2E | — |
| P08-C | Dimensions budgets `0053` | 100 % tranche | [#435](https://github.com/skaba89/kora-finance/pull/435) | **mergée** | HTTP | Rattachement plus tard |
| P05-C | Quota dossiers observe | livré code | [#432](https://github.com/skaba89/kora-finance/pull/432) | post-rebase | purs+isolation | Hold merge (D8) |
| P09-D | Calendrier / préparatoire | livré code | [#434](https://github.com/skaba89/kora-finance/pull/434) | post-rebase #435 | API+E2E | Hold merge ; 0 migration |
| P18 | Cessions preview | livré code | [#436](https://github.com/skaba89/kora-finance/pull/436) | post-rebase #435 | purs+HTTP | Hold merge ; 0 migration |
| P15 | Inventaire skips E2E | 100 % docs | [#437](https://github.com/skaba89/kora-finance/pull/437) | **mergée** | `E2E_SKIPS.md` | D01–D10 à qualifier |
| P15 | Preuves VPS / PRA réel | 0 % | — | — | — | **Opérateur** |
| KF-15/16 | Signature expert | 0 % | — | — | — | **ONECCA** |

## 3bis. Campagne — vague 2 (parallèle, isolation stricte)

Lancée 11 déc. soir (Europe/Paris). VMs cloud séparées. Règles anti-conflit :

- **Une seule** branche autorisée à toucher `openapi.json` / `schema.ts` : **P13**.
- **Zéro** migration Alembic dans cette vague (`0054` reste libre).
- P06 = UI admin uniquement (réutilise APIs billing existantes).
- P14 = frontend + note WCAG (pas d’API).
- Docs E2E = documentation (#437 mergée).

| Lot | Fonctionnalité | Branche | Worker | OpenAPI | Migration |
|---|---|---|---|---|---|
| P13 | Suggestions comptes lecture | `cursor/p13-account-suggestions-db87` | bc-3cc99a8a… | **oui (seul)** | non |
| P14 | WCAG parcours critiques | `cursor/p14-wcag-critical-db87` | bc-f34afc54… | non | non |
| P06-C | Relances SaaS (préparation UI) | `cursor/p06c-billing-reminders-ui-db87` | bc-21cc76ff… | non (cible) | non |
| Docs | Inventaire skips E2E | `cursor/p15-e2e-skips-inventory-db87` | bc-5ef45b55… | non | **mergée #437** |

## 4. Règles de campagne

- Quotas : mode **observation** par défaut (D1) jusqu'à GO DSIG.
- Pas de paiement réel / prélèvement (D5).
- Pas de fusion sans GO produit (D8).
- Pas de déploiement production sans autorisation explicite.
- Un lot n'est « terminé » que selon §10 du brief (API+UI+tests+CI+permissions).
- Score global **non augmenté** sans preuves CI + recette.
- Parallelisme : fichiers contrat et Alembic **sérialisés** ; worklog/PROGRAMME en append.

## 5. Prochaines actions

1. Attendre CI verte puis GO merge : #432 → #434 → #436 (ordre recommandé).
2. Consolider vague 2 dès PR ouvertes (P13 → puis les UI/docs).
3. ~~Documenter skips E2E~~ → fait (`docs/E2E_SKIPS.md`). Reste : qualification DEMO D01–D10.
4. Après merges : ne lancer une migration `0054` que pour un lot unique (P18 statut cédée **après** validation expert).
5. Collecter PROD-1 dès autorisation opérateur.
