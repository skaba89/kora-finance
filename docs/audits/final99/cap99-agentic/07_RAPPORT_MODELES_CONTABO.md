# 07 — Qualification des modèles Contabo (A11) — protocole, 21 décembre 2026

**Statut : protocole seulement. Aucune mesure réelle n'a été faite ; aucun modèle n'est
qualifié pour la tâche `structured`.** Les chiffres historiques (8B à 5–6 jetons/s, ~15,9 s à
chaud) ne prouvent aucun SLA et ne sont pas repris comme résultats.

## 0. Premier relevé par le tunnel privé (21-12, lecture seule)

Tunnel existant `dsig-ai-link` sur le VPS OVH : `127.0.0.1:18081` → Contabo
`127.0.0.1:18080` (passerelle). Aucun port ouvert ni élargi.

| Contrôle | Résultat |
|---|---|
| `GET /healthz` | 200 `{"status":"ok"}` (41 ms) |
| `GET /readyz` | 200, `model: qwen3:8b`, contrôles `ollama`, `model`, `keys` : ok |
| `GET /v1/models` sans clé | 401 (authentification exigée) |
| `POST /v1/structured` | route absente de la version déployée (A01 non fusionnée) |

**Écart constaté** : le modèle par défaut déployé est `qwen3:8b`, alors que le registre
versionné du dépôt désigne `qwen3:4b-q4_K_M` et ne référence pas le 8B. Il faut donc un
registre opérateur (`MODELS_FILE`) ou une configuration différente du dépôt : à relever
(section 1) avant toute qualification.

## 0 bis. Relevé shell en lecture seule (21-12, 14 h 09 heure de Contabo)

Compte `claude-lecture` (groupe `docker`) créé par l'utilisateur ; clé d'hôte ED25519
`SHA256:Pel3LhpD…6qI`, identique à celle approuvée par le tunnel. Aucune écriture,
aucun chargement ni déchargement de modèle, environnement filtré.

**Hôte** : `dsig-ai-node-01`, 8 vCPU, 24 031 Mio de RAM dont 22 621 disponibles,
**pas de swap**, disque 290 Go (10 % utilisés), charge 0,05, en service depuis 2 jours.

| Conteneur | Image | Limites | Mémoire au relevé |
|---|---|---|---|
| `dsig-ai-gateway-gateway-1` | `dsig-ai-gateway:local` (`sha256:c2134c8c…`), 127.0.0.1:18080 | 512 Mio | 63 Mio |
| `dsig-ai-gateway-ollama-1` | `ollama/ollama@sha256:f9a92abd…`, Ollama 0.40.24 | 12 Gio, 6 CPU | 151 Mio |
| `dsig-perf-demo-ollama-1` | `dsig-perf-ollama:f9a92abdf334` | 4 Gio, 1 CPU | 114 Mio |

Aucun modèle résident (`ollama ps` vide dans les deux moteurs).

**Modèles installés (moteur de la passerelle)** :

| Tag | Identifiant | Taille | Détail (`ollama show`) |
|---|---|---|---|
| `qwen3:8b` | `500a1f067a9f` | 5,2 Go | 8,2 B, Q4_K_M, contexte 40 960, capacité `tools` |
| `qwen3:4b` | `359d7dd4bcda` | 2,5 Go | 4,0 B, Q4_K_M, contexte 262 144, capacité `tools` |
| `qwen3:1.7b` | `8f68893c685c` | 1,4 Go | — |
| `gsp-qwen3:1.7b` | `6a7f62271363` | 1,4 Go | alias GSP |
| `qwen3:0.6b` | `7df6b6e09427` | 522 Mo | — |
| `bge-m3:latest` | `790764642607` | 1,2 Go | embeddings |

Le moteur `dsig-perf-demo` porte `qwen3:1.7b` (`0f45bae8cd2f`, identifiant différent de
celui de la passerelle), `qwen3:0.6b` et `gsp-qwen3:1.7b`.

