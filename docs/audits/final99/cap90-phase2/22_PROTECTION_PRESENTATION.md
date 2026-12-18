# 22 — Protection de la présentation du 21 décembre

| Référence protégée | Valeur constatée le 18-12 (lecture seule) |
|---|---|
| Commit qualifié | `7667d75` |
| Images | `kora-demo-api:7667d75fd7ca`, `kora-demo-web:7667d75fd7ca` (worker et planificateur sur la même image API), `dsig-ai-gateway:local` |
| Projet Compose | `kora-demo` (postgres, redis, minio, api, worker, scheduler, web, ia-gateway) |
| Base | volume du conteneur `kora-demo-postgres-1` |
| Parcours | D01–D10 (`docs/DEMO_20261221_QUALIFICATION.md`) |

Engagements de la phase 2 : aucune commande dans le projet `kora-demo`, aucune reconstruction de ces étiquettes, aucune migration 0068+ sur cette base, aucun déploiement de la campagne sur cette instance. Les tests de la campagne utilisent des piles jetables portant un autre nom de projet.
