# 04 — Coordination parallèle (CAP 99 agentique) — 21 décembre 2026

## Constat

Deux agents travaillent en même temps sur `skaba89/kora-finance` avec le **même compte
GitHub** (`skaba89`) : on ne peut pas les distinguer par l'auteur des PR. Le 21 décembre,
entre 11 h 38 et 12 h 43 UTC :

- l'autre agent a fusionné #548 (règle Dependabot TypeScript) et #551 (npm regroupé) et a
  ouvert #547 (sécurité OCR) ;
- Claude Code a ouvert puis fermé #549 (doublon de #548), corrigé #547, rebasé et fusionné
  #529, fusionné #547, ouvert #550, #551 et #552, et dsig-ai-gateway#203.

Un même correctif a donc été fait deux fois (#548 / #549). Ce manifeste sert à l'éviter.

## Règles

1. **Avant de commencer un lot**, l'agent ajoute une ligne dans le tableau ci-dessous (PR
   de documentation ou commentaire sur la PR du lot), puis vérifie qu'aucune PR ouverte ne
   touche les mêmes fichiers (`gh pr list` + `gh pr diff --name-only`).
2. **Un worktree par agent et par lot**, branche `final99/<lot>-<description>`. On ne
   reprend jamais le worktree d'un autre agent ; pas de force-push sur la branche d'un
   autre (un commit ajouté, sans réécriture, reste possible pour réparer une CI, avec un
   commentaire sur la PR).
3. **Fusion** : squash, `--match-head-commit` avec le SHA complet, CI 9/9 verte sur ce
   SHA ; jamais de fusion d'une PR brouillon d'un autre agent.
4. **Fichiers à intégrateur unique** (conflits fréquents) : `apps/api/alembic/versions/`
   (révision attribuée au moment de la fusion, une seule tête), `apps/api/openapi.json` et
   `apps/web/src/lib/api/schema.ts` (régénérés par `./scripts/check-contract.sh --write`),
   `CLAUDE.md`, `worklog.md`, `apps/web/src/lib/i18n/{fr,en}.ts`. Conflit résolu par
   rebase de sa propre branche, jamais en écrasant le travail de l'autre.
5. **Dépôt DSIG (`dsig-ai-gateway`)** : PR en brouillon, pas de fusion par Claude
   (consigne propre à ce dépôt) ; pas de PR empilées.

## Lots en cours (à tenir à jour)

