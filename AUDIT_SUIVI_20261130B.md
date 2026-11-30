# Audit de suivi — 30 novembre 2026 (B) — quatre lots parallèles fusionnés, zéro conflit de contrat

Prolongement de `AUDIT_SUIVI_20261130.md` (référence `1bb89d3`) et du
hotfix E2E `cb18074`. Référence courante : `main` = `1e6f7a8` après fusion
de **#259** (outbox transactionnelle, HYG-1 étape 2), **#260**
(squelettes de chargement, UX-2), **#261** (couverture vitest des
composants transverses) et **#262** (cadrage M6-quotas) — trois tours de
CI indépendants en parallèle, périmètres de fichiers strictement
disjoints, **aucun des quatre lots ne touche le contrat**
(`openapi.json`/`schema.ts` intacts de bout en bout : le job
« Contrat d'API à jour » est passé quatre fois sans diff). Audit réalisé
depuis un bac à sable d'exécution : aucun accès au VPS de production ni
à REC, aucune donnée de production consultée, aucun déploiement effectué.

## 1. Le tour en un coup d'œil

| PR | Lot | Périmètre (disjoint) | Fusion |
|---|---|---|---|
| #259 | HYG-1 étape 2 — notification indissociable de l'acte métier | `apps/api` : `recovery.py`, `invitations.py`, `worker/tasks.py`, `test_email_outbox.py` | 9/9 → `80eb9a3` |
| #260 | UX-2 — squelettes de chargement des segments lourds | `apps/web` : 5 nouveaux `loading.tsx` (balance, grand-livre, ventes, achats, trésorerie) | 9/9 → `9801083` |
| #261 | Tests vitest des composants transverses | `apps/web` : 6 nouveaux fichiers `*.test.tsx`, aucun composant modifié | 9/9 → `1e6f7a8` |
| #262 | Cadrage M6-quotas (docs) | `docs/M6_QUOTAS_CADRAGE.md` uniquement | pass → `8cd5398` |

Le lot « e2e annulation d'import » prévu initialement a été **recalibré
avant toute écriture** : le parcours existe déjà (`imports.spec.ts`,
dernier test). Remplacé par la couverture vitest des composants
(`#261`) — même discipline : fichiers nouveaux uniquement.

## 2. #259 — HYG-1 étape 2 : plus aucune fenêtre de perte de notification

Le suivi précédent documentait une fenêtre résiduelle de quelques
millisecondes (crash du worker entre le commit du jeton et l'écriture de
l'outbox). Le lot la ferme et en profite pour brancher les chemins 4D
qui n'avaient **aucun** doublon durable :

| Garantie | Implémentation et preuve |
|---|---|
| Jeton et notification indissociables | `_prepare_and_deliver` écrit la ligne d'outbox dans la **même transaction** que le jeton (`prepare_password_reset`, `prepare_email_verification`, `invitations.prepare_email` ne commettent plus le chemin de succès ; le bridage garde son commit propre). Test : panne simulée de l'écriture outbox → transaction entière annulée (ni jeton, ni audit, ni ligne) |
| Relances 4D doublées | `send_sales_reminder` double l'email dans l'outbox avant l'enfilage — avant ce lot, une file Redis injoignable au tick d'envoi **perdait la relance sans trace**. Test sur chaîne réelle : file injoignable → ligne `pending` → balayage → livraison unique → `dispatched` → second balayage sans effet |
| Documents de vente doublés | `send_sales_document_email` même discipline (`_doubler_outbox`) |
| Échec de file avalé | helper partagé `_enqueue_with_outbox` — le balayage horaire rattrape, jusqu'à la lettre morte après `MAX_ATTEMPTS` |

Fenêtre résiduelle restante (documentée dans le code) : un crash entre la
création de la relance et le traitement de l'actor — la relance reste
renvoyable depuis l'historique (mécanisme existant), inchangé.

## 3. #260 et #261 — front : attente couverte, composants verrouillés

- **UX-2 (#260)** : les cinq segments serveurs lourds identifiés par
  l'audit UX (P2.1) affichent désormais `PageSkeleton` pendant le
  chargement — plus d'écran blanc sur balance, grand-livre, ventes,
  achats et trésorerie. Réutilisation pure : aucun composant ni style
  existant modifié.
- **#261** : 16 assertions vitest nouvelles verrouillent les composants
  partagés qui n'avaient aucun test : `NavLink` (`aria-current`, préfixe,
  `exact`, pré-hydratation), `SkipLink` (premier arrêt clavier),
  `DataTable` (région navigable, densités, `desktopOnly`),
  `TableDensitySelect`, `ErrorScreen` (digest confiné au bloc support,
  journal console), `EmailsDisabledNotice` (note accessible). Aucun
  comportement changé : la couverture protège les prochains refontes
  (P2.2 extraction ventes/achats).

## 4. #262 — le prochain sous-lot M6 est cadré, pas inventé

`docs/M6_QUOTAS_CADRAGE.md` pose l'option recommandée (plafonds
**nullables** portés par l'offre versionnée — `NULL` = illimité, aucun
changement de comportement tant que l'exploitation ne renseigne pas les
seuils), les garanties attendues (refus métier explicite sans jamais
couper l'accès aux données existantes, audit `commercial.quota_exceeded`,
lisibilité écrans), le découpage en trois PRs (Q1 moteur sans route →
Q2 HTTP = lot contrat exclusif → Q3 écrans) et les **questions ouvertes
pour l'opérateur** (portée, seuils, grâce). Tarifs/facturation/PSP/MoMo
restent hors périmètre (bloqués métier).

## 5. Validation

- **#259** : ruff check + format verts, mypy strict 0 erreur (4 fichiers
  modifiés) ; CI **9/9** — le job API a rejoué la suite intégrale (dont
  `test_email_outbox.py` étendu : 13 tests) sur la pile réelle, le job
  « Contrat d'API à jour » est passé **sans diff**.
