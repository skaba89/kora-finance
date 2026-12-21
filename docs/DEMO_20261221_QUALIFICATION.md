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
| Commit candidat | **Proposé : `7667d75`** (CI 9/9, déployé sur la démo le 14 déc., voir `AUDIT_MATURITE_20261214.md` §5) ; préqualification du 13 déc. sur `f3f7a89` + #443 + #444 |
| Images et digests | `kora-demo-api:7667d75fd7ca`, `kora-demo-web:7667d75fd7ca` (construites hors serveur) ; digests à consigner au gel |
| Date et environnement | À renseigner |
| Résultats D01-D10 | **14 déc., `7667d75`** : démo réelle 25/25 (lecture et refus) + D02 6/6 ; copie locale jetable 23/23 + 36/36 (parcours avec mutation) — voir « Recette D01–D10 sur `7667d75` » ci-dessous. 13 déc. : préqualification locale 59/59 |
| Captures de secours | `docs/captures/demo-20261214/` (14 déc., `7667d75`) |
| Incidents et écarts | Menu mobile ouvert par défaut (#450, corrigé) ; cockpit à trésorerie négative dû au scénario du jeu (R-13-11) ; modules analytique, immobilisations et paie non activés sur le dossier démo |
| Décision et validateur | **GO démonstration** du 21 déc. 2026, donné le 14 déc. par le responsable produit (propriétaire du dépôt `skaba89`) sur `7667d75`, recette D01–D10 du 14 déc. et captures de secours. **Ne vaut pas GO production clients** ; gel des fonctionnalités maintenu au 16 déc. ; toute nouvelle version de la démo avant le 21 déc. exige une nouvelle recette |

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

## Mise en ligne de la démonstration — 14 décembre 2026

| Élément | État |
|---|---|
| Adresse | `https://demo.kora-finance.com` (DNS `A demo` chez LWS → `51.75.248.4`) ; certificat Let's Encrypt jusqu'au 13 mars 2027 ; `X-Robots-Tag: noindex, nofollow` |
| Pile | projet Docker `kora-demo` (base, Redis, stockage, secrets distincts de la production) ; images `kora-demo-api/web:a3d7fea050f4` ; migrations `0036 → 0055` ; sauvegarde préalable `~/kora-demo/sauvegardes/kora-demo-20261213T232624Z.dump` |
| Proxy | fichier dédié `~/vps-proxy/sites/kora-demo.caddy`, alias réseau `kora-demo-web` ; le site de production n'est pas modifié |
| Comptes | `directeur@`, `comptable@`, `lecteur@demo.kora.gn` : mot de passe aléatoire hors dépôt (`~/kora-demo/.demo-identifiants`, 600) ; double authentification de ces comptes fictifs réinitialisée avec accord de l'utilisateur |
| Contrôles | connexion des trois profils, cookies `Secure` + `httpOnly`, rôle lecture seule respecté, aucun débordement à 390 px et 1440 px ; production toujours 200 |

Incident corrigé : `KORA_API_INTERNAL_URL: http://api:8000` résolvait, sur le réseau partagé `edge`,
l'API d'un **autre projet** du serveur. La démo vise désormais `kora-demo-api-1` (comme la production
vise `kora-api-1`). Règle : sur un réseau Docker partagé, ne jamais adresser un service par un nom
générique ; mot de passe de démonstration régénéré par précaution.

Point de présentation : trésorerie disponible négative (−9 495 000 GNF) et chiffre d'affaires du mois
nul, car les écritures fictives sont datées d'octobre-novembre ; données inchangées (pas d'écriture
inventée pour embellir la démonstration).

## IA visible le 21 décembre — lecture assistée des pièces (lot 7A)

