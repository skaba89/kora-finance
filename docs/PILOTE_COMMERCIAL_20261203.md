# Pilote commercial KFG — 2026-12-03

Préparation uniquement, sans activation commerciale ni certification.
Références : docs/DOSSIER_EXPERT_COMPTABLE.md, docs/M6_QUOTAS_CADRAGE.md,
docs/PLAN.md, CLAUDE.md, AUDIT_SUIVI_20261130.md.

## Parcours de recette (données fictives, environnement DEMO isolé)

| Scénario | Critère de réussite | Preuve |
|---|---|---|
| Inscription et invitation | accès au seul dossier autorisé, email reçu | À collecter |
| MFA et rôles | refus des opérations interdites, accès légitime conservé | À collecter |
| Cabinet | deux dossiers distincts, changement de contexte sans fuite | À collecter |
| Comptabilité | balance équilibrée, bilan et résultat rapprochés | À collecter |
| Vente et achat | facture, règlement, avoir, comptabilisation, audit | À collecter |
| Import | précontrôle CSV/FEC/XLSX, refus anomalie, aucun doublon | À collecter |
| Licence | essai, activation, suspension, réactivation, renouvellement | À collecter |
| Mobile | connexion KFG, navigation FR/EN, clavier, réseau faible | À collecter |
| Sortie | exports autorisés, récupération des données et révocation accès | À collecter |

Ne pas présenter un précontrôle comme un import exécuté. Ne pas enregistrer un
paiement fictif comme réel. Aucun connecteur opérateur sans contrat.

## Arbitrages à valider avant Q1

Proposition : plafonds sur version d'offre, NULL = illimité ; compter les dossiers
actifs, puis membres selon définition métier à approuver. Refus strict des nouvelles
créations au plafond, sans coupure de lecture des données existantes. Aucun seuil
numérique ni prix proposé. Décider du traitement des dossiers archivés, des invitations
en attente, des réactivations, de la concurrence et d'une éventuelle période de grâce.
La décision appartient à l'opérateur ; aucune activation dans ce lot.

## Matrice et décision

| Domaine | État documentaire | Reste |
|---|---|---|
| Socle et comptabilité | Livrés | revue expert et recette |
| Ventes, achats, trésorerie | Livrés | recette métier réelle |
| Import comptable | Partiel | vérifier exécution transactionnelle |
| Licences | Cycle minimal livré | quotas et facturation |
| Cabinet | Partiel | parcours multi-dossiers complet |
| Mobile/offline | Partiel | pièces hors ligne et réseau faible |
| Financement et IA | À développer | spécifications et tests |

Dernier score documentaire connu : 93/100 (PR #263), non recalculé.
CI 46954157773 : 9/9 après relance. Aucun point supplémentaire attribué pour une
relance ou ce document. GO démonstration fictive ; pilote réel conditionné à la
qualification production et à la revue expert ; NO-GO commercialisation générale
sans validation métier, conditions contractuelles et politique commerciale approuvées.

## Journal de session

2026-12-03 : CI rétablie, préparation des recettes et arbitrages. Aucun changement
applicatif, aucune migration, aucun déploiement. Résultats de recette à renseigner.
