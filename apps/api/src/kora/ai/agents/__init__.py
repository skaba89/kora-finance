"""Agents IA de Kora (A03) : orchestrateur durable, registre fermé des agents, exécuteur.

Aucun agent n'est enregistré par défaut, et le coupe-circuit `KORA_AI_AGENTS_ENABLED`
est faux : ce paquet ne fait rien tant qu'un lot suivant (A04…) n'y inscrit pas un
agent et que l'exploitation ne l'active pas.
"""
