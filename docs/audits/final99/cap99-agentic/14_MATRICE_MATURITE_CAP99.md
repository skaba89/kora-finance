# 14 — Matrice de maturité (CAP 99 agentique, P10) — 27 décembre 2026

- **Référence** : `main` `535dd35` (#582), CI run 52031746134 entièrement verte : 9/9, dont
  API 2 754 tests (couverture 91,63 %, seuil 90 %), Web 346 tests et build, E2E sur la pile
  complète, restauration synthétique, SCA, contrat, gitleaks.
- **Règle inchangée.** Un point n'est attribué que sur l'une de ces preuves :
  - du code fusionné, avec une CI verte sur le SHA de référence ;
  - une mesure datée ;
  - une recette datée.

  Une fonctionnalité désactivée par défaut compte comme **livrée et testée**, jamais comme
  **exploitée**. Rien n'est déployé en production depuis le 19-12.
- Mesure locale du 27-12 (Vitest + v8, même SHA) : couverture web de 23,81 % en
  instructions, 20,39 % en branches.

| Axe | Barème | 19 déc. | 27 déc. | Preuve du changement | Ce qui manque encore |
|---|---:|---:|---:|---|---|
| Fonctionnalités financières | 25 | 23 | **24** | Imputation multi-comptes (#527, migration 0070) et marge commerciale et BFR dans le pilotage (#528) : deux des trois manques sont comblés | Cessions finales : validation par l'expert-comptable |
| Intégrité comptable | 15 | 13 | 13 | — | Revue de l'expert-comptable. Dette P02 : 58 montants encore en entier JSON dans le contrat, en baisse, garde-fou en CI |
| Sécurité et multi-tenant | 15 | 13 | 13 | — (#547 durcit l'OCR, #573 corrige une CVE : maintien, pas un manque comblé) | CSP (décision), pentest |
| Qualité logicielle | 10 | 8 | 8 | — (web 21,8 % → 23,8 % : insuffisant pour un point) | Couverture web |
| UI/UX | 10 | 8 | 8 | — (écran Agents IA lisible, #579 : pas d'audit) | Audit WCAG externe, essai sur téléphone réel |
| Data Engineering | 7 | 6 | **7** | Catalogue des 98 tables généré et vérifié en CI, dictionnaire des KPI (#529) ; dictionnaire confronté au code et registre Alembic complet (#565, tests vérifiés par erreurs volontaires) | Marts finance et lignage par indicateur : améliorations, pas des manques de la grille |
| Infrastructure | 8 | 4 | 4 | — | PRA réel, test d'alerte (accès à la production requis) |
| Performance | 5 | 3 | 3 | — | Mesures en recette, import de 100 000 lignes |
| IA | 2 | 2 | 2 | Axe déjà au maximum | Évaluation réelle des modèles (A11, Contabo) : non faite, l'axe ne la compte pas |
| Commercial | 3 | 1 | 1 | — | Tarifs, PSP, CGV |
| **Total** | **100** | **81** | **83** | | |

**Score vérifié au 27 décembre : 83/100.**

Seuils du programme :

| Seuil | État |
|---|---|
| 90 | non atteint |
| 95 | non atteint |
| 99 | non atteint |

**Verdict : pas de GO.**

## Ce que la campagne agentique a livré, et pourquoi le score ne monte presque pas

Livré et fusionné entre le 21-12 et le 27-12, chaque PR avec 9/9 sur son SHA de tête :

| Lot | PR | Contenu |
|---|---|---|
| A02 | #552 | moteur des sorties structurées au choix (`claude` / `dsig` / `disabled`) |
| A03 | #566, #568, #570, #571 | orchestrateur durable : bail, réessais, lettre morte, budgets ; outils fermés, propositions et revue humaine, API et écran |
| A04–A08 | #572, #574, #575–#578 | cinq agents : pièces, rapprochement, recouvrement, rapport DAF, qualité. Seul A04 utilise un modèle. |
| A10 | #579–#582 | centre de contrôle : vues lisibles, effets, catalogue, rejet avec motif, pause par dossier, état et mode dégradé explicite |
| 7F3 | #558 | relances rédigées par l'IA, désactivées par défaut |
| P02, P06 | #556, #560, #565 | dette des montants en entier, dictionnaire des KPI vérifié |
| P00 | #550, #551, #573 | dépendances regroupées, CVE pypdf |

L'axe IA est plafonné à 2 points et les avait déjà. La campagne agentique ne fait donc
**pas** monter le score, et nous ne gonflons pas la grille pour qu'elle le fasse. Les deux
points gagnés viennent des lots fonctionnels et data, livrés en parallèle.

**Risque, pas gain.** Les agents ajoutent du code d'orchestration, une surface d'API et
quatre migrations (0072 à 0075). Garde-fous en place :
- tout est désactivé par défaut (`KORA_AI_AGENTS_ENABLED=false`, module du dossier, choix du
  dossier) ;
- la RLS s'applique ;
- les décisions humaines sont auditées.

Recette d'activation à faire avant toute mise en service : voir plus bas.

## Lots du programme non faits (bloqués, sans accord)

| Lot | Raison | Ce qu'il faut |
|---|---|---|
| A09 assistant documentaire (RAG) | exige des embeddings bge-m3 qualifiés, et donc A11 | accord pour Contabo |
| A11 qualification des modèles | essais réels de qwen3:8b, qwen3:4b et bge-m3 sur Contabo (protocole : rapport 07) | accord pour Contabo |
| A12 liaison inter-VPS et SRE | touche les serveurs, le tunnel et la supervision | accord |
| Tableau d'administration multi-dossiers | le SUPER_ADMIN n'a pas accès aux données des dossiers (décision du 2026-10-23) | décider d'une vue agrégée sans donnée de dossier |
| E2E de l'écran Agents IA | les agents sont coupés dans la pile E2E : un parcours doit les activer dans la seule pile de test | à écrire (aucun accès requis) |

## Pour gagner des points, par ordre de rendement

1. **Couverture web**, Qualité, +1 à +2 : tests des composants synchrones restants. Faisable
   sans aucun accès.
2. **PRA réel et test d'alerte**, Infrastructure, jusqu'à +4 : il faut un accord pour une
   restauration sur un hôte de recette et le déclenchement d'une alerte de test.
3. **Mesures de performance en recette, import de 100 000 lignes**, Performance, +2 : il
   faut une pile de recette, pas le VPS partagé.
4. **Revue de l'expert-comptable**, Intégrité, Fonctionnalités et Data : +3 au plus.
5. **CSP et pentest**, Sécurité, +2 : une décision et un prestataire.
6. **Commercial**, +2 : tarifs, CGV, PSP (dépense et décision).
7. **UI/UX**, +2 : audit WCAG externe, essai sur téléphone réel.

## Recette d'activation des agents (avant toute mise en service, sur accord)

Sur une pile de recette, jamais en production :
1. Mettre `KORA_AI_AGENTS_ENABLED=true`, activer le module du dossier de test et choisir
   ses déclenchements.
2. Vérifier l'état des agents dans `/agents-ia` : plage horaire, quota, moteur.
3. Déposer une pièce, importer un relevé, attendre un lundi simulé.
4. Décider chaque proposition : approuver, rejeter avec motif, prendre connaissance.
5. Mettre un agent en pause puis le reprendre.
6. Relire le journal d'audit.
