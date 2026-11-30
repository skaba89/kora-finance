# Audit de suivi — 30 novembre 2026 (écran d'activation + outbox durable, deux lots parallèles)

Prolongement de `AUDIT_SUIVI_20261129.md` (référence `ee326c7`, clôture
M6c10 côté moteur). Référence courante : `main` = `1bb89d3` après fusion
de **#254** (outbox durable des emails, HYG-1/KF-22) puis de **#255**
(écran d'activation essai → payé, M6c10-UI) — **chacune 9/9 avant
fusion**. Périmètre : fermer le gap écran du cycle commercial (l'écran
rattrape le moteur) et le point P2 d'hygiène HYG-1 (aucune notification
perdue à la frontière base/file). Audit réalisé depuis un bac à sable
d'exécution : aucun accès au VPS de production ni à REC, aucune donnée
de production consultée, aucun déploiement effectué.

## 1. Deux lots parallèles, zéro conflit, zéro régression

| PR | Périmètre | Fichiers | Garantie clé |
|---|---|---|---|
| #254 | API/worker/email (migration 0036, service outbox, acteurs, planificateur, tests) | `apps/api` uniquement | scénario KF-22 exécuté de bout en bout sur la pile de recette réelle : file coupée entre commit et enfilage → notification persistée puis livrée **une seule fois** et confirmée durablement |
| #255 | Console web (action serveur, composant, page licences, seed recette, e2e) | `apps/web` + script seed `apps/api` (disjoint de #254) | conversion essai → payé opérable depuis l'écran : idempotence `changed:false`, suspendu → 422, **aucun paiement enregistré**, motif 3–500 audités, confirmation native sur l'irréversibilité |

Les contrats restent inchangés des deux côtés (#254 n'ouvre aucune route ;
#255 consomme la route déjà publiée en `openapi.json`/`schema.ts` par
#241) : aucun conflit de contrat possible entre les deux lots.

## 2. HYG-1 — outbox durable des emails (#254, fusionnée 9/9)

| Garantie | Implémentation et preuve |
|---|---|
| Aucune notification perdue | `_prepare_and_deliver` écrit `email_outbox` (doublon JSONB du message, même forme que la file Dramatiq) avant l'enfilage ; un échec de file est **avalé et rattrapé** par le balayage du planificateur |
| Livraison une seule fois | confirmation `dispatched` posée par `deliver_email` après `sender.send` ; `sweep_pending` ne re-enfile que les `pending` plus anciens que le délai de sécurité (120 s) ; un second balayage après confirmation ne livre rien (testé) |
| Plafond et lettres mortes | après **20 enfilements sans confirmation** (≈ 20 h de ticks horaires), la ligne passe `dead` sans nouvel essai et une alerte est journalisée pour exploitation |
| Concurrence maîtrisée | `FOR UPDATE SKIP LOCKED` + lots bornés (50) : deux balayages simultanés se partagent les lignes sans doublon de tour |
| Ajout seul | `REVOKE DELETE, TRUNCATE ON email_outbox FROM kora_app` (migration 0036) : une lettre morte reste consultable, la purge est un choix d'exploitation, jamais un effet de bord applicatif |
| Compatibilité | messages sans `outbox_id` (pré-outbox) livrés sans écriture ; aucun service `prepare_*` modifié ; `enqueue_best_effort` côté routes inchangé |

Point d'ingénierie (attrapé par les tests, pas par la CI) : les acteurs
Dramatiq ouvrent leurs propres sessions — sans `commit` explicite, le
rollback implicite à la fermeture perdait `attempts`, les lettres mortes
et les confirmations `dispatched` (le balayage aurait re-enfilé les
mêmes messages indéfiniment). Corrigé et couvert par le scénario KF-22.

## 3. Écran d'activation essai → payé (#255, fusionnée 9/9)

Le cycle commercial minimal est désormais **complet de bout en bout** :
attribution → essai → **activation depuis l'écran** → suspension/
réactivation → renouvellement, sans tarif ni PSP.

- `activateLicenseAction` (server action) : `PUT …/activation`, erreurs
  API affichées (422 « réactivez avant »), `refresh()` après succès.
- `LicenseActivationForm` : gabarit suspension (motif obligatoire
  3–500, mêmes bornes que l'API), confirmation native explicite (« la
  conversion est définitive, aucun retour à l'essai, aucun paiement »).
- Période d'essai suspendue : note FR/EN « Réactiver la période avant de
  la convertir. » (le moteur refuse le 422, l'écran prévient avant).
- Seed recette : la conversion étant **définitive**, les dossiers
  « A Recette Licences Activation {n} » sont des vagues consommables —
  le seed crée une nouvelle vague uniquement si aucune période d'essai
  du préfixe n'est disponible (croissance d'un dossier par consommation,
  pas par exécution) ; le parcours E2E ouvre la vague la plus récente
  (tri alphabétique ≠ numérique : maximum numérique calculé) et **skip
  proprement** si la vague courante est déjà consommée (résilience CI).

## 4. Validation

- **#254** : pile de recette réelle (PostgreSQL 54330 / Redis 63790 /
  S3 moto) reconstruite après recyclage du bac à sable — la roue
  `pgserver` ne livre plus `btree_gist` : module **recompilé depuis les
  sources officielles 16.2** contre le `pg_config` embarqué (le .so PGDG
  16.15 était incompatible : symbole `pg_mblen_range` absent du serveur
  16.2). `test_email_outbox.py` **11/11**, voisinage **87 verts** (worker
  imports/relances, audit, licences activation/suspension/routes,
  emails ; les 2 erreurs `test_email_smtp` exigent Mailpit du compose
  CI, préexistantes), ruff verts, **mypy strict 0 erreur** ; premier tour
  CI **9/9**, fusion `642039d`.
- **#255** : vitest **13/13** (4 nouveaux : bornes du motif, confirmation,
  annulation, erreur API), `next typegen` + `tsc --noEmit` verts,
  eslint 0 erreur, ruff + mypy verts sur le seed modifié ; premier tour
  CI **9/9** (job E2E réel compris), fusion `1bb89d3`.