| Lot | Agent | Branche / worktree | Fichiers principaux | Base | PR | Statut |
|---|---|---|---|---|---|---|
| P01 Dependabot TypeScript | autre agent | — | `.github/dependabot.yml` | `460fd13` | #548 | fusionnée |
| P01 npm regroupé | Claude Code | `final99/p01-deps-npm`, `~/kora-wt/final99-deps-npm` | `apps/web/package*.json` | `3333360` | #551 | fusionnée (par l'autre agent) |
| P01 pip regroupé | Claude Code | `final99/p01-deps-pip`, `~/kora-wt/final99-deps-pip` | `apps/api/pyproject.toml`, `uv.lock`, `tests/test_ai_releves.py` | `3333360` | #550 | CI en cours |
| P01 / P06 catalogue | Claude Code (session du 19-12) | `docs/cap90-phase2-l02-f05d`, `~/kora-wt/docs83` | `kora/db/catalogue.py`, modèles (docstrings), `docs/CATALOGUE_DONNEES.md`, `docs/DICTIONNAIRE_KPI.md` | `3333360` | #529 | fusionnée |
| Sécurité OCR | autre agent (+ correctif CI Claude) | `fix/final99-ocr-gateway-safety-20261221` | `kora/ai/gateway.py` | `460fd13` | #547 | fusionnée |
| A01 contrat structuré | Claude Code | `final99/a01-structured-contract` (dépôt DSIG), `~/kora-wt/final99-gw-a01` | `app/gateway/{contracts,routers,structured}/`, SDK, OpenAPI | `a5e71bb` | dsig-ai-gateway#203 | brouillon, revue DSIG |
| A02 moteur structuré | Claude Code | `final99/a02-structured-provider`, `~/kora-wt/final99-a02` | `kora/ai/{provider,dsig_structured,dsig_manifest}.py`, gardes IA, `core/config.py`, `deploy/vps/` | `1f4fbf2` | #552 | brouillon, CI |
| Vague 0 documents | Claude Code | `final99/cap99-vague0-coordination`, `~/kora-wt/final99-docs` | `docs/audits/final99/cap99-agentic/` | `adcd041` | à ouvrir | en cours |
| A04 agent pièces (P01-A) | Claude Code (session du 25-12) | `final99/a04-agent-pieces`, `~/kora-wt/final99-a04` | `kora/ai/agents/{pieces,slot,executor}.py`, `ai/automation.py`, `accounting/ai_apply.py`, `api/v1/ai_agents.py`, contrat, écran `agents-ia`, i18n | `4812150` | #572 (+ #574) | fusionnée |
| A05 agent rapprochement (P01-B) | Claude Code (session du 26-12) | `final99/a05-agent-rapprochement` | `kora/ai/agents/{reconciliation,proposals,executor}.py`, `ai/automation.py` | `9fb6d6d` | #575 | fusionnée (`8a1c11c`) |
| A06 agent recouvrement (P01-C) | Claude Code (session du 26-12) | `final99/a06-agent-recouvrement` | `kora/ai/agents/{collections,executor}.py`, `worker/tasks.py` | `8a1c11c` | #576 | fusionnée (`3e78bd4`) |
| A07 agent DAF (P01-D) | Claude Code (session du 26-12) | `final99/a07-agent-daf` | `kora/ai/agents/{finance_report,executor}.py`, `worker/tasks.py` | `3e78bd4` | #577 | fusionnée (`9613f03`) |
| A08 agent qualité (P01-E) | Claude Code (session du 26-12) | `final99/a08-agent-qualite` | `kora/ai/agents/{data_quality,executor}.py`, `worker/tasks.py` | `9613f03` | #578 | fusionnée (`4989f9d`) |
| A10a centre des agents (P01-F) | Claude Code (session du 26-12) | `final99/a10a-centre-agents`, `~/kora-wt/final99-a08` | `apps/web/src/components/agents/`, page `agents-ia`, i18n | `4989f9d` | #579 | fusionnée (`786fc92`) |
| A10b-1 rejet avec motif (P01-F) | Claude Code (session du 26-12) | `final99/a10b-rejet-motif`, `~/kora-wt/final99-a10b` | migration 0074, `ai/agents/{proposals,review}.py`, `api/v1/ai_agents.py`, contrat, page `agents-ia` | `786fc92` | #580 | fusionnée (`212ca88`) |
| A10b-2 pause d'un agent (P01-F) | Claude Code (session du 26-12) | `final99/a10b2-pause-agent`, `~/kora-wt/final99-a10b` | migration 0075, `ai/agents/{pauses,executor}.py`, `api/v1/ai_agents.py`, contrat, page `agents-ia` | `212ca88` | #581 | fusionnée (`7d52556`) |
| A10b-3 état des agents (P01-F) | Claude Code (session du 27-12) | `final99/a10b3-etat-agents`, `~/kora-wt/final99-a10b` | `ai/agents/status.py`, `api/v1/ai_agents.py`, contrat, `components/agents/agents-status-panel.tsx` | `7d52556` | #582 | fusionnée (`535dd35`) |
| P10 score vérifié | Claude Code (session du 27-12) | `final99/p10-score-agents`, `~/kora-wt/final99-a10b` | `docs/audits/final99/cap99-agentic/14_*`, `13_*` | `535dd35` | à ouvrir | en cours |
| P00 pypdf | Claude Code (session du 26-12) | `final99/p00-pypdf` | `apps/api/pyproject.toml`, `uv.lock` | `4812150` | #573 | fusionnée |
| P00 SCA passerelle | Claude Code (session du 25-12) | `final99/p00-sca-exceptions` (dépôt DSIG), `~/kora-wt/final99-gw-p00` | `.github/workflows/ci.yml`, `docs/EXCEPTIONS_SCA.md`, `tests/security/test_exceptions_sca.py` | `f089e76` | dsig-ai-gateway#221 | fusionnée (par l'utilisateur) |
| A11 corpus et outil de qualification (P02) | Claude Code (session du 31-12) | `final99/a11-corpus`, `~/kora-wt/a11-qualif` | `kora/ai/qualification/`, `kora/scripts/qualification.py`, `tests/test_a11_qualification.py`, rapport `07_*` | `1b9df94` | #624 | ouverte (exécution réelle après accord et coordination) |
| A12 supervision du moteur IA (côté Kora) | Claude Code (session du 31-12) | `final99/a12-supervision`, `~/kora-wt/a12-supervision` | migration 0081, `ai/monitor.py`, `models/ai_monitor.py`, `api/v1/ai_monitor.py`, `worker/{tasks,scheduler}.py`, gabarits e-mail, page `/administration/moteur-ia`, `deploy/vps/` | `1b9df94` | à ouvrir | en cours |
| A09 questions sur les pièces (plein texte) | Claude Code (session du 31-12) | `final99/a09-documentaire`, `~/kora-wt/a09-documentaire` | migration 0082, `ai/doc_answering.py`, `attachments/ai_questions.py`, `api/v1/ai_doc_questions.py`, `components/ai/ai-doc-box.tsx`, page `assistant`, registre DSIG | `1b9df94` | à ouvrir | en cours |

Prochains lots réservés par Claude Code : A03 (orchestrateur durable, `kora/ai/agents/`,
migration à attribuer), A11 (protocole de qualification, dossier
`docs/audits/final99/cap99-agentic/07_*`). L'autre agent est invité à inscrire ses lots
ici avant de démarrer.
