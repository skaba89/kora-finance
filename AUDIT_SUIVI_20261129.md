# Audit de suivi — 29 novembre 2026 (CAB-2 clôturé, M6c10 en revue)

Prolongement de `AUDIT_SUIVI_20261128B.md` (état figé sur PR #219/#220,
référence `5fad681`). Référence courante : `main` = `ee326c7` après fusion de **#240** puis
de **#241** (M6c10, 9/9 au second tour). Périmètre : clôture du volet cabinet (CAB-1/CAB-2 :
écrans, parcours E2E, révocation de session, journaux d'audit plateforme)
et ouverture du cycle commercial minimal (activation essai → payé).
Audit réalisé depuis un bac à sable d'exécution : **aucun accès au VPS de
production ni à REC**, aucune donnée de production consultée, aucun
déploiement effectué.

## 1. CAB-2 livré (#236–#240, cinq PR, toutes 9/9 avant fusion)

| PR | Contenu | Garantie clé et preuve de test |
|---|---|---|
| #236 | Révocation effective après renouvellement de session | une session révoquée ne survit pas à un renouvellement : chaîne de cookies `kora_at`/`kora_rt`, fraîcheur `exp − now > 60 s`, redirection anonyme 307 vers `/connexion?suivant=…` |
| #237 | Écran de création d'un cabinet comptable | formulaire serveur (`POST /api/v1/firms`), retour portefeuille ; le créateur devient `CABINET_ADMIN` |
| #239 | Dossier client rattaché à son cabinet | `company.firm_id` depuis l'espace cabinet ; seul un dossier du cabinet est visible des membres |
| #238 | Parcours E2E cabinets | création, membres (ajout/retrait), interdits (403/404 croisés), états vides ; exécutés sur la pile réelle par le job E2E CI |
| #240 | Journaux d'audit du volet cabinet | `firm.created` : chaîne plateforme (`tenant_id NULL`, lu via `bind_tenant(db, None)`), payload `{"nom"}`, acteur créateur ; `firm.member_added` : payload `{"user_id", "role"}` ; **doublon → 409 sans second événement** |

Point d'ingénierie : le premier tour de #238 était rouge **à cause du
test, pas de l'app** — les cinq parcours naviguaient sans connexion
(proxy → 307 `/connexion`, champ jamais rendu). Diagnostic complet par
artefacts Playwright (rapport zip + trace : séquence `newPage`→`goto` sans
login, cookie absent), correction minimale (`registerAndLogin` en tête de
chaque parcours), second tour 9/9.

Le journal d'audit plateforme du volet cabinet est désormais intégralement
couvert : création, ajout de membre, révocation et affectations
(`firm.collaborator_assigned` déjà testé), chaîne append-only vérifiée à
chaque cas.

## 2. M6c10 — activation essai → payé (#241, fusionnée 9/9)

Troisième intervention commerciale du moteur M6, même gabarit que la
suspension (M6c6) et le renouvellement (M6c9) ; fichiers disjoints de #240
→ zéro risque de régression croisée.

