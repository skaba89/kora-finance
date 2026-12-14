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
