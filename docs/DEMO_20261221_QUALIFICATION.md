# Qualification de la présentation KFG — 21 décembre 2026

Statut initial : à qualifier. Ce document ne constitue pas une attestation de réussite.

## Périmètre

Démonstration de Djouma Distribution SARL sur une pile isolée, selon DEMO.md.
Ne jamais charger ni réinitialiser ce jeu de données sur une base réelle.
Les modules non livrés restent désactivés ; aucune promesse de fonctionnalité
inachevée, de conformité fiscale certifiée ou de décision bancaire.

## Parcours à vérifier

| ID | Parcours | Preuve attendue |
| --- | --- | --- |
| D01 | Connexion dirigeant, comptable, lecteur | Captures et résultat des trois connexions |
| D02 | Tableau de bord et navigation FR/EN | Captures aux largeurs 360, 768 et 1440 px |
| D03 | Saisie guidée et validation | Identifiant fictif, écriture équilibrée |
| D04 | Refus d'écriture du lecteur | Refus HTTP attendu et absence de mutation |
| D05 | Balance, grand livre, bilan et résultat | Exports concordants avec les données fictives |
| D06 | Import de relevé et rapprochement | Import valide, doublon refusé, confirmation manuelle |
| D07 | Prévisions 30/60/90 jours | Horizons, hypothèses et avertissements visibles |
| D08 | Hors connexion et synchronisation | Brouillon récupéré, absence de double écriture |
| D09 | Configuration des modules livrés | Autorisations, dépendances, historique préservé |
| D10 | Sécurité et isolation | MFA admin, refus inter-dossiers et secrets absents |

Le scénario de prévision du jeu de données est daté. Ne pas annoncer une
tension future précise au 21 décembre sans la recalculer sur la période choisie.

## Conditions de GO démonstration

- Commit candidat et digests des images consignés.
- CI obligatoire verte sur le commit candidat.
- Pile DEMO isolée, secrets propres, aucun accès aux données réelles.
- Parcours D01 à D10 exécutés et preuves datées ; écart bloquant = NO-GO.
- HTTPS et capacités du serveur vérifiés ; répétition complète.
- Captures ou vidéo de secours sans données personnelles.
- Validation explicite du responsable avant exposition externe.

Un GO démonstration ne vaut pas GO production clients. Aucun déploiement
automatique ni utilisation des identifiants fictifs sur une pile réelle.

## Registre de qualification

| Champ | Valeur |
| --- | --- |
| Commit candidat | À renseigner (gel le 16 déc.) ; préqualification du 13 déc. sur `f3f7a89` + #443 + #444 |
| Images et digests | À renseigner |
| Date et environnement | À renseigner |
| Résultats D01-D10 | 13 déc. (pile locale, préqualification) : D01 à D10 PASS (59 contrôles API + captures D02 FR/EN 360/768/1440) ; à rejouer sur l'environnement de démonstration avant le GO. Voir `docs/PROGRAMME_EXCELLENCE_99.md` §0.4 |
| Incidents et écarts | Menu mobile ouvert par défaut (#450) ; cockpit à trésorerie négative dû au scénario du jeu (R-13-11) ; modules analytique, immobilisations et paie non activés sur le dossier démo |
| Décision et validateur | À renseigner |

Gel des fonctionnalités proposé : 16 décembre. Recette et répétition avant
le 21 décembre. Tout report de fonctionnalité doit être indiqué au présentateur.

## Arbitrages du 14 décembre 2026 (délégués par l'utilisateur)

| Sujet | Décision | Motif |
|---|---|---|
| Chèque postdaté de 195 M GNF (jeu de démonstration) | **Inchangé** : la tension de trésorerie reste voulue ; le choix 4011/409 relève de la comptabilité réelle et reste **à valider par un expert-comptable guinéen** | Règle comptable incertaine : ne pas l'inventer (CLAUDE.md, règle 3) |
| Pile `kora-demo` du VPS | **Non exposée en l'état** : elle tourne sur `120cbbd` (30 nov.), sans les correctifs livrés depuis | Ne pas publier une version en retard de sécurité ; exposition sur `demo.kora-finance.com` seulement après mise à niveau sur la release de production et nouvelle recette |
| Support de la démonstration du 21 déc. | Pile de démonstration à jour (recette D01–D10 PASS) ; adresse publique dès que l'enregistrement DNS `demo` existe | Données fictives jamais chargées dans la base de production |
| D11–D17 | **Non inventés** : la recette de référence reste D01–D10 | Aucun critère dans le dépôt ; un scénario créé a posteriori ne prouverait rien |
| Lots UI 13B–13E | **Après la démonstration** (gel au 16 déc.) | Pas de changement visuel non requalifié avant le 21 déc. |
| Authentification email | Déjà configurée chez LWS (SPF, DKIM, DMARC) | Aucune action DNS requise |

