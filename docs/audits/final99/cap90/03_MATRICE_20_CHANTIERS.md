# 03 — Matrice des 20 chantiers

- **Date** : 17 décembre 2026 — **Référence** : `main` `01f5357`
- Statuts autorisés : TERMINÉ, PARTIEL, MANQUANT, EN COURS, BLOQUÉ, NON TESTÉ.

| # | Chantier | Statut | Preuve | Reste à faire |
|---|---|---|---|---|
| F01 | Exports asynchrones (API, worker) | EN COURS | PR #509 : migration 0068 up/down/up + `alembic check` OK ; 9 tests L16 ; CI verte hors API (en cours) | Fusion après CI verte |
| F02 | Écran des exports préparés | EN COURS | PR #510 : vitest 6/6, tsc, eslint ; E2E ajouté | CI puis fusion après #509 |
| F03 | Immobilisations / cessions | BLOQUÉ | Prévisualisation + proposition tracée (`asset_disposal_service.py`) ; schéma marqué « à valider par un expert-comptable guinéen » | Validation expert, puis statut « cédée » et écritures |
| F04 | Type `Money` généralisé | PARTIEL | `Money` en vigueur sur la comptabilité ; R-13-4 ouvert pour ventes/achats | Lot de contrat versionné rétrocompatible |
| F05 | Cockpit DAF | PARTIEL | L08 fusionné (`01f5357`) : engagements budgétaires dans le pilotage | Marge, BFR, DPO |
| F06 | Modélisation data | MANQUANT | Aucun modèle analytique séparé | Conception (vues ou schéma analytique) |
| F07 | Qualité / lignage data | PARTIEL | Contrôles d'import 5D1–5D2, audit chaîné | Tableau de qualité et lignage explicite |
| F08 | Import 100 000 lignes | NON TESTÉ | — | Budget de ressources hors production |
| F09 | Performance | PARTIEL | Scénarios k6 locaux antérieurs | Mesure sur pile dimensionnée |
| F10 | Passerelle IA multi-fournisseurs | BLOQUÉ | Passerelle DSIG = OCR seul (`ai/gateway.py`) ; génération Claude seule (`ai/claude.py`) | Spécification de l'API de génération DSIG |
| F11 | Assistant agentique / RAG | PARTIEL | Lots 7B–7F fusionnés, l'IA propose, l'humain valide | Après F10/F12 |
| F12 | Évaluation IA | PARTIEL | Jeu d'évaluation simulé PASS | Évaluation sur modèle réel (clé, budget) — NON TESTÉ |
| F13 | UI/UX premium | PARTIEL | Kora Premium `docs/STYLE_UI.md` §10 | Lots UX restants |
| F14 | Responsive / a11y / hors connexion | PARTIEL | E2E desktop + Pixel 5 émulé ; spec accessibilité | Test sur téléphone réel |
| F15 | Sécurité | PARTIEL | SCA 0 vulnérabilité ; gitleaks ; RLS testée | CSP sans `unsafe-inline` ; pentest externe |
| F16 | Qualité / CI | PARTIEL | API 2 468 tests, couverture 91,51 % ; 14 skips documentés | Mesure de couverture web |
| F17 | Infra OVH / PRA | BLOQUÉ | Restauration synthétique en CI (≠ PRA réel) | Autorisation + coût d'un serveur de PRA |
| F18 | SaaS / simulateur PSP | PARTIEL | Facturation d'abonnements manuelle (C02) | Choix PSP ; aucune transaction réelle |
| F19 | Qualification commerciale | PARTIEL | Demande de démo, offres versionnées | Grille tarifaire validée |
| F20 | Indépendance MakitiPlus + audit final | EN COURS | PR #511 ; aucune interconnexion dans le code | Fusion ; retrait de l'énumération dans un lot de contrat |

**Synthèse** : 0 TERMINÉ à ce stade (3 EN COURS en CI), 11 PARTIEL, 1 MANQUANT, 4 BLOQUÉ, 1 NON TESTÉ.

## Mise à jour du 18 décembre 2026

| # | Statut | Preuve |
|---|---|---|
| F01 | **TERMINÉ** | #509 fusionnée ; `main` `767532b` CI verte |
| F02 | **TERMINÉ** | #510 fusionnée (`e0db0f6`), E2E 198 réussis, test L16b sur ordinateur et mobile |
| F20 | **TERMINÉ** (lot profils) | #511 fusionnée ; retrait de l'identifiant `makitiplus` reporté à un lot de contrat versionné |
| F16 | EN COURS | #513 : couverture web mesurée (lignes 21,8 %), seuil de non-régression |
| F05 | EN COURS | #514 : recouvrement (DSO) dans le pilotage ; DPO, marge, BFR restants |

**Synthèse** : 3 TERMINÉ, 2 EN COURS, 9 PARTIEL, 1 MANQUANT, 4 BLOQUÉ, 1 NON TESTÉ.

## Mise à jour du 18 décembre 2026 (après-midi)

| # | Statut | Preuve |
|---|---|---|
| F16 | **TERMINÉ** | #513 fusionnée (`a05c248`) : couverture web mesurée à chaque CI (`make web-test`), seuils de non-régression 21/22/23/18 ; #518 fusionnée (`087a426`) : budget du job API 70 → 90 min après deux runs coupés sans test en échec |
| F05 | EN COURS | #514 (DSO dans le pilotage, `7cf87e5`) et #517 (route `/payables/kpis`, DPO, `1d140d3`) fusionnées ; #519 (DPO dans le pilotage, `9e2bb69`) fusionnée avec CI verte, E2E du parcours fournisseur compris. Marge et BFR **bloqués** sur la validation des regroupements de comptes par un expert-comptable guinéen |

Terminé ne veut pas dire suffisant : la couverture web reste basse (lignes 22 %) ; F16 est terminé au sens « mesurée et protégée contre la baisse ».

**Synthèse** : 4 TERMINÉ, 1 EN COURS, 9 PARTIEL, 1 MANQUANT, 4 BLOQUÉ, 1 NON TESTÉ.
