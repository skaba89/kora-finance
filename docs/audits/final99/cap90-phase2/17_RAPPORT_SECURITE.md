# 17 — Sécurité (P2-15) — point du 19 décembre 2026

| Champ | Valeur |
|---|---|
| SHA | `main` `d562de8` |
| Responsable | Claude VPS |

## CSP : `unsafe-inline` pour les scripts

Constat : `script-src 'self' 'unsafe-inline'` (`apps/web/src/proxy.ts`), choix documenté le 2026-10-23 : avec Cache Components, la coquille statique est produite au build et ne peut pas porter un nonce par requête.

| Option | Effet | Coût |
|---|---|---|
| A. Nonce par requête | supprime `unsafe-inline` pour les scripts | toutes les pages deviennent dynamiques : plus de coquille statique, temps de réponse et charge du serveur en hausse ; à mesurer |
| B. Empreintes (SRI / hash) | supprime `unsafe-inline` sans rendu dynamique | encore expérimental dans Next.js 16 |
| C. Statu quo documenté | inchangé | risque résiduel maîtrisé par l'échappement React (aucun `dangerouslySetInnerHTML`) |

**Décision attendue du propriétaire.** Recommandation : C jusqu'à la stabilisation de B ; A seulement après mesure de performance en recette. `style-src 'unsafe-inline'` reste nécessaire (styles en ligne des composants).

## Rappel

Les scans en CI (gitleaks, pip-audit, npm audit, SBOM, scan d'images) restent actifs. Un scan automatisé n'est pas un pentest : le pentest externe reste à décider (dépense).
