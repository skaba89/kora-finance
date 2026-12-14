# Audit de maturité au 14 décembre 2026, rapporté à l'objectif

Cet audit fait le point sur `main` `7667d75`, une semaine avant le jalon commercial du
**21 décembre 2026**. La grille et la règle de calcul sont celles de
`docs/PROGRAMME_EXCELLENCE_99.md` §1 : dix dimensions, global = moyenne arrondie.

Une note ne bouge que si une preuve nouvelle existe. Une preuve compte si elle est vérifiable :
une CI, une recette datée ou une mesure sur l'environnement. Ce document ne certifie aucune
conformité réglementaire.

## 1. Objectif de référence

| Horizon | Objectif | Source |
|---|---|---|
| 16 déc. | Gel des fonctionnalités | `DEMO_20261221_QUALIFICATION.md` |
| 21 déc. | **GO démonstration** KFG : parcours D01 à D10 rejoués sur la démo, répétition, validation du responsable | idem, « Conditions de GO » |
| Programme | **99/100 sous preuves** | `PROGRAMME_EXCELLENCE_99.md` |
| Palier 90 | Fusion de #443/#444, CI verte sur `main`, correctifs de précision intégrés | idem §0.6 |

## 2. État vérifié

| Contrôle | Résultat |
|---|---|
| `main` | `7667d75` (#484) ; CI 9/9 verte ; 1 080 fichiers suivis |
| Schéma | 57 migrations, tête unique `0057` |
| PR ouvertes | **Aucune** |
| PR fusionnées depuis le 13 déc. | 40 : #443 à #484 sauf #445 et #447. #445 a été fusionnée le 12 déc. et #447 a été fermée. Le total comprend 11 mises à jour Dependabot. |
| Tests | API 2 181/2 181 (197 fichiers) ; web 288/288 (60 fichiers) ; E2E en CI 182 réussis, 0 échec, 14 ignorés (46 fichiers de specs). Les 14 ignorés sont des parcours d'administration réservés à l'ordinateur, inventoriés dans `E2E_SKIPS.md`. |
| Charge (`TESTS_CHARGE.md`) | 3 057 requêtes, 0 erreur ; p95 352 ms et p99 656 ms ; p95 balance + états 429 ms |
| Production `kora-finance.com` | release `a3d7fea050f4` (13 déc.) ; `/health/ready` 200 en 0,14 s ; MFA admin imposée ; timers de sauvegarde, de fraîcheur et de sonde actifs |
| Démonstration `demo.kora-finance.com` | **mise à jour ce jour** sur `7667d75fd7ca`, voir §5 |

## 3. Score de maturité

| Dimension | 11–13 déc. | 14 déc. | Preuve nouvelle | Ce qui manque pour la cible |
|---|---:|---:|---|---|
| Architecture | 97 | 97 | Aucune | Parallélisation des tests API (R-13-9) |
| Comptabilité et finance | 95 | 95 | Contrôles sur la démo : balance D = C ; résultat = CJ du bilan ; actif = passif | **Revue de l'expert-comptable guinéen** (règles « à valider ») |
| Cybersécurité / multi-tenant | 96 | 96 | MFA admin imposée en production. Rotation de `kora_app`. Garde du lecteur sur 2 pages (#482). | CSP sans `unsafe-inline`. Un incident d'exposition d'URL a eu lieu le 13 déc. ; une rotation a suivi. |
| Tests et qualité | 97 | 97 | Suites complètes vertes, aucun test supprimé | `main` a été rouge deux fois (#450, #484). Il faut une porte de fusion qui exige la CI. |
| UX/UI | 93 | **94** | Lot Premium 13A (#454). Graphiques interactifs accessibles (#483). Menu mobile corrigé (#450, #452, #484). Répétition de 299 pages, 0 anomalie. | Lots 13B–13E (après le 21 déc.), recette WCAG externe |
| Finance avancée | 93 | **94** | Analytique multi-axes et marge par axe (#443) | Rapports croisés, budgets multi-dimensions rattachés, cessions en statut final |
| Industrialisation SaaS | 85 | **86** | Quotas transactionnels et périmètres commerciaux (#444), en **observation** | Facturation SaaS automatique, portail client ; quotas bloquants (GO DSIG) |
| Infrastructure | 72 | **73** | Release versionnée déployée avec sauvegarde pré-migration. Supervision KF-12 active (#448, #457). Domaine et TLS en place. Démo isolée. | **PRA réel** jamais exécuté en production. Test d'alerte email non fait. Hôte partagé : 2 saturations le 14 déc. et swap plein au moment de l'audit (§4). Construction des images sur le serveur. |
| Conformité | 70 | 70 | Aucune | Signature de l'expert ou de l'ONECCA. Fiscalité et paie restent des **simulations**. |
| Commercialisation | 72 | **75** | Démo publique en HTTPS. Répétition des 3 profils. Lecture IA souveraine visible. | GO du 21 déc. Grille tarifaire non publiée (D10). Onboarding, SLA. |
| **Global** | **87** | **88** (87,7) | | |

La moyenne passe de 87,0 à 87,7, soit **88**. La hausse vient de preuves fusionnées et
recettées ; aucune note n'est relevée sur une promesse.

**Pourquoi pas 90 ?** Les trois conditions du palier 90 sont remplies : #443 et #444 sont
fusionnées, la CI de `main` est verte, et les correctifs de précision #446 et #475 sont
intégrés. Mais la grille calculée ne donne pas 90. Trois dimensions tirent le score vers le
bas :
- l'infrastructure, à 73 ;
- la conformité, à 70 ;
- la commercialisation, à 75.

Elles ne dépendent pas du code : il leur faut un PRA, une signature d'expert et une décision
commerciale. Le seuil du palier est atteint, la note de 90 ne l'est pas.

## 4. Constats de l'audit

| ID | Constat | Gravité | Action proposée |
|---|---|---|---|
| A-14-1 | **Hôte partagé saturé.** Le VPS de production héberge aussi d'autres projets (gsp, minefleet) et des sessions d'agents. Vers 14:58–15:03 UTC, des conteneurs de test lancés à la main par d'autres agents ont saturé la mémoire : Kora (production et démo) n'a plus répondu pendant environ 5 minutes. Après l'accord de l'utilisateur, les piles `korawt-p05/p07/p11` ont été arrêtées ; leurs volumes sont conservés. À 16:25 UTC, le swap était de nouveau plein (4 095/4 095 Mo) à cause d'un autre conteneur de test, `condescending_cray` (1,6 Go). Ce conteneur n'appartient pas à Kora et n'a pas été touché. | **Élevée** | Interdire les campagnes de test sur le VPS de production. À terme, un hôte dédié, conformément à la décision du 25 oct. |
| A-14-2 | Le PRA n'a jamais été exécuté sur la production. Seul l'exercice de restauration de la CI est prouvé. | Élevée | Restauration réelle sur une pile jetable, depuis le bucket de sauvegarde |
| A-14-3 | Le test d'alerte email (KF-12) n'a pas été fait sur la production | Moyenne | Déclencher une alerte contrôlée |
| A-14-4 | `main` est passé deux fois au rouge après une fusion sans CI verte (#450, Dependabot) | Moyenne | Fusion conditionnée à la CI (GitHub Pro requis sur un dépôt privé) ou discipline de fusion |
| A-14-5 | R-13-4 : les montants des ventes et achats sont encore des `integer` JSON et non des `Money` en chaîne | Moyenne | Lot de contrat dédié **après** le 21 déc. |
| A-14-6 | Les images de production sont construites sur le serveur : BuildKit a déjà contribué à des saturations | Moyenne | Construire hors serveur. La méthode est déjà utilisée pour la démo (§5). |
| A-14-7 | La validation par l'expert-comptable n'a toujours pas commencé : plan, états, TVA, saisie guidée, chèque postdaté 4011/409 | Élevée (vente) | Transmettre `DOSSIER_EXPERT_COMPTABLE.md` |
| A-14-8 | Un brouillon « TESTT » a été créé à la main dans la démo | Faible | À supprimer par l'utilisateur (comptable → Écritures → Supprimer le brouillon) |

## 5. Mise à jour de la démonstration du 14 décembre

Les images `kora-demo-api` et `kora-demo-web:7667d75fd7ca` ont été construites **sur le poste
de développement**. Elles ont été transférées par
`docker save | gzip | ssh … 'nice ionice gunzip | docker load'`, ce qui évite tout BuildKit sur
le VPS ; les identifiants d'image sont vérifiés.

Avant la bascule, une sauvegarde a été prise : `~/kora-demo/sauvegardes/kora-demo-20261214T162622Z.dump`,
signature `PGDMP` vérifiée. Une copie de `compose.demo.yml` a été conservée.

Le service `migrate` s'est terminé avec le code 0 et aucune migration n'a été appliquée : de
`8c518cc` à `7667d75`, côté API, seul `pyproject.toml` change. La bascule a été faite par
`up -d --no-build --wait`.

Le dépôt source de la démo est aligné sur `7667d75`.

Contrôles après la bascule :
- les trois profils se connectent ;
- le graphique « Chiffre d'affaires et charges par mois » est présent ;
- la prévision de trésorerie affiche ses deux graphiques ;
- le lecteur obtient « Page introuvable » sur le journal d'audit et les utilisateurs, et n'a
  aucune erreur ;
- la lecture IA reste activée ;
- la production répond toujours 200.

Pour le registre de qualification, le **commit candidat proposé** est `7667d75` (CI 9/9). La
décision et le validateur restent à renseigner par le responsable.

## 6. Distance à l'objectif et recommandation

- **GO démonstration du 21 déc. : atteignable.** Les conditions techniques sont réunies : le
  commit candidat a une CI verte, la pile démo est isolée et à jour, et la répétition des trois
  profils est faite. Il reste à rejouer D01–D10 sur la démo avec des preuves datées, à préparer
  des captures de secours et à obtenir la validation du responsable.
- **99/100 : pas atteignable au 21 déc.** L'écart de 11 points se concentre dans les trois
  dimensions qui ne dépendent pas du code (§3). Les prochaines marches, par gain attendu :
  1. PRA réel et test d'alerte (infrastructure, environ +4) ;
  2. hôte dédié ou fin des tests sur le VPS (infrastructure, environ +3) ;
  3. revue de l'expert-comptable et signature (conformité et comptabilité, environ +8 cumulés) ;
  4. GO commercial, tarifs et onboarding (commercialisation, environ +8).

  Les autres dimensions sont déjà entre 94 et 97.
- **Gel du 16 déc. :** aucune nouvelle fonctionnalité. Seuls des correctifs de recette et de la
  documentation sont acceptés jusqu'au 21 déc.
