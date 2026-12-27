"""Agents IA de Kora (A03) : orchestrateur durable, registre fermé des agents, exécuteur.

Agents inscrits : A04 `pieces.preparation`, A05 `releves.rapprochement`, A06
`recouvrement.priorites`, A07 `daf.rapport_hebdo`, A08 `qualite.controle_hebdo`. Le
coupe-circuit `KORA_AI_AGENTS_ENABLED` est faux par défaut : rien ne s'exécute tant que
l'exploitation ne l'active pas et que le module « ai » du dossier n'est pas actif.
"""
