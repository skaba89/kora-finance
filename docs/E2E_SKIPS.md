# Inventaire des skips E2E Playwright

Référence : branche inventaire P15 / qualification DEMO.
Périmètre scanné : `apps/web/e2e/**/*.ts` (motifs `test.skip`, `describe.skip`,
`test.fixme`, `describe.fixme`).

Projets Playwright (`apps/web/playwright.config.ts`) : `chromium` (Desktop Chrome)
et `mobile` (Pixel 5). Aucun `test.fixme` / `describe.skip` / `describe.fixme`
n’est présent au moment de cet inventaire.

## Synthèse

| Catégorie | Occurrences | Fichiers |
|---|---:|---|
| Desktop-only (`project.name !== "chromium"`) | 4 sites | `abonnements-archivage`, `administration-licences`, `demande-demo`, `facturation-abonnements` |
| Conditionnel « vague licences » | 1 site | `administration-licences` (test activation) |
| `fixme` / `describe.skip` | 0 | — |

Les skips desktop-only excluent volontairement la console d’administration
plateforme du projet mobile. Le parcours DEMO D01–D10
(`docs/DEMO_20261221_QUALIFICATION.md`) reste couvert par d’autres specs
(connexion, tableau de bord, saisie, états, trésorerie, hors connexion, etc.)
qui **ne** skippent **pas** le mobile.

## Tableau détaillé

| Fichier | Site | Motif | Impact recette DEMO | Action proposée |
|---|---|---|---|---|
| `apps/web/e2e/abonnements-archivage.spec.ts` | Test « abonnement d'entreprise… » : `test.skip(project !== "chromium", …)` | Console des abonnements (P05-C) : ordinateur uniquement. | Hors D01–D10. L'archivage d'un dossier (même fichier) tourne aussi en mobile. | **Garder** + documenter. |
| `apps/web/e2e/administration-licences.spec.ts` | `test.beforeEach` L30–33 : `test.skip(project !== "chromium", …)` | Console admin plateforme : recette ordinateur uniquement. S’applique aux **8** tests du fichier. | Hors D01–D08. D09 porte sur la config modules (autre spec). Couverture mobile de licences absente par design. Sur `chromium`, la suite SEC-1 / M6 reste exécutée. | **Garder** + documenter (choix produit desktop-only). |
| `apps/web/e2e/administration-licences.spec.ts` | Test « activation : conversion… » L208 : `test.skip(!pret, "aucune période d'essai disponible dans la vague courante")` | Vague d’activation consommable (essai → payant définitif). Si la vague la plus récente n’a plus d’essai visible après attente 8 s, le test est sauté plutôt qu’échoué. | Pas un parcours D01–D10 métier. Risque CI : faux vert sur l’activation licence si le seed est épuisé ou une exécution précédente a consommé la vague. | **Corriger** (seed / isolation de vague / slots non consommés entre runs) **ou** documenter comme flaky connu jusqu’au correctif ; ne pas traiter comme bug de sélecteur. |
| `apps/web/e2e/demande-demo.spec.ts` | Test « reçue puis suivie… » L41 : `test.skip(project !== "chromium", …)` | Partie admin (suivi prospects) : ordinateur uniquement. | Le test « consentement obligatoire » (L26) tourne aussi en mobile. Le suivi plateforme n’est pas dans D01–D10. | **Garder** + documenter. |
| `apps/web/e2e/facturation-abonnements.spec.ts` | Unique test L11 : `test.skip(project !== "chromium", …)` | Console facturation abonnements (C02) : ordinateur uniquement. | Hors D01–D10 (facturation manuelle plateforme, pas parcours DEMO Djouma). | **Garder** + documenter. |

## Hors périmètre « skip » (noté pour éviter les faux positifs)

| Fichier | Observation |
|---|---|
| `apps/web/e2e/accessibilite-premium.spec.ts` | Lien « Skip to main content » / « Aller au contenu… » : accessibilité, **pas** un `test.skip`. |
| `apps/web/e2e/hors-connexion.spec.ts` | `test.use({ channel: "chromium", … })` pour WebCrypto / origine non sécurisée en E2E ; le test **s’exécute** (pas de skip). |
| `apps/web/e2e/tableau-de-bord.spec.ts`, `recette-finance-premium.spec.ts` | Adaptation des largeurs selon `project.name` (`mobile` vs desktop) ; pas de skip. |
| `apps/web/e2e/administration-modules.spec.ts` | Aucun `test.skip` desktop-only (asymétrie vs licences / facturation). À surveiller si la console modules doit aussi être hors mobile. |
| `apps/web/e2e/cabinets.spec.ts` | `uniqueSuffix()` : homonyme lexical, pas un skip Playwright. |

## Lien qualification DEMO

| ID DEMO | Couvert par un skip listé ? | Note |
|---|---|---|
| D01–D08 | Non | Specs métier sans `test.skip` desktop/vague. |
| D09 | Non directement | Modules : `administration-modules.spec.ts` sans skip ; licences admin skippées en mobile seulement. |
| D10 | Non | MFA / isolation : autres specs / preuves manuelles. |

Inventaire figé pour la campagne docs ; toute nouvelle occurrence de
`test.skip` / `*.fixme` sous `apps/web/e2e/` doit mettre à jour ce fichier.