| Garantie | Implémentation et preuve |
|---|---|
| Privilège minimal | migration **0035** : `GRANT UPDATE (kind)` colonne seule — dates, tenant, offre et DELETE toujours refusées (`has_column_privilege` étendu : `kind=True`, tout le reste `False`) |
| RBAC/IDOR | admin plateforme exigé (`bind_module_client`) ; licence d'un autre dossier ou inconnue → 404 ; propriétaire de dossier → 403 |
| Transitions | essai → payé = 200 `changed:true` ; double envoi = 200 `changed:false` (idempotent, sans second audit) ; essai suspendu → 422 (réactiver d'abord) ; **irréversible** (pas de retour paid → trial) |
| Audit atomique | `commercial.license_activated` (`previous_kind`, `kind`, `reason`) dans la chaîne du dossier, `verify_chain` verte après opération |
| Rien d'autre | **aucun paiement constaté**, aucune date ni offre modifiée, aucun droit comptable changé ; motifs partagés avec la suspension (3–500 car., `\0` refusé) |

Route `PUT /platform/module-clients/{client_id}/licenses/{license_id}/activation`,
contrat (`openapi.json` + types TS) régénéré — 145 chemins. Le cycle
commercial minimal est complet côté moteur : attribution → essai →
**activation** → suspension/réactivation → renouvellement, sans tarif ni
PSP (sous-lots indépendants, aucune invention de tarification).

## 3. Validation

- **#240** : ruff (check + format) verts, premier tour de CI **9/9 verts**
  (le job API rejoue la suite pytest intégrale sur la vraie base
  `kora_test` avec couverture ≥ 90 %), fusion `b5e4a9e`.
- **#241** : premier tour **7/8** — le job API a attrapé deux vraies
  fautes de test (l'app restait saine) : anti-chevauchement (second seed
  à dates décalées) et lecture d'audit sous le tenant du dossier
  (RLS fermée ; état `session.info` qui survit au rollback). Corrigé et
  prouvé en local après réparation de la pile de recette (base
  `kora_test` recréée, `btree_gist` à `kora_owner`, GRANTs du bootstrap) :
  **8/8 activation + 43/43 voisinage**, second tour **9/9**, fusion
  `ee326c7`.
- CI post-fusion de `ee326c7` relancée automatiquement (9 jobs).

## 4. Reste mis à jour

| Priorité | Item | État après CAB-2 |
|---|---|---|
| P0 | PROD-1 déploiement VPS (#204/#207/#208/#211–#220) + santé/migrations/sauvegardes/rollback | **Inchangé — action opérateur, autorisation explicite requise** |
| P0 | SEC-2 vérifier l'activation réelle du MFA admin sur l'environnement déployé | Dépend de PROD-1 |
| P0 | Protection de branche `main` (permission explicite opérateur) | À proposer ; jamais modifiée sans permission |
| P1 | ~~CAB-1 frontend espace cabinet ; CAB-2 tests séparation/révocation/journaux~~ | **Fait (#236, #237, #239, #238, #240)** |
| P1 | ~~M6c10 activation essai → payé~~ (moteur) | **Fait (#241, fusionnée 9/9)** ; reste écrans SaaS, quotas, webhooks en sous-lots indépendants |
| P1 | SAAS-1 abonnements/factures SaaS | Tarifs/entité facturante/PSP restent **bloqués métier** ; le moteur M6 avance sans eux |
| P1 | MOMO-1 imports Orange Money / MTN MoMo dédiés | Ouvert ; connecteurs réels interdits sans contrat opérateur |
| P2 | IA-1 OCR/IA contrôlé ; FIN-1 dossier de financement ; UX-1 accessibilité/réseaux lents ; HYG-1 outbox + réconciliation S3 | Ouvert |
| P3 | OHADA-1 multi-pays (**exige un professionnel qualifié du pays**) ; MOD-1 stock/immobilisations/budgets/analytique/multidevise | Ouvert/bloqué métier |

## 5. Tableau de pilotage

| Dimension | État |
|---|---|
| Maturité | **90/100** (+3 : le volet cabinet est clôturé de bout en bout — écrans, dossiers clients, parcours E2E réels, révocation de session prouvée et journal d'audit plateforme complet avec preuve de non-doublon ; et le moteur commercial M6 couvre désormais tout le cycle licence — attribution, essai, **activation essai → payé**, suspension, renouvellement — sans toucher aux droits métier, aux prix ni aux données comptables) |
| Prochaine action | PROD-1 (opérateur, autorisation requise) + protection `main` — en parallèle dev : sous-lots M6 suivants (écrans SaaS de consultation, puis quotas) et reprise des P2 |

## 6. Limites

- Le score ne vaut que pour l'état fusionné `ee326c7` et les preuves
  citées ; la CI (9 jobs) reste l'arbitre avant chaque fusion.
- La suite pytest intégrale n'a pas été rejouée en une seule passe locale
  (fenêtre d'exécution du bac à sable) ; les voisinages ciblés l'ont été
  après réparation de la pile de recette — backend PostgreSQL zombie en
  boucle CPU après un timeout (SIGKILL → crash recovery), base
  `kora_test` recréée, `btree_gist` rendue à `kora_owner` (le downgrade
  0003 la détruit : elle ne doit pas appartenir à l'admin), GRANTs du
  bootstrap réappliqués ; le job API de la CI reste l'arbitre (même
  suite, vraie base, couverture ≥ 90 %).
- Pas d'accès VPS/REC ; aucune donnée de production consultée.
- PRs ouvertes à re-vérifier à chaque session avec un jeton à périmètre
  limité, détruit après usage.