| Élément | État (14 déc.) |
|---|---|
| Passerelle | projet Docker `kora-demo-ia` (`~/kora-demo/ia/compose.yml`), image `dsig-ai-gateway:local` (V20, Tesseract `fra`/`eng`), **sans modèle de langage ni Ollama** ; aucun port publié, joignable seulement depuis le réseau `kora-demo_default` (alias `kora-demo-ia`) ; 512 Mo, 0,5 CPU, lecture seule, `cap_drop: ALL` |
| Clé | identifiant dédié `kora-finance/kora-demo`, portée `documents:write` ; empreinte SHA-256 dans `~/kora-demo/ia/secrets/keys.json` (600), clé dans `~/kora-demo/.env.demo` ; jamais affichée |
| Kora | `KORA_AI_READING_ENABLED=true`, `KORA_AI_GATEWAY_URL=http://kora-demo-ia:8000` sur la **démonstration seulement** ; production inchangée (désactivée) |
| Mesures | 4 pièces fictives : confiance OCR 92 à 94 %, 7 à 11 s par photo ; date et total TTC (proposé en premier) justes sur les 4 |
| Défauts trouvés | montants et dates bruts, actualisation manuelle → PR #476 ; loyer suggéré en 61 et facture fournisseur en 41 → PR #477 |