- **#260** : `next typegen` + `tsc --noEmit` verts, eslint
  `--max-warnings=0` vert ; CI **9/9** (job Web réel compris).
- **#261** : vitest **16/16** nouveaux verts (6 fichiers), tsc et eslint
  verts ; CI **9/9**.
- **#262** : docs seul — le job « Périmètre modifié » a skippé les jobs
  code (mécanisme prévu), Résultat pass ; fusion directe.
- CI post-fusion relancée automatiquement sur `1e6f7a8`.

## 6. Reste mis à jour

| Priorité | Item | État après ce tour |
|---|---|---|
| P0 | PROD-1 déploiement VPS + santé/migrations/sauvegardes/rollback | **Inchangé — action opérateur, autorisation explicite requise** |
| P0 | SEC-2 activation réelle du MFA admin sur l'environnement déployé | Dépend de PROD-1 |
| P0 | Protection de branche `main` (permission explicite opérateur) | À proposer ; jamais modifiée sans permission |
| P1 | ~~HYG-1 étape 2~~ outbox dans la transaction métier + chemins 4D doublés | **Fait (#259)** |
| P1 | M6-quotas | **Cadré (#262)** : Q1 moteur prêt à ouvrir après arbitrage opérateur ; webhooks ensuite |
| P1 | SAAS-1 abonnements/factures SaaS | Toujours **bloqué métier** (tarifs, entité facturante, PSP) |
| P2 | ~~UX-2 loading segments lourds~~ | **Fait (#260)** ; reste P2.2 extraction composants ventes/achats, P2.3 bandeau de confirmation (décision produit) |
| P2 | ~~Couverture composants transverses~~ | **Fait (#261)** |
| P2 | IA-1 OCR/IA contrôlé ; FIN-1 dossier de financement | Ouvert |
| P3 | OHADA-1 multi-pays (**exige un professionnel qualifié**) ; MOD-1 | Ouvert/bloqué métier |

## 7. Tableau de pilotage

| Dimension | État |
|---|---|
| Maturité | **93/100** (+1 : l'exploitation ne peut plus perdre une notification nulle part — la fenêtre de crash est fermée et les relances/documents de vente sont désormais doublés durablement ; l'attente de chargement est couverte sur les segments lourds et les composants partagés sont verrouillés par tests, préparant la refactorisation P2.2) |
| Prochaine action | PROD-1 (opérateur, autorisation requise) + protection `main` — en parallèle dev : arbitrage M6-quotas (section 5 du cadrage) puis Q1 ; P2.2 en lot web indépendant |

## 8. Limites

- Le score ne vaut que pour l'état fusionné `1e6f7a8` et les preuves
  citées ; la CI (9 jobs) reste l'arbitre avant chaque fusion.
- La fenêtre résiduelle entre création d'une relance et traitement de
  l'actor n'est pas couverte (crash process en millisecondes) : la relance
  reste renvoyable depuis l'historique.
- Le cadrage M6-quotas n'implémente rien : les seuils et la portée exigent
  une décision opérateur avant Q1.
- Pas d'accès VPS/REC ; aucune donnée de production consultée.
- PRs ouvertes à re-vérifier à chaque session avec un jeton à périmètre
  limité, détruit après usage.
