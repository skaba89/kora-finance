# 03 — Matrice de maturité FINAL99 (grille sur 100)

Chaque point est attribué sur preuve. Les preuves sont de trois types :

- **V** : vérifié par CI, recette datée ou mesure ;
- **D** : déclaré dans la documentation, sans preuve récente ;
- **NT** : non testé.

Cette note **n'est pas comparable** au 88/100 du 14 décembre, pour deux raisons. L'ancienne
grille était une moyenne de dix dimensions de même poids. La nouvelle pondère fortement des
domaines sans preuve d'exploitation : infrastructure, data et commercialisation.

| Axe | Barème | Note initiale (15 déc.) | Justification | Ce qui manque |
|---|---:|---:|---|---|
| Fonctionnalités financières | 25 | **20** | V : comptabilité, ventes, achats sans commandes, trésorerie, analytique, budgets sans engagements, immobilisations | Bons de commande, engagements/alertes/approbation budgétaire, cessions finales, 2g3b, écrans financement (#492) |
| Intégrité comptable | 15 | **13** | V : équilibre, immutabilité, séquences sans trou et verrou d'exercice imposés par PostgreSQL ; audit chaîné SHA-256 ; contrôles sur la démo (D = C, actif = passif) | Revue et signature d'un expert-comptable guinéen |
| Sécurité et multi-tenant | 15 | **13** | V : RLS forcée sur toute table tenant (test automatique), isolation inter-tenant sur toutes les routes, MFA, gitleaks, SCA, scan d'images | CSP sans `unsafe-inline` ; test d'intrusion externe ; incident d'URL du 13 décembre clos par rotation |
| Qualité logicielle et tests | 10 | **8** | V : 2 227 + 291 + 184 tests, 0 échec ; couverture API 91,38 % | Couverture web non mesurée ; pas de porte de fusion imposée (main rouge deux fois) |
| UI/UX | 10 | **8** | V : lots Premium, graphiques accessibles, répétition de 299 pages | Recette WCAG externe ; lots 13B–13E |
| Data Engineering et reporting | 7 | **4** | V : précontrôle et réconciliation des imports, états, exports tracés | Modèles analytiques historisés, lignage, contrôles qualité planifiés, exports asynchrones |
| Infrastructure et résilience | 8 | **4** | V : déploiement versionné avec sauvegarde pré-migration, retour automatique, supervision, restauration synthétique en CI | **PRA réel jamais exécuté** ; hôte partagé saturé ; test d'alerte email non fait |
| Performance | 5 | **3** | V : k6 local 3 057 requêtes, 0 erreur, p95 352 ms | Mesure sur l'infrastructure cible ; import de 100 000 lignes |
| Intelligence artificielle | 2 | **1** | V : lecture de pièces souveraine, désactivée par défaut, validation humaine | Catégorisation et audit qualifiés |
| Préparation commerciale | 3 | **1** | V : démo qualifiée (GO 21 décembre) | Tarifs validés, paiement en ligne, onboarding, SLA |
| **Total** | **100** | **75** | | |

## Score final vérifié de la session du 15 décembre

**75/100, inchangé.** Pendant cette session, seule la PR #492 a été réconciliée avec `main` ;
elle n'est pas fusionnée. Les autres livrables sont documentaires. La note bougera quand la
#492 sera fusionnée avec sa CI verte, et quand les points P0 de `14_REMAINING_BACKLOG.md`
seront prouvés.

## Trajectoire réaliste vers 99

| Marche | Gain attendu | Dépend de |
|---|---:|---|
| PRA réel sur une pile jetable, test d'alerte, hôte dédié | +3 à +4 | Autorisation d'infrastructure, coût |
| Revue et signature de l'expert-comptable | +2 | Expert externe |
| Bons de commande, engagements budgétaires, cessions finales, 2g3b | +4 | Code (après le 21 décembre) |
| Data : historisation, lignage, exports asynchrones | +3 | Code |
| Couverture web, porte de fusion, CSP | +2 à +3 | Code, GitHub Pro |
| Mesures de performance en recette | +2 | Pile de recette isolée |
| Commercial : tarifs, PSP, onboarding | +2 | Décisions DSIG |

Même avec toutes ces marches, il manque environ 6 points pour atteindre 99. Ils exigent :

- des preuves d'exploitation sur la durée : disponibilité mesurée, incidents traités ;
- des audits externes : test d'intrusion, WCAG.

Un 99 sans ces preuves serait artificiel.

## Mise à jour du 17 décembre 2026

Preuve : CI de `main` `b198a57`, run 50092760938, toutes les vérifications vertes. Les PR
#492, #495 à #506 sont fusionnées avec leur CI verte.

| Axe | Barème | 15 déc. | 17 déc. | Preuve du changement | Ce qui manque encore |
|---|---:|---:|---:|---|---|
| Fonctionnalités financières | 25 | 20 | **23** | V : écrans du dossier de financement et page `/partage` (#492) ; photos de pièces hors connexion 2g3b (#495) ; bons de commande avec circuit d'approbation, API et écrans (#498) ; engagements sur les budgets de charges et règles d'approbation datées (#499) | Cessions en statut final (après l'expert) ; budget et alertes dans le cockpit (L08) |
| Intelligence artificielle | 2 | 1 | **2** | V : revue automatique et suggestion de contrepartie **sans modèle de langage** (#496, #497) ; assistant Claude 7B à 7F (#500 à #506) : proposition d'écriture, catégorisation de relevés, questions, revue commentée, déclenchements automatiques, relances rédigées. Désactivé par défaut, validation humaine obligatoire, aucune donnée client envoyée pour les relances, quota appliqué | **NT** : aucun appel réel à Claude (clé non fournie) ; les tests utilisent un modèle simulé. Recette réelle à faire avec la clé du responsable |
| Autres axes | 73 | 54 | **54** | Inchangés. Sécurité : SCA désormais sans aucune vulnérabilité connue (#504), mais les manques listés (CSP, test d'intrusion) demeurent | Voir le tableau initial |
| **Total** | **100** | **75** | **79** | | |

**Score vérifié au 17 décembre : 79/100.** Le gain vient uniquement de code fusionné et
testé en CI. Les marches P0 (PRA, alerte, hôte dédié, expert-comptable) restent ouvertes et
pèsent toujours sur l'infrastructure, l'intégrité et la commercialisation.
