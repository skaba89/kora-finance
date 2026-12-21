# 01 — Audit actualisé (campagne CAP 90)

- **Date** : 17 décembre 2026
- **Référence** : `main` `01f5357`, CI run 50132719765 (n° 1258), 9/9 jobs verts
- **Démonstration du 21 décembre** : release qualifiée `7667d75` (`docs/DEMO_20261221_QUALIFICATION.md`), **non modifiée** par cette campagne

## Commandes exécutées

```
git fetch origin ; git log --oneline -3 origin/main ; git worktree list
gh pr list --state open ; gh pr view 509 --json statusCheckRollup
gh run view 50132719765 --log   # extraction des compteurs de tests
git grep -n -i makiti origin/main
```

## État vérifié de `main` (`01f5357`)

| Suite | Résultat réel |
|---|---|
| API (pytest) | 2 468 réussis, 0 échec ; couverture 91,51 % (seuil 90 %) |
| Web (vitest) | 307 réussis |
| E2E (Playwright) | 196 réussis, 14 ignorés, 0 échec |
| SCA | 0 vulnérabilité connue (Python et npm) |

## Travaux actifs au démarrage

| PR | Objet | État au démarrage |
|---|---|---|
| #509 | L16a exports asynchrones (API, worker, migration 0068) | CI en cours |

Aucune autre PR ouverte. Les worktrees d'autres agents (`kora-wt-ia`, etc.) n'ont pas été touchés.

## Constats nouveaux de la campagne

- **IA** : la passerelle DSIG n'est utilisée que pour l'OCR (`POST /v1/documents/extract`, `kora/ai/gateway.py`). La génération (7B–7F) passe uniquement par Claude (`kora/ai/claude.py`), désactivée par défaut. Aucune spécification d'un point de génération de la passerelle n'existe dans le dépôt.
- **MakitiPlus** : seule trace, l'identifiant de module `makitiplus` non publié (`released=False`), sans code ; il figurait dans le profil web « commerce » (corrigé par #511).
- **Cessions** : prévisualisation et proposition tracée existent ; ni statut final ni écriture, volontairement, faute de validation du schéma 654/754 vs 81/82 par l'expert-comptable.
- **14 E2E ignorés** : tous « ordinateur uniquement » sur des consoles d'administration (`docs/E2E_SKIPS.md`), aucun dans D01–D10.

## Limitations

Aucune action sur la production, le VPS ou des données réelles. Les mesures de performance, le PRA réel, les appels réels à Claude et les tests sur téléphone n'ont pas été exécutés.