- CI post-fusion relancée automatiquement sur `1bb89d3`.

## 5. Reste mis à jour

| Priorité | Item | État après ce lot |
|---|---|---|
| P0 | PROD-1 déploiement VPS (#204/#207/#208/#211–#220) + santé/migrations/sauvegardes/rollback | **Inchangé — action opérateur, autorisation explicite requise** |
| P0 | SEC-2 vérifier l'activation réelle du MFA admin sur l'environnement déployé | Dépend de PROD-1 |
| P0 | Protection de branche `main` (permission explicite opérateur) | À proposer ; jamais modifiée sans permission |
| P1 | ~~M6c10 activation essai → payé~~ moteur **et écran** | **Fait (#241 moteur, #255 UI)** ; reste sous-lots M6 : quotas, webhooks (indépendants) |
| P1 | SAAS-1 abonnements/factures SaaS | Tarifs/entité facturante/PSP restent **bloqués métier** |
| P1 | MOMO-1 imports Orange Money / MTN MoMo | Ouvert ; connecteurs réels interdits sans contrat opérateur |
| P2 | ~~HYG-1 outbox + réconciliation S3~~ | **Fait côté outbox (#254)** ; la réconciliation d'objets S3 reste couverte par le balayage existant (`reconcile_import_objects`), l'étape 2 (hook outbox dans les services `prepare_*` pour la fenêtre crash process en millisecondes) reste possible |
| P2 | IA-1 OCR/IA contrôlé ; FIN-1 dossier de financement ; UX-1 accessibilité/réseaux lents | Ouvert |
| P3 | OHADA-1 multi-pays (**exige un professionnel qualifié du pays**) ; MOD-1 stock/immobilisations/budgets/analytique/multidevise | Ouvert/bloqué métier |

## 6. Tableau de pilotage

| Dimension | État |
|---|---|
| Maturité | **92/100** (+2 : le cycle commercial minimal est opérable depuis l'interface — l'écran d'activation complète le moteur sans toucher aux prix ni aux droits comptables ; et le risque d'exploitation le plus visible côté notifications (email perdu à la frontière base/file, KF-22) est fermé avec preuve de livraison unique et lettres mortes exploitables) |
| Prochaine action | PROD-1 (opérateur, autorisation requise) + protection `main` — en parallèle dev : sous-lots M6 suivants (quotas, puis webhooks) et reprise des P2 restants (UX-1 en tête) |

## 7. Limites

- Le score ne vaut que pour l'état fusionné `1bb89d3` et les preuves
  citées ; la CI (9 jobs) reste l'arbitre avant chaque fusion.
- La suite pytest intégrale n'a pas été rejouée en une seule passe
  locale (fenêtre d'exécution du bac à sable) ; le voisinage ciblé l'a
  été sur la vraie pile, le job API de la CI (suite intégrale, vraie
  base, couverture ≥ 90 %) a arbitré les deux fusions.
- La fenêtre résiduelle de perte (crash du processus worker **entre** le
  commit du jeton et l'écriture de l'outbox, quelques millisecondes)
  n'est pas couverte par l'étape 1 : elle exigerait d'écrire l'outbox
  dans la transaction des services `prepare_*` (étape 2, PR indépendante
  possible).
- Pas d'accès VPS/REC ; aucune donnée de production consultée.
- PRs ouvertes à re-vérifier à chaque session avec un jeton à périmètre
  limité, détruit après usage.
