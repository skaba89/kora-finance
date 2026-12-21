# Programme Excellence 99 — suivi opérationnel

Jalon commercial : **21 décembre 2026**. Cible **99/100 sous preuves**.
Ce document ne certifie ni conformité réglementaire ni superiorité concurrentielle.
Référence G0 initiale : `main` `7642ca1` (11 déc. 2026). **G0 actualisé : `main` `f3f7a89`
(13 déc. 2026, merge #445), tête Alembic `0057` — voir §0.** `main` en fin de vague : `dac1dc5`
(fusions #448, #446, #443 par l'utilisateur), tête `0054`, CI verte.
Audit consolidé : `AUDIT_SUIVI_20261211.md` + §0 ci-dessous. Cadre produit : `docs/EXCELLENCE_99.md`.

## 0. G0 actualisé — 13 décembre 2026 (sprint final d'industrialisation)

### 0.1 État vérifié

| Contrôle | Résultat (13 déc.) |
|---|---|
| `main` | `f3f7a89` = référence attendue ; 1 016 fichiers ; 55 migrations ; CI [48997372089](https://github.com/skaba89/kora-finance/actions/runs/48997372089) : 9 jobs verts |
| Graphe Alembic `main` | `… 0052 → 0053 → 0056 → 0057` (tête unique `0057`) ; `0054` et `0055` réservées par #443 / #444 |
| PR ouvertes au départ | #443 et #444 seulement, toutes deux **CONFLICTING** (worklog + contrat généré), migrations parentées sur `0056` (⇒ deux têtes après fusion de `main`) |
| Autres agents | Aucun commit sur les branches #443/#444 depuis le 12 déc. 13:36 UTC ; worktrees `kora-wt-7a`, `kora-wt-login-v2` propres et inactifs (non modifiés) |
| Copie locale principale | Branche `docs/worklog-recette-20261125`, dossier non suivi `apps/web/recette-locale/` **préservé** (non touché) |
| Poste d'exécution | Docker Desktop 8 CPU / ~6 Go ; ports de la pile fixes ⇒ **une seule campagne de tests à la fois** sur ce poste ; la CI GitHub reste la porte de qualité de référence |

### 0.2 Registre des lots (vague du 13 déc.)

| Lot | Responsable | Branche | Worktree | SHA de départ | Fichiers / migrations réservés | PR | Dépendances | Tests | Prochaine action |
|---|---|---|---|---|---|---|---|---|---|
| P00-A analytique | Agent A (intégration) | `feature/p07c-ventilation-multi-axes` | `kora-wt-p07c` | `8bd513a` → `d55552c` | `0054` (rechaînée `0056` → `0057`), contrat | [#443](https://github.com/skaba89/kora-finance/pull/443) | `main` | CI : 8/9, job API annulé à 45 min **sans échec** (95 %) ; `main` après fusion : 9/9 ([49104933659](https://github.com/skaba89/kora-finance/actions/runs/49104933659)) | **Fusionnée** (11:39 UTC, par l'utilisateur) |
| P00-B quotas | Agent A | `feature/p05c-quotas-transactionnels` | `kora-wt-p05c` | `93dbe1d` → `b9d8bbd` | `0055` (provisoirement → `0057`), contrat | [#444](https://github.com/skaba89/kora-finance/pull/444) | #443 (fusionnée) | CI 9/9 avant rechaînage final ; rechaînée `0055 → 0054` sur `dac1dc5`, tête unique `0055`, contrat identique : CI 9/9 | **Fusionnée** |
| P00-C consolidation | Agent A | `qualif/integration-443-444` | `kora-wt-integ` | `d55552c` + #444 | `0057 → 0054 → 0055`, contrat consolidé | [#447](https://github.com/skaba89/kora-finance/pull/447) | #443, #444 | 8/9, API annulé à 45 min sans échec | **Fermée** (obsolète après fusion #443) |
| P09-C précision / devise | Agent C | `fix/p09c-precision-devise` | `kora-wt-p09c` | `f3f7a89` | aucune migration ; aucun changement de contrat | [#446](https://github.com/skaba89/kora-finance/pull/446) | — | CI 9/9 | **Fusionnée** |
| P15 sondes de santé | Agent F | `fix/p15-sonde-sante-proxy-commun` | `kora-wt-p15` | `f3f7a89` | `proxy.ts` (liste PUBLIC) | [#448](https://github.com/skaba89/kora-finance/pull/448) | — | CI 9/9 | **Fusionnée** ; déploiement autorisé + contrôle `kora-probe.timer` à faire |
| CI budget API | Agent F | `ci/budget-api-pytest` | `kora-wt-ci` | `dac1dc5` | `.github/workflows/ci.yml`, `Makefile` | [#449](https://github.com/skaba89/kora-finance/pull/449) | — | CI 9/9 | **Fusionnée** |
| P14 menu mobile | Agent E | `fix/p14-menu-mobile-ferme` | `kora-wt-p14` | `dac1dc5` | `company-navigation.tsx`, 8 specs E2E | [#450](https://github.com/skaba89/kora-finance/pull/450) | — | CI : **E2E 7 échecs mobiles** | Fusionnée malgré l'échec ⇒ `main` rouge ; correctif `fix/e2e-menu-mobile` |

Ordre de fusion recommandé : #446 et #448 (indépendants, sans migration) ; #443 ; puis #444 rechaînée.
`proxy.ts`, `openapi.json`, `schema.ts`, `alembic/versions/` et `i18n/*.ts` restent **sérialisés** (un seul lot à la fois).

### 0.3 Registre des migrations

| Révision | Parente sur `main` | Lot | État |
|---|---|---|---|
| `0053` budget_dimensions | `0052` | P08-C (#435) | `main` |
| `0056` registre salariés / paie simulation | `0053` | P17 (#442) | `main` |
| `0057` import_mapping | `0056` | P11 (#445) | `main` (tête) |
| `0054` analytic_axis_allocations | **`0057`** (était `0056`) | P07-C (#443) | PR, jamais appliquée sur un environnement partagé |
| `0055` commercial_scopes | `0057` sur #444 ; **`0054`** sur la cible #447 | P05-C (#444) | PR, jamais appliquée sur un environnement partagé |

Downgrade `0057` examiné : purge des lots `raw-csv`/`raw-xlsx`/`mapped` sous RLS levée **dans la même
transaction** (`transaction_per_migration=True`, DDL transactionnel PostgreSQL, verrou ACCESS EXCLUSIVE :
aucune fenêtre d'exposition), `FORCE` rétabli explicitement, objets chiffrés orphelins repris par
`reconcile_import_objects`. Écart de test : l'aller-retour `base ↔ head` s'exécute sur une base vide, la
purge de lignes réelles n'est pas exercée (test à ajouter).

### 0.4 Résultats de tests et de recette

**CI.** `main` `dac1dc5` : 9/9 ([49104933659](https://github.com/skaba89/kora-finance/actions/runs/49104933659), job API 36 min).
#444, #446, #448 : 9/9. #443, #447 : 8/9, job API **annulé** par la limite de 45 min, aucun test en échec.
Aucun test supprimé, ignoré ou assoupli.

**Budget du job API (risque R-13-9).** Durée du job : 26 min (12 déc. matin) → 43 min 24 s (12 déc. soir)
→ 45 min dépassées (#443). #449 (fusionnée) porte le budget à 70 min et affiche `--durations=25`. Sur
`main` `86c8b7c` : **2 179 tests en 33 min 54 s, test le plus lent 7,2 s**, job complet 35 min. Une première
analyse par horodatage des journaux désignait `test_l15b_demo_requests.py` : **c'était un artefact**. La
sortie de pytest est mise en tampon dans `docker compose run -T`, donc les horodatages GitHub marquent les
vidages de tampon, pas la fin des fichiers. La cause réelle est la croissance de la suite. Piste
d'optimisation après le gel : exécution parallèle (pytest-xdist) avec bases isolées.

**Recette API sur pile DEMO locale isolée** (`kora-wt-integ` = `main` `f3f7a89` + #443 + #444, jeu fictif
Djouma, script `scripts/recette-demo-api.py`) : **23/23 PASS**.

| Parcours | Résultat observé | Verdict |
|---|---|---|
| D01 | connexion dirigeant, comptable, lecteur : 200 ; dossier visible | PASS |
| D03 | brouillon équilibré créé ; déséquilibré non validable (422) ; validé n° attribué ; rejeu idempotent ; écriture validée immuable (422) | PASS |
| D04 | écriture refusée au lecteur (403) ; nombre d'écritures inchangé | PASS |
| D05 | balance `balanced=true`, totaux D=C (période 845 295 000 / 845 295 000) ; états consultables ; aucun compte non affecté ; exports Excel balance, grand livre, états | PASS |
| D10 | compte extérieur : 404 sur dossier, écritures, balance, journaux et en écriture ; sans jeton 401 | PASS |
| D11–D17 | non définis dans `docs/DEMO_20261221_QUALIFICATION.md` (seuls D01–D10 y figurent) | À DÉFINIR |

**Seconde vague (13 déc. après-midi, même pile, script `scripts/recette-demo-plateforme.py`) : 36/36 PASS.**
API lancée avec `KORA_PLATFORM_ADMIN_REQUIRE_MFA=true` ; administrateur fictif créé par
`seed_platform_recette`.

| Parcours | Résultat observé | Verdict |
|---|---|---|
| D02 | tableau de bord FR et EN à 360, 768 et 1440 px : `lang` conforme, aucun débordement horizontal (6/6) ; captures `docs/captures/recette-20261213/02-tableau-de-bord-{fr,en}-{360,768,1440}.png` | PASS (image web de la pile antérieure à #450 : menu mobile à revérifier sur `main`) |
| D06 | import refusé au lecteur (403) ; CSV valide importé (2 lignes) ; même fichier réimporté refusé (409) ; faux fichier refusé (422) ; lignes en attente, aucun rapprochement automatique ; candidat proposé, rapprochement confirmé puis annulé ; ligne ignorée ; état de rapprochement lisible par le lecteur | PASS |
| D07 | horizons 30/60/90 j ; scénarios PRUDENT et OPTIMISTE ; horizon 120 refusé (422) ; hypothèses exposées (méthode, périmètre classe 5 hors 58x) ; montants en chaînes entières ; export Excel | PASS — statut **CRITIQUE** sur le jeu démo (trésorerie d'ouverture −10 095 000 GNF, voir R-13-12) |
| D08 (API) | trois envois du même brouillon (même identifiant) : 201, 200, 200, un seul brouillon créé | PASS ; parcours navigateur couvert par `e2e/hors-connexion.spec.ts` (CI) |
| D09 | liste plateforme réservée à l'admin (dirigeant 403) ; désactivation de la trésorerie → prévision `dependency_disabled` et 403 ; révision obsolète 409 ; réactivation → prévision identique (ouverture inchangée) ; événement `module.configuration_changed` dans l'audit | PASS |
| D10 MFA admin | admin sans 2FA refusé (403) ; enrôlement avec réauthentification (mauvais mot de passe 401) ; connexion exige le second facteur ; code faux 401 ; code déjà consommé refusé (anti-rejeu) ; connexion avec TOTP valide | PASS — en production, `deploy.sh` bloque toute mise à jour si le flag n'est pas `true` ; état réel du VPS non vérifié (pas d'accès SSH) |

**Recette visuelle réelle** (Playwright, 1440 et 360 px, FR, captures dans
`docs/captures/recette-20261213/`) : tableau de bord, balance, prévision, simulation fiscale, ventes
rendus sans erreur ni débordement horizontal à 360 px. Analytique, immobilisations, paie : « Page
introuvable », car ces modules ne sont pas activés sur le dossier de démonstration ; à activer pour D11–D14 si
ces modules sont présentés.

### 0.5 Risques nouveaux ou requalifiés

| ID | Risque | Gravité | Traitement |
|---|---|---|---|
| R-13-1 | Simulation fiscale : `Number()` sur des montants jusqu'à 10^17 (perte au-delà de 2^53) | Élevée (exactitude) | #446 |
| R-13-2 | Simulation fiscale : règles GNF appliquées à un dossier XOF/EUR sans refus | Élevée (exactitude) | #446 (refus 422 côté API + écran) |
| R-13-3 | Ventes/achats : saisies `12,7`, `1e6`, > 2^53 arrondies silencieusement | Moyenne | #446 |
| R-13-4 | Contrats ventes/achats : montants en `integer` JSON (pas `Money`) ; prix unitaire encore `Math.round(Number())` | Moyenne | Lot de contrat dédié **après** #443/#444 |
| R-13-5 | E2E activation licence : skip conditionnel ⇒ faux vert | Moyenne (qualité) | #446 (échec explicite) |
| R-13-6 | Production : `/health/ready` → 307 vers `/connexion` (mode proxy commun) ⇒ sonde KF-12 inopérante | **Élevée (exploitation)** | #448 + vérification opérateur du timer |
| R-13-7 | Garde-fou `client-boundary.test.ts` > 30 s sur montage Windows (local uniquement) | Faible | Constat d'environnement ; CI Linux de référence |
| R-13-8 | CSP `unsafe-inline` toujours en production (constaté sur les en-têtes publics) | Moyenne | Inchangé (décision 2026-10-23) |
| R-13-9 | Job API CI au-delà de 45 min (annulation sans échec) : croissance de la suite (2 179 tests, 34 min) | Moyenne | #449 fusionnée (budget 70 min) ; parallélisation après le gel |
| R-13-10 | Téléphone : menu du dossier ouvert par défaut, contenu à y = 1 765 px à 360 px | Élevée (UX mobile) | #450 |
| R-13-11 | Démo : chèque postdaté de 195 000 000 GNF au débit de 4011 ⇒ trésorerie −10 095 000 et fournisseurs −156 720 000 sur le cockpit ; une avance sans facture relève plutôt du 409 | Moyenne (crédibilité démo) | Décision produit + **à valider par un expert-comptable guinéen** ; ne pas présenter le cockpit sans l'expliquer |
| R-13-12 | Tests locaux sous Windows : `HypothesisWarning` (répertoire `.hypothesis` non inscriptible via le montage) | Faible | Environnement local uniquement |

### 0.6 Maturité

**Mise à jour du 14 déc. :** score recalculé sous preuves **88/100** (87,7), voir `docs/AUDIT_MATURITE_20261214.md`.

Score global (13 déc.) **inchangé : 87/100**. Les correctifs de la vague sont en PR Draft, pas fusionnés ;
aucune qualification de recette ni de production nouvelle. Le palier 90 exige la fusion autorisée de
#443/#444, la CI verte sur `main` et les correctifs de précision intégrés (§12 du brief).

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
| P06-C Facturation SaaS | Avancé | C02 + garde (#429) + relances UI (#440) | Portail, churn, envoi auto interdit |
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