**Déroulé de présentation conseillé** (pièces fictives dans `Documents/kora-demo-pieces/`, une
pièce ne se lit qu'une fois) :

1. Profil `comptable@demo.kora.gn` → Écritures → un brouillon (ou Nouvelle écriture).
2. Pièces justificatives → joindre la photo → **Lire la pièce** → confirmer l'envoi au service DSIG.
3. Commenter le résultat : texte reconnu, date, montants, comptes **suggérés et jamais appliqués**.
4. Message clé : IA **souveraine** (traitement sur le serveur, aucun fournisseur extérieur) et
   **sous contrôle humain** (aucune écriture créée ni modifiée par l'IA).

Hors périmètre : assistant conversationnel (reste de la phase 7, non commencé). Ne pas l'annoncer
comme disponible.


## Répétition en lecture seule — 14 décembre 2026

Parcours automatisé de `https://demo.kora-finance.com` (navigateur Chromium, requêtes GET
uniquement, aucune action ni saisie) : connexion de chaque profil puis visite de toutes les pages
du dossier atteignables par lien, y compris les fiches d'écritures, de documents et de tiers.

| Profil et écran | Pages | Anomalies |
|---|---|---|
| `directeur@` — 1440 px | 77 | 0 |
| `comptable@` — 1440 px | 76 | 0 |
| `comptable@` — 390 px | 76 | 0 |
| `lecteur@` — 1440 px | 70 | 0 |

Critères vérifiés sur chaque page : statut HTTP < 400, aucun message d'erreur (« Une erreur
inattendue », page introuvable…), un titre `h1`, aucun débordement horizontal, aucune erreur dans la
console du navigateur, chargement < 8 s (le plus lent : tableau de bord, 2,4 s). Seul signalement :
l'ouverture d'une pièce jointe, qui renvoie le fichier lui-même et non une page (pas de `h1`
attendu). Non couverts par ce parcours : les actions (création, validation, envoi), les exports
téléchargés et la lecture IA, vérifiée séparément ci-dessus.

## Recette D01–D10 sur `7667d75` — 14 décembre 2026

Une écriture validée est immuable : rejouer sur la démo les parcours qui créent des données
modifierait définitivement les chiffres présentés. La recette est donc partagée :

| Où | Script | Parcours | Résultat |
|---|---|---|---|
| Démo réelle `demo.kora-finance.com`, 16:37 UTC, depuis le conteneur API | `scripts/recette-demo-lecture.py` (aucune mutation ; seuls les exports sont tracés dans l'audit) | D01 connexions et visibilité ; D04 refus au lecteur, 81 → 81 écritures ; D05 balance équilibrée (844 845 000 / 357 460 000), états, 3 exports Excel ; D06 import refusé au lecteur ; D07 30/60/90 j, scénarios, horizon 120 → 422 ; D09 administration refusée au dirigeant ; D10 401 sans jeton ou jeton invalide, 404 sur dossier inconnu | **25/25 PASS** |
| Démo réelle, navigateur | Playwright | D02 tableau de bord FR et EN à 360, 768 et 1440 px : `lang` conforme, aucun débordement, aucune erreur | **6/6 PASS** |
| Copie locale jetable (mêmes sources `7667d75`, jeu Djouma, `KORA_PLATFORM_ADMIN_REQUIRE_MFA=true`) | `scripts/recette-demo-api.py` | D01, D03 saisie/validation/idempotence/immuabilité, D04, D05, D10 isolation par compte extérieur | **23/23 PASS** |
| idem | `scripts/recette-demo-plateforme.py` | D06 import, doublon 409, rapprochement confirmé puis annulé ; D07 ; D08 idempotence hors connexion ; D09 modules ; D10 MFA admin (enrôlement, anti-rejeu, connexion TOTP) | **36/36 PASS** |

MFA administrateur imposée (`true`) vérifiée sur la démo et la production. D08 côté navigateur :
`e2e/hors-connexion.spec.ts` (CI verte).

Défaut de script corrigé : `recette-demo-plateforme.py` se reconnectait avec le code TOTP déjà
consommé par l'activation et échouait de façon aléatoire (refus anti-rejeu, comportement attendu de
l'API) ; il attend désormais le pas TOTP suivant.

Brouillon manuel « TESTT » (7 475 838 485 GNF, visible dans « Dernières écritures ») **supprimé**
le 14 déc. avec l'accord de l'utilisateur : une seule correspondance, statut brouillon, 81 → 80
écritures, sauvegarde préalable `kora-demo-20261214T162622Z.dump`.

**Captures de secours** (démo réelle, `7667d75`, profil dirigeant, données fictives) :
`docs/captures/demo-20261214/` — tableau de bord, balance, états financiers, prévision de trésorerie,
ventes, écritures à 1440 px ; tableau de bord D02 FR/EN à 360, 768 et 1440 px (FR 1440 = `01-tableau-de-bord.png`).

## Modules analytique, budgets, immobilisations et paie sur la démo (L7) — 14 décembre 2026

Demande de l'utilisateur : rendre ces modules livrés visibles sur la démonstration. **Configuration
et données fictives seulement : version inchangée (`7667d75`).**

| Étape | Détail |
|---|---|
| Sauvegarde | `~/kora-demo/sauvegardes/kora-demo-20261214T190355Z.dump` (PGDMP) |
| Administrateur temporaire | `admin@demo.kora.gn` créé par l'inscription ; rôle plateforme accordé **par l'utilisateur** (commande SQL lancée à sa demande) ; double authentification enrôlée ; mot de passe et secret dans `~/kora-demo/.demo-admin` et `.demo-admin-totp` (600, jamais affichés) |
| Activation | `analytics`, `budgets`, `assets`, `payroll` par l'API plateforme (MFA, révision attendue, journal d'audit) — `scripts/demo-activer-modules.py` (PR #489) |
| Données fictives | par l'API du produit — `scripts/demo-enrichir-modules.py` (PR #489) : axe et 3 centres par site (Kaloum, Matoto, Kindia), 49 lignes ventilées (100 %) ; 3 immobilisations (349 000 000 GNF) ; 4 salariés en CDI ; campagne de paie 11/2026 **en simulation, non finalisée** |
| Grand livre | inchangé : 80 écritures (77 validées, 3 brouillons) avant et après |
| Clôture | administrateur temporaire **retiré** (`is_platform_admin = false`, `is_active = false`) ; connexion refusée (401) |
| Recette après changement | `recette-demo-lecture.py` 25/25 ; écrans analytique, budgets, immobilisations, paie OK pour comptable et dirigeant ; paie introuvable pour le lecteur (droit `payroll:read` réservé, voulu) |
| Captures | `docs/captures/demo-20261214/10-analytique.png` à `13-paie.png` |

Message de présentation : la paie est une **simulation** (bandeau « document non réglementaire ») ; les
immobilisations n'ont pas d'écriture automatique ; l'analytique ventile sans modifier le grand livre.
Toutes les règles restent **à valider par un expert-comptable guinéen**.