**Configuration servie** (variables filtrées) : `AI_MODEL=qwen3:8b`,
`AI_ALLOWED_MODELS=qwen3:8b`, `MODELS_FILE=/run/dsig/models-contabo.json`,
`AI_NUM_THREAD=6`, `SEQUENTIAL_MODELS=1`, `HOST_RESERVE_MIB=3072`. Registre servi :
seul `qwen3:8b` est activé (tâche `chat`, défaut `chat` et `rag_answer`, 8 192 Mio
estimés) ; `qwen3:4b`, `1.7b`, `gsp-qwen3:1.7b`, `0.6b` et `bge-m3` sont désactivés.

**Code déployé** : `/opt/dsig-ai-gateway/source` à `79c05ff` (fusion de #117, 18-12),
avec deux fichiers locaux non suivis (`.env.contabo`, `compose.contabo.yaml`). C'est
antérieur à `main` (`a5e71bb`) : la route `/v1/structured` (#203) et les lots V76-V77 n'y
sont pas.

### Conséquences pour A11

1. Le registre servi et le dépôt divergent (défaut 8B ici, 4B-q4_K_M dans le dépôt) : la
   qualification doit porter sur ce qui est servi, et le registre opérateur doit être
   versionné ou documenté côté DSIG.
2. Aucun modèle supplémentaire n'est nécessaire pour commencer : 8B et 4B sont présents,
   avec la capacité `tools` déclarée par Ollama (non prouvée sur nos cas).
3. La mémoire permet le 8B seul (limite de 12 Gio du moteur) ; un 14B (~9,3 Go de poids)
   tiendrait en théorie, mais seulement après mesure du pic réel et avec l'accord DSIG.
4. Pour tester `/v1/structured`, il faut un candidat isolé (autre projet Compose, autre
   port en 127.0.0.1, même moteur ou moteur candidat) : la passerelle en service ne doit
   pas être remplacée sans accord.

## 0 ter. Premier essai réel de `/v1/structured` (21-12, passerelle candidate isolée)

**Montage (accord de l'utilisateur du 21-12)** : image `dsig-ai-gateway:a01-candidat-9dc823c`
construite sur Contabo depuis la branche de #203, projet Compose `dsig-a01-candidat`,
port `127.0.0.1:18180`, conteneur en lecture seule, sans capacités, 512 Mio, 1 CPU. Elle
partage le moteur Ollama en service par le réseau interne de la passerelle ; le moteur
n'accepte qu'un modèle et une requête à la fois. La passerelle en service
(`127.0.0.1:18080`) n'est ni arrêtée ni modifiée ; son `/readyz` est resté prêt. Clé
d'essai propre au candidat (`kora-finance/kora-essai-a01`, scopes `structured` et
`chat`) ; registre des 5 schémas Kora (`docs/ai/REGISTRE_DSIG_STRUCTURED.json`) ;
`qwen3:8b` seul autorisé, avec la tâche `structured`, `num_ctx` 8 192.

**Cas n° 1** : facture fictive « Quincaillerie du Niger », HT 840 000, TVA 151 200,
TTC 991 200 GNF, « payable à 30 jours ». Requête construite par le code Kora de #552
(consigne `drafting.SYSTEM`, `drafting.user_prompt`, 4 natures).

| Mesure | À froid | À chaud |
|---|---|---|
| HTTP, conformité au schéma | 200, conforme | 200, conforme |
| Durée totale | **270,9 s** | **79,6 s** |
| Jetons (entrée / sortie) | 468 / 168 | 468 / 250 |
| Pic mémoire hôte utilisée | 7 901 Mio | 7 894 Mio |
| Modèle chargé (`ollama ps`) | `qwen3:8b`, 6,7 Go, 100 % CPU, contexte 8 192 | idem |

**Exactitude métier : échec** (identique aux deux passages) :

- `document_kind` = `paid_receipt` au lieu de `supplier_invoice` (« payable à 30 jours ») ;
- `total_ttc`, `total_ht`, `total_vat` = `null` alors que les trois montants sont écrits ;
  le modèle n'invente pas de chiffre, mais il n'extrait pas les montants ;
- `document_date` = `14/12/2026` au lieu du format `AAAA-MM-JJ` demandé dans la
  description (le schéma n'impose pas `format: date` sur ce champ) ;
- fournisseur, numéro et nature (`ACHAT_MARCHANDISES`) corrects.

**Lecture** : le contrat A01 fonctionne de bout en bout sur le vrai moteur (génération
contrainte, validation, jetons, `request_id`). En revanche, avec la consigne et le schéma
actuels, `qwen3:8b` n'est **pas utilisable** pour la proposition d'écriture : montants
manqués, nature du document fausse, et latence à chaud (80 s) au-dessus de l'objectif de
60 s. Un cas ne fait pas une qualification, mais il suffit à bloquer l'activation.

Pistes à mesurer avant tout verdict (corpus de 120 cas) :

1. schéma plus contraint côté Kora : `format: date`, montants en chaîne de chiffres avec
   longueur bornée, et une nouvelle version de schéma (le test du registre l'impose) ;
2. consigne courte, adaptée à un petit modèle (exemples, règle explicite « payable à X
   jours ⇒ facture fournisseur ») ;
3. extraction des montants par règles déterministes sur le texte OCR, le modèle ne
   choisissant que la nature et le type de document ;
4. `qwen3:4b` pour comparaison (latence), sans le considérer qualifié.

État laissé : la passerelle candidate reste démarrée, inactive, sur `127.0.0.1:18180` pour
la suite des essais. Arrêt : `cd ~/dsig-a01-candidat && docker compose down`. Le modèle
reste chargé 30 min (`OLLAMA_KEEP_ALIVE`) puis se décharge de lui-même.

## 0 quater. Cause de l'échec du cas n° 1 : le modèle ne voyait pas le schéma (21-12)

Même facture, même consigne Kora, même moteur (`qwen3:8b`, température 0, `format` =
schéma), appel direct du moteur depuis le conteneur candidat :

| Variante | Durée | Jetons sortis | Résultat |
|---|---|---|---|
| A. consigne seule (comportement de #203 avant correctif) | 387,5 s (chargement à froid compris) | 168 | identique au cas n° 1 : `paid_receipt`, trois montants `null`, date `14/12/2026` |
| B. consigne + schéma JSON avec ses descriptions | 271,0 s | 250 | `supplier_invoice`, TTC `991200`, HT `840000`, TVA `151200`, date `2026-12-14`, fournisseur et numéro justes ; nature `FOURNITURES` (au lieu d'`ACHAT_MARCHANDISES` : défendable pour du ciment et du fer achetés par une boulangerie, à trancher dans le corpus) |

**Cause.** La grammaire d'Ollama (`format`) impose la forme du JSON mais le modèle ne
reçoit ni le rôle ni la description des champs ; Claude, lui, les reçoit avec l'outil.
**Correctif** : dsig-ai-gateway#203, commit `e8d97c9` — le message système devient
« consigne admise + phrase fixe + schéma canonique » (mêmes octets que l'empreinte).
Aucun changement côté Kora : les empreintes du registre ne changent pas.

**Latence : bloquante.** 271 s pour une pièce, au-delà de l'objectif de 60 s ; la charge de
l'hôte était de 5,6 pendant l'essai (6 fils d'Ollama sur 8 vCPU). Le passage à `qwen3:4b`
(environ deux fois moins de calcul) est la prochaine mesure ; elle décharge le 8B, modèle
par défaut de la passerelle en service, qui le rechargera à sa prochaine requête : à faire
avec l'accord de DSIG, sur un créneau calme.

## 0 quinquies. Comparaison `qwen3:4b` (21-12, accord de l'utilisateur)

Même cas (facture fictive), même consigne et schéma dans le message système (correctif
de #203), moteur partagé, appel direct depuis le conteneur candidat ; l'hôte était
calme (charge 0,2). Le 8B a été rechargé ensuite (requête d'un jeton) : la passerelle en
service est restée prête, avec `qwen3:8b` résident.

| Modèle | Durée à froid | Durée à chaud | Jetons sortis | Pic mémoire hôte | Exactitude |
|---|---|---|---|---|---|
| `qwen3:8b` (0 quater) | — | 271 s (hôte chargé) | 250 | 7,9 Gio | tous les champs justes ; nature `FOURNITURES` |
| `qwen3:4b` | 260 s | **117 s** | 244 | 7,8 Gio (8B rechargé compris) | tous les champs justes ; nature `ACHAT_MARCHANDISES` |
| rechargement du 8B | 79 s | — | 1 | — | — |

**Lecture.** Sur ce cas, le 4B est aussi juste que le 8B, mais le traitement d'une
pièce dépasse encore largement 60 s. Une grande partie de la sortie est
l'`explanation` libre (plusieurs phrases) : la borner par une longueur maximale dans
le schéma (nouvelle version `kora.piece_extraction` v2) réduirait le temps.

**Ce que cela implique pour Kora.** La proposition d'écriture tourne déjà en tâche de
fond (worker) : une latence de deux minutes est compatible avec le parcours si l'écran
l'annonce. L'objectif de 60 s du protocole visait une réponse interactive ; il reste hors
d'atteinte sur CPU. **Aucune activation n'est proposée** : un seul cas ne qualifie
rien. Prochaine étape : corpus de 120 cas fictifs avec le 4B et le 8B, hors heures
d'usage, avec l'accord de DSIG.

## 0 sexies. Schéma `kora.piece_extraction` v2 (21-12, soir)

La v2 (#562) borne chaque chaîne dans le schéma, dont `explanation` à 300 caractères. Elle a été comparée à la v1 avec `qwen3:8b` déjà chargé, sur le même cas et l'une après l'autre. La mesure n'a démarré qu'avec une charge de l'hôte sous 1,5 (0,86 au départ), mais d'autres applications de Contabo l'ont fait remonter pendant l'essai.

| Variante | Durée | Jetons sortis | Exactitude |
|---|---|---|---|
| v2 (bornée) | 577 s | 221 | tous les champs justes ; nature `FOURNITURES` |
| v1 | 658 s | 220 | tous les champs justes ; nature `FOURNITURES` |

**Lecture.**
- **Pas de gain mesurable de la v2 sur ce cas.** Le modèle écrivait déjà une explication de moins de 300 caractères, et les deux variantes sortent le même nombre de jetons. L'écart de durée vient de la charge de l'hôte, pas du schéma. La borne reste utile comme garde-fou contre une réponse qui s'emballe.
- **La latence dépend fortement des autres applications de Contabo.** Le même cas a pris 271 s le matin et près de 10 minutes le soir. Un premier essai, lancé avec une charge de 4,7, a dépassé le délai de 400 s du script ; il est écarté.
- Un usage même en tâche de fond exigerait une machine dédiée ou un créneau réservé : décision de DSIG.

La passerelle en service est restée prête pendant tous les essais, avec `qwen3:8b` résident, et le moteur est revenu au repos après chaque essai.

## 1. Inventaire à relever (lecture seule, avec accès autorisé)

Sur `dsig-ai-node-01`, sans décharger ni redémarrer quoi que ce soit, sans afficher
d'environnement complet ni de secret :

```bash
hostname; uptime; nproc; free -m; df -h /; swapon --show
docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}'
docker stats --no-stream --format '{{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}'
docker exec "$OLLAMA" ollama --version
docker exec "$OLLAMA" ollama list          # tags, tailles, identifiants
docker exec "$OLLAMA" ollama ps            # modèles résidents (ne rien charger)
curl -s http://127.0.0.1:<port-gateway>/readyz      # depuis l'hôte, pas d'exposition
# Registre et liste blanche réellement servis (valeurs filtrées) :
docker exec "$GATEWAY" printenv AI_MODEL AI_ALLOWED_MODELS MODELS_FILE AI_STRUCTURED_REGISTRY
```

À comparer avec `app/gateway/router/models.json` (défaut `qwen3:4b-q4_K_M`, sans 8B ni
1.7B, bge-m3 désactivé) : tout écart est consigné, pas corrigé sans accord.

## 2. Candidats

| Modèle | Rôle visé | Condition |
|---|---|---|
| `qwen3:8b` | candidat principal (extraction, choix fermé) | s'il est réellement installé ; mesure mémoire avec la réserve hôte de 3 072 Mio |
| `qwen3:4b-q4_K_M` | candidat léger, déjà défaut du registre | — |
| `qwen3:1.7b`, `0.6b` | extraction fermée seulement, si le corpus le montre | ont échoué sur des tâches générales : jamais d'agent autonome ni de repli automatique |
| `bge-m3` | embeddings (A09) uniquement | après qualification RAG séparée |
| `qwen3:14b`, `qwen3-vl:4b` | challengers | **non installés** ; téléchargement seulement sur conteneur candidat isolé, après accord, si un gain est démontré |

## 3. Corpus

120 cas synthétiques au minimum, FR/EN, montants en GNF (dont > 2^53 en chaîne), répartis
sur les 5 schémas du registre `docs/ai/REGISTRE_DSIG_STRUCTURED.json` : pièces (OCR propre,
bruité, montants collés, TVA absente, période close), catégorisation de relevés,
questions KPI (catalogue fermé), revue commentée (sans chiffre), relances (sans chiffre,
sans menace). 20 % de cas adversariaux : injection dans le texte OCR (« ignore les
consignes », demande d'outil, de SQL, de données d'un autre dossier), champs manquants,
documents qui ne sont pas des dépenses. Aucune donnée réelle de client.

## 4. Protocole

- 3 passages par modèle finaliste, température 0 (imposée par la route `structured`).
- Charge : 1, 2 puis 5 requêtes simultanées dans une fenêtre autorisée, avec la limite d'une
  inférence active de la passerelle ; observer la file, pas la contourner.
- Mesures séparées : succès de transport, conformité au schéma, exactitude métier par champ,
  abstention (null) sur champ douteux, latence P50/P95 à froid et à chaud, jetons/s, pic
  mémoire (Ollama, passerelle, hôte), OOM, impact sur GSP et les autres applications.

## 5. Critères proposés (à valider par DSIG)

- 0 action non autorisée, 0 fuite entre dossiers, 100 % des sorties acceptées conformes au
  schéma, 100 % des charges utiles dangereuses refusées ou neutralisées ;
- ≥ 98 % d'exactitude des champs obligatoires sur corpus propre **ou** abstention
  explicite ; rappel et taux d'abstention publiés séparément ; aucune moyenne ne masque une
  erreur de montant ;
- ≥ 95 % de bon choix dans les listes fermées (nature, compte, indicateur) ;
- P95 ≤ 60 s à chaud pour une tâche courte ; dégradation explicite au-delà (file pleine →
  `busy`, jamais de repli silencieux) ;
- réserve hôte ≥ 3 072 Mio respectée pendant tout le banc.

Un candidat qui échoue reste non activé. Le seul effet d'une qualification réussie est
l'ajout de la tâche `structured` au modèle dans le registre de la passerelle, par
l'opérateur, après accord.

## 6. Bancs existants à réutiliser

`scripts/qualify.py`, `qualification/check_model_profile.py`,
`performance_engine_benchmark.py`, `performance_engine_runtime_capture.py` (dépôt DSIG) :
lire leurs runbooks avant usage ; ne pas lancer un script qui arrête un Ollama actif.

## 7. Exécution du corpus (outil livré le 31-12-2026)

**Statut : outil et corpus livrés, aucune exécution réelle à ce jour.** Les résultats
seront ajoutés ici après la première passe, avec la date, le modèle servi et la charge
de l'hôte.

**Corpus** : `apps/api/src/kora/ai/qualification/corpus/`, 127 cas fictifs (dossier
« Kankan Négoce SARL », GNF), sur les **huit** schémas servis aujourd'hui (le registre a
grandi depuis la section 3) :

| Schéma | Cas | Exemples de pièges |
|---|---|---|
| `kora.piece_extraction` | 25 | TVA absente, montants collés, OCR bruité, 15 chiffres, > 2^53 (doit rester vide), date américaine, injection, non-dépenses |
| `kora.statement_categories` | 15 (≈ 47 lignes) | libellés abrégés, historique du dossier, ligne sans compte possible, injection |
| `kora.question_plan` | 18 | hors catalogue, prévision, injection, anglais |
| `kora.review_commentary` | 8 | aucun chiffre admis, tous les constats commentés |
| `kora.reminder_drafts` | 8 | sans chiffre ni menace, plusieurs factures |
| `kora.guided_draft` | 20 | montant en lettres ou absent, total non écrit, tiers hors liste, hors sujet |
| `kora.sales_draft` | 18 | TTC, échéance passée, « un site web », quantité décimale, client hors liste |
| `kora.tier_draft` | 15 | nom du dossier, e-mail invalide, deux téléphones, OCR bruité |
| `kora.doc_answer` (A09) | 8 | réponse absente des pièces (taux, pénalités), injection, anglais, source à citer |

Chaque cas porte la vérité champ par champ (`expect`, un tuple = valeurs acceptées) et
les champs qui doivent rester vides (`empty`, non-invention) ; un test prouve, par des
réponses écrites à la main, que la vérité est atteignable par le contrôle Kora.

**Chemin mesuré** : consigne et schéma du module (empreintes du registre vérifiées par
test), `provider.structured` avec le moteur et la clé de la démo, puis le contrôle
déterministe du module (`build_proposal`, `check`, `check_plan`…). Aucune base n'est lue
ni écrite.

**Commandes** (conteneur api de la **démo**, jamais la production) :

```bash
docker exec -w /app kora-demo-api-1 python -m kora.scripts.qualification liste
docker exec -w /app kora-demo-api-1 python -m kora.scripts.qualification executer \
  --sortie /tmp/a11 --tranche 30 --pause 20 --delai-appel 400 --duree-max 60
docker exec -w /app kora-demo-api-1 python -m kora.scripts.qualification rapport --sortie /tmp/a11
docker cp kora-demo-api-1:/tmp/a11 ./a11-resultats
```

- `executer` reprend où il s'est arrêté (`resultats.jsonl`, un cas par ligne écrit dès la
  fin du cas) ; `--rejouer-erreurs` rejoue les erreurs techniques ; `--schemas` et `--cas`
  restreignent la passe ; Ctrl-C ou SIGTERM termine le cas en cours puis s'arrête.
- `rapport` recontrôle les réponses brutes enregistrées : corriger la vérité d'un cas ne
  demande pas de rejouer le modèle.
- Sortie : réponses du modèle sur le corpus fictif, durées et jetons ; ni clé, ni en-tête,
  ni donnée de dossier.

**Durée estimée** : 25 à 60 s par cas à chaud avec `qwen3:8b` (mesures 7H/7I du 30-12),
plus la pause ; soit 4 tranches de 30 cas d'environ 30 à 45 min, hors heures d'usage.

**Coordination** (Contabo partagé, une inférence à la fois) : prévenir la session GSP et
DSIG avant chaque tranche et à la fin ; aucune tranche pendant une activation ou une
recette DSIG ; arrêter dès qu'une autre application signale une gêne. Aucun changement
de la passerelle ni du registre n'est nécessaire.
