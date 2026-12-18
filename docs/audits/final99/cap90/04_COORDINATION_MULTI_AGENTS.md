# 04 — Coordination multi-agents

- **Date** : 17 décembre 2026

## Règles appliquées

- Un worktree par lot ; aucune intervention dans les worktrees d'autres agents (`kora-wt-ia` notamment).
- Aucun `reset --hard`, aucun force-push, aucune suppression de worktree.
- Les PR empilées sont déclarées (#510 sur la branche de #509) et reciblées sur `main` après fusion de la base.
- Exécution séquentielle des suites Docker lourdes (mémoire du poste : deux surveillances de fond ont été arrêtées par le système pendant la campagne ; elles n'ont pas été relancées).

## Worktrees utilisés par cette campagne

| Worktree | Branche | Objet |
|---|---|---|
| `kora-wt-final99-maj` | `feat/l16-exports-asynchrones`, `feat/l16b-exports-ecran` | F01, F02 |
| `kora-wt-f20` | `fix/f20-independance-makitiplus` | F20 |
| `kora-wt-cap90` | `docs/final99-cap90` | Livrables CAP 90 |
| `kora-wt-docs` | — | Pile Docker partagée (postgres, storage, redis, mailpit) utilisée en lecture pour les tests |

## Événements observés

- La PR #506 a été fusionnée dans la branche de #505, puis #505 dans `main`, depuis le compte de l'utilisateur : constaté, non initié par cet agent.
- Une exécution CI de #505 a échoué sur une coupure réseau du runner (`github.com:443`) ; seuls les jobs échoués ont été relancés (`gh run rerun --failed`), verts ensuite.
