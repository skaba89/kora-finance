# Matrice de coordination multi-agents

La matrice à jour (worktrees, propriétaires, fichiers partagés, intégrateur unique) est tenue dans
`docs/audits/final99/05_COORDINATION_MULTI_AGENTS.md`. Toute nouvelle session (Claude Code, Codex,
Cursor) y déclare son worktree, sa branche et son périmètre **avant** de modifier un fichier.
