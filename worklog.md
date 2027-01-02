# Journal de travail Kora Finance

Entrées datées, les plus récentes en haut. Chaque session y note ce qui a été fait,
vérifié, et ce qui reste.

## 2027-01-02 — Couverture web : 50,35 % → 60,68 % des lignes

Seuil fixé à l'avance dans la matrice de maturité (15_MATRICE_MATURITE_20270102) :
+1 point Qualité à 60 % des lignes mesurées par la CI. Mesure locale, identique à
la CI jusqu'ici (run 53331001299 : 50,35 % local comme CI).

- 133 fichiers, 1 019 tests (contre 993 avant les composants hors connexion) ; tous verts.
- Lignes 60,68 % (3 715/6 122), instructions 59,79 %, fonctions 51,31 %, branches 45,34 %.
- Nouveaux tests : Server Actions (budgets, achats, prospects, modules, exports,
  intégrité, immobilisations, sécurité, tiers, saisie guidée, périmètres commerciaux,
  assistant IA 7D/7E/7F/7G/7H, cycle des licences), saisie hors connexion (page de
  saisie, appareil, synchronisation, photos, déconnexion, hooks), thème, menu du
  dossier, choix de la saisie guidée, réduction des photos.
- Aucun test supprimé ou affaibli, aucun fichier exclu de la mesure.
- Seuils de non-régression relevés (vitest.config.mts) : lignes 49 → 60,
  instructions 48 → 59, fonctions 43 → 51, branches 36 → 45.
- Non couverts : `lib/offline/store.ts` (IndexedDB, pas de simulacre installé —
  couvert par l'E2E hors connexion) et les pages serveur (couvertes par l'E2E).

## 2027-01-02 — Matrice de maturité recalculée : 85/100 (pas de GO)

`docs/audits/final99/cap99-agentic/15_MATRICE_MATURITE_20270102.md` : Infrastructure 4 → 6
sur preuves datées (test d'alerte réel qui a révélé et fait corriger #634, e-mail reçu ;
restauration réelle chronométrée d'une sauvegarde de production, `docs/PRA_REEL_20270102.md`).
Couverture web mesurée par la CI sur 2c8a992 : lignes 50,35 % (23,8 % le 27-12) ; aucun
point faute de seuil fixé à l'avance, seuil posé pour la suite (+1 à 60 %, +2 à 70 %).
Prochaines actions sans accès ni dépense : couverture web vers 60 %, import de 100 000
lignes en CI.

## 2027-01-02 — Alertes d'exploitation : elles ne partaient pas

Essai volontaire en production (`./alert.sh essai-alerte-manuel-20270102`) : **échec**.
`alert.sh` lançait `kora.scripts.notify` dans le conteneur `backup`, qui ne reçoit que
les secrets de sauvegarde (KF-09) ; `get_settings()` y échoue (base, Redis, JWT, S3
absents) avant tout envoi. Aucune alerte de sauvegarde, de fraîcheur ou de sonde n'a
donc pu partir depuis KF-12 ; seule la trace locale `backups/alertes/journal.log`
était écrite. La CI vérifiait la présence des chaînes, pas la configuration reçue par
le service d'envoi.

- `alert.sh` : envoi par `docker compose run --rm --no-deps worker` (configuration
  `x-api-env` : SMTP, `KORA_ALERT_EMAIL`) ; `--no-deps` pour alerter même pile arrêtée.
- `check-supervision.py` : refuse un envoi depuis `backup`, exige `KORA_ALERT_EMAIL`,
  `KORA_EMAIL_BACKEND` et `KORA_SMTP_HOST` dans `x-api-env` et le worker branché dessus
  (vérifié en cassant volontairement chacun des deux points).
- Prouvé en production avant la PR : envoi par le service worker → « Alerte envoyée ».
- Même jour : restauration réelle de la sauvegarde pré-migration 20270102T065325Z dans
  une base jetable sans réseau (données, 61 événements d'audit et empreinte finale,
  déclencheurs identiques à la production ; seuls écarts attendus : version 0080 et la
  table `ai_doc_questions` de 0082).

## 2027-01-02 — A11 : lecture des pièces corrigée d'après la première qualification réelle

Première exécution réelle du corpus A11 sur la démo (93b0c21, qwen3:8b sur Contabo,
30 cas sur 135, données fictives) : `kora.piece_extraction` **0 pièce sur 25
entièrement juste**, date juste 33 %, type d'opération 36 %, non-invention 59 %.
Trois défauts systématiques, corrigés de façon déterministe dans `ai/drafting.py`
(schéma et registre DSIG inchangés) :

- **Date** : le modèle écrit « 1412-06-20 » pour « 14/12/2026 » (jour et mois en tête).
  Kora écartait déjà la date, le champ restait vide. Désormais, si les quatre premiers
  chiffres renvoyés sont le jour et le mois d'une **seule** date écrite dans la pièce,
  elle est reprise et signalée (`date_corrigee`) ; ambiguë ou absente, elle reste vide.
- **Type d'opération** : le modèle répond « reçu payé » pour des factures « payable à
  30 jours », « à régler avant », « paiement sous ». Mentions de délai sans mention de
  paiement effectué → facture fournisseur ; l'inverse → achat comptant
  (`operation_corrigee`) ; devis, relevé de compte, facture de vente, ou pièce sans
  montant, date ni fournisseur → pas une dépense. Une réponse « pas une dépense » du
  modèle n'est jamais retournée en dépense (une facture de vente deviendrait une charge).
- **Montants inventés** : HT ou TVA absents du texte, TVA nulle, HT recopié du TTC sans
  TVA → non pré-remplis (`detail_absent_du_texte` quand le montant est absent du texte).

Mesure : les **mêmes 25 réponses brutes** rejouées (`scoring.evaluate_record`) donnent
12/25 entièrement justes, champs 65 % → 86 %, non-invention 59 % → 92 %, date 33 % →
100 %, opération 36 % → 96 %. Réserve : les règles ont été écrites en voyant ces 25 cas ;
le gain réel se mesurera sur les 110 autres cas et sur de vraies pièces. Restent des
erreurs du modèle (totaux non lus sur piece-001 et piece-015, références tronquées).
Tests : `test_ai_propositions.py` (date reprise, ambiguë, absente ; type corrigé ;
pièce illisible ; HT/TVA absents ; montant écrit avec séparateurs).
L'ancien test « date absente » attendait un champ vide pour « 0512-06-20 » face à
« 05/12/2026 » : c'est précisément le cas désormais repris et signalé ; le cas absent
est gardé avec une autre date.

## 2027-01-01 — Numéro de facture unique (PDF = relance) et jeux de données relatifs à l'année

Défaut de production repéré lors du changement d'année : l'e-mail de relance datait le
numéro par l'**année d'émission** (`reminders._numero_affichage`), le PDF par l'**année de
début d'exercice**. Sur l'exercice glissant 2026-2027, une facture émise en 2027 portait
FAC-2026-00001 sur le PDF et FAC-2027-00001 dans la relance ; idem pour tout exercice
décalé. La balance âgée exportée écrivait « FAC-00001 », sans exercice.

- Source unique : `kora.sales.pdf.format_document_number` (préfixe, année de début
  d'exercice, cinq chiffres) et sa nouvelle enveloppe `document_display_number(session,
  document)` qui lit l'exercice du document. Utilisée par : PDF et nom du fichier, e-mail
  d'envoi, e-mail de relance, brouillons de relance IA (`ai_reminders._fill`), écriture
  comptable (référence), avoir (numéro d'origine), export balance âgée PDF/Excel
  (`AgingRow.display_number`). `reminders._numero_affichage` supprimée.
- Tests : `test_email_de_relance_compose_depuis_etat_persiste` exige désormais le numéro
  du PDF (et le compare au nom du fichier PDF) ; nouveau
  `test_relance_et_pdf_portent_le_meme_numero` (exercice civil et exercice décalé
  juillet-juin) ; l'export Excel de la balance âgée doit contenir les numéros complets.
- Écrans : les listes de relances et de règlements affichent un raccourci « FAC-42 » sans
  année (pas de numéro contradictoire, mais abrégé) ; laissé en l'état, l'API ne renvoie
  pas encore de numéro d'affichage pour ces listes.
- Seeds : `seed_demo` calcule l'année du scénario (`scenario_year` : année en cours à
  partir du 1er octobre, précédente sinon), date tout le scénario depuis `ANNEE`, et ouvre
  l'exercice courant par le service après le scénario quand l'année a changé ;
  `seed_platform_recette` crée un premier exercice de 24 mois (année précédente + année
  en cours). Aucun 29 février (contrôlé par `test_seed_annee_relative`). Mot de passe
  fictif et RCCM fictif inchangés. docs/DEMO.md mis à jour (AAAA = année du scénario).

## 2027-01-01 — Alerte de fin d'exercice

Cas réel du jour : le dossier de production n'avait que l'exercice 2026, plus aucune
facture ni écriture datée du 1er janvier ne pouvait être enregistrée.

- API : `GET /companies/{id}/fiscal-years/coverage` (`company:read`, tout membre) —
  niveau `ok` / `ending` / `uncovered`, exercice couvrant aujourd'hui, jours restants,
  existence d'un exercice suivant, exercice proposé (lendemain de la fin du dernier
  exercice, 12 mois, fin de mois bornée). Logique pure `organization/fiscal_coverage.py`
  (seuils documentés : bandeau à 45 jours, rappel à 30 jours).
- Création en un clic : la route existante `POST /fiscal-years` (`fiscal_years:manage`,
  chevauchement, durée maximale, audit `fiscal_year.created`) avec les dates proposées ;
  aucune règle nouvelle, aucune clôture automatique.
- Web : bandeau sur toutes les pages du dossier (layout, sous Suspense) : orange quand
  l'exercice finit dans ≤ 45 jours sans suivant, rouge quand aucun exercice ne couvre
  aujourd'hui ; bouton « Créer l'exercice 2027 » (ou les dates si l'exercice n'est pas
  civil) pour `fiscal_years:manage`, sinon « Demandez au dirigeant ou au comptable… » ;
  masqué sur un dossier archivé. FR/EN.
- Rappel e-mail : balayage quotidien du planificateur (06 h UTC, à côté de D2-a),
  `check_fiscal_year_renewal` par dossier actif (tenant lié, outbox), une seule fois par
  exercice 30 jours avant la fin si aucun exercice suivant, aux membres actifs dont le rôle
  a `fiscal_years:manage` (dirigeant, comptable) ; unicité par mise à jour conditionnelle
  de `fiscal_years.renewal_reminded_on` (**migration 0083**), audit
  `fiscal_year.renewal_reminded`. Les collaborateurs de cabinet (accès par affectation)
  ne reçoivent pas ce rappel : le bandeau les prévient.
- Tests : pytest pur (niveaux, seuils, proposition, exercice décalé, bissextile, trou de
  plusieurs années) et parcours base/worker (création, permissions, 404 inter-dossiers,
  rappel unique, audit) en CI ; vitest du bandeau et de l'action. Dates relatives à la
  date réelle : aucun test ne dépend de l'année.

## 2027-01-01 — CI : suite de tests indépendante du changement d'année

Au 1er janvier 2027, la CI de main (1ed3755, verte la veille) a cassé : 183 tests API en
422 « Aucun exercice ne couvre le 01/01/2027 » et 17 parcours E2E en « Aucun exercice ne
couvre le …/2026 ». Cause : dates en dur d'un côté (premier exercice 2026 de
`make_company`, règlements et bons datés de 2026), date du jour de l'autre (émission,
envoi, brouillons, échéances relatives, exercice proposé par l'écran de création).

- API : `tests/exercice_glissant.py`. Les dossiers commerciaux de test
  (`tests.test_sales._dossier`, fixture `dossier` de test_ai_sales, scénarios de
  test_permissions, dossier non conforme de test_sales_pdf) reçoivent un premier exercice
  de 24 mois (plafond admis) : année précédente + année en cours. Le jour présent y tombe
  toujours ; les dates fixes passent dans l'année précédente (toujours passées, comme à
  l'écriture des tests) ; l'exercice suivant est l'année prochaine ; numéros attendus
  (`FAC-AAAA-00001`, `BC-…`) calculés sur l'année de début. Les autres tests gardent
  l'exercice 2026 en dur : leurs dates sont toutes fixes.
- E2E : `ANNEE`, `jour()` et `jourAffiche()` dans `e2e/helpers.ts` ; les parcours gardent
  l'exercice proposé par l'écran (année en cours) et y datent leurs écritures, CSV,
  verrouillages, exercices suivants et noms de fichiers exportés.
- Aucune assertion affaiblie, aucun test retiré ni ignoré ; deux contrôles renforcés
  (nom de fichier exporté comparé exactement ; parcours-dossier crée de nouveau un vrai
  exercice suivant au lieu de heurter l'exercice en cours).
- time-machine écarté : `created_at` vient de `now()` PostgreSQL (horloge réelle) et est
  comparé à `utcnow()` dans une douzaine de contrôles ; inopérant sur la pile E2E.
- Production (signalé, non modifié) : un dossier sans exercice couvrant le jour ne peut
  plus émettre ni saisir au jour même (créer l'exercice 2027) ; `seed_demo.py` et
  `seed_platform_recette.py` créent un exercice 2026 en dur.
- Production (signalé, non modifié) : le courriel de relance date le numéro par l'année
  d'émission (`sales/reminders.py` `_numero_affichage`), le PDF par l'année de début
  d'exercice (`sales/pdf.py`) : numéros différents pour une même facture dès que
  l'exercice n'est pas l'année civile (premier exercice de 24 mois, exercice décalé).
- Limite connue, antérieure : les tests de relance qui sautent à J+30 touchent l'année
  suivante après le 1er décembre (déjà noté dans test_sales_reminders).

## 2026-12-30 — 7I : fiche tiers depuis un texte collé

Un texte collé (signature d'e-mail, en-tête de facture, carte de visite) → formulaire
« Nouveau tier » pré-rempli. Migration 0079 `ai_partner_drafts` (RLS forcée, mêmes droits
que 0077), module pur `ai/partner_drafting.py` (schéma `kora.tier_draft` v1), service
`partners/ai_drafts.py`, tâche `draft_partner`, routes `/ai/partner-drafts`
(`partners:manage`, 202 puis pending/succeeded/failed, historique par personne). L'IA ne
reçoit que le texte ; chaque valeur n'est reprise que si elle y figure (comparaison
normalisée), e-mail et téléphone validés, doublons possibles (nom, e-mail, téléphone d'un
tier actif) signalés après l'appel ; refus seulement hors champ. Aucune fiche créée par
l'IA : `?proposition=<id>#fiche-tiers` pré-remplit le formulaire habituel. Tests : pytest
pur (contrôles) et parcours base/worker/RLS avec moteur simulé (CI), vitest du
pré-remplissage ; pas d'E2E de la génération (aucun E2E ne simule le moteur IA). Reste :
enregistrer `kora.tier_draft` dans le registre de la passerelle Contabo (opérateur), puis
recette sur la démo.

## 2026-12-30 — 7H v2 : taux cité retenu par Kora, exemples dans les consignes

- Essai sur la démo (main 69c6976, qwen3:8b) : 3 phrases sur 3 préremplies, type juste,
  aucun nombre inventé ; mais quantités « 20 » et « 2 », prix « 600 000 » et « TVA 18 % »
  laissés vides par le modèle.
- `sales_drafting.tax_from_text` : si la phrase parle de taxe et cite un pourcentage qui
  correspond à un seul taux actif du dossier, Kora retient ce taux (il prime sur le choix
  de l'IA) et ajoute la note `taxe_reprise_du_texte` ; aucun taux si plusieurs taux ont ce
  pourcentage ou si la phrase ne parle pas de taxe (« remise 18 % »).
- Consignes : exemples avec Q et P (toujours sans chiffre) pour la quantité et le prix
  unitaire, y compris « Q sacs à P GNF le sac ». Schéma DSIG `kora.sales_draft` v2,
  registre régénéré (script Contabo à lancer en root).

## 2026-12-30 — 7H : facture ou devis depuis une phrase

Une phrase (« Facture à Boutique Diallo : 3 sacs de riz à 450 000 GNF avec TVA ») →
brouillon de vente proposé. Migration 0078 `ai_sales_drafts` (RLS forcée, mêmes droits
que 0077, plus `applied_at`/`applied_by_user_id`/`document_id`), module pur
`ai/sales_drafting.py` (schéma `kora.sales_draft` v1, consignes sans chiffre), service
`sales/ai_drafts.py`, tâche `draft_sales_document`, routes `/ai/sales-drafts`
(`sales:manage`, 202 puis pending/succeeded/failed, historique par personne, `apply`).
Contrôles : quantité et prix exigés en chiffres dans la phrase (sinon ligne « à
compléter »), prix TTC jamais pris pour du HT, client nommé ou retrouvé par son nom,
taux seulement si la phrase parle de taxe, numéro hors liste jamais suivi, échéance
écrite et non passée, 10 lignes au plus ; refus seulement hors champ. « Créer le
brouillon » = `create_document` (brouillon, jamais émis ni numéroté), idempotent sous
verrou ; proposition incomplète → formulaire de création pré-rempli
(`lib/sales-prefill.ts`, proposition relue côté serveur). Tests : pytest pur (sans base)
et parcours base/worker/RLS avec moteur simulé (CI), vitest du pré-remplissage ; aucun
E2E existant ne simule le moteur IA : pas d'E2E de la génération. Reste : enregistrer
`kora.sales_draft` dans le registre de la passerelle Contabo (opérateur), puis recette
sur la démo.

## 2026-12-29 — 7G : tiers nommé retrouvé par Kora

Troisième essai sur la démo (v3, 02287a3) : 5 phrases sur 5 pré-remplies avec la bonne
opération (loyer Orange Money exact ; facture à Diallo SARL = facture client ; règlement
client ; carburant sans montant = montant à saisir, nature 605 et caisse ; facture F-88
reçue de Mamaya Import). Seul défaut : Mamaya Import, présent dans la liste, reçoit un
numéro hors liste du modèle. Kora retrouve désormais seul le tiers quand **un seul**
tiers du bon type a tous les mots de son nom (hors formes juridiques) dans la phrase
(`tiers_repris_du_texte`, à vérifier par la personne). Code seul : consignes et
registre DSIG inchangés.

## 2026-12-29 — 7G v3 : montant à saisir, « facture à » = facture client

Second essai sur la démo (v2, 8db6d87) : loyer payé par Orange Money pré-rempli
exactement ; règlement client pré-rempli (client à choisir) ; « Facture à Diallo SARL »
lu comme une facture fournisseur ; phrase sans montant toujours refusée (montant inventé
par le modèle). v3 : un montant absent de la phrase n'est jamais pré-rempli mais ne fait
plus refuser la demande (`montant_non_repris`) ; consigne « facture à » quelqu'un =
facture client. Schéma `kora.guided_draft` v3.

## 2026-12-29 — 7G v2 : contrôles tolérants après l'essai sur la démo

Démo e1ae180, qwen3:8b sur Contabo, 4 phrases réelles : 1 refus juste (montant inventé
pour une phrase sans montant) et 3 refus injustes (`operation_mismatch`) : le modèle
remplit des champs inutiles (nature sur un encaissement, compte d'arrivée hors virement)
ou choisit une nature d'achat pour une facture client et un client non nommé. v2 : seul
un montant absent de la phrase ou une phrase hors champ fait refuser ; tout compte
douteux est laissé vide et signalé (`checks`), tiers repris seulement si son nom figure
dans la phrase (sans accents ni casse, formes juridiques ignorées). Consignes enrichies
(champs par opération, dépense payée = achat comptant) : schéma `kora.guided_draft` v2,
registre de la passerelle à mettre à jour. Rejeu des 3 réponses : 3 formulaires
pré-remplis exploitables.

## 2026-12-29 — 7G : saisie en langage naturel

Une phrase (« Vendu des marchandises pour 1 250 000 GNF en espèces le 05/12/2026 ») →
paramètres de la saisie guidée. Migration 0077 `ai_guided_drafts` (RLS forcée, même
contrat que `ai_questions`), service `accounting/ai_guided.py`, module pur
`ai/guided_drafting.py` (schéma `kora.guided_draft` v1 ajouté au registre DSIG), tâche
`draft_guided_entry`, routes `/ai/guided-drafts` (`entries:write`, 202 puis
pending/succeeded/failed, historique par personne). Contrôles : montant exigé en chiffres
dans la phrase, date reprise seulement si elle y figure, numéros pris dans les listes
fermées, cohérence opération/nature/tiers/trésorerie. Web : encadré « Décrire l'opération
en une phrase » sur la page Saisie guidée (module IA + moteur ouvert, sinon message),
historique, lien « Ouvrir dans la saisie guidée » qui pré-remplit le formulaire par l'URL
(`lib/guided-prefill.ts`, valeurs revalidées) avec l'avertissement « l'IA peut se
tromper ». Aucune écriture créée par l'IA : la personne passe par l'aperçu puis le
brouillon existants. Tests : pytest (contrôles purs + parcours base/worker/RLS), vitest
du pré-remplissage, E2E du pré-remplissage par l'URL (aucun E2E existant ne simule le
moteur IA : la génération elle-même n'est pas jouée en E2E). Reste : enregistrer
`kora.guided_draft` dans le registre structured de la passerelle Contabo (opérateur),
puis recette sur la démo.

## 2026-12-29 — Raccourcis d'ajout en haut des pages Tiers et Utilisateurs

Retour de l'utilisateur : les formulaires « Nouveau tier » et « Donner accès à une personne »
sont sous les listes et passent inaperçus. Bouton dans l'en-tête de chaque page (droits
`partners:manage` / `members:manage`), qui descend au formulaire (`#fiche-tiers`,
`#donner-acces`). E2E achats : le raccourci mène au formulaire.

## 2026-12-28 — Production a12ed99 et lien privé chiffré vers la passerelle IA

Production déployée sur a12ed99 (accord de l'utilisateur) par `deploy.sh` : sauvegarde
pré-migration vérifiée, migrations 0058→0076, IA désactivée. Pour brancher l'IA DSIG sans
exposer la passerelle (option validée : https privé), `KORA_AI_GATEWAY_CA_FILE` (autorité
interne, `ai/tls.py`) est pris en compte par la lecture des pièces, le mode `dsig` et la
sonde des agents ; vérification du nom d'hôte conservée. Tests : vrai serveur https local
signé par une autorité de test (jointe, refusée sans autorité, autre autorité refusée, nom
d'hôte vérifié) et validation de la configuration. Documentation : `DEPLOIEMENT.md` §6 ter.

## 2026-12-28 — D2-c : échéances dans la console DSIG

Branche `final99/d2c-licences-echeances`. Route `GET /platform/license-overview`
(`tenancy/license_overview.py`, filtre `expiring`, tenant lié dossier par dossier),
écran Licences avec date de fin, badge et filtre « Expire bientôt (30 jours) ». Tests API
(statuts, filtre, suite programmée, expirée, accès refusé hors plateforme) et E2E C03.
Le plan D2 (alertes, bandeau, vue DSIG) est terminé ; rien n'est déployé.

## 2026-12-28 — D2-b : bandeau d'échéance de licence

Branche `final99/d2b-bandeau-licence` (sur D2-a). Route `GET /companies/{id}/license-standing`
(`tenancy/license_expiry.standing`, décision du bandeau côté serveur, sans prix), bandeau
masquable pour la journée dans le layout du dossier (`components/licenses/license-banner.tsx`,
`lib/license-banner.ts`), textes FR/EN. Tests : API (sans licence, essai, payant long, fin à
30 jours, suite programmée, à venir, expirée), vitest (message, masquage par dossier), E2E C03
(bandeau visible puis masqué). Contrat et types régénérés. Reste : vue DSIG « expire bientôt ».

## 2026-12-28 — D2-a : alertes d'expiration de licence

Branche `final99/d2-alertes-expiration`, plan validé par l'utilisateur. Migration 0076
`license_expiry_notices` (RLS forcée, une alerte par palier), service
`tenancy/license_expiry.py`, tâches `scan_license_expiry` / `check_license_expiry` (outbox
dans la même transaction que l'alerte et l'audit), passage quotidien du planificateur à
partir de 06 h UTC, gabarits `license_expiry_owner` (FR/EN) et `license_expiry_internal`.
Tests : paliers (paramétré), idempotence et expiration de bout en bout par le worker, suite
programmée, isolation RLS, sans adresse commerciale, planificateur une fois par jour.
Détail : `docs/MODULARITE.md` § D2-a. Reste D2-b (bandeau et vue DSIG).

Même session, hors dépôt : passerelle DSIG de Contabo mise à jour en d70ca47 avec la sortie
structurée et qwen3:8b (script lancé en root par l'utilisateur), démo Kora sur 42b469a
branchée en `dsig` : les 5 tâches IA répondent (59 à 141 s). Production non touchée.

## 2026-12-27 — Contrôles IA renforcés après la qualification des modèles DSIG

Branche `final99/ia-dsig-controles`. Qualification sur Contabo (12 cas fictifs construits avec
les vraies fonctions `user_prompt` de Kora, réglages de la passerelle : `format` = schéma,
`temperature` 0, sans réflexion) :

| Modèle | Format valide | Éléments justes | Temps par réponse |
|---|---|---|---|
| qwen3:1.7b | 12/12 | 8/18 | 7 à 30 s |
| qwen3:4b | 12/12 | 11/18 | 12 à 80 s |
| qwen3:8b | 12/12 | 14/18 | 20 à 140 s |

Deux défauts de Kora, indépendants du modèle, corrigés ici :
- **Revue commentée (7E)** : les descriptions des règles envoyées au modèle contenaient des
  numéros de compte (« (57) », « (40, hors avances 409) ») alors que toute réponse contenant un
  chiffre est rejetée ; les modèles les recopiaient (4 commentaires sur 4 rejetés). Descriptions
  sans chiffre, vérifiées par un test.
- **Proposition d'écriture (7B)** : une date bien formée mais absente de la pièce (« 0512-06-20 »
  lu dans « 05/12/2026 ») était pré-remplie. Elle ne l'est plus : contrôle
  `date_absente_du_texte` (formes jj/mm/aaaa, jj.mm.aa, aaaa-mm-jj, « 5 décembre 2026 »).

Le registre `docs/ai/REGISTRE_DSIG_STRUCTURED.json` est inchangé (seules les consignes système
sont des empreintes). Reste : déployer la passerelle d70ca47 sur Contabo avec qwen3:8b pour la
tâche `structured`, délai Kora porté à 300 s, puis essai de la démo.

## 2026-12-27 — Réglages IA transmis par le compose de production

Branche `final99/ia-reglages-compose`. L'audit du 27-12 a montré que
`deploy/vps/compose.yml` ne transmettait ni `KORA_AI_READING_ENABLED`, ni
`KORA_AI_GATEWAY_URL`, ni `KORA_AI_GATEWAY_KEY`, ni le modèle ou l'effort de Claude.
Conséquences :
- la lecture des pièces (7A) ne pouvait pas être activée en production, et avec elle
  7B, le déclenchement « pièce déposée » et l'agent A04 ;
- `KORA_AI_STRUCTURED_PROVIDER=dsig` exigeait une URL jamais transmise, donc l'API
  ne démarrait pas.

Le contrôle CI ne voyait rien : il ne vérifiait que les variables non commentées.
- **compose** : les 5 variables sont transmises. Leurs valeurs par défaut sont celles
  du code (désactivé, vide, `claude-opus-5-5`, `medium`) : rien ne change tant que le
  `.env` n'est pas modifié.
- **`env.example`** : section 7A documentée, modèle et effort ajoutés. La note
  « Aucun agent n'est encore inscrit » est remplacée par la liste des agents A04 à A08.
- **`scripts/check-compose-env.py`** : pour la production, les réglages en commentaire
  (`# VAR=`) doivent aussi atteindre les conteneurs. Seule exception : la clé
  d'administration des sauvegardes, qui reste hors du VPS (KF-09). Le contrôle a été
  éprouvé : il échoue si l'on retire `KORA_AI_GATEWAY_URL`.
- **`docs/DEPLOIEMENT.md` §6 ter** : procédure d'activation de l'IA, avec réglages,
  prérequis, réseau (tunnel 127.0.0.1 injoignable, https exigé), module par dossier et
  points juridiques. La docstring de `ai/agents/__init__.py` est corrigée.
- **Mention du moteur réel** : `GET /api/v1/ai/engine` renvoie le seul nom du moteur
  (`claude`, `dsig` ou `disabled`), sans clé, URL ni donnée de dossier. Les écrans
  Trésorerie, Questions IA, Revue et Proposition d'écriture nomment désormais le
  destinataire réel des données, avec « {engine} » dans les textes au lieu de
  « Claude (Anthropic) » figé, qui était faux en mode dsig. Une proposition déjà
  rédigée nomme le moteur qui l'a produite, d'après le modèle enregistré. Tests :
  `tests/test_ai_moteur_annonce.py` (6 cas), `lib/ai-engine.test.ts` (2) et la lecture
  dans `dal.test.ts`. Vitest complet : 793 tests, instructions 48,7 %.
- **Non fait, sur décision** : aucune activation et aucun changement réseau. Sans
  point d'accès TLS vers la passerelle joignable depuis les conteneurs, 7A reste
  impossible en production.

## 2026-12-27 — C03 : publier une offre et attribuer une première licence depuis l'API

Branche `final99/c-attribution-licences`. L'audit de commercialisation du 27-12 a relevé
deux manques : `publish_offer` et `assign_license` n'étaient appelées que par le script
de recette, sans route ni écran. Une vente était donc impossible sans accès au serveur.
- **Publication d'une offre** : `POST /platform/commercial-offers`, sans prix. Modules
  du catalogue livrés, prérequis inclus, doublons et champs inconnus refusés. Une même
  version donne un 409. `OfferOut` expose désormais `modules`, en ajout seul.
- **Première attribution** : `POST /platform/module-clients/{id}/licenses`, d'essai ou
  payée. Elle passe par `tenancy/license_creation.py` (motif, refus du rétroactif),
  puis par `assign_license` (administrateur actif, offre publiée, contrainte GiST).
- **Tests** : `tests/test_c03_offres_licences_http.py`, 4 cas (RBAC, IDOR, validation,
  409, audit, chaîne vérifiée, modules inchangés). Les deux gardes qui figeaient
  l'absence de toute écriture sur `/licenses` incluent maintenant le POST revu. Le test
  générique des routes plateforme reçoit un corps valide pour la publication.
- **Vérifié en local** : ruff, format, mypy (fichiers touchés), contrat régénéré (ajouts
  seuls), tsc web, vitest de `commercial.test.ts`. pytest n'a pas été lancé, il passe
  par la CI.
- **Écran** `/administration/licences` :
  - carte « Offres publiées » : liste avec modules, et formulaire de publication avec
    confirmation, qui précise qu'aucun prix n'est enregistré ;
  - carte « Nouvelle attribution » sur le dossier choisi : offre, type (essai par
    défaut), début au plus tôt aujourd'hui, fin, motif.
  - Les libellés des modules sont partagés dans `lib/module-names.ts`.
  - 11 tests vitest : actions (corps envoyé, refus locaux sans appel, erreurs de l'API)
    et formulaires. Deux mutations ont été vérifiées : type par défaut et plafond vide.
  - Un scénario E2E a été ajouté à `administration-licences.spec.ts` (publication,
    attribution d'un essai, 409 au double envoi).
  - Vitest complet : 801 tests, instructions 48,88 %, branches 36,93 %.
- **Reste** : essai automatique à l'inscription et durée de l'essai (décision
  commerciale D10), alertes d'expiration D2, prix des offres (grille non validée).

## 2026-12-27 — Couverture web, 5e lot : synchronisation hors connexion, pièces, cabinets, financement, prévision

Branche `final99/q-couverture-web-5`, depuis main 70bc41f. 62 tests ajoutés (790 au total) :
- **synchronisation hors connexion (`lib/offline/sync.ts`)**, stockage simulé en mémoire et
  vraies règles de `model.ts` :
  - ordre de saisie ; brouillon créé ou refus conservé avec son motif ;
  - arrêt sur `auth`, sur `retry` et sur Server Action injoignable ;
  - saisie retirée pendant l'envoi jamais recréée ; autre utilisateur ignoré ;
  - rétention de 7 jours, sauf si une photo reste ;
  - photos : envoyées puis effacées, refusées avec motif, arrêt sur panne ou session ;
  - verrou Web Locks propre à l'utilisateur ;
- **pièces justificatives** : corps brut avec nom et type ; « déjà jointe » (200) ; lecture et
  proposition IA coupées (503) dites, sans repli ; proposition relue appliquée avec le seul
  compte utile à l'opération ;
- **cabinets** : nom, collaborateur et dossier exigés ; rôle collaborateur imposé ;
- **dossier de financement** : durée de lien de 1 à 90 jours ; jeton rendu une seule fois ;
  consultation par le corps de la requête, sans jeton de session ;
- **prévision de trésorerie** : « 1e3 », « 0x10 », négatif et dépassement refusés ; seuil de
  surveillance sous le critique refusé ; scénario inconnu ramené à NEUTRE.
Mesure locale : instructions 48,69 %, branches 36,8 %, fonctions 43,07 %, lignes 49,48 %.
Plancher relevé à 49/48/43/36.
Contrôles par mutation : contrôle de surveillance ≥ critique retiré ; saisie recréée après
retrait. Chacune fait échouer son test. Aucun code applicatif modifié.

## 2026-12-27 — Couverture web, 4e lot : éditeur d'écritures, contrepartie suggérée, précontrôle d'import

Branche `final99/q-couverture-web-4`. 21 tests de composants clients (711 au total) :
- **éditeur d'écritures** : totaux exacts au-delà de 2^53 ; compte inconnu, montant
  invalide, débit et crédit à la fois, aucune ligne : refusés sans envoi ; contenu
  envoyé (montants en chaînes, compte résolu par son numéro, pièce vide à null,
  intention) ; brouillon repris ; après un refus de validation, l'identifiant du
  brouillon créé et la même clé d'idempotence sont renvoyés ;
- **contrepartie suggérée (L5b)** : une seule demande 400 ms après la dernière
  frappe ; rien sous 3 caractères ; « Utiliser » sélectionne sans enregistrer ;
  panne signalée ; réponse périmée ignorée ; changement de type et réinitialisation ;
- **précontrôle d'import (L2)** : suivi de la tâche jusqu'au rapport ; échec du worker
  avec motif ; anomalies page par page ; brouillons puis validation après
  `confirm` ; sans droit de validation ; annulation ; fichier de plus de 10 Mo.
Mesure locale (avant intégration de #587) : instructions 45,83 %, branches 34,53 %,
fonctions 41,74 %, lignes 46,58 %. Plancher relevé à 46/45/41/34. Aucun code
applicatif modifié.

## 2026-12-27 — Trésorerie : pagination des mouvements, relevés et lignes réellement transmise

Défaut relevé en écrivant les tests de `lib/dal.ts`, présent depuis la phase 3B.
`getTreasuryMovements`, `getTreasuryStatements` et `getStatementLines` plaçaient
`query` hors de `params` : openapi-fetch l'ignorait. L'API appliquait donc ses
défauts, et l'écran taisait le reste sans le dire :
- **mouvements** : 100 au plus, les plus anciens d'abord. Au-delà, les mouvements
  récents n'apparaissaient pas ;
- **relevés** : 50 au plus ;
- **lignes de relevé** : 100 au plus, alors que l'en-tête annonçait « N lignes ».

La limite visée de 500 aurait d'ailleurs été refusée (`MAX_PAGE_SIZE` = 200).
Correction :
- requêtes par pages de 200 avec un décalage (`lib/treasury-pages.ts`) ;
- `PageNav` (bornes « x–y sur N », Précédent/Suivant) sous chacune des trois listes,
  absente quand tout tient sur une page ;
- paramètres `mouvements`, `releves` et `lignes` conservés dans les liens de l'écran ;
- la liste vide est décidée par le total, et non par la page.
Tests : 17 nouveaux, dont 3 qui échouent sur l'ancien code. tsc et eslint propres.
Aucun changement d'API.

## 2026-12-27 — Couverture web, 3e lot : dossiers, facturation, bons de commande, assistant d'import, lectures

Branche `final99/q-couverture-web-3`, depuis main 316f9ad. Même harnais. 139 tests
ajoutés (690 au total) :
- **dossiers** : création en GNF avec premier exercice facultatif ; fiche, exercice
  et comptes ; taux en points de base, code en majuscules ; rôle inconnu ramené à
  `PME_LECTEUR` ; invitation dont l'email n'est pas parti signalée en erreur ;
  vérification de la chaîne d'audit ;
- **facturation des abonnements** : contrôles avant appel (FR et EN) ; montant
  entier en chaîne ; clé d'idempotence du règlement ; motif d'annulation ;
- **bons de commande** : ligne invalide désignée par son numéro ; champs vides
  omis ; refus de l'API rendu à chaque étape du circuit ;
- **assistant d'import** : dépôt en corps brut, 10 Mio, extensions ; 404 = fichier
  expiré ; préfixe « Value error, » retiré ; mise en attente puis précontrôle ;
  profil avec version attendue ;
- **lectures (`lib/dal.ts`)** : 401 → connexion, 404 → introuvable, autre échec =
  erreur explicite ; toutes les pages de comptes actifs, sans boucle infinie ;
  dossier archivé en lecture seule ; route et paramètres de 64 lectures.
Mesure locale : instructions 42,6 %, branches 32,08 %, fonctions 38,59 %,
lignes 43,36 %. Plancher relevé à 43/42/38/32.
Contrôles par mutation : `can()` sans la règle d'archivage, et rôle transmis sans
filtre. Chacune fait échouer des tests. Aucun code applicatif modifié.
Défaut relevé, corrigé à part : `getTreasuryMovements`, `getTreasuryStatements` et
`getStatementLines` placent `query` hors de `params`. La pagination n'est donc pas
envoyée, et l'API applique ses défauts (100, 50, 100).

## 2026-12-27 — Couverture web, 2e lot : paie, analytique, imports, authentification, hors connexion, proxy

Branche `final99/q-couverture-web-2` (empilée sur #584). Même harnais, qui
conserve désormais les en-têtes envoyés (`sentHeaders`). 89 tests ajoutés
(551 au total) :
- **paie** : fiche, contrat, lot et éléments variables ; refus sans appel ; salaire
  en chaîne ; révision attendue transmise ;
- **analytique** : poids entiers 0 à 1 000 000 ; centres non UUID refusés ; modèle
  prioritaire sur les poids ; motif exigé pour une correction ;
- **imports** : 10 Mo, format et séparateur contrôlés avant le dépôt ; corps brut ;
  précontrôle confié au worker ; pagination du rapport ;
- **authentification** : cookies httpOnly posés et effacés ; page de retour externe
  ignorée ; jeton MFA seul quand la 2FA est exigée ; déconnexion locale même si
  l'API est injoignable ; mot de passe transmis sans être rogné ;
- **hors connexion** : instantané (journaux actifs, périodes saisissables après
  verrouillage) ; synchronisation idempotente avec second essai sur 409 ;
  `auth` sur 401 ; nouvel essai sur 429, 5xx et panne réseau ; marqueur serveur
  `X-Kora-Offline-Sync` ; photos contrôlées (type, taille) ;
- **proxy** : garde des pages, langue, CSP et `no-referrer` des pages à jeton ;
  renouvellement de session (dernière adresse `X-Forwarded-For` seulement,
  cookies effacés sur 401, session gardée si l'API est en panne).
Mesure locale : instructions 38,63 %, branches 29,75 %, fonctions 33,64 %,
lignes 39,33 %. Plancher relevé à 39/38/33/29.
Contrôles par mutation : suppression du second essai sur 409, et première
adresse au lieu de la dernière dans `X-Forwarded-For`. Chacune fait échouer
son test. Aucun code applicatif modifié.

## 2026-12-27 — Couverture web : tests des Server Actions (ventes, achats, trésorerie, écritures, agents)

Branche `final99/q-couverture-web`. Harnais `apps/web/src/test/server-actions.ts` :
le VRAI client API (`api()`, openapi-fetch, `failure()`) tourne contre un `fetch`
simulé ; seuls les cookies (`next/headers`), `refresh` (`next/cache`) et, pour les
écritures, `redirect` sont simulés. Chaque test vérifie la requête réellement émise
(méthode, chemin, corps JSON) : montants transmis en chaînes de chiffres, saisie
invalide refusée **sans aucun appel**, erreur de l'API rendue telle quelle,
erreur de validation FastAPI listée. 116 tests ajoutés (`lib/actions/{sales,
purchases,treasury,ledger,ai-agents}.test.ts`), 462 au total.
Mesure locale : instructions 23,81 → 31,41 %, branches 20,39 → 24,74 %,
fonctions 25,58 → 29,56 %, lignes 23,64 → 31,80 %. Plancher de non-régression
relevé à 31/31/29/24 (lignes/instructions/fonctions/branches), juste sous la mesure.
Contrôle par mutation : un montant de règlement envoyé en nombre au lieu d'une
chaîne fait échouer le test correspondant. Aucun code applicatif modifié.
Reste non couvert : `lib/offline/store.ts`, `components/offline/*`, `lib/dal.ts`,
`proxy.ts`, actions d'analytique, de paie, d'imports et d'authentification.

## 2026-12-27 — P10 : score recalculé sur preuves, 83/100 (CAP 99 agentique)

- `docs/audits/final99/cap99-agentic/14_MATRICE_MATURITE_CAP99.md`. Référence : `main`
  `535dd35`, CI run 52031746134 verte (API 2 754 tests, couverture 91,63 %). Couverture web
  mesurée en local sur le même SHA : 23,81 %.
- 81 → 83 :
  - Fonctionnalités +1 : multi-comptes (#527) et marge/BFR (#528) ;
  - Data +1 : catalogue et dictionnaire des KPI (#529, #565).
- L'axe IA était déjà au maximum (2/2) : la campagne agentique n'ajoute aucun point, et la
  grille n'est pas modifiée pour qu'elle en ajoute.
- Seuils 90, 95 et 99 non atteints, pas de GO.
- Bloqués sans accord :
  - A09, A11 (Contabo) ;
  - A12 (serveurs) ;
  - tableau d'administration multi-dossiers (décision sur le périmètre).
- Registre des PR (rapport 13) complété de #550 à #582.

## 2026-12-27 — A10b-3 : état des agents d'un dossier et mode dégradé explicite (P01-F)

- `ai/agents/status.py` + `GET /ai/agents/status` (droit `entries:read`) : coupe-circuit
  global, module du dossier, plage horaire (ouverte ou non), exécutions du jour et
  plafond, échecs sur 7 jours (agent, code, date ; 10 derniers), moteur des sorties
  structurées et, en mode `dsig`, sonde réelle de la passerelle `GET /readyz` (3 s, sans
  clé, sans redirection) : `ready`, `not_ready` (503), `unreachable`. `degraded` = moteur
  choisi mais indisponible. Ni prompt, ni clé, ni nom de modèle, ni autre dossier.
- Écran : panneau « État des agents pour ce dossier » en tête de `/agents-ia`, alerte
  explicite en mode dégradé, rappel que seule la préparation des pièces utilise un modèle.
- Vérifié : `tests/test_a10b_etat_agents.py` (5 cas, fausse passerelle HTTP locale :
  prête, 503, port fermé ; quota et échecs du seul dossier ; lecteur autorisé) ; mutation
  « dégradé ignoré » détectée ; mutation « filtre applicatif du dossier retiré » NON
  détectée : la RLS cache déjà les autres dossiers (isolation garantie par la base, filtre
  applicatif conservé en défense en profondeur). 844 tests API ciblés ; ruff, mypy 2.5 ;
  web : 3 tests du panneau, Vitest 346/346, tsc, ESLint.
- A10 terminé côté dossier. Le tableau d'administration plateforme multi-dossiers n'est
  pas fait : le SUPER_ADMIN n'a pas accès aux données des dossiers (décision 2026-10-23),
  une vue agrégée sans données de dossier est à cadrer.

## 2026-12-26 — A10b-2 : pause d'un agent pour un dossier (P01-F)

- Migration 0075 : table `ai_agent_pauses` (une ligne par dossier et agent, RLS forcée,
  `kora_app` : SELECT, INSERT, DELETE).
- `executor.submit` ne crée rien pour un agent en pause ; `executor.execute` annule
  l'exécution en file (`agent_paused`) au lieu de la lancer. Les propositions déjà écrites
  restent à décider.
- API : `GET /ai/agents` (agents inscrits et pause), `POST /ai/agents/{agent}/pause` et
  `/resume` (droit `entries:write`, comme l'annulation ; nom validé ; agent inconnu = 404),
  idempotentes, auditées une seule fois (`ai_agent.paused` / `ai_agent.resumed`).
- Écran : état et bouton « Mettre en pause » / « Reprendre » sur chaque carte du catalogue.
- Vérifié : `tests/test_a10b_pause_agent.py` (3 cas : file annulée et création bloquée,
  reprise ; idempotence et audit, 404/422 ; lecteur refusé, autre dossier non touché) ;
  deux mutations détectées (création, exécution) ; 939 tests API ciblés (A03–A08, A10b,
  isolation, migrations, catalogue) ; ruff, mypy ; web : tsc, ESLint, Vitest 343/343.
- Reste A10b : tableau d'administration (quotas, erreurs, disponibilité de la passerelle).

## 2026-12-26 — A10b-1 : rejet d'une proposition d'agent avec motif (P01-F)

- Migration 0074 : colonne `decision_reason` de `ai_agent_proposals` (texte facultatif),
  deux contraintes en base : motif seulement sur une proposition rejetée, 1 à 500
  caractères hors espaces.
- API : `POST …/agent-proposals/{id}/reject` accepte un corps facultatif `{reason}`
  (`AgentRejectIn`, champs inconnus refusés, espaces retirés, 500 caractères au plus ;
  vide = sans motif) ; `AgentProposalOut.decision_reason` ; motif journalisé dans
  l'audit chaîné (`motif`), absent quand il n'y en a pas. Contrat et catalogue des
  données régénérés.
- Écran : champ « Motif du rejet » dans le formulaire de rejet, section « Propositions
  rejetées récemment » (10 dernières, motif ou « Sans motif »).
- Vérifié : `tests/test_a10b_motif_rejet.py` (8 cas, dont 422 sans décision, 500
  caractères accepté, contrainte en base) ; deux mutations détectées (audit sans motif,
  espaces non retirés) ; A03b/A03c, isolation des dossiers, migrations et catalogue :
  881 tests ; ruff, mypy ; web : tsc, ESLint, Vitest 343/343. Build et E2E : CI.
- Reste A10b : pause d'un agent par dossier, tableau d'administration (quotas, erreurs,
  disponibilité de la passerelle avec statut dégradé explicite).

## 2026-12-26 — A10a : centre de contrôle des agents, vues lisibles et catalogue (P01-F)

- Écran « Agents IA » : chaque nature de proposition connue a sa vue
  (`components/agents/agent-proposal-content.tsx`) — paires de rapprochement et lignes
  ambiguës (A05), liste de recouvrement priorisée avec lien vers la facture (A06), rapport
  DAF par section avec variations libellées et constats (A07), contrôle qualité avec
  chaîne d'audit, revue L5a et données manquantes (A08). Vues construites sur les champs
  structurés (FR/EN), montants par `formatMoney` sans calcul, liens limités aux écrans
  du dossier.
- Contrôle de forme champ par champ, fait **pendant** la construction de la vue : une
  forme inattendue (montant non entier, lien hors du dossier, agent plus récent) revient
  au contenu brut au lieu de casser la page. Nature inconnue (A04) : contenu brut.
- Effet écrit sur chaque carte ; « Prendre connaissance » pour les natures sans effet
  (A06–A08). La mention générale « les approuver n'applique encore rien » était devenue
  fausse avec A05 (l'approbation confirme les rapprochements) : remplacée.
- Catalogue des cinq agents (déclenchement, choix du dossier, effet) et rappel que rien
  ne tourne sans l'orchestrateur ni le choix du dossier.
- Vérifié : 7 tests Vitest du composant (dont repli brut et lien externe refusé), suite
  web 343/343, `tsc`, ESLint `--max-warnings=0`. Build Next et E2E : CI. Reste (A10b) :
  rejet avec motif (API), pause d'un agent par dossier, tableau d'administration
  (quotas, erreurs, disponibilité de la passerelle).

## 2026-12-26 — A08 : agent qualité des données et audit, contrôle hebdomadaire (P01-E)

- Agent `qualite.controle_hebdo` v1 (`ai/agents/data_quality.py`), **sans modèle** :
  chaque lundi, un contrôle qui rassemble des vérifications existantes, sans rien
  corriger : revue L5a de l'exercice en cours (doublons, soldes anormaux, vieux
  brouillons, pièces manquantes, montants inhabituels) et comptes non affectés aux
  postes, dans un même instantané ; intégrité de la chaîne d'audit (`verify_chain` :
  résultat seul, jamais le contenu) ; clients actifs sans email et tiers sans
  identifiant fiscal ; lignes de relevé à rapprocher. Gravités de L5a, chaîne rompue
  = « important » ; chaque section porte l'écran qui corrige.
- Tâche interne « Agents IA » (droit `entries:read`), prise de connaissance sans effet ;
  un contrôle plus récent rend le précédent périmé. Déclenchement : `run_ai_automations`
  le lundi, orchestrateur actif (faux par défaut), revue du lundi choisie, module IA
  actif ; une exécution par semaine ISO.
- Vérifié : `tests/test_a08_agent_qualite.py` (5 cas), 2 mutations détectées (chaîne
  rompue non comptée, filtre email retiré) ; A05–A07, 7F2, audit verts ; ruff, mypy
  `src tests`. `test_l5_revue` : 1 échec local dû au stockage S3 absent (pièce jointe
  503), non lié. Reste : écran dédié, contrôles supplémentaires à définir avec
  l'expert-comptable (compte d'attente, TVA).

## 2026-12-26 — A07 : agent DAF et trésorerie, rapport hebdomadaire (P01-D)

- Agent `daf.rapport_hebdo` v1 (`ai/agents/finance_report.py`), **sans modèle** : chaque
  lundi, un rapport interne qui **reprend** les calculs de Kora, sans en inventer :
  trésorerie 52/53/55/57 et activité (tableau de bord 2h), marge XA et BFR BK − DP
  (pilotage F05d), encours/part échue/DSO/recouvrement (B4) et encours/DPO (4F), dans
  un même instantané REPEATABLE READ ; prévision 30/60/90 jours neutre et point bas du
  scénario prudent (3E, si le module « Prévisionnel » est actif) ; variations depuis le
  rapport précédent ; constats factuels (brouillons, comptes non affectés, trésorerie
  négative, statut de prévision du moteur 3E, historique insuffisant), chacun avec le
  chemin de l'écran source.
- Tâche interne « Agents IA » (outil `daf.rapport_hebdo`, droit `entries:read`) ; la
  prise de connaissance n'a aucun effet ; un rapport plus récent rend le précédent
  périmé. Déclenchement : passage quotidien `run_ai_automations` le lundi, orchestrateur
  actif (faux par défaut), revue du lundi choisie (`weekly_review`), module IA actif ;
  une exécution par semaine ISO.
- Vérifié : `tests/test_a07_agent_daf.py` (5 cas), 2 mutations détectées (variations
  ignorées, version constante) ; A04–A06, 7F2, tableau de bord et prévisionnel verts ;
  ruff, mypy `src tests`. Reste : écran dédié du rapport, export PDF, regroupements à
  valider par un expert-comptable (comme le tableau de bord et F05d).

## 2026-12-26 — A06 : agent de recouvrement, liste quotidienne des relances (P01-C)

- Agent `recouvrement.priorites` v1 (`ai/agents/collections.py`), **sans modèle**
  (budget d'appels nul) : chaque jour, factures échues non soldées lues par la requête
  déterministe 4D (`reminders.overdue_invoices`), classées par tranche de retard
  (> 90, 61–90, 31–60, 1–30 jours), puis solde restant dû, puis ancienneté. Chaque
  ligne : niveau de relance à faire, raisons en clair, signalements « sans email »,
  « relancée aujourd'hui », « message IA préparé » (7F2) ; montants en chaîne,
  totaux par tranche ; 50 factures listées au plus (au-delà : `truncated`).
- Résultat = **tâche interne** dans « Agents IA » (outil `recouvrement.proposer_liste`,
  `draft`, droit `sales:read`) ; prise en charge par `sales:manage`, **sans aucun
  effet** : aucune relance créée, aucun email, SMS ni WhatsApp. Chaque relance reste
  un clic dans l'écran Recouvrement (4D) ; les relances automatiques B2 et 7F3 gardent
  leur politique. Version = empreinte des factures échues (soldes, relances faites) :
  un paiement ou une relance entre-temps rend la tâche périmée.
- Déclenchement : passage quotidien `run_ai_automations`, si l'orchestrateur est actif
  (`KORA_AI_AGENTS_ENABLED`, faux par défaut), que le dossier a choisi les messages de
  relance (`reminder_drafts`) et que le module « Assistant IA » est actif ; une
  exécution par dossier et par jour (sujet `recouvrement:<date>`).
- Vérifié : `tests/test_a06_agent_recouvrement.py` (6 cas), 2 mutations détectées
  (tri sans tranche, version constante) ; ruff, mypy `src tests`. Reste : écran dédié
  de la liste (contenu brut dans « Agents IA » aujourd'hui), brouillons de relance
  FR/EN propres à l'agent (aujourd'hui 7F2), règles de fréquence à valider avec le
  métier.

## 2026-12-26 — A05 : agent de rapprochement d'un relevé (P01-B)

- Agent `releves.rapprochement` v1 (`ai/agents/reconciliation.py`), **sans modèle**
  (budget d'appels nul) : chaque ligne en attente du relevé passe au moteur 3C
  (`propose_candidates` : même compte, montant égal, sens cohérent, jamais rapproché).
  Paire nette = candidat seul assez proche (≤ 3 jours) ou devançant le second d'au moins
  10 points, et mouvement revendiqué par une seule ligne (dédoublonnage). Les autres
  lignes sont listées « ambiguës » ou « sans candidat », jamais proposées. 200 lignes
  au plus par exécution (au-delà : signalé `truncated`).
- Une proposition par relevé (outil `rapprochements.proposer`, `draft`, droit
  `treasury:read` pour préparer) : score, écart, raisons en clair, montants en chaîne.
  Rien de net : exécution terminée sans proposition.
- Approbation (`treasury:manage`) : chaque paire confirmée par
  `reconciliation.confirm_match` au nom de la personne qui approuve (verrous, audit par
  ligne, réversible), dans la transaction de la décision. Version = empreinte des lignes
  du relevé et des mouvements du compte : un changement entre-temps rend la proposition
  périmée, rien n'est appliqué.
- Socle : effets à l'approbation par nature (`proposals.register_applier`, même
  transaction que la décision) ; `AgentContext.record` (journal sans contenu métier).
- Déclenchement : import d'un relevé, orchestrateur actif (`KORA_AI_AGENTS_ENABLED`,
  faux par défaut) et déclenchement « relevés » du dossier (`categorize_statements`) ;
  la catégorisation 7C garde son propre chemin.
- Vérifié : `tests/test_a05_agent_rapprochement.py` (5 cas), 3 mutations détectées
  (approbation sans effet, dédoublonnage retiré, version constante) ; A03b/A03c/A04
  verts ; ruff, mypy `src tests`. `test_treasury_reconciliation` : mêmes 12 échecs
  qu'avec main intact (import de relevé = S3 absent en local). Reste : écran dédié des
  paires (aujourd'hui contenu brut dans « Agents IA »), seuils à valider sur données
  réelles.

## 2026-12-25 — A04 : premier agent, préparation d'une pièce (P01-A)

- Agent `pieces.preparation` v1 (`ai/agents/pieces.py`) : suite fixe, sans outil ni choix
  du modèle — lecture de la pièce (passerelle DSIG, 7A) puis proposition d'écriture (7B),
  par les mêmes fonctions que les demandes faites d'un clic (contrôles, audit, plafonds
  de coût, au nom de la personne qui a déposé la pièce). Fin en « à revoir » ; la
  personne vérifie et applique au **brouillon** depuis l'écriture (`accounting/ai_apply.py`),
  ce qui clôt la revue de l'exécution dans la même transaction. Rien n'est validé.
- Branchement : `ai/automation.after_attachment_added` crée une exécution durable au lieu
  des deux tâches 7F1 **seulement si** `KORA_AI_AGENTS_ENABLED` est vrai (faux par
  défaut) et que le dossier a choisi le déclenchement ; sinon 7F1 inchangé. Plafond du
  jour atteint : rien de créé, journalisé. Même pièce redéposée : pas de doublon.
- « Une génération à la fois » (cadrage A03) : jeton Redis unique `SET NX` + durée de vie,
  rendu par son seul titulaire (`ai/agents/slot.py`) ; occupé ou Redis injoignable =
  réessai différé `generation_busy`, jamais d'appel sans jeton. Bail prolongé avant un
  appel long (`heartbeat(at_least_seconds=…)`).
- Budget : 3 étapes, 3 appels, réessais compris (chemin normal 2/2 : un seul appel peut
  être refait). Erreurs passagères (`unavailable`, `busy`, `timeout`…) = réessai ;
  autres = échec définitif. Une reprise ne relit pas une pièce déjà lue.
- API : `entry_id` (écriture liée, lu dans l'instantané) dans `AgentRunOut` ; l'écran
  « Agents IA » mène à l'écriture (« Vérifier et appliquer la proposition »).
- Vérifié : `tests/test_a04_agent_pieces.py` (6 cas : parcours complet jusqu'à
  l'application, jeton occupé, erreur passagère, reprise sans relecture, erreur
  définitive, plafond + coupe-circuit), A03/A03b/A03c verts, ruff, mypy, ESLint,
  typecheck. Suites 7B/7F : mêmes 22 échecs qu'avec main intact, tous dus à l'absence de
  S3 en local (CI juge). Reste : E2E de l'écran avec une exécution réelle (exige un faux
  modèle dans la pile E2E) ; mesure réelle de durée sur Contabo (P02).

## 2026-12-22 — A03c-2 : écran « Agents IA » (revue humaine)

- Page `/dossiers/{id}/agents-ia` (FR/EN), dans « États et pilotage » après « Questions
  IA », visible seulement si le module « ai » est actif et avec `entries:read` :
  propositions en attente (contenu affiché comme texte brut — c'est la sortie d'un
  modèle —, double contrôle signalé, boutons Approuver/Rejeter seulement si le rôle
  porte la permission exigée par la proposition), dernières exécutions (état,
  tentatives, étapes, code d'erreur, annulation avec confirmation si `entries:write`).
  Le serveur revérifie tout ; les messages distinguent approuvée, première approbation
  et périmée.
- Server Actions `lib/actions/ai-agents.ts`, lectures `getAgentProposals`/`getAgentRuns`.
- Vérifié : vitest navigation (13), ESLint des fichiers touchés, typecheck complet
  (`next typegen && tsc`). Pas d'E2E : aucun agent inscrit, donc aucune donnée réelle
  à revoir ; à ajouter avec le premier agent (A04). Build Next laissé à la CI (mémoire
  du serveur partagé).

## 2026-12-22 — A03c-1 : revue humaine des agents par l'API, plafond et plage horaire

- Routes (`api/v1/ai_agents.py`, `ai/agents/review.py`) : liste et détail des exécutions
  (journal, propositions, nombre en attente), liste des propositions (`status=PENDING` =
  file à décider), approbation et rejet (droit porté par la proposition, double
  contrôle, module « ai » exigé, audit chaîné `ai_agent_proposal.*`), annulation d'une
  exécution (`entries:write`) qui rejette ses propositions en attente. Contenu des
  propositions renvoyé comme donnée, jamais interprété.
- Plafond quotidien par dossier à la création (`QuotaExceeded`, verrou consultatif du
  dossier, défaut 50/jour) ; plage horaire hors pointe (défaut 19 h–7 h UTC) : hors
  plage, ni balayage ni exécution, l'exécution attend en file.
- Réglages `KORA_AI_AGENTS_DAILY_RUNS_PER_DOSSIER`, `KORA_AI_AGENTS_WINDOW_START_HOUR`,
  `KORA_AI_AGENTS_WINDOW_END_HOUR` (compose VPS et env.example).
- Contrat d'API régénéré (6 routes) ; `tests/test_a03c_revue.py` (18 cas) ; les tests
  A03/A03b fixent la plage à 0–24 h pour ne pas dépendre de l'heure.
- Reste : écran de revue (A03c-2), une génération à la fois sur Contabo (à mettre en
  place avec le premier appel de modèle, A04).

## 2026-12-22 — A03b : outils des agents, propositions et revue humaine

- `ai/agents/tools.py` : catalogue fermé d'outils (nom, version, schéma d'arguments
  strict, permission, classe d'effet `read` ou `draft` seulement, `max_rows` ≤ 200,
  délai ≤ 30 s), inscription refusée hors de ces bornes. Chaque appel est décidé côté
  serveur, quoi que demande le modèle : outil connu et déclaré par l'agent, bail et
  budget (une étape par appel, décomptée avant), dossier actif, module « ai », demandeur
  actif et détenteur de la permission (relus à chaque appel), arguments validés et
  bornés à 4 Kio, `statement_timeout` posé puis restauré, résultat tronqué. Journal :
  nom, issue, empreinte SHA-256 des arguments, lignes — jamais les arguments ni le
  résultat ; un nom d'outil inventé n'est pas recopié.
- Premier outil : `comptes.lister` (plan comptable du dossier par préfixe, lecture).
- Migration 0073 : `ai_agent_proposals` (RLS forcée, jamais supprimée par le rôle
  applicatif) ; un appel d'outil `draft` rejoué ne crée pas de doublon.
- `ai/agents/proposals.py` : approbation et rejet par une personne active détenant la
  permission exigée ; contrôle de péremption par version figée (objet changé → STALE ;
  type sans contrôle de version → jamais approuvable) ; double contrôle par deux
  personnes distinctes (aussi imposé par la base) ; décision unique sous verrou ; fin
  de la revue de l'exécution quand plus rien n'attend. Approuver n'applique rien : chaque
  agent (A04…) appliquera par la route métier.
- Tests : `tests/test_a03b_outils.py` (24 cas : injections, outils interdits, arguments
  malformés, élévation de droits, autre dossier, délai, budget, bail perdu, rejeu,
  péremption, double contrôle) ; 4 mutations des protections toutes détectées ; garde-fous
  transverses 865 tests verts ; ruff et mypy verts.
- Reste : routes et écran de revue (A03c), quotas par dossier et plages hors pointe,
  file d'exception ; puis A04.

## 2026-12-21 — A03a : orchestrateur durable des agents IA (socle)

- Migration 0072 : `ai_agent_runs` (état persistant d'une exécution, sous RLS forcée ;
  le rôle applicatif lit, crée et fait avancer, jamais ne supprime) et
  `ai_agent_run_events` (journal des transitions en ajout seul, identifiant croissant
  pour un ordre exact). Contraintes en base : états valides, bail présent si et
  seulement si RUNNING, date de fin si et seulement si terminal, tentatives, étapes et
  appels bornés.
- `ai/agents/runs.py` : création idempotente (unicité dossier + agent + version +
  objet), prise exclusive (`FOR UPDATE SKIP LOCKED` + bail daté), battement, reprise
  après expiration du bail (l'ancien titulaire perd la main), réessai différé
  (exponentiel plafonné, gigue 50–100 %), lettre morte, échéance, budgets décomptés
  avant consommation, annulation, fin de revue humaine.
- `ai/agents/executor.py` : registre fermé (aucun agent inscrit), dossier revérifié à
  chaque prise (module « ai » inactif → exécution annulée), issue consignée ; erreurs
  transitoires réessayées, refus définitifs et budget épuisé en FAILED.
- Worker : `scan_agent_runs` (tick du planificateur) et `run_agent` ; coupe-circuit
  `KORA_AI_AGENTS_ENABLED`, faux par défaut (compose et env.example).
- Défaut trouvé par les tests : l'ordre du journal départagé par UUID était aléatoire
  dans une même transaction ; remplacé par un identifiant IDENTITY.
- Tests : `tests/test_a03_orchestrateur.py` (17 cas), garde-fous transverses (migrations,
  RLS, isolation, catalogue, registre) : 842 tests verts en local ; ruff et mypy verts.
- Reste (A03b) : catalogue fermé d'outils (schéma, permission, effet, plafond de lignes,
  délai, idempotence), file d'exception, revue humaine branchée sur les routes métier,
  tests d'injection ; puis A04 (premier agent : pièces et précomptabilisation).

## 2026-12-21 — 7F3 : relances automatiques rédigées par l'IA

- Demande de l'utilisateur : relances automatiques entièrement faites par un modèle, sans
  clic. Option `ai_message` de la politique de relance (migration 0071, avec
  `ai_message_user_id` = personne qui l'active, au nom de qui les plafonds de coût sont
  comptés ; SET NULL si le compte disparaît). Désactivée par défaut ; l'activer exige le
  module « Assistant IA » (403) et `provider.enabled` (422). L'API renvoie
  `ai_available` pour l'écran.
- `sales/ai_reminders.for_automatic()` : avant tout verrou, réutilise les messages déjà
  préparés (7F2) et demande les manquants en un appel (même consigne, même schéma, même
  registre DSIG inchangé) ; `run_policy` joint le message au champ `note` si le niveau
  compté sous verrou correspond. Échec quelconque → texte standard, la relance part
  quand même. Factures déjà relancées le jour même écartées avant la rédaction (sinon
  chaque balayage horaire rappelait l'IA — trouvé par les tests).
- `ai/reminder_drafting.py` : refus des menaces (pénalité, huissier, tribunal, mise en
  demeure, intérêts de retard…), insensible aux accents et majuscules, pour tous les
  messages.
- Écran : case « Rédiger le message de chaque relance avec l'IA, envoyé sans relecture »
  dans la carte Relances automatiques (FR/EN), grisée avec explication si indisponible.
- Tests : `tests/test_sales_reminders_auto_ia.py` (19 cas) ; 58 tests relances/IA verts
  en local, ruff, mypy, ESLint, TypeScript et Vitest verts.
- Reste pour l'utiliser réellement : choisir le moteur (`KORA_AI_STRUCTURED_PROVIDER`).
  En `dsig`, la passerelle Contabo doit offrir `/v1/structured` (absente de la version
  déployée 79c05ff) et une clé Kora avec ce droit ; en `claude`, clé API payante.

## 2026-12-21 — A02 : moteur des sorties structurées (DSIG local ou Claude)

- `kora/ai/provider.py` : point d'entrée unique des lots 7B à 7F, même signature et mêmes
  codes d'erreur que `claude.structured()`. `KORA_AI_STRUCTURED_PROVIDER` = `claude`
  (défaut, inchangé), `dsig` (modèle local, aucun appel externe) ou `disabled`
  (coupe-circuit global). Les gardes `ai_claude_enabled` passent par `provider.enabled`
  et `provider.ready`.
- `kora/ai/dsig_structured.py` : client de `POST /v1/structured` (PR DSIG #203, brouillon) :
  clé dédiée `KORA_AI_DSIG_STRUCTURED_KEY`, schémas fermés, aucune redirection suivie,
  texte trop long refusé (`too_long`, jamais coupé), réponse revalidée par Pydantic,
  un seul réessai sur 429 court, disjoncteur (3 pannes → 60 s), plafond de 1 024 jetons.
- `docs/ai/REGISTRE_DSIG_STRUCTURED.json` (`make ai-dsig-registry`) : empreintes des 5
  schémas et consignes à faire enregistrer par l'opérateur DSIG ; un test bloque toute
  modification de schéma ou de consigne sans nouvelle version.
- Tests : `tests/test_ai_dsig_structured.py` (42 cas, passerelle simulée par un serveur
  HTTP local). Reste : fusion de la PR DSIG, qualification d'un modèle (A11), essai réel
  sur pile isolée ; rien n'est activé.

## 2026-12-19 — F05d : marge commerciale et BFR dans le pilotage

- Nouvelle route en lecture `GET /financial-statements/indicators` (`entries:read`) :
  ventes de marchandises (TA), marge commerciale (XA = TA − RA − RB), chiffre d'affaires
  (XB), actif circulant (BK), passif circulant (DP) et BFR = BK − DP, en chaînes `Money`.
  Exercice courant seul sous instantané REPEATABLE READ (pas de N-1) : lecture légère.
- Aucun regroupement propre au pilotage : les valeurs sont celles du bilan et du compte de
  résultat déjà livrés (test d'égalité avec `/financial-statements`). Les affectations des
  comptes aux postes restent **à valider par un expert-comptable guinéen**.
- Pilotage : indicateurs « Marge commerciale » (part des ventes de marchandises, au pour
  mille tronqué ; avertissement si négative) et « Besoin en fonds de roulement » (ressource
  si négatif) ; comptes non affectés signalés ; lien vers les états financiers.
- Tests : `tests/test_f05d_indicateurs_pilotage.py` (3 cas), `steering.test.ts` (22/22,
  dont un montant au-delà de 2^53), E2E `pilotage-marge-bfr.spec.ts`.
- F05 (cockpit DAF) complet : budgets, engagements, DSO, DPO, marge, BFR.

## 2026-12-19 — P2-08c : catalogue des données et dictionnaire des KPI

- `kora/db/catalogue.py` génère `docs/CATALOGUE_DONNEES.md` depuis les modèles (98
  tables : domaine, isolation RLS ou plateforme, description, colonnes, types, clés
  étrangères) ; `make data-catalogue` ; `tests/test_catalogue_donnees.py` exige une
  description pour chaque table et un catalogue committé à jour.
- 30 modèles sans docstring décrits (aucun changement de comportement).
- Le catalogue a révélé que `IntegrityRun` (#525) manquait au registre
  `kora/db/models.py` lu par Alembic : ajouté (migrations et garde-fous verts).
- `docs/DICTIONNAIRE_KPI.md` : chaque indicateur (tableau de bord, pilotage, recouvrement,
  états, qualité, catalogue des questions IA) avec formule, source, route, permission et
  statut de validation (expert-comptable ou signal de pilotage) ; permissions vérifiées
  dans le code.

## 2026-12-19 — L02 : imputation multi-comptes des ventes et des achats

- Migration 0070 (réversible, ajout seul) : `account_id` facultatif sur
  `sales_document_lines` et `purchase_document_lines`, clé étrangère composite
  `(tenant_id, account_id)` vers `accounts` (même dossier imposé par la base).
- Validation à la saisie (`accounting/line_accounts.py`) : compte du dossier, actif, sans
  sous-compte ; classe 7 pour une vente, classe 6 ou 2 pour un achat. Le compte suit la
  ligne (brouillon seulement, figé à l'émission) et passe du devis à la facture.
- Comptabilisation : le HT de chaque taux est réparti par compte ; une ligne sans compte
  suit le compte choisi à la comptabilisation, sinon 701 / 601. Tiers et TVA inchangés,
  écriture équilibrée, avoir inversé. Documents existants comptabilisés comme avant.
- API rétrocompatible : `account_id` facultatif en entrée et renvoyé sur chaque ligne.
- Web : sélecteur « Compte d'imputation » par ligne (comptes imputables de la bonne classe)
  dans les formulaires de vente et d'achat.
- Tests : `tests/test_l02_imputation_multi_comptes.py` (7 cas), vitest
  `document-lines.test.ts`, E2E « facture à deux comptes de produits ».
- Règle d'usage courant, **à valider par un expert-comptable guinéen** (classes admises,
  immobilisation directe en classe 2 depuis une facture d'achat).

## 2026-12-18 — F05c : dettes fournisseurs (DPO) dans le pilotage

- Nouvel indicateur « Dettes fournisseurs (DPO) » du panneau Pilotage, placé après le
  recouvrement, lu sur `GET /payables/kpis` (F05b). Lecteurs des achats, module Achats
  actif, et seulement s'il y a une dette ou un achat sur la fenêtre de 90 jours.
- Montants reçus en chaînes : aucun garde-fou de précision nécessaire (contrairement au
  DSO, R-13-4). Ton « avertissement » dès qu'une facture fournisseur est échue, sans seuil
  de criticité inventé ; lien vers l'échéancier fournisseurs.
- Tests : 4 cas unitaires (`steering.test.ts`, 17/17), dont un montant au-delà de 2^53 ;
  E2E « une facture fournisseur enregistrée apparaît dans les dettes du pilotage ».
- Reste F05 : marge et BFR (regroupements « à valider par un expert-comptable guinéen »).

## 2026-12-18 — F05b : indicateurs des dettes fournisseurs et DPO (API)

- Nouvelle route en lecture `GET /payables/kpis` (`purchases:read`) : encours fournisseurs,
  part échue, DPO en jours d'achats, acheté sur la fenêtre (7 à 365 jours, 90 par défaut).
- Même formule que le DSO (B-4) : `encours × N ÷ acheté(N)`, borné à N, entière, arrondie
  au plus proche ; soldes calculés comme l'échéancier fournisseurs (même encours).
- Montants en chaînes (`Money`) dès l'origine : la nouvelle route ne reproduit pas
  l'écart R-13-4 des routes `/receivables/kpis` et `/payables/aging` (inchangées).
- Le DPO mesure un délai observé, sans qualifier sa conformité aux délais légaux ou
  contractuels (à valider par un expert-comptable guinéen).
- Tests : `tests/test_purchases_kpis.py` (5 cas) ; contrat OpenAPI en ajout seul.
- Reste F05 : afficher le DPO dans le pilotage (après #514), marge et BFR.

## 2026-12-18 — F05a : recouvrement clients dans le pilotage du tableau de bord

- Nouvel indicateur « Recouvrement (DSO) » du panneau Pilotage, lu sur la route existante
  `GET /receivables/kpis` (B-4) : DSO, encours, part échue. Aucune nouvelle route, aucun
  calcul de montant côté web (formatage seulement).
- Visible pour les lecteurs des ventes, module Ventes actif, et seulement s'il y a un
  encours ou une facturation sur la fenêtre de 90 jours. Ton « avertissement » dès qu'une
  facture est échue, « conforme » sinon : aucun seuil de criticité inventé.
- R-13-4 : cette route renvoie encore les montants en nombres JSON ; au-delà de 2^53
  l'indicateur est masqué plutôt qu'affiché faux.
- Tests : 4 cas unitaires (`steering.test.ts`, 13/13) ; E2E « une facture émise apparaît
  dans le recouvrement du pilotage » (`ventes.spec.ts`).
- Reste F05 : DPO (pas de calcul côté achats), marge et BFR (regroupements de comptes
  « à valider par un expert-comptable guinéen »).

## 2026-12-18 — F16 : couverture des tests unitaires web mesurée en CI

- `@vitest/coverage-v8` 5.1.2 (même version que Vitest, dépôt officiel `vitest-dev/vitest`),
  épinglé ; `make web-test` lance désormais `vitest run --coverage`.
- Périmètre : tout `src/`, fichiers non testés compris ; hors tests, outillage de test,
  `schema.ts` généré et déclarations.
- **Mesure réelle** (308 tests) : lignes 21,80 %, instructions 22,04 %, fonctions
  23,85 %, branches 18,76 %. Par dossier (lignes) : `components` 35,0 %, `lib` 27,9 %,
  `app` 0 % et `proxy.ts` 0 % (pages et composants serveur async, que Vitest ne sait pas
  rendre, exercés uniquement par l'E2E).
- Seuils de **non-régression** juste sous la mesure (21/22/23/18) : ils interdisent la
  baisse, ils ne qualifient pas la couverture de suffisante.
- Reste : relever la couverture de `lib/` (actions, DAL) et décider d'une mesure de la
  couverture E2E.

## 2026-12-17 — L16b : écran des exports préparés en tâche de fond

- `ExportLinks` : à côté des liens PDF/Excel inchangés, un formulaire « Préparer en
  arrière-plan » (format au choix) pour les cinq exports comptables du worker, et un lien
  vers « Exports préparés ». Les exports immédiats restent disponibles.
- Page `/dossiers/{id}/exports-prepares` : historique de la personne connectée, états
  (en attente, en cours, terminé, échoué avec motif, expiré), taille, lignes, date
  d'expiration ; actualisation automatique toutes les 5 s tant qu'une préparation est
  active ; mise en page en fiches, lisible sur téléphone.
- Route BFF `exports-prepares/{tâche}/fichier` : relais en flux, identifiant validé ;
  l'API seule décide de l'accès (demandeur, non expiré).
- Vérifié : `export-jobs.test.ts` 6/6, `tsc`, eslint. E2E `exports.spec.ts` complété
  (préparation, suivi jusqu'à « Terminé », téléchargement, identifiants invalides),
  exécuté en CI.

## 2026-12-17 — L16a : exports comptables préparés en tâche de fond (API et worker)

Les exports synchrones (KF-13) restent inchangés. On peut désormais demander la balance,
le grand livre, les écritures, les états financiers ou le TFT en tâche de fond, sur le
modèle des tâches d'import L2.

- Table `export_jobs` (migration 0068) : RLS forcée ; `kora_app` lit, insère et ne
  met à jour que l'état et le résultat (ni suppression, ni changement de nature, de
  paramètres ou de demandeur) ; cohérence des états imposée par une contrainte CHECK.
- `POST /companies/{id}/export-jobs` (202) : droits `entries:read`, période validée,
  **quota d'exports KF-13 consommé à la demande** ; au plus 3 préparations actives par
  personne ; une tâche bloquée plus de 30 min est déclarée perdue.
- Worker `run_export_job` : droits relus à l'exécution, **même code** que l'export
  synchrone (`service.render_core`, instantané KF-05), fichier chiffré AES-256-GCM sous
  `exports/<dossier>/<tâche>`, audit `export.generated` (mode `tache_de_fond`).
- Liste, état et téléchargement réservés à la personne qui a demandé l'export (404
  sinon) ; téléchargement tracé (`export.downloaded`) ; fichier conservé 24 h, puis
  purgé par le planificateur (`scan_export_purge`, état `expired`).
- Tests : `test_l16_exports_asynchrones.py`, 9/9 (contenu identique au synchrone,
  chiffrement, échec métier, accès réservé, droits relus, limite et tâche perdue,
  quota partagé, purge, protections de la base). Migration aller-retour et
  `alembic check` sans écart.
- Reste L16b : écran web (demande, suivi, téléchargement par le BFF).

## 2026-12-17 — L08 : engagements d'achats dans le cockpit

Le panneau « Pilotage » montrait déjà les budgets au rythme de l'exercice (V07d) et les
dépassements du mois (L13b). Il ignorait les bons de commande : un budget pouvait sembler
conforme au grand livre alors que des bons approuvés le consommaient déjà.

- Nouvel indicateur `engagements` (`lib/steering.ts`), lu sur l'API L04 existante
  `/purchase-budget-commitments` de l'exercice, seulement avec `purchases:read`. Aucun
  changement d'API ni de schéma.
- Niveau par budget calculé par l'API (réalisé + engagé, seuil de la règle d'approbation
  en vigueur) ; le web compte les budgets dépassés et au-delà du seuil, et additionne
  l'engagé et l'en-attente en BigInt.
- Indicateur masqué quand aucun bon n'est engagé ni soumis (il répéterait celui des
  budgets) ; lien vers `achats/budgets`.
- Vérifié : `steering.test.ts` 9/9 (dont 4 nouveaux), `tsc` et eslint OK. E2E
  `budgets-achats.spec.ts` complété (cockpit en danger après un bon approuvé hors budget),
  exécuté en CI.

## 2026-12-17 — 7F2 : revue commentée du lundi et relances rédigées par l'IA

- Deux déclenchements planifiés de plus dans `ai_automation_settings` (migration 0067),
  **désactivés par défaut**, exécutés par le planificateur horaire
  (`scan_ai_automations` → `run_ai_automations` par dossier). Une exécution par jour
  au plus (`*_ran_on` réservé sous verrou de ligne, quel qu'en soit le résultat), au nom
  de la **dernière personne qui a enregistré les réglages**, ignorée si elle n'est plus
  membre du dossier, si le module est retiré ou si l'IA générative est coupée.
- Revue du lundi (`accounting/ai_review.weekly`) : même demande qu'un clic 7E, du début
  de l'exercice à aujourd'hui ; aucune demande (donc aucun coût) sans constat.
- Relances rédigées (`sales/ai_reminders.py`, `ai/reminder_drafting.py` pur) : **un seul
  appel** pour toutes les factures échues relançables par email (50 au plus) qui n'ont
  pas encore de message à leur prochain niveau. L'IA ne reçoit qu'une référence locale,
  le niveau et l'ancienneté du retard en mots — ni client, ni numéro, ni montant, ni
  date. Texte sans chiffre, champs permis `{client}`, `{facture}`, `{echeance}` remplis
  par Kora ; message invalide écarté seul, référence inconnue ou répétée = réponse
  entière refusée. Table `ai_reminder_drafts` (un message par facture et par niveau,
  RLS forcée, SELECT/INSERT seulement), audit `ai_reminder_drafts.prepared`.
- **Rien n'est envoyé** : carte « Messages de relance préparés par l'IA » dans Ventes ›
  Recouvrement (module actif), message modifiable puis « Relancer avec ce message »
  = relance 4D habituelle (note de la relance). Lecture `GET /ai/reminder-drafts`
  (`sales:read`).
- Web : quatre cases dans les automatismes de la page Assistant.
- Vérifié : migration 0067 montée/descendue/remontée, `alembic check`, ruff, mypy
  (518 fichiers), 23 tests 7F (11 nouveaux), contrat régénéré, typecheck et eslint web.
- À valider : ton des relances par un utilisateur du recouvrement ; la référence
  affichée suit la convention FAC-année-numéro du PDF.

## 2026-12-17 — 7F1 : déclenchements automatiques de l'assistant IA

- Demande : que l'IA prépare d'elle-même les tâches les plus fréquentes. Choix de
  l'utilisateur : pièce déposée → brouillon, relevé importé → catégorisé (ce lot),
  revue commentée hebdomadaire et relances rédigées (lot 7F2).
- `kora/ai/automation.py` : réglages par dossier (`ai_automation_settings`, migration
  0066, RLS forcée, sans DELETE), **tout désactivé par défaut** ; activer exige
  `company:update` et le module « Assistant IA » ; contrôle de révision (409) ; audit
  `ai_automation.updated` (avant/après).
- Déclencheurs « au mieux », après la transaction métier : dépôt d'une pièce → lecture
  (7A) ; lecture réussie (worker) → proposition d'écriture (7B) ; import d'un relevé →
  catégorisation en lot (7C). Chacun fait **la même demande qu'un clic** (mêmes
  contrôles, plafonds imputés à la personne qui a déposé ou importé) et laisse une trace
  `ai_automation.triggered` ; service coupé, module retiré, plafond atteint ou file
  injoignable : journalisé, le dépôt ou l'import aboutit quand même. Rien n'est validé
  ni appliqué en comptabilité.
- Routes `GET/PUT /ai/automation` ; web : bloc « Automatismes de l'assistant » sur la
  page Assistant (lecture seule sans `company:update`, avertissement si un service est
  coupé).
- Vérifié : migration 0066 montée/descendue/remontée, `alembic check`, ruff, mypy,
  12 tests 7F ; typecheck et eslint web.
- Reste : 7F2 (revue commentée hebdomadaire, relances rédigées par l'IA).

## 2026-12-17 — 7E : revue commentée du dossier

- Principe : l'IA **commente** la revue automatique L5a sans voir la comptabilité.
  Claude reçoit la période, les seuils et, pour chaque constat, le code de règle, la
  gravité et le nombre — ni écriture, ni libellé, ni tiers, ni montant. Il renvoie une
  synthèse et, par constat, une explication et une démarche de vérification, du plus
  prioritaire au moins prioritaire.
- Contrôles (`kora/ai/review_commentary.py`, pur) : règle absente de la revue ou
  répétée refusée ; **tout chiffre dans le texte refusé** (les nombres affichés viennent
  de Kora) ; textes tronqués. Les descriptions de règles envoyées à l'IA sont vérifiées
  identiques à `review.Rule` par un test.
- Service `kora/accounting/ai_review.py` : revue recalculée sous instantané à la
  demande, **constats figés** dans la ligne, demande auditée (codes des constats et
  période), plafonds communs 7B/7C/7D, une seule demande en cours par période (la
  seconde ne consomme pas le plafond), demande perdue après 10 min remplaçable ;
  période sans constat refusée (422). Table `ai_review_commentaries` (migration 0065,
  RLS forcée, clé étrangère composite vers l'exercice, sans DELETE pour `kora_app`).
  Routes `POST /ai/review-commentaries`, `GET /ai/review-commentaries/latest`
  (`entries:read`) ; commentaire partagé par les membres du dossier.
- Web : bloc « Commentaire de l'assistant IA » sur la page Revue automatique (si le
  module IA est actif et qu'il y a des constats) : demande, état, synthèse, points
  commentés avec le nombre calculé par Kora et lien vers le constat ; avertissement si
  la revue a changé depuis le commentaire.
- Reste : recette avec une vraie clé Anthropic (non configurée), activation décidée par
  l'utilisateur ; les quatre tâches IA choisies (7B à 7E) sont livrées.

## 2026-12-16 — 7D : questions en langage naturel sur les chiffres du dossier

- Principe : **l'IA ne calcule rien et ne voit aucun montant**. Claude reçoit la
  question, la date du jour, les exercices et le plan de comptes (numéros, libellés) ;
  il renvoie un **plan** : un indicateur d'un catalogue fermé (trésorerie, chiffre
  d'affaires, produits, charges, résultat provisoire, créances clients, dettes
  fournisseurs, solde ou mouvements d'un compte/groupe), deux dates et, au besoin, un
  préfixe de compte. Aucune requête SQL n'est construite à partir de la réponse.
- API : `kora/ai/questions.py` (pur : catalogue, consignes, contrôle du plan —
  hors catalogue, date illisible, période inversée, préfixe absent/non numérique ou
  inconnu du plan) ; `kora/accounting/ai_questions.py` (hors `kora.ai`) : demande
  auditée (l'audit ne garde que la longueur de la question), plafonds communs 7B/7C,
  calcul par `reports.trial_balance` sur les écritures validées, mêmes regroupements
  que le tableau de bord ; période ramenée à l'exercice et « avant inventaire »
  signalés ; réponse enregistrée avec la date de calcul. Table `ai_questions`
  (migration 0064, RLS forcée, sans DELETE pour `kora_app`). Routes
  `POST/GET /ai/questions`, `GET /ai/questions/{id}` (`entries:read`) ; historique
  propre à chaque personne ; question sans réponse après 10 min présentée « perdue ».
- Web : page « Questions IA » (navigation visible seulement si le module IA est actif),
  formulaire, historique, chiffres et principaux comptes, points d'attention.
- Vérifié : migration 0064 montée/descendue/remontée, `alembic check`, ruff, mypy,
  28 tests 7D (valeurs identiques au test du tableau de bord, aucun montant dans le
  prompt, plans refusés sans calcul, isolation, historique, plafond) ; typecheck,
  eslint, vitest web.
- Reste : 7E (revue commentée).

## 2026-12-16 — 7C : catégorisation en lot des relevés par l'IA générative (Claude)

- Suite de 7B (même moteur, mêmes garde-fous) : « relevés catégorisés en lot ».
- API : `kora/ai/categorizing.py` (pur : schéma, consignes, contrôles — compte hors
  liste fermée, charge pour une entrée / produit pour une sortie, écart avec
  l'historique L5b, confiance faible ; une réponse pour une ligne inconnue ou en
  double est ignorée) ; `kora/ai/statement_categories.py` (demande auditée, au plus
  150 lignes **en attente** par appel, liste fermée = comptes d'imputation actifs des
  classes 1, 4, 6, 7, indice L5b par ligne, délai 300 s, aucune transaction ouverte
  pendant l'appel) ; table `ai_statement_categorizations` (migration 0063, RLS forcée,
  cascade avec le relevé, sans DELETE pour `kora_app`) ; plafonds communs avec 7B.
- Application **ligne par ligne** (`kora/treasury/ai_apply.py`, hors `kora.ai`) : la
  personne confirme la contrepartie ; Kora enregistre le mouvement (écriture validée,
  contrôles existants) puis rapproche la ligne. Marque `applied_movement_id` posée
  sous verrou dans la transaction du mouvement : une ligne n'est jamais appliquée deux
  fois. Type déduit : entrée → dépôt, sortie vers 631 → frais, autre sortie → retrait
  (à valider par un expert-comptable guinéen). `record_movement` accepte un
  identifiant de mouvement choisi par l'appelant (paramètre optionnel).
- Web : bloc « Catégorisation par l'assistant IA » dans le relevé (module actif),
  proposition et points à vérifier sous chaque ligne en attente, bouton
  « Enregistrer et rapprocher » avec confirmation ; autre compte = formulaire existant.
- Vérifié : migration 0063 montée/descendue/remontée, `alembic check`, ruff, mypy,
  13 tests 7C, suites IA, trésorerie, isolation, permissions, garde-fous ; typecheck
  et eslint web.
- Reste : 7D (livré ensuite), 7E (revue commentée).

## 2026-12-16 — 7B : proposition d'écriture par l'IA générative à partir d'une pièce (DSIG + Claude)

- Demande : « que l'IA fonctionne pour automatiser certaines tâches ». Arbitrage
  utilisateur : moteur « passerelle DSIG (OCR local) + API Claude », quatre tâches
  (pièce → brouillon, relevés catégorisés en lot, questions en langage naturel, revue
  commentée) livrées en lots ; **7B = pièce → brouillon**. Principe : l'IA prépare,
  une personne valide ; aucune écriture sans un clic humain.
- API : `kora/ai/claude.py` (SDK officiel `anthropic==2.16.0`, sortie structurée
  Pydantic, repli serveur en cas de refus `fallbacks: "default"`, erreurs → codes
  stables, ni clé ni contenu journalisés) ; `kora/ai/drafting.py` (schéma, consignes,
  **contrôles déterministes** : total absent du texte reconnu, HT + TVA ≠ TTC, nature
  hors liste fermée, TVA sur une nature sans TVA, date impossible, confiance faible) ;
  `kora/ai/proposals.py` (demande auditée sans contenu, worker sans transaction
  ouverte pendant l'appel, jetons consommés enregistrés) ; table `ai_proposals`
  (migration 0062, RLS forcée, sans DELETE pour `kora_app`).
- Application : `kora/accounting/ai_apply.py`, **hors** du paquet `kora.ai` (garde-fou
  AST inchangé) : part des champs **soumis par la personne**, reconstruit l'écriture
  par la saisie guidée (TVA du dossier), remplace le **brouillon** de l'écriture de
  la pièce (écriture validée refusée), une seule fois ; l'audit `ai_proposal.applied`
  liste les champs corrigés par rapport à la proposition.
- Garde-fous : `KORA_AI_CLAUDE_ENABLED=false` par défaut (503 sans appel), module
  « Assistant IA » **livré mais désactivé** par dossier (403), lecture 7A préalable
  (409), plafonds Redis fail-closed par dossier/jour (100) et utilisateur/heure (30)
  → 429 ; seul le texte reconnu part chez Anthropic, jamais l'image.
- Web : panneau « Proposition d'écriture (assistant IA) » sous une lecture réussie
  (si le module est actif) : points à vérifier, formulaire pré-rempli et modifiable,
  confirmation avant remplacement du brouillon. FR/EN.
- Compose : passage explicite des réglages `KORA_AI_CLAUDE_*` / `KORA_ANTHROPIC_API_KEY`
  (défaut désactivé), documentés commentés dans `deploy/vps/env.example`.
- Dépendances : `uv.lock` régénéré ; il était en retard sur ses propres épingles
  (boto3 1.43.126 au lieu de 1.44.23, stubs) car des PR Dependabot ont changé
  `pyproject.toml` sans le verrou — l'image (`uv sync --frozen`) embarquait donc
  l'ancienne version. Corrigé ici.
- Vérifié : migration 0062 montée/descendue/remontée, `alembic check` propre, ruff,
  mypy, 43 tests 7B (parcours complet, plafonds, contrôles, application, client
  Claude), suites IA existantes, typecheck et eslint web.
- Reste : aucune clé configurée (à fournir hors conversation) ; activation en
  production = décision explicite ; correspondances à valider par un expert-comptable
  guinéen ; lots 7C (relevés en lot), 7D (questions sur métriques paramétrées), 7E
  (revue commentée de L5a).

## 2026-12-16 — L04 : engagements des bons sur les budgets de charges (V07) et règles d'approbation datées (PR #499)

- Constat (audit FINAL99, suite de F-05) : les bons de commande (L03) étaient approuvés
  sans référence budgétaire ni seuil de montant ; un dirigeant seul pouvait tout valider.
- Décision de l'utilisateur : **une seule notion de budget**. La première version
  (table `purchase_budgets` séparée) est abandonnée avant fusion ; les bons engagent les
  budgets de charges existants de V07 (`expense_budgets` : un compte par exercice,
  révisions motivées).
- Migration **0061** : `purchase_approval_rules` (versions datées : seuil de double
  validation TTC, seuil d'alerte budgétaire), RLS forcée, versions **jamais modifiées**
  (déclencheur, suppression admise seulement par la cascade du dossier) ;
  `purchase_orders.budget_id` → `expense_budgets` (clé étrangère composite, budget et bon
  du même exercice, nouvelle contrainte unique `(tenant_id, fiscal_year_id, id)`) et
  `over_budget` (contrainte : approuvé, budget présent, justification écrite) ;
  déclencheur des bons étendu (budget figé après soumission, dépassement figé avec la
  décision). Montée, descente et remontée vérifiées, `alembic check` propre.
- Service `purchases/budgets.py` : réalisé = écritures validées de l'exercice sur le
  compte (comme V07) ; **engagé** = bons approuvés, HT diminué du HT de leurs factures
  émises **et comptabilisées** (déjà dans le réalisé : jamais comptées deux fois) ;
  en attente = bons soumis ; disponible = budget − réalisé − engagé. Approbation au-delà
  exigeant un commentaire (audit `depassement_budget`) ; sérialisation de deux
  approbations sur le même budget par **verrou consultatif de transaction**
  (`kora_app` n'a pas le droit UPDATE sur `expense_budgets`, donc pas de `FOR UPDATE` ;
  droit non élargi). Au-delà du seuil de double validation, auto-validation refusée même
  sans autre approbateur ; une règle ne prend pas effet dans le passé. Aucune écriture.
- Routes : `GET /purchase-budget-commitments` (`purchases:read`),
  `GET|POST /purchase-approval-rules` (écriture `purchases:approve`) ;
  `GET /budget-actuals` (V07) gagne `committed` et `available`.
- Écrans : `/achats/budgets` devient « Engagements budgétaires » (lecture : budget,
  réalisé, engagé, en attente, disponible, état ; création et révision renvoyées à
  `/budgets`) + règles ; budget de charges au choix sur le formulaire de bon ;
  `/budgets` affiche « Engagé (bons de commande) » et « Disponible après engagements » ;
  FR/EN.
- Tests : `test_l04_budgets.py` (7 : engagement, alerte, dépassement justifié, annulation
  qui libère, révision V07, facture comptabilisée qui passe de l'engagé au réalisé,
  **deux approbations simultanées** dont une seule passe sans justification, exercice du
  budget, seuil de double validation, règles figées, contraintes de la base) ;
  permissions, garde-fous, isolation, RLS et migrations (138) et tests budgets V07 (48)
  verts en local ; vitest 302 ; E2E `budgets-achats.spec.ts` vérifié par la CI.
- Reste : circuit d'approbation à plusieurs niveaux ; engagement HT, extinction à la
  comptabilisation (y compris facture imputée sur un autre compte que celui du budget),
  seuil TTC et alerte par défaut (80 %) à valider par un expert-comptable guinéen.

## 2026-12-16 — L03 : bons de commande fournisseurs et circuit d'approbation (API + écrans, PR #498)

- Constat (audit FINAL99, F-05) : les achats commençaient à la facture ; aucun bon de
  commande ni validation préalable.
- Migration **0060** : `purchase_orders` + `purchase_order_lines` (tenant, RLS forcée),
  `purchase_documents.purchase_order_id` (facture seulement), compteur BC dans
  `document_sequences`. Déclencheurs : bon soumis figé (contenu, numéro, auteur), transitions
  admises seulement (soumis → approuvé/refusé/annulé, approuvé → annulé), décision figée,
  suppression réservée aux brouillons, lignes figées hors brouillon.
- Service `purchases/orders.py` et routes `/purchase-orders` : brouillon modifiable →
  soumission (numéro BC-année-00001) → approbation (`purchases:approve`, dirigeant et
  administrateur de cabinet) ou refus motivé (définitif) → annulation motivée. Séparation
  des tâches : l'auteur de la soumission n'approuve pas tant qu'une autre personne
  habilitée existe ; seul approbateur, il peut le faire (`self_approved`, audit
  `auto_validation`). Un bon approuvé devient une facture fournisseur en brouillon
  rattachée ; un bon entièrement facturé n'en produit plus ; annulation refusée tant
  qu'une facture issue du bon vit. Aucune écriture comptable.
- Tests : `test_l03_bons_de_commande.py` (cycle et séparation des tâches, auto-validation,
  refus, brouillon puis contenu figé, refus de la base, permissions et isolation,
  fournisseur et dates) ; matrice des permissions et contrat régénérés.
- Écrans (L03b) : `/achats/commandes` (liste filtrable par statut et recherche, paginée côté
  serveur, création d'un brouillon sur le modèle des lignes d'achat) et
  `/achats/commandes/{id}` (lignes et totaux formatés en BigInt, circuit de validation avec
  avertissement d'auto-validation, factures issues, actions selon statut et droits :
  soumettre, supprimer, approuver avec commentaire, refuser ou annuler avec motif, créer la
  facture). Lien depuis la navigation interne des achats ; FR/EN ; E2E
  `bons-de-commande.spec.ts` (non exécuté localement faute de mémoire : vérifié par la CI).
- Reste : seuils d'approbation par montant et engagements budgétaires (L04),
  à valider par un expert-comptable guinéen.

## 2026-12-16 — L5b : catégorisation des mouvements de trésorerie, sans modèle de langage

- Constat : à chaque mouvement de trésorerie, la personne choisit le compte de contrepartie
  à la main, même pour une opération qu'elle a déjà saisie dix fois (loyer, frais bancaires…).
- Service `treasury/suggestions.py` : libellés pliés (minuscules, sans accents, mots d'au
  moins trois lettres, nombres et mots outils écartés), ressemblance de Jaccard en
  pourcentage entier (seuil 50), sur les 1 000 derniers mouvements du dossier **dans le même
  sens** (entrée pour un dépôt, sortie pour un retrait ou des frais), virements exclus ;
  comptes désactivés ou devenus regroupements écartés ; classement déterministe (usages,
  ressemblance, récence, numéro) ; trois propositions au plus, chacune expliquée (nombre de
  mouvements semblables, exemple et date).
- Route `GET /companies/{id}/treasury/counterpart-suggestions?label=&kind=` (lecture
  trésorerie, aucune écriture) ; contrat régénéré.
- Écran trésorerie : composant client `CounterpartField` (libellé + contrepartie) ; après
  400 ms sans frappe, une Server Action demande les propositions ; « Utiliser » sélectionne
  le compte dans la liste, que la personne peut encore changer. Rien n'est appliqué sans clic ;
  erreur réseau affichée, saisie manuelle toujours possible.
- Tests : `test_l5b_categorisation.py` (pliage, classement et exemple, sens, seuil,
  compte désactivé, isolation, lecteur autorisé, paramètres), E2E `categorisation.spec.ts`.
- À valider par un expert-comptable guinéen : un même libellé peut appeler des contreparties
  différentes ; la proposition reste un rappel de l'historique, pas une règle comptable.

## 2026-12-15 — L5a : revue automatique du dossier, sans modèle de langage (PR #496)

- `accounting/review.py` + `GET /companies/{id}/review` (`entries:read`, période d'un
  exercice, instantané REPEATABLE READ). Le service est en lecture seule : aucune écriture,
  aucun audit, rien n'est modifié.
- 7 règles déterministes, toutes « à valider par un expert-comptable guinéen » :
  - doublons probables (même journal et même montant, avec même date et même libellé, ou
    même référence ; écritures contre-passées écartées) ;
  - caisse (57) créditrice ;
  - fournisseurs (40 hors 409) débiteurs ;
  - clients (41 hors 419) créditeurs ;
  - brouillons de plus de 30 jours ;
  - écritures validées sans pièce (hors à-nouveaux et clôture) ;
  - montants supérieurs à 10 fois la médiane du journal (journaux d'au moins 20 écritures).

  Les réglages sont renvoyés à l'écran. Au plus 20 éléments sont cités par constat ; le
  compte est exact.
- Règle « compte d'attente » écartée : le plan SYSCOHADA chargé n'en désigne aucun (471 =
  débiteurs et créditeurs divers). Ce point est à définir avec l'expert.
- Écran `/dossiers/{id}/revue` (FR/EN), menu « États financiers » : résumé par gravité,
  explication de chaque règle, liens vers l'écriture ou le grand livre du compte. Il porte
  la mention « sans intelligence artificielle générative ».
- Tests : `test_l5_revue.py` (5 tests : dossier vide, doublons et contre-passation, soldes
  anormaux et date de fin, brouillons, pièces et montants atypiques, lecture seule, droits
  et isolation), isolation inter-tenant automatique de la nouvelle route ; E2E `revue.spec.ts`.

## 2026-12-15 — L3 : photos de pièces prises hors connexion (2g3b, PR #495 fusionnée)

- Saisie hors connexion : bloc « Photos de la pièce (facultatif) » ; jusqu'à 5 photos ou PDF
  par saisie, photos réduites dans le navigateur (2000 px, JPEG) avant d'être rangées.
- IndexedDB passe en version 2 : magasin `photos` (description et contenu chiffrés à part en
  AES-GCM, clé non exportable de l'utilisateur, identifiants liés au chiffré). La mise à niveau
  conserve les données de la version 1.
- Synchronisation : saisies d'abord (brouillons), puis photos des saisies devenues brouillons,
  envoyées par la Server Action `syncOfflinePhotoAction` sur la route des pièces existante.
  Aucun changement d'API. Le serveur relit le type réel et ignore un second envoi du même
  fichier, donc un renvoi après une coupure ne crée pas de doublon. Photo envoyée : effacée de
  l'appareil. Photo refusée : gardée avec le motif jusqu'à ce que la personne la retire. Rien
  n'est validé hors connexion.
- Bandeau et déconnexion : les photos non envoyées sont signalées ; la suppression d'une
  saisie, la purge à la déconnexion et la rétention de 7 jours tiennent compte des photos.
- Vérifié : tsc, eslint, 295 tests vitest (règles des photos, chiffrement binaire) ; E2E
  `hors-connexion.spec.ts` (3 tests, dont le nouveau) et `pieces.spec.ts`, 4/4 sur ordinateur
  et mobile en exécution séquentielle. En parallèle, sur un poste chargé, l'inscription a
  dépassé son délai de 5 s : contention locale, sans lien avec ce lot ; la CI fait foi.
- Reste : recette visuelle sur un vrai téléphone (appareil photo) ; mise à niveau v1 → v2
  vérifiée par relecture du code seulement.

## 2026-12-15 — L1b/L1c : écrans du dossier de financement et page publique `/partage` (PR #492)

- Écran `/dossiers/{id}/financement` (FR/EN) : visible seulement si le module `funding` est actif
  **et** la permission `funding:share` accordée (menu « États financiers », sinon 404). Génération
  (exercice, arrêté facultatif), documents relayés en flux par une route BFF (`no-store`),
  création de lien (destinataire, 1 à 90 jours) avec adresse affichée **une seule fois** et
  bouton de copie, tableau des liens (état, expiration, nombre et date des consultations),
  révocation confirmée, détail des consultations (`?lien=`).
- Page publique `/partage` : le jeton est dans le **fragment** (`/partage#jeton=…`), jamais envoyé
  au serveur dans l'URL ; lu par le navigateur puis transmis dans le corps d'une Server Action ;
  téléchargements par formulaire POST (`/partage/telecharger`). Ajoutée aux pages à jeton du proxy
  (`Referrer-Policy: no-referrer`), `noindex`. Lien incomplet → message explicite.
- Tests : `lib/funding.test.ts` (fragment, bornes, états), navigation (module + permission),
  E2E `financement.spec.ts` (désactivé par défaut → activation plateforme → génération →
  partage → consultation sans compte → compteur et détail → révocation → lien refusé).
- Reste : recette visuelle ; revue du contenu de la synthèse par un expert-comptable guinéen.

## 2026-12-15 — L2 : imports en tâche de fond et validation en masse (API + écran, PR #493 fusionnée)

- Constat : l'import acceptait déjà 100 000 lignes, mais précontrôle et confirmation
  tournaient dans la requête HTTP (délai dépassé sur un gros fichier) ; aucune validation
  en masse des brouillons importés.
- Migration **0059** `accounting_import_jobs` (tenant, RLS forcée) : création et évolution
  d'état seulement (ni suppression, ni changement de nature, de batch ou de demandeur) ;
  une seule tâche active par import (index unique partiel) ; purge/annulation du batch par
  CASCADE.
- Routes : `POST …/{batch}/jobs` (précontrôle ou confirmation, `entries:write`),
  `POST …/{batch}/post-job` (validation en masse, `entries:post`), `GET …/jobs[/{id}]`.
  Worker `run_import_job` (sans réessai, 20 min) : **mêmes services** que les routes
  synchrones, droits revérifiés à l'exécution ; dossier archivé ou compte désactivé →
  échec motivé ; tâche bloquée au-delà de 30 min déclarée perdue à la demande suivante ;
  file injoignable → tâche close en échec (503).
- Validation en masse : tout ou rien, ordre chronologique (date, référence), mêmes contrôles
  que la validation unitaire, audit `entry.posted` par écriture + `import.posted`.
- Les routes synchrones existantes restent inchangées (compatibilité de l'écran actuel).
- Vérifié : ruff, mypy strict, 6 tests L2 (parcours complet, tout ou rien, tâche unique et
  perdue, motif d'échec, droits/isolation, droits PostgreSQL), tests d'import, migrations,
  garde-fous, worker. Contrat OpenAPI/TS régénéré (3 chemins ajoutés, aucun retiré).
- Écran d'import standard (L2b) : dépôt puis précontrôle en tâche de fond, confirmation en
  tâche de fond, suivi par relecture de l'état toutes les secondes (25 min au plus, message
  « traitement en cours »), puis bouton « Valider toutes les écritures de l'import » (rôles
  `entries:post`, confirmation explicite). Motif d'échec et exemples affichés. L'assistant de
  correspondance garde la confirmation synchrone (inchangé).
- Tests web : `lib/import-jobs.test.ts` (suivi, délai, erreurs, montants en chaînes) ;
  E2E `imports.spec.ts` étendu (validation en masse).
- Reste : recette visuelle ; mesure de durée sur un fichier réel de 100 000 lignes (hors
  production).

## 2026-12-14 (soir) — L1a : dossier de financement partageable, API (PR Draft, fusion après le 21)

- Gel produit respecté : branche `feat/l1-dossier-financement-partage`, PR **Draft**, fusion
  seulement après la démonstration du 21 décembre ; la démo et le GO restent sur `7667d75`.
- Migration **0058** : `funding_packs`, `funding_pack_documents`, `funding_share_accesses`
  (tenant, RLS forcée, lecture/insertion seules) et `funding_share_links` (plateforme, empreinte
  du jeton seule, révocation par UPDATE des deux colonnes de révocation, aucune suppression).
  Clés étrangères composites `(tenant_id, …)` : aucun objet ne peut pointer vers un autre dossier.
- Module `funding` livré mais **désactivé par défaut** ; permission `funding:share` réservée au
  dirigeant et à l'administrateur de cabinet.
- Un paquet fige 4 documents lus sous un même instantané (synthèse PDF, états financiers PDF,
  TFT PDF, balance Excel), chiffrés dans le stockage, empreinte vérifiée à chaque lecture ;
  quota d'exports KF-13 ; audit `funding.pack_created/link_created/link_revoked`.
- Liens : 1 à 90 jours (30 par défaut), 50 actifs au plus par dossier, jeton affiché une fois.
  Consultation publique `POST /funding-shares/consult|download` (jeton dans le corps, débit
  limité) ; lien inconnu, expiré, révoqué ou module coupé → même réponse 400 ; chaque accès
  journalisé (IP, navigateur) et visible du dirigeant.
- Vérifié : ruff, mypy strict, 705 tests (migrations aller-retour, isolation tenants,
  garde-fous) + matrice des permissions et 7 tests L1. Contrat OpenAPI/TS et `PERMISSIONS.md`
  régénérés.
- Reste : L1b écrans (dossier + page publique `/partage`), L1c E2E. Le contenu de la synthèse
  reste à valider par un expert-comptable guinéen.

## 2026-12-14 (fin d'après-midi) — Audit de maturité, démo sur `7667d75`, second incident VPS

- Audit consolidé : `docs/AUDIT_MATURITE_20261214.md`. Score recalculé sous preuves **88** (87,7 ;
  était 87) : UX +1, finance avancée +1, industrialisation +1, infrastructure +1, commercialisation +3.
  Palier 90 non atteint (infrastructure 73, conformité 70, commercialisation 75).
- Démo mise à jour sur `7667d75fd7ca` (images construites hors serveur, sauvegarde préalable,
  aucune migration) ; 3 profils, graphiques et garde lecteur vérifiés.
- Incident 14:58–15:03 UTC : mémoire du VPS épuisée par des conteneurs de test d'autres agents ;
  production et démo injoignables ~5 min ; piles `korawt-p05/p07/p11` arrêtées avec accord
  (volumes conservés). À 16:25 UTC, swap de nouveau plein (conteneur tiers, non touché).

## 2026-12-14 — Lecture IA : comptes suggérés alignés sur le plan SYSCOHADA de Kora

Recette de la lecture assistée sur la démonstration : une facture de loyer suggérait **61**
(« Transports » dans `syscohada_revise_2017.csv`) alors que la saisie guidée impute le loyer en
**622** ; toute facture, même fournisseur, suggérait **41** (clients). Corrigé : loyer → 622,
« facture » seule ne suggère plus de compte. Nouveau test : chaque préfixe suggéré existe dans le
plan préchargé. Toujours de simples suggestions, à valider par un expert-comptable guinéen.

## 2026-12-14 — Lignes de documents (ventes, achats) : aucune perte ni arrondi silencieux

Les deux formulaires de création partageaient un analyseur `Number()` + `Math.round` : une
ligne nommée sans quantité ou avec une valeur illisible était **ignorée sans message**, un prix
« 12.7 » arrondi à 13, « 1e6 » accepté, la quantité calculée en flottant. Nouveau module pur
`lib/document-lines.ts` (quantité en millièmes, prix entier, remise en points de base via
`parseAmount`/`safeIntegerAmount`) : une ligne invalide est refusée avec son numéro
(`lineInvalid` FR/EN). Contrat d'API inchangé ; le typage entier des montants ventes/achats
(R-13-4) reste un lot de contrat distinct. Vitest 270/270 (13 nouveaux), ESLint et tsc OK.
## 2026-12-14 — Proxy commun : l'API n'est plus adressée par un nom générique

`deploy/vps/compose.proxy-externe.yml` laissait le web appeler `http://api:8000` alors qu'il
rejoint le réseau partagé `edge` : ce nom peut y désigner l'API d'un autre projet (cas réel sur
la démonstration). La production n'était protégée que par une surcharge locale non versionnée
(`compose.kora-prod.yml`). Correctif : alias `kora-api-interne` sur le réseau interne ;
`check-runtime-db-separation.py` refuse désormais tout nom de service générique dans les URL
d'un service relié à un réseau externe (échec vérifié sur l'ancienne configuration).

## 2026-12-14 — Démonstration publique sur demo.kora-finance.com

Pile `kora-demo` du VPS passée de `120cbbd` à la release `a3d7fea` (sauvegarde puis migrations
0036 → 0055), exposée par le proxy commun avec `noindex`. Comptes fictifs : mot de passe aléatoire
hors dépôt, 2FA réinitialisée (accord utilisateur). Incident de résolution `api` sur le réseau
`edge` corrigé. Détail : `docs/DEMO_20261221_QUALIFICATION.md`.

## 2026-12-14 — Domaine kora-finance.com en production ; Docker du poste réparé

- DNS LWS basculé par l'utilisateur ; proxy commun, certificat Let's Encrypt, `KORA_DOMAIN`,
  redirections 301 (www, ancienne adresse sslip). Contrôles et sonde OK. Détail :
  `docs/QUALIFICATION_PRODUCTION_20261203.md`.
- Poste : après compactage manuel, `docker_data.vhdx` était resté attaché à Windows (moteur
  Docker bloqué au démarrage) ; détaché par `Dismount-VHD` (administrateur), images et volumes
  intacts, 40 Go libres.

## 2026-12-13 (nuit, suite) — Supervision KF-12 active, rotation `kora_app`, disque du poste

- Timers `kora-freshness` / `kora-probe` installés ; échec 203/EXEC dû aux modes Git des scripts →
  #457 (fusionnée, CI 9/9) ; production réalignée sur `0a3e51b`, preflight 0 anomalie.
- Mot de passe `kora_app` changé sans affichage ; services sains.
- Poste : `fstrim` dans la VM Docker puis compactage de `docker_data.vhdx` (46 → 13,8 Go) :
  39 Go libres sur C:.

## 2026-12-13 (nuit) — Déploiement production `a3d7fea` (GO utilisateur)

- `deploy.sh` sur le VPS : sauvegarde pré-migration vérifiée, migrations jusqu'à 0055, bascule
  `healthy`, retour arrière disponible vers `8b57026073f5`. `/health/ready` public : 200.
- Supervision : `kora-freshness.timer` et `kora-probe.timer` jamais installés (seul
  `kora-backup.timer` est actif) — installation à autoriser séparément.
- Incident : URL de connexion `kora_app` affichée dans une sortie locale de session ; rotation
  du mot de passe recommandée. Détail : `docs/QUALIFICATION_PRODUCTION_20261203.md`.
- Poste : cache de build Docker purgé (21,4 Go) mais le disque virtuel `docker_data.vhdx` (46 Go)
  doit être compacté avec les droits administrateur pour rendre l'espace à Windows.

## 2026-12-13 (soir) — Lot UI Premium 13A fusionné ; poste de développement saturé

- Analyse visuelle de 10 écrans réels (pile démo `main` `001dcd2`, 1440 px) : rupture d'identité KFG
  après connexion, carte isolée dans la grille du dirigeant, montants qui passent à la ligne,
  tableau de bord trop long, formulaires secondaires toujours ouverts. Détail et suite 13B–13E :
  `docs/STYLE_UI.md` §10, lot 13A.
- #454 (lot 13A, présentation uniquement) : CI 9/9, rendu vérifié sur les captures E2E de la CI,
  fusionnée avec l'accord de l'utilisateur (« merger les PR si tout est vert »).
- `main` `001dcd2` : CI 9/9, job API 50 min (budget 70 min).
- Incident poste : disque C: plein (629 Mo libres) → plantages de Docker Desktop et échec de
  `npm ci`. `node_modules` supprimés dans 6 worktrees de lots fusionnés (régénérables) : 4,4 Go
  libres. Libération d'espace supplémentaire à faire par l'utilisateur.
- Toujours en attente : autorisation explicite de déploiement (#448 et migrations 0054–0057),
  décision expert-comptable sur le chèque de 195 M GNF du jeu démo (4011 ou 409).

## 2026-12-13 (après-midi) — Recette D02, D06–D10 sur pile démo locale

- Docker Desktop relancé après sa panne mémoire ; pile `kora-wt-integ` (jeu fictif Djouma) redémarrée seule.
- `scripts/recette-demo-plateforme.py` : 36/36 PASS (D06 import et rapprochement, D07 prévisions,
  D08 rejeu idempotent, D09 modules et dépendances, D10 MFA admin avec
  `KORA_PLATFORM_ADMIN_REQUIRE_MFA=true`). Détails : `docs/PROGRAMME_EXCELLENCE_99.md` §0.4.
- D02 : captures FR/EN à 360, 768 et 1440 px, aucun débordement horizontal.
- Constat : le premier login TOTP juste après l'activation est refusé, car le même pas de 30 s
  vient d'être consommé (anti-rejeu voulu, `auth/mfa.py`).
- D11–D17 ne sont définis dans aucun document du dépôt : à définir avant de les exécuter.
- Aucun déploiement ; données de démonstration non modifiées (chèque 195 M GNF en 4011 : décision en attente).

## 2026-12-13 — Sprint final : G0 actualisé, intégration #443/#444, précision monétaire, sondes, recette

Référence `f3f7a89` (CI 48997372089 verte). #443 et #444 conflictuelles (worklog + contrat) et
parentées sur `0056` : `0054` rechaînée sur `0057`, contrat régénéré (sur-ensemble strict vérifié).
L'utilisateur a fusionné #448, #446 puis #443 (`main` `dac1dc5`, tête `0054`, CI 9/9) ; #444 rechaînée
`0055 → 0054`, tête unique `0055`. #446 : refus des simulations fiscales hors GNF, montants exacts
au-delà de 2^53, saisies ventes/achats non arrondies, test d'activation de licence sans faux vert.
#448 : `/health/ready` répondait 307 vers `/connexion` en production (proxy commun) ; le web relaie
désormais les sondes. #449 : job API annulé à 45 min sans échec ;
budget porté à 70 min (fusionnée) ; `--durations` montre qu'aucun test n'est lent (max 7,2 s, 2 179
tests en 33 min 54 s) : la croissance de la suite seule explique le dépassement. #450 : menu mobile fermé par défaut (contenu à
y = 1 765 px à 360 px) ; fusionnée avec 7 E2E mobiles en échec, `main` rouge, correctif en cours. Recette API locale 23/23 (D01, D03, D04, D05, D10 hors MFA admin), captures
réelles dans `docs/captures/recette-20261213/`. Reste : D02, D06–D09, D11–D17 ; MFA admin et preuves
VPS (accès non autorisé dans la session) ; scénario 4011 du jeu démo à arbitrer avec un expert-comptable.
Score maintenu à 87/100 (détails : `docs/PROGRAMME_EXCELLENCE_99.md` §0).

## 2026-12-12 — P05-C périmètres commerciaux, quota de dossiers et archivage

Migration `0055` (chaînée après `0054`) : abonnement de périmètre (cabinet ou entreprise), rattachements et
historique en ajout seul. Le quota de dossiers est contrôlé dans la transaction de
création, de rattachement et de réactivation, sous verrou de l'abonnement. Mode par
défaut inchangé (`observe`) : un dépassement est tracé, jamais bloqué ; le blocage
commercial attend une validation DSIG. Archivage d'un dossier : lecture seule par garde
centrale, réversible, aucune donnée supprimée ; la purge de rétention des imports
continue. Console plateforme, vue client et vue cabinet FR/EN. Offre fictive
`recette-quotas` ajoutée au seed de recette. Reste : décision DSIG sur le blocage.

## 2026-12-12 — P07-C ventilation analytique multi-axes

Migration `0054` (chaînée après `0057`) : valeurs d'axe, modèles de répartition, ventilations versionnées en
ajout seul (RLS FORCE, ni UPDATE ni DELETE pour `kora_app`). Chaque axe répartit la
totalité de la ligne validée (classes 6 et 7) ; un déclencheur différé vérifie la somme
et le signe des parts. Exercice clôturé : ventilation refusée. Rapport de marge par axe
rapproché du grand livre, export Excel / PDF, vue « Par axe » FR/EN. Le grand livre et la
ventilation par centre ne changent pas. Reste : budgets par dimension (P08-C) ;
périmètre « classes 6 et 7, hors classe 8 » à valider par un expert-comptable guinéen.

## 2026-12-12 — P11 assistant de migration comptable

Migration `0057` : profils de correspondance et trace des migrations (RLS FORCE). Export
CSV ou XLSX quelconque → lecture proposée, correspondance des colonnes, comptes et
journaux, simulation (anomalies, doublons, totaux source et cible rapprochés), puis dépôt
dans le circuit d'import existant : brouillons seulement, annulation possible. Balance
d'ouverture prise en charge. Aucun format propriétaire annoncé : voir
`docs/MIGRATION_COMPTABLE.md` pour les fichiers réels à fournir.

## 2026-12-12 — P17 registre des salariés et paie en simulation

Migration `0056` (parente `0053`, à rechaîner si une autre migration est fusionnée avant).
Module `payroll` désactivé par défaut, permissions `payroll:read|manage` refusées au lecteur.
Salariés, contrats sans chevauchement, lots mensuels brouillon → arrêté immuable → annulé,
bulletins et journal marqués SIMULATION, aperçu d'écriture sans création. `hide_parameters`
activé sur le moteur SQL. À valider par un expert-comptable guinéen : primes incluses dans le
brut, absence de prorata, plancher CNSS, comptes suggérés. Reste : portail salarié, congés.

## 2026-12-11 — Vague 2 Excellence 99 (parallèle)

Campagnes lancées sans migration : P13 suggestions comptes (seul openapi),
P14 WCAG parcours critiques, P06 relances SaaS UI (APIs existantes), inventaire
skips E2E. `0054` non attribuée. Suivi : `docs/PROGRAMME_EXCELLENCE_99.md`.

## 2026-12-11 — Inventaire skips E2E

Scan `apps/web/e2e/` : 3 sites desktop-only (`administration-licences` beforeEach,
`demande-demo` suivi admin, `facturation-abonnements`) + 1 skip conditionnel vague
d’activation licences ; 0 `test.fixme` / `describe.skip`. Livrable
`docs/E2E_SKIPS.md` (fichier → motif → impact DEMO → action). Programme §5 item
skips coché ; D01–D10 et score global inchangés. Docs only, aucun correctif
runtime (vague licences = seed/isolation, pas bug de sélecteur trivial).

## 2026-12-11 — P06-C relances SaaS préparation

Préparation manuelle de relance sur l'admin facturation pour les factures
`OVERDUE` : panneau modal FR/EN (texte avec dossier, n° facture, échéance, reste
dû via `formatMoney`), actions copier + `mailto:` — aucun SMTP automatique, aucun
paiement en ligne (D5). Zéro endpoint / OpenAPI / Alembic. Vitest montants exacts
+ E2E admin desktop-only. Reste : portail client, ARR/churn, envoi tracé éventuel.

## 2026-12-11 — P13 suggestions comptes lecture

Lecture assistée des pièces : clé `accounts` (préfixes SYSCOHADA candidats) via
heuristiques déterministes FR→comptes usuels (loyer→61, salaire→66, client/facture→41,
fournisseur→40, banque→52, caisse→57, TVA→443/445). Suggestions **jamais appliquées** ;
passerelle toujours désactivée par défaut. Schéma `ReadingSuggestions` + openapi +
`schema.ts` ; panneau `reading-panel` FR/EN avec rappel « à vérifier / non appliqué ».
Affectations à valider par un expert-comptable guinéen. Aucune migration. Tests
unitaires purs + assertions HTTP lecture adaptées. Contrat régénéré hors Docker.

## 2026-12-11 — P14 WCAG parcours critiques

Branche `cursor/p14-wcag-critical-db87`. Frontend only : formulaires auth
(`Field`/`PasswordField`/`ActionForm` — `aria-invalid`, `aria-describedby`,
`role="alert"` focusable, `aria-pressed` sur le toggle), connexion/2FA
(focus visible, région MFA), cockpit (régions nommées, focus visible KPI /
raccourcis). Helper `lib/a11y.ts`. Vitest ciblés + E2E
`wcag-parcours-critiques.spec.ts` (desktop). Note
`docs/WCAG_PARCOURS_CRITIQUES.md` (écarts restants, pas de score inventé).
Ligne P14 dans `docs/PROGRAMME_EXCELLENCE_99.md`. Aucune API / OpenAPI /
Alembic. Hold merge.

## 2026-12-11 — P08-C catalogue dimensions budgétaires

Migration `0053` `budget_dimensions` (nature projet/département/site, code
normalisé, libellé, `is_active`, RLS FORCE, INSERT/SELECT). Service + routes
`/budgets/dimensions` (module `BUDGETS` livré désactivé par défaut, D3 ;
dépendance analytique). Aucune colonne sur `expense_budgets`. Tests HTTP
isolation + lecteur 403 + non-régression budget par compte. Reste : rattachement
aux lignes budgétaires, scénarios, import (non cadrés dans le code).

## 2026-12-11 — P18 cession immobilisations (tranche preview)

Sans migration : calcul VNA / produit / écart, preview HTTP
`…/disposal-preview` et enregistrement audit `asset.disposal_proposed`
(`…/disposal-proposals`) — **jamais d'écriture auto-postée**. Comptes
654/754 vs 81/82 indicatifs. UI proposition sur la fiche immobilisation.
Note expert `docs/NOTE_EXPERT_CESSIONS_IMMOBILISATIONS.md`. Tests purs +
HTTP. Contrat OpenAPI régénéré. Suite : statut « cédée » / table
(`0054` réservé) après validation expert.

## 2026-12-11 — P09-D calendrier fiscal & dossiers préparatoires

Branche `cursor/p09d-fiscal-calendar-prep-db87` (depuis `main`, PR séparée de
#433). Moteurs purs `fiscal/calendar.py`, `preparation.py`, extension
`review.py` (statuts de revue). API GET `…/fiscal/calendar|preparations|rule-reviews`
(`taxes:read`, mode `preparation`, disclaimer, zéro écriture). UI
`/calendrier-fiscal` (Pilotage). Échéance RTS = 15 du mois suivant (art. 72) ;
TVA/VF sans date inventée. Pas de migration (pas de persistance `validated_by`).
Tests purs + HTTP + vitest nav + E2E minimal. Contrat régénéré hors Docker.

## 2026-12-11 — P07-C persistance axes analytiques

Migration `0052` `analytic_axes` (code normalisé, libellé, `is_active`, RLS FORCE,
INSERT/SELECT runtime). Service `analytic_axes` + routes `/analytics/axes` (module
analytics, `entries:read`/`entries:write`), `normalize_axis_code` à la création.
UI liste/création sur `/analytique`. Pas de ventilation par axe (pas de double
comptage). Tests HTTP isolation + lecteur 403. Contrat OpenAPI régénéré hors
Docker (uv + Node 24). Pytest non exécuté ici (pas de Docker/Postgres).

## 2026-12-11 — P10-B : cockpits financiers par profil

Branche `cursor/p10b-cockpit-profiles-db87`. Sélecteur pur `lib/cockpit.ts` :
profils dirigeant (PME_DIRIGEANT / CABINET_ADMIN), comptable (PME_COMPTABLE /
CABINET_COLLABORATEUR), lecteur (PME_LECTEUR) ; KPI issus uniquement de
`getDashboard` ; blocs filtrés par permissions (`entries:read` / `entries:write`).
Bandeau FR/EN + grille KPI sur le tableau de bord dossier. Vitest sélecteur +
bandeau ; E2E minimal lecteur sans saisie. Aucune migration ni changement API.
Suite : CI, recette visuelle multi-rôles.

## 2026-12-11 — P09-C : interface de simulation fiscale

Routes GET `/api/v1/companies/{id}/fiscal/rules` et `/fiscal/simulate/*`
(bulletin, TVA, IS, IMF) en lecture seule, permission `taxes:read`, toujours
étiquetées `mode=simulation`. Écran dossier FR/EN `simulation-fiscale` :
sources, dates d'effet, statut documentaire ; jamais « certifié ». Aucune
migration. Tests API `test_p09c_fiscal_simulation_api.py`, Vitest pastille de
statut, E2E minimal. Pas de taux inventé.

## 2026-12-11 — P05-C : usage dossiers actifs (lecture)

Service `dossier_quota` : comptage COMPANY/FIRM, projection via
`permits_creation` + `remaining_capacity`, lecture plateforme combinée
dossiers/collaborateurs. Route `GET …/quota-usage` (observe, aucun refus).
Écran licences : consommation affichée. Pas de migration, pas d'enforcement.
Reste : brancher le refus à la création de dossier (mode enforce), archivage
des dossiers, périmètre commercial multi-dossiers licencié au cabinet.

## 2026-12-11 — Alignement PLAN/CLAUDE après audit

Suite à `AUDIT_SUIVI_20261211.md` : phases 5 (IMP-2/3/4), 7 (7A+7A-2) et
état partiel des phases 6/8 mis à jour dans `CLAUDE.md` et `docs/PLAN.md`.
Aucun changement applicatif. Prochaine action ops : qualification DEMO D01–D10
et preuves PROD-1 (opérateur).

## 2026-12-11 — Audit consolidé

Référence `main` `c490ab6`, CI run 48763232984 (9/9 verts). Rapport
`AUDIT_SUIVI_20261211.md` : GO DEMO conditionnel ; NO-GO pilote clients et
commercialisation générale. Risques P0 : PROD-1, MFA admin effectif, PRA réel,
revue expert ONECCA. Maturité documentaire figée 93/100 (30 nov.) non recalculée.
Aucun déploiement ni accès VPS.

## 2026-11-22 — Modularité M5a : administration plateforme

PR #159 fusionnée (`c0849da`), CI #371 verte. Écran FR/EN de gestion des
modules par client, confirmation et révisions ; aucun changement de schéma.
Déploiement VPS confirmé par les healthchecks. Recette métier positive à
confirmer. Ajout d'une recette Playwright de refus de l'administration par un
dirigeant ordinaire et de conservation de son accès métier ; CI à exécuter.
Suite : simulation/visibilité des restrictions et cadrage M6 des offres.

## 2026-11-21 — Phase 5D2b1 : fondations du staging

PR #139 fusionnée (`54d1140`), CI #323 verte. Migration additive 0026 et
modèle ImportBatch : RLS forcée, empreinte et options uniques par tenant,
référence objet canonique, clé enveloppée, taille et expiration. Dix cas
PostgreSQL ajoutés, à valider en CI ; compilation et diff vérifiés localement.
Pas d'upload actif, de purge ni d'écriture comptable dans ce lot.

## 2026-11-21 — Phase 5D2a : catalogue tenant réel

PR #138 fusionnée (`9e1d415`), CI #320 verte. Service de précontrôle en
instantané RLS, vérification du rôle et de la devise GNF, lecture du catalogue
réel sans écriture. 16 tests purs réussis ; 4 tests PostgreSQL ajoutés pour
le catalogue, l'isolation, les permissions et la devise, à exécuter en CI.
Staging et exécution différée restent à livrer.

## 2026-11-21 — Phase 5D1 : contrôle métier commun

PR #137 fusionnée (`2a2488e`), CI #318 verte. Contrôles purs CSV/FEC/XLSX
sur catalogue : comptes, journaux, imputabilité, exercice et période verrouillée.
16 tests ciblés réussis. Pas d'accès base ni d'écriture ; chargement tenant,
staging et réexécution des contrôles transactionnels restent à livrer.

## 2026-11-21 — Phase 5C : précontrôle Excel normalisé

PR #136 fusionnée (`7a84471`), CI #315 verte. Adaptateur XLSX en lecture seule,
contrôle ZIP/XML borné, refus des formules et des types ambigus, aucune
conversion flottante. Douze tests purs exécutés (CSV, FEC, XLSX). La CI
intégrée reste obligatoire ; aucun endpoint ni changement de persistance.

## 2026-11-21 — Phase 5B : précontrôle FEC textuel

PR #135 fusionnée (`86ff070`). Adaptateur FEC strict avec taille maximale,
encodage et séparateur explicites, conversion entière sans arrondi, réutilisation
du contrôle CSV et erreurs sans données source. Huit tests purs exécutés,
dont les quatre tests de non-régression CSV. Aucune API, migration, écriture
ou certification réglementaire. Ruff, mypy et suites intégrées à valider en CI.
Suite : Excel puis staging et contrôles métier isolés par tenant.

## 2026-11-21 — Kora Premium, lot 5B : achats et fournisseurs

Base `0969103` (PR #118 et #119 intégrées). Navigation par ancres,
création accessible depuis le titre, liste fournisseurs responsive, filtres
et pagination serveur 25/50/100, solde total des dettes en KpiCard et
décaissements/échéancier en DataTable. Actions et contrat API inchangés.
Scénario E2E de création fournisseur/brouillon, montant, filtre, reset,
échéancier et capture desktop/mobile ajouté.
Validation locale : ESLint, typecheck, Vitest 90/90 et build Next 115/115 OK.
Backend et Playwright intégrés à valider en CI (Docker indisponible localement).

Correctif PR #120 : CI Playwright 72/74 ; le sélecteur Fournisseur du
brouillon n'avait pas de nom accessible propre car `champ-partner_id` était
dupliqué avec le formulaire d'avance. Identifiants uniques explicites pour
les champs partagés des documents, règlements, avances et actions de ligne ;
noms de champs transmis aux Server Actions inchangés. Scénario renforcé avec
vérification des deux sélecteurs accessibles avant saisie, sans retirer de test.

## 2026-11-21 — Kora Premium, lot 4B : balance, grand livre, lettrage

Base `597e173` (PR #117 intégrée). DataTable avec en-tête fixe complet,
densité réglable et fiches mobiles conservées ; pagination du grand livre
25/50/100 (100 par défaut), lettrage 200 par page et sélection unique.
Filtres de période et cibles tactiles harmonisés, aucun changement API,
permissions, arithmétique ou schéma. Scénarios E2E enrichis et captures prévues.
Validation locale : lint, typecheck, Vitest 90/90 et build Next 115/115 OK.
Backend et Playwright intégrés à valider en CI (Docker indisponible localement).

## 2026-11-21 — Kora Premium, lot 4A : DataTable et liste des écritures

Base `eeb7a42` (PR #116 intégrée, CI verte). DataTable sémantique, en-têtes
fixes, densité et taille de page dans l'URL, filtre exercice via contrat API
existant, état vide, réinitialisation, pagination et exports explicitement
sur l'exercice complet. Aucune mutation des montants, droits ou schéma.
Quatre tests unitaires de préférences et scénario E2E de contre-passation
enrichi (filtres combinés, densité, pagination, retour aux défauts, capture).
Backend et E2E à exécuter en CI (Docker indisponible localement).
Validation locale : ESLint, typecheck, Vitest 90/90, build Next 115/115 et diff check OK.

Correctif PR #117 : CI E2E 70/72 (desktop et mobile, même assertion de reset).
La navigation client conservait la valeur DOM 25 malgré l'URL réinitialisée.
Clé de formulaire dérivée des critères et lien de réinitialisation en navigation
complète ; assertions renforcées pour recherche, statut, exercice et densité,
y compris le reset d'une modification non soumise. Aucun test supprimé.

## 2026-11-21 — Kora Premium, lot 5A : ventes et recouvrement

Base `597e173` (PR #118 encore en cours à l'ouverture du lot indépendant).
Documents : pagination serveur 25/50/100, densité, reset, en-têtes fixes
desktop et présentation mobile préservée. Navigation par vues, encaissements
et indicateurs de recouvrement harmonisés. Actions, permissions, API et calculs
inchangés. Le scénario Playwright valide création, montant, filtres, reset,
navigation et droits lecture seule ; captures prévues en CI.
Validation locale : ESLint, typecheck, Vitest 90/90 et build Next 115/115 OK.
Backend et Playwright à valider en CI (Docker indisponible localement).

## 2026-11-21 — Kora Premium, lot 3A : tableau de bord financier

Base `8d65f57` (PR #114 et #115 intégrées dans main, CI des deux verte).
KpiCard réutilisable, six indicateurs inchangés, grille responsive, montants
tabulaires, raccourcis métier tactiles, comptes/écritures sans troncature,
graphique mensuel et détail clavier/toucher. Aucun changement de source de
données ni d'arithmétique. Deux tests unitaires du format et des liens ; scénario
E2E existant enrichi avec vérification du débordement aux six résolutions et
captures. Tests intégrés à exécuter en CI (Docker indisponible localement).
Validation locale : ESLint, typecheck, Vitest 86/86 et build Next 115/115 OK.

## 2026-11-21 — Kora Premium, lot 2B : navigation repliable

Base `b77c53b` (PR #113 réintégrant le lot 2A dans main, CI verte).
Sidebar compacte à 72 px sur desktop, menu repliable sur mobile, contrôle clavier
Ctrl/Cmd+K avec réouverture et focus, libellés FR/EN et noms accessibles en mode
compact. Les liens, permissions et routes existants restent inchangés.
Validation locale : ESLint, typecheck, Vitest 84/84, build Next 115/115 et diff check OK.
Scénario Playwright enrichi pour les deux états et captures jointes au rapport ;
recette intégrée et tests backend à exécuter en CI (Docker indisponible ici).
Suite : sélecteur de dossier et barre supérieure, puis dashboard et KpiCard.

## 2026-11-21 — Kora Premium, lot 2A : navigation métier et recherche

Branche dépendante du lot 1 (PR #111). Organisation des 21 destinations existantes
par domaine, icônes décoratives, recherche FR/EN sans accent ni casse, raccourci
Ctrl/Cmd+K, état vide et effacement à la navigation. Permissions filtrées côté
serveur avant transmission des seuls liens accessibles. Aucun changement de route,
de DAL, d'API, de rôle ni de comptabilité. Trois tests unitaires du modèle et un
scénario Playwright de recherche/navigation ajoutés ; recette intégrée à confirmer.
Validation locale : Vitest 84/84, ESLint, typecheck, build Next (115 pages) et
diff check OK. Le scénario Playwright joint une capture de la navigation dans
le rapport CI desktop/mobile ; non exécuté localement (Docker indisponible).

## 2026-11-21 — Kora Premium, lot 2C : barre supérieure et sélecteur de dossier

Branche indépendante du lot 2B, base `b77c53b` (PR #113 intégrée). TopBar commune,
accès liste et sécurité mobile, sélecteur natif limité aux dossiers autorisés,
confirmation explicite avant navigation, libellés FR/EN. Aucun changement API,
session, permissions ou calculs. Scénario Playwright dédié avec captures FR/EN.
Voir `docs/UX_TOPBAR.md` pour les détails et limites.

## 2026-11-21 — Kora Premium, lot 1 : fondations visuelles

Base `ce89b41` (PR #110, parcours Ventes conservé). Aucune PR ouverte au début ;
CI du dernier merge en cours, précédentes exécutions vertes. 37 pages recensées.
Inter variable via Next Font, palette claire émeraude/ardoise et tokens sémantiques
dans les deux thèmes, focus visible et mouvement réduit, hiérarchie des titres,
conteneur connecté jusqu'à 1536 px et panneau de navigation desktop. Aucun
changement d'API, de permissions, de montants, de migrations ou de session.

Validation locale : ESLint, typecheck, Vitest 81/81 et build Next (115 pages) OK ;
audit numérique des 16 paires de contraste OK (seuil 4,5:1). Docker absent et
démarrage local Next bloqué par `uv_interface_addresses` : pas de capture
avant/après ni de recette E2E locale déclarée. CI et recette visuelle à confirmer
avant fusion. Suite priorisée dans `docs/STYLE_UI.md` §10.

## 2026-11-13 — Phase 3D : architecture Mobile Money documentée (PR #80)

**Objet** — `docs/PHASE_3D_MOMO.md` : conditions officielles des API
(momodeveloper.mtn.com : Collections/Disbursements/Remittances, sandbox,
production = contrat par marché ; developer.orange.com om-webpay : contrat
marchand OAuth2 par pays — sources consultées le 13/11/2026). Aucune
autorisation opérateur pour ce projet : **connecteurs API non implémentés**,
aucun écran ni statut « connecté », aucune activation simulée.

**Livré** : import CSV étiqueté (colonne frais → ligne `[FRAIS]` distincte,
PR #81), déduplications fichier + ligne inchangées, rapprochement 3C avec
confirmation humaine obligatoire, architecture cible des connecteurs
(config par dossier via `financial_accounts.operator`, modes IMPORT/PULL/
WEBHOOK, identifiants chiffrés futurs, jamais d'auto-posting).

**Reste** : adaptateur Excel, recollement sur export réel opérateur, journal
d'erreurs de synchronisation, connecteur pull API uniquement après contrat.

## 2026-11-13 — Make compatible PowerShell (PR #79) : première exécution réelle de l'utilisateur

**Reterrain** — première exécution sur Docker Desktop (Windows 11, PowerShell) :
`make seed` a bien atteint le conteneur api et le seed a répondu « La
démonstration existe déjà ; utilisez --reset » (pile en marche, données
prêtes) ; en revanche `make env` et `make up` échouaient car PowerShell n'a
ni `bash` ni les coreutils (`id`) sur le PATH — erreurs CreateProcess sur
`id -u`/`id -g` et « Le fichier spécifié est introuvable » sur
`./scripts/init-env.sh`.

**Corrections (Makefile)** :

- `KORA_UID`/`KORA_GID` : détection `OS=Windows_NT` + `MSYSTEM` — Git Bash
  garde `id -u`/`id -g` (comportement inchangé), PowerShell/cmd prennent 1000
  (Compose applique déjà `${KORA_UID:-1000}`) sans plus de bruit CreateProcess ;
  Linux/macOS inchangés ;
- `env` : appel explicite `bash ./scripts/init-env.sh` avec message d'action
  clair si bash manque (".env présent → passer à make up" / "Git Bash §5")
  au lieu d'une erreur Windows illisible ;
- `up` : le prérequis `env` n'est déclenché que si `.env` est absent
  (`$(wildcard .env)`) — Compose lit `.env` lui-même, donc `make up` marche
  depuis PowerShell une fois l'environnement créé.

**Documentation (`docs/DEMO.md`)** : tableau §5.1 étendu à 4 colonnes
(Windows PowerShell), nouvelle §5.8 « PowerShell (sans Git Bash) » — cibles
fonctionnelles, exception `make env`, et précision explicite : le message
« La démonstration existe déjà » n'est **pas une panne** (garde anti-doublon
volontaire du seed, pile saine).

**Validation** : `make -n up` sans `.env` (prérequis env + message), avec
`.env` touché puis supprimé (compose direct), `make help` (libellés) ;
cohérence du tableau markdown vérifiée (5 pipes par ligne). Aucun code
applicatif — pas d'impact pytest/score.

**Reste** : confirmation utilisateur sur PowerShell après pull ; suite
Phase 3D.

## 2026-11-13 — Cibles `make seed` / `make seed-reset` (PR #78) et contrôle statique de la pile Docker

**Motivation** — lancement de la pile sur Docker Desktop : le parcours était
documenté dans `docs/DEMO.md` mais le seed passait par une commande `docker
compose exec` à recopier ; deux cibles Make le raccourcissent.

- `make seed` : charge le jeu de démonstration Djouma Distribution SARL
  (équivalent exact de la commande documentée en §1) ;
- `make seed-reset` : réinitialisation complète — passe
  `KORA_DATABASE_MIGRATION_URL` interpolée par Compose depuis le `.env` (le
  conteneur `api` ne porte pas les droits DDL, séparation runtime/DDL
  inchangée) — même commande que §3 ;
- `docs/DEMO.md` §1 et §3 mentionnent les deux raccourcis (les commandes
  détaillées restent la référence).

**Contrôle statique de la pile avant lancement Docker Desktop** (aucune
modification, tout était déjà cohérent) : YAML compose valide (13 services),
fichiers montés présents (`init-roles.sh`, `garage.toml`, `bootstrap.py`),
cibles Dockerfile `runtime`/`dev` présentes (api et web), les 11 variables
obligatoires (`${VAR:?lancer make env}`) couvertes par `.env.example`,
`scripts/check-compose-budgets.py` (KF-13) en succès.

**Validation** : `make -n seed`, `make -n seed-reset`, `make help` (recettes
sèches correctes, tabulations préservées) ; aucun code applicatif touché —
pytest/lint/typecheck non requises (Makefile + docs seulement). Pas d'impact
de score.

**Reste** : exécution réelle sur Docker Desktop (Windows 11 / WSL 2) par le
porteur du projet — les pannes déjà rencontrées et leurs remèdes sont dans
`docs/DEMO.md` §5.4 ; suite du chantier Phase 3D (connecteurs Mobile Money).

## 2026-11-13 — Phase 3E finalisée : écrans de seuils/instantanés + démonstration de la tension

**Écrans manquants livrés (PR #75)** — l'API des seuils et instantanés existait
depuis §28, il manquait l'interface :

- `GET /cashflow/snapshots/{id}` (détail d'un instantané, isolation vérifiée) —
  contrat pur ajout (ancien contrat identique une fois le chemin retiré), types TS
  régénérés ;
- écran **Seuils d'alerte** (`/previsions/reglages`) : seuil critique, seuil de
  surveillance (GNF), horizon et scénario par défaut ; lecture dès
  `treasury:read`, enregistrement réservé à `treasury:manage` (audité) ;
- écran **Instantané** (`/previsions/instantanes/{id}`) : en-tête figé +
  comparaison jour à jour **prévisionnel / réalisé / écart**, totaux et écarts
  les plus marquants ;
- prévision : « Figer cette prévision » (InlineAction, scénario lié — patron 3C)
  et lien seuils ; i18n fr/en +14 clés (parité 68/68).

**Démonstration enrichie (PR #76)** — `seed_demo.apply_forecast_echeances()` :

- chèque postdaté **reçu** de Sahel Agro à +10 j (12 500 000 GNF, ENGAGE) ;
- chèque postdaté **remis** à Mamaya Import-Export à +20 j (195 000 000 GNF,
  réassort trimestriel — **tension volontaire**) ;
- brouillon de règlement Soleil Élec à +25 j (brouillons futurs exclus) ;
- facture fournisseur à régler FAC-F-2026-052 (14 750 000 GNF, non lettrée) ;
- `demo_today()` : date d'exécution dans la fenêtre octobre-novembre 2026, sinon
  date de référence documentée — échéances dans l'exercice ouvert, relevés
  **déterministes** (deux exécutions : fichiers identiques).

**Résultat du scénario vérifié sur base réelle (PG 16.2, RLS active)** :
prévision 30 j NEUTRE = **CRITIQUE**, point bas **−6 947 387 GNF le 2026-12-03**,
première date critique 3 décembre ; flux ENGAGE +12,5 M le 23/11 et −195 M le
03/12 ; `docs/DEMO.md` étapes 9-11 (tension, seuils, instantanés).

**Validation locale** : pytest **778/778** (nouveau test détail + isolation),
ruff check + format, mypy strict, ESLint 0, tsc 0, Vitest 69/69, build Next OK.
Reste à la CI (facturation) : restauration synthétique, pip-audit/SBOM, E2E.
Suivi : `AUDIT_SUIVI_20261109.md` §30.

## 2026-11-13 — Fusion des PRs 70-73, diagnostic CI définitif (facturation du compte)

**Diagnostic CI clos avec preuve officielle** : re-exécution du run de la branche
repo-hygiene (run `43262026312`, attempt 2) → **8 jobs rejetés en ~3 s, 0 step
exécuté, aucun runner attribué, aucun log**. L'annotation du check-run GitHub :

> « The job was not started because recent account payments have failed or your
> spending limit needs to be increased. Please check the 'Billing & plans' section
> in your settings »

Ce n'est donc **pas un défaut de code** : `main` est dans le même état depuis le
11/11. Constat associé : la lecture de la protection de branche renvoie 403
(« Upgrade to GitHub Pro or make this repository public ») — le paiement GitHub Pro
échouant, **la protection de branche est actuellement désactivée** côté GitHub ; la
discipline feature → PR → merge continue d'être appliquée volontairement. Chaque PR
(#70-73) porte en commentaire le statut CI honnête + la preuve locale. Action
utilisateur : Settings → Billing & plans (régler le paiement ou relever la limite),
puis re-jouer la CI sur `main`.

**Fusion** : séquence **#72 (.gitattributes) → #71 (docs Windows) → #70
(`resolve_out_dir`) → #73 (Phase 3E)** par l'API GitHub (commits de merge). Deux
résolutions de conflit réalisées sur les branches avant fusion :

- #70 : `worklog.md` (entrées C2+C3 conservées) + `docs/DEMO.md` §5.3/§5.4 passés
  au présent (le repli `resolve_out_dir` est désormais fusionné) ;
- #73 : `worklog.md` (3E au-dessus de C2/C3) + `AUDIT_SUIVI_20261109.md`
  (numérotation §27 C3 puis §28 3E restaurée).

**Revalidation complète du composé** (pile locale réelle : PostgreSQL 17.11,
Redis, S3 d'essai, Mailpit) — l'arbre fusionné est **identique bit à bit à `main`**
(arbre `515f3b5b` vérifié des deux côtés) :

- **pytest 775/775** (698 sur `main` avant fusion + 40 moteur cashflow + 11
  intégration cashflow + 5 seed-outdir + ~21 isolations/ajouts 3E) en 5 min 08 ;
- ruff check + format verts (169 fichiers) ; mypy strict **169 fichiers** OK ;
- ESLint `--max-warnings=0` ; `tsc --noEmit` 0 erreur ; **Vitest 69/69** ;
- contrat OpenAPI : `openapi.json` **identique** (85 chemins, 140 schémas).

Reste à la CI (quotas restaurés) : restauration synthétique, pip-audit/SBOM, E2E
Playwright. Suivi : `AUDIT_SUIVI_20261109.md` §29.

## 2026-11-13 — Corrections 3E après première exécution réelle de la suite

Première exécution de la suite API complète sur une pile locale réelle
(PostgreSQL 17.11 décompressé sans root, Redis réel, S3 d'essai, Mailpit) — la CI
étant indisponible côté GitHub (runners refusés au niveau du compte, 0 step).
Quatre défauts trouvés, corrigés, couverts :

- `PUT /cashflow/settings` et `POST /cashflow/snapshots` ne commitaient pas
  (flush annulé à la fermeture de session) → seuils ignorés, instantanés
  invisibles ; commit explicite après l'événement d'audit (patron invitations.py).
- Migration 0014 : FK simple `tenant_id → companies.id` manquante sur
  `cashflow_snapshot_lines` (la convention « composite + simple » de 0005) ;
  la garde alembic l'a détectée, corrigée dans la migration.
- `AssumptionsOut` tronquait les hypothèses (5 champs rejetés par pydantic) :
  modèle complété, contrat + `schema.ts` régénérés (addition pure).
- Catégories d'historique polluées par des buckets 0 (defaultdict des deux sens) :
  un flux n'alimente plus que son sens ; deux attentes de test rectifiées (moyenne
  /3 sur les décaissements, comme le moteur le fait pour les deux flux).

**Preuves** : pytest **770/770** (suite intégrale, 5 min 06) ; ruff check+format
verts (183 fichiers) ; mypy strict 168 fichiers ; tsc 0 erreur ; ESLint 0 ;
vitest 69/69. Détail : `AUDIT_SUIVI_20261109.md` §28 bis.

## 2026-11-12 — Phase 3E : prévision de trésorerie 30/60/90 jours

**Livré**
- Moteur pur (`kora/cashflow/engine.py`) : OBSERVE + ENGAGE + ESTIME, 3 scénarios
  (coefficients documentés dans `assumptions.py`, sérialisés dans chaque snapshot),
  détection de tension (seuils critique/surveillance), agrégat beyond_horizon
  (aucun flux perdu), arithmétique 100 % entière.
- Service + API : 7 endpoints sous `/cashflow/*` (prévision, export PDF/XLSX audité,
  seuils, instantanés, prévision vs réalisé), migration **0014** (3 tables tenant,
  RLS ENABLE+FORCE — renumérotée depuis 0011 : 3A/3B/3C ont pris 0011-0013 sur
  `main` entre-temps), statuts/scénarios déclarés en `Literal` et hypothèses en
  modèle pydantic dédié (`AssumptionsOut`) pour un contrat OpenAPI précis.
- Frontend : page `tresorerie/previsions` mobile-first (horizon/scénario via URL),
  graphique hebdomadaire BigInt, détail journalier, hypothèses affichées,
  instantanés ; exports branchés sur la liste blanche `exports.ts`
  (`previsions-tresorerie`) et le proxy BFF existant ; i18n fr/en fusionnés dans
  `lib/i18n` ; navigation du dossier (« Prévision de trésorerie », `treasury:read`).
- Permissions : consultation `treasury:read` (visible pour les rôles de lecture,
  cohérent avec la section Trésorerie de la 3A), écritures (seuils, figeage)
  `treasury:manage` — adoptées selon le guide d'intégration §2-5 (le main réel
  expose des permissions plus fines que `entries:*`).
- Documentation : `docs/PLAN.md` (3E cochée), `docs/DEMO.md` (étape 9),
  `AUDIT_SUIVI_20261109.md` §28.

**Adaptations au `main` réel** (guide d'intégration §2) : registre des routeurs
(`cashflow` entre statements et exports), registre des modèles (`db/models.py`),
migration renumérotée, fusion i18n, fusion DAL (4 fonctions dans `dal.ts`),
lien de navigation, permissions treasury:read/manage, contrat OpenAPI + types TS
régénérés (addition pure : 5 chemins cashflow + schémas dédiés).

**Preuves locales (uv, Python 3.13.18 — 12/11/2026)**
- pytest moteur : **40/40** ; ruff check : All checks passed ; ruff format --check :
  183 fichiers OK ; **mypy strict : Success, 168 fichiers**.
- Frontend : `tsc --noEmit` strict **0 erreur** (après typegen) ; ESLint
  `--max-warnings=0` **0 problème** ; **vitest 69/69** (dont 7 cashflow + 2 exports
  prévisions) ; contrat OpenAPI régénéré et `schema.ts` resynchronisés.
- Corrections apportées lors de l'adaptation : signature `formatMoney` du main
  (`number | bigint`), variants Badge du composant `ui/badge` (`statusVariant`),
  `noUncheckedIndexedAccess` (reduce typé, accès gardés), props `ExportLinks`
  remplacées par `previsionsExportHref` + liste blanche, import `getCompany`
  manquant, accès `company.company.currency`.

**Reste**
- Tests d'intégration `tests/test_cashflow.py` (base réelle requise) et E2E : à
  exécuter sur la pile Docker / CI à la revue du PR (quotas Actions — voir
  REVUE_INITIALE_20261112.md).
- Écrans de figeage d'instantané et de réglage des seuils (l'API est prête,
  `POST /cashflow/snapshots` et `PUT /cashflow/settings`) : PR de suivi.
- Enrichissement `seed_demo` (chèque post-daté +10 j, brouillon fournisseur +25 j)
  : PR de suivi après vérification déterministe sur base réelle.

## 2026-11-12 — C2 : guide de démarrage Windows (Git Bash) dans docs/DEMO.md

**Livré**
- `docs/DEMO.md` §5 « Démarrage Windows (Git Bash) » : correspondances Ubuntu ↔
  Windows (`MSYS_NO_PATHCONV=1`, `docker compose exec -T`, conteneur durci),
  installation GNU Make (winget), démarrage complet sans Make, diagnostic des
  cinq pannes déjà rencontrées (résolues), vérification des 3 rôles, isolation
  de la démonstration prospects.
- Commandes **exécutées et validées** en session du 12/11/2026 (Windows 11 +
  Git Bash + Docker Desktop/WSL 2) — voir AUDIT_SUIVI_20261109.md.

**Reste**
- ~~Correctif `resolve_out_dir`~~ : fait — la note du §5.3 est passée au présent
  lors de la fusion conjointe des PR demo-docs et seed-outdir (repli désormais
  automatique, §4).

## 2026-11-12 — C3 : seed_demo tolérant aux conteneurs durcis (resolve_out_dir)

**Livré**
- `kora.scripts.seed_demo` : `resolve_out_dir()` — sonde d'écriture, repli
  automatique `/tmp/kora-demo` + consigne `docker compose cp` affichée sur
  stdout si le répertoire demandé est refusé (conteneur durci : `/app` en
  lecture seule), `OSError` honnête si même le repli échoue (aucune perte
  silencieuse). Appelé dès `main()` : fail fast avant tout travail.
- `tests/test_seed_demo_out_dir.py` : 5 tests unitaires (sans base ; 2 skipif
  sur Windows — chmod de répertoire sans effet —, voie heureuse couverte partout).
- `docs/DEMO.md` §4 : comportement automatique documenté (fin du contournement
  manuel `--out /tmp/demo`) ; `AUDIT_SUIVI_20261109.md` §27.

**Preuve (locale)**
- Fonction exécutée sur les 3 cas (répertoire OK ; chmod 0o555 → repli + consigne ;
  repli chmod 0o555 → OSError) : 3/3 verts en session du 12/11/2026.
- `python -m pytest tests/test_seed_demo_out_dir.py -q` : 5 passed
  (uv, exécution du jour — voir PR).

**Reste**
- ~~Note §5.3 du guide Windows~~ : fait — mise au présent lors de la fusion
  conjointe des PR demo-docs et seed-outdir (voir `docs/DEMO.md` §5.3/§5.4).

## 2026-10-23 — Phase 1 (socle)

Commits : `dac9685` (1a), `070ad3d` (1b), `796c2b6` (1c), `35262c0` (1d-1e), puis 1f (frontend).

**Livré**
- 1a — Identité et tenancy (users, firms, companies = tenants, memberships, affectations),
  contexte tenant RLS réappliqué à chaque transaction, journal d'audit chaîné SHA-256
  (par dossier + plateforme), ajout seul (trigger + REVOKE), vérificateur.
- 1b — Auth : argon2id, JWT d'accès 15 min (token_version), refresh tokens rotatifs avec
  révocation de famille (tolérance 20 s), verrouillage après 5 échecs (423), limitation
  de débit Redis par IP (429 ; 503 si Redis indisponible), format d'erreur commun.
- 1c — 2FA TOTP : enrôlement en deux temps, secret chiffré (Fernet), anti-rejeu,
  10 codes de secours, désactivation/régénération avec mot de passe + code.
- 1d — RBAC 7 rôles (matrice unique → `docs/PERMISSIONS.md` généré et vérifié),
  dossiers, membres (garde du dernier dirigeant), cabinets/affectations (API),
  exercices (sans chevauchement, ≤ 24 mois).
- 1e — Plan SYSCOHADA révisé préchargé (520 comptes, classes 1-8), sous-comptes,
  masquage ; taux de taxes en points de base, versionnés par date, « à vérifier DGI ».
- 1f — Frontend BFF : connexion/inscription/2FA, dossiers, tableau de bord de mise en
  route, fiche entreprise, exercices, plan comptable (recherche, pagination), taxes,
  utilisateurs, journal d'audit (vérification d'intégrité), sécurité du compte ;
  i18n fr/en ; PWA (manifeste, icônes, service worker, page hors connexion) ; CSP et
  en-têtes de sécurité.

**Vérifié**
- `make check` → code 0 : ruff, mypy strict, **182 tests pytest**, ESLint, tsc,
  26 tests Vitest, contrat d'API à jour.
- `make e2e` → **24/24** Playwright (desktop + mobile) : parcours complet dossier,
  droits du comptable, 2FA de bout en bout, redirections, 404 cross-tenant, cookies
  httpOnly, renouvellement de session, langue, PWA, aucune erreur console.
- Critères d'acceptation de la phase 1 :
  - isolation testée sur 100 % des routes `/companies/{id}/…` (test générique, 404) +
    RLS exigée sur toute table à `tenant_id` + tests IDOR ;
  - altération / suppression / troncature du journal d'audit détectées ;
  - verrouillage au 5ᵉ échec (mot de passe ou code 2FA) ;
  - matrice rôle × permission testée de bout en bout pour les 5 rôles de dossier.
- Historique git scanné par gitleaks : aucune fuite.

**Problèmes trouvés et corrigés en cours de route**
- CSP à nonce incompatible avec la coquille statique de Cache Components (JS bloqué) →
  CSP sans nonce, décision documentée.
- uvicorn `--proxy-headers --forwarded-allow-ips "*"` rendait l'IP client falsifiable →
  retiré.
- Requêtes parallèles avec le même refresh token → fenêtre de tolérance.
- FastAPI 0.162 imbrique les routeurs (`_IncludedRouter`) → registre public `ROUTERS`
  pour que les tests d'isolation ne soient jamais vides (test sentinelle).
- Connexion sur réseau lent : le champ « suivant » arrivait en streaming après le
  formulaire, qui pouvait être envoyé sans lui → formulaire rendu en un seul bloc.
- Revue visuelle : sur téléphone, le menu du dossier occupait tout le premier écran →
  barre horizontale défilante sous `md`.
- E2E : 3 exécutions consécutives à 24/24 après correction de courses dans les tests
  (navigation avant la fin d'une Server Action).

**Reste à faire — non livré en phase 1 (à traiter avant une mise en production)**
- **Emails** : vérification de l'adresse, *mot de passe oublié*, invitation d'une
  personne sans compte. Sans « mot de passe oublié », un utilisateur qui perd son mot
  de passe ne peut pas récupérer son compte. Nécessite un fournisseur d'email.
- **Écrans cabinet** : l'API cabinets/affectations existe, pas encore d'écran (phase 8).
- **Messages d'erreur de l'API en français uniquement** : un utilisateur en anglais voit
  les erreurs métier en français (traduire par `code` côté web ou localiser l'API).
- **Vérification quotidienne de la chaîne d'audit + ancrage externe des têtes** :
  vérification disponible à la demande (API + écran), pas encore planifiée.
- La CI n'a toujours pas tourné sur GitHub (pas de remote).
- Durée des tests API (~2 min 30) : surtout argon2 et la création de 520 comptes par
  dossier ; à optimiser si elle devient gênante.

**À valider par un expert-comptable guinéen** : plan SYSCOHADA préchargé (`apps/api/src/
kora/accounting/data/syscohada_revise_2017.csv`), formes juridiques, durée maximale
d'un exercice (24 mois), taux de TVA par défaut (18 %, comptes 4431/4452).

**Prochaine étape proposée** : sous-livrable 1g « emails » (mot de passe oublié,
vérification d'adresse, invitations), puis phase 2.

## 2026-10-23 — Audit initial + phase 0 (fondations du dépôt)

**Audit.** Aucun code Kora Finance préexistant : projet démarré de zéro.
Kora est un projet indépendant, sans lien avec les autres dépôts présents sur la machine.

**Plan** par phases validé par l'utilisateur (`docs/PLAN.md`).

**Décision utilisateur** : Next.js 16 au lieu de 14 (Next 14 sans correctif de sécurité
depuis le 2025-12-11).

**Livré (phase 0)**
- Monorepo `apps/api` (FastAPI, SQLAlchemy 2.1 sync, Alembic, Pydantic 2.14, Dramatiq)
  et `apps/web` (Next 16.4.2, React 19.3, Tailwind 4.3, shadcn/ui radix-nova, TS strict).
- `docker-compose.yml` : postgres, redis, migrate (one-shot), api, worker, web ;
  profils `tools` et `e2e`. Ports sur 127.0.0.1 uniquement. Images non root.
- Rôles PostgreSQL `kora_owner` (migrations) / `kora_app` (NOBYPASSRLS, sans DDL),
  bases `kora` et `kora_test` (`infra/postgres/init-roles.sh`).
- Sondes `/health/live` et `/health/ready` (base + Redis, 503 si dépendance KO) ;
  page d'accueil qui affiche le statut réel de l'API ; tâche worker `ping`.
- Contrat OpenAPI committé + types TS générés, vérifiés par `make contract`.
- Garde-fous AST : `create_all()` et SQL interpolé interdits.
- CI GitHub Actions (`.github/workflows/ci.yml`) : gitleaks, API, web, contrat, E2E,
  job agrégateur « Résultat ». Actions épinglées par SHA.
- `CLAUDE.md`, `docs/CAHIER_DES_CHARGES.md`, `docs/PLAN.md`, `README.md`.

**Vérifié**
- `make check` → code 0 : ruff OK, mypy strict OK, 22 tests pytest (couverture 96 %),
  ESLint OK, `tsc` OK, 7 tests Vitest, contrat à jour.
- `make up` → les 6 services sains ; web → API → PostgreSQL + Redis vérifié ; une tâche
  envoyée depuis l'API est traitée par le worker (log `ping reçu`).
- `make e2e` → 2/2 Playwright (Chromium desktop + Pixel 5).
- Dans une copie jetable avec commit : test cassé → `make api-test` échoue ; API modifiée
  sans régénération → `make contract` échoue ; secret committé → gitleaks échoue.
- `actionlint` sur le workflow : aucune erreur.

**Non vérifié / reste à faire par l'utilisateur**
- La CI n'a jamais tourné sur GitHub : le dépôt n'a ni commit ni remote. Après le
  premier push, activer la protection de branche sur `main` en exigeant le statut
  « CI / Résultat » (c'est ce qui bloque réellement une PR).

**Incidents rencontrés (pour mémoire)**
- `@types/node@20` (choisi par create-next-app) incompatible avec Vitest 5 → `@types/node@24`.
- Starlette déprécie `httpx` pour son TestClient → `httpx2` (pydantic/httpx2).
- shadcn 4.22 utilise le paquet `cn` (publié par shadcn) au lieu de clsx + tailwind-merge.
- `UID` est en lecture seule dans bash → variables `KORA_UID` / `KORA_GID`.
- `make` installé sur la machine via apt (absent auparavant).

**Prochaine étape** : phase 1 (socle). Commencer par le modèle tenants/memberships/RBAC
et la RLS, puis l'auth, puis l'audit chaîné.

## 2026-10-24 — Phase 1g : emails (mot de passe oublié, vérification, invitations)

**Décision** : sans préférence de l'utilisateur sur le fournisseur, envoi **SMTP générique**
(Brevo, Mailgun, SES, Postmark… par configuration) ; Mailpit v1.31.3 en local et en E2E.

**Livré**
- Migration 0004 : `email_tokens` (jetons à usage unique, empreinte SHA-256) et
  `invitations` (une seule en attente par adresse et par dossier).
- Worker : `request_password_reset`, `send_email_verification`, `notify_password_changed`,
  `send_invitation`, puis `deliver_email` (8 réessais espacés de 10 s à 30 min).
- API : `POST /auth/password/forgot` (202 toujours), `/auth/password/reset`,
  `/auth/email/verify`, `/auth/email/verification` (renvoi) ; `UserOut.email_verified` ;
  `POST /companies/{id}/members` renvoie `member` ou `invited` ;
  `GET/POST resend/DELETE /companies/{id}/invitations…` ; `/invitations/preview|accept|join`.
- Notification par email après tout changement ou réinitialisation de mot de passe.
- Garde-fous : quotas Redis (3 emails de compte/h, 20 invitations/dossier/24 h), invitant
  à l'adresse vérifiée, échappement HTML et anti-injection d'en-têtes, configuration
  refusée en production si SMTP non chiffré ou URL non https, boîte mémoire réservée aux tests.
- Web : pages `/mot-de-passe-oublie`, `/reinitialisation-mot-de-passe`,
  `/verification-email`, `/invitation` ; bandeau « confirmez votre adresse » avec renvoi ;
  invitations en attente (renvoyer, annuler) sur la page Utilisateurs ; FR/EN.

**Vérifié**
- `make check` : ruff, mypy strict, **219 tests pytest** (dont SMTP réel contre Mailpit),
  ESLint, tsc, 28 tests Vitest, contrat à jour ; `make web-build` OK.
- `make e2e` : **32/32, trois fois de suite** (desktop + Pixel 5), dont 4 nouveaux
  parcours qui lisent les vrais emails dans Mailpit.
- Les nouvelles routes tenant sont couvertes automatiquement par les tests d'isolation
  (404 cross-tenant, 401 sans session) + tests IDOR dédiés aux invitations.
- Revue visuelle mobile/desktop des nouveaux écrans.

**Reste à faire**
- Choisir le fournisseur SMTP de production et authentifier le domaine d'envoi
  (SPF, DKIM, DMARC) : à faire par l'utilisateur.
- Invitations côté cabinet (phase 8) ; changement d'adresse email (non prévu à ce stade).
- Tableau des membres : sur mobile, la colonne Actions impose un défilement horizontal
  (antérieur à 1g).
- Toujours en suspens depuis la phase 1 : messages d'erreur API traduits, vérification
  planifiée de la chaîne d'audit + ancrage externe, CI jamais exécutée sur GitHub.

## 2026-10-24 — Mise en ligne GitHub et CI

- Dépôt privé https://github.com/skaba89/kora-finance créé, `main` poussée.
- Premier run CI : échec du job « Contrat » — sur machine vierge, le journal du build
  Docker se mêlait au contrat exporté. Corrigé (`scripts/check-contract.sh` : image
  construite d'abord, export validé). Run suivant : **6/6 jobs verts**.
- Protection de branche : **non active** (GitHub Pro requis pour un dépôt privé).
  Livraisons désormais par branche + pull request, fusion après CI verte.

## 2026-10-24 — Phase 2a : journaux et saisie en partie double

**Livré**
- Migration 0005 : `journals`, `journal_entries`, `journal_lines`, `journal_sequences`
  (RLS FORCE), clés étrangères composites `(tenant_id, id)`, déclencheurs : création en
  brouillon uniquement, validation refusée si déséquilibrée (< 2 lignes, ∑D ≠ ∑C, total
  nul), écriture validée et ses lignes ni modifiables ni supprimables (tout rôle).
  Journaux par défaut ajoutés aux dossiers existants.
- Service : brouillons (création idempotente par identifiant client), validation
  (équilibre, exercice ouvert, comptes actifs et non regroupés, à-nouveaux au 1er jour),
  numéro sans trou par journal et exercice, contre-passation liée ; audit `entry.posted`,
  `entry.reversed`, `journal.*`.
- Permissions `journals:manage`, `entries:read|write|post` (docs/PERMISSIONS.md régénéré).
- API : `/journals`, `/entries` (filtres, pagination, totaux de page en une requête),
  `/entries/{id}/post|reversal` ; montants en chaînes (`Money`).
- Web : liste filtrée, saisie (lignes dynamiques, recherche de compte, écart en BigInt),
  détail, validation, suppression de brouillon, contre-passation, page Journaux.

**Vérifié**
- `make check` : **289 tests pytest** dont 40 séquences Hypothesis (aucun déséquilibre,
  numérotation continue), 20 validations simultanées (numéros 1..20 sans doublon),
  déclencheurs testés avec le rôle applicatif **et** le propriétaire ; 35 tests Vitest.
- `make e2e` : **36/36, trois fois de suite** ; revue visuelle mobile/desktop.
- Bug trouvé par les E2E : `crypto.randomUUID` absent hors HTTPS → `lib/uuid.ts`.

**Reste à faire (phase 2)** : 2b balance et grand livre, 2c lettrage, 2d clôture et
à-nouveaux, 2e états financiers, 2f exports, 2g pièces jointes et hors-ligne.

## 2026-10-24 — Phase 2b : balance générale et grand livre

**Livré**
- `accounting/reports.py` : balance à six colonnes (ouverture, mouvements, clôture) en
  une requête agrégée ; grand livre d'un compte avec solde progressif (fonction de
  fenêtre, NUMERIC) exact sur chaque page. Écritures validées uniquement ; à-nouveaux
  toujours dans l'ouverture.
- API `GET /trial-balance` (filtres classe, préfixe, comptes sans mouvement ; indicateur
  `balanced`, null si filtré) et `GET /ledger` ; soldes signés en chaîne.
- Web : pages Balance (sous-totaux par classe en BigInt, lien vers le grand livre) et
  Grand livre (pagination) ; présentation en fiches sur téléphone.

**Vérifié**
- Jeu de référence calculé à la main (à-nouveaux, vente avec TVA, achat, encaissement,
  brouillon exclu) ; concordance balance ↔ grand livre sur 25 écritures aléatoires ;
  pagination du solde progressif ; isolation (routes couvertes automatiquement).
- Revue visuelle : la balance à 6 colonnes débordait sur téléphone → fiches par compte.

**À valider par un expert-comptable** : présentation de la balance, traitement des
à-nouveaux dans l'ouverture.

## 2026-10-24 — Phase 2c : lettrage des comptes de tiers

**Livré**
- Migration 0006 : `letterings` + `lettering_lines` (RLS FORCE, clés composites) ;
  déclencheur de contrainte **différé** : ≥ 2 lignes validées du compte lettré, somme nulle.
- Service : lettrage manuel (contrôles explicites, code A, B, … AA par compte, numérotation
  sous verrou), délettrage, lettrage automatique par référence de pièce (casse et espaces
  ignorés) ; audit `lettering.created|deleted`. Permission `lettering:manage`.
- API : `GET /lettering/lines` (tous exercices, solde non lettré), `POST /letterings`,
  `POST /letterings/auto`, `DELETE /letterings/{id}`.
- Web : page Lettrage (cases à cocher, écart en BigInt, bouton actif à écart nul, groupes
  lettrés avec délettrage, pagination).

**Vérifié** : tests du service, de la base (lettrage déséquilibré ou sur un autre compte
refusé au commit), IDOR, matrice des permissions ; E2E desktop + mobile ; revue mobile.

## 2026-10-24 — Phase 2d : verrouillage, clôture, à-nouveaux, réouverture

**Livré**
- Migration 0007 : `fiscal_years.locked_until`, `journal_entries.origin` (MANUAL/CLOSING) ;
  déclencheur réécrit : création, modification et validation refusées dans un exercice
  clôturé ou une période verrouillée (tout rôle).
- `accounting/closing.py` : verrouillage (refusé s'il reste des brouillons ; reculer la date
  exige `fiscal_years:close`), contrôle préalable sans effet, clôture (aucun brouillon,
  exercice suivant ouvert, à-nouveaux classes 1–5 + résultat 131/139 dans le journal AN au
  1er jour), réouverture par contre-passation des à-nouveaux générés.
- Lettrage : les à-nouveaux générés sont exclus (le solde n'est pas compté deux fois) ; les
  factures et règlements restent lettrables d'un exercice à l'autre.
- API : `POST …/fiscal-years/{id}/lock|closing|reopening`, `GET …/closing-check`.
- Web : page Exercices (une carte par exercice : verrouillage, résultat, blocages, clôture,
  réouverture).

**Vérifié** : critère d'acceptation « les à-nouveaux reproduisent exactement le bilan de
clôture » testé compte par compte ; bénéfice (131) et perte (139) ; réouverture puis
nouvelle clôture après correction ; réouverture refusée si l'exercice suivant est clôturé ;
déclencheur testé en SQL direct ; matrice des permissions ; E2E desktop + mobile.

## 2026-10-24 — Phase 2e : bilan et compte de résultat

**Livré**
- Référentiels versionnés `SYSCOHADA_REVISE_2017_ETATS_V1` : postes AD…BZ, CA…DZ, TA…XI
  avec formules des totaux (`etats_syscohada_2017.csv`) ; affectation des comptes par
  préfixe le plus long et sens du solde, avec une note par choix incertain
  (`etats_affectations_2017.csv`). Validés au chargement (codes, formules, ordre).
- `accounting/statements.py` : calcul sur écritures validées à une date ; colonnes brut,
  amortissements et dépréciations, net à l'actif ; résultat de la période ajouté à CJ ;
  comptes non affectés listés. API `GET /financial-statements` avec comparatif N-1.
- Web : page États financiers (Bilan / Compte de résultat), postes vides masqués par
  défaut, fiches sur téléphone, avertissement « à valider par un expert-comptable ».

**Vérifié** : chaque compte du plan affecté au bon état ; XI se développe exactement en
produits − charges ; BZ et DZ couvrent chaque poste une fois ; jeu de référence calculé à
la main (y compris amortissement et découvert bancaire) ; comparatif N-1 après clôture ;
bilan équilibré sur 40 écritures aléatoires couvrant tout le plan.

**Reste** : TFT (2e-bis), exports PDF/Excel (2f), pièces jointes et hors-ligne (2g).

## 2026-10-24 — Phase 2f : exports PDF et Excel

**Livré**
- Dépendances (provenance vérifiée, versions de plus de deux semaines) : openpyxl 3.1.5 (MIT),
  reportlab 5.0.1 (BSD ; la 5.1.0 avait deux jours), stubs de typage ; police
  `fonts-dejavu-core` installée dans les images.
- `kora/exports` : document neutre (sections, colonnes, lignes de total) rendu en Excel
  (montants numériques, format #,##0, dates réelles) ou en PDF A4 (en-tête RCCM/NIF,
  mentions, « Page x / y »). Balance, grand livre (un compte ou tous, en deux requêtes),
  journal des écritures, états financiers (actif, passif, compte de résultat, N-1).
- API `GET /exports/{trial-balance|ledger|entries|financial-statements}?format=pdf|xlsx` ;
  chaque export tracé (`export.generated`) ; PDF refusé au-delà de 20 000 lignes.
- Web : route de téléchargement BFF (flux), boutons PDF / Excel sur Balance, Grand livre,
  Écritures, États financiers.

**Vérifié** : contenus Excel recoupés avec l'API (montants numériques), PDF valides,
nom de fichier sans accent ni balise (bogue trouvé : les lettres accentuées étaient
supprimées → normalisation NFKD), téléchargements réels en E2E ; PDF rendus en image et
relus (colonne « Réf. » élargie, zéros des lignes de détail masqués).

## 2026-10-25 — Phase 2g1 : pièces justificatives

**Livré**
- Stockage S3 local : Garage v2.4.1 (image officielle, publiée le 8 septembre), service
  `storage` + `storage-init` (`infra/garage/bootstrap.py`, API d'administration, idempotent).
  Buckets `kora` et `kora-test`. Secrets Garage et clé S3 générés par `make env`, qui
  complète désormais un `.env` existant sans toucher aux valeurs présentes.
- Dépendances : boto3 / botocore 1.43.111 (Amazon, Apache-2.0, publiés le 9 octobre ;
  versions quotidiennes → version exacte), stubs `types-boto3[s3]`.
- `kora/storage` : chiffrement AES-256-GCM par l'application (clé par objet, enveloppée par
  `KORA_ENCRYPTION_KEYS`, nom de l'objet authentifié). `kora/attachments` : type lu dans le
  contenu (PDF/JPEG/PNG/WebP), 10 Mo, 20 pièces par écriture, dédoublonnage SHA-256,
  intégrité vérifiée à chaque lecture, audit `attachment.added` / `attachment.removed`.
- Migration 0008 : table `attachments` (RLS), déclencheur : pièce jamais modifiée, non
  supprimable si l'écriture est validée. Suppression d'un brouillon = pièces purgées ;
  objet non supprimable sur le moment → tâche worker `delete_stored_object` (réessais).
- API : `POST/GET /entries/{id}/attachments`, `GET /attachments/{id}/content`,
  `DELETE /attachments/{id}` (lecture : `entries:read`, écriture : `entries:write`).
- Web : section « Pièces justificatives » sur la fiche d'écriture (brouillon et validée),
  photos réduites dans le navigateur avant l'envoi, consultation par route BFF.
- Production : `KORA_S3_ENDPOINT_URL` en https:// obligatoire (tests de configuration).

**Vérifié** : contre le vrai Garage — objet chiffré (aucun octet du PDF lisible), altération
et substitution d'objet détectées (409), purge après échec en base, retrait différé si le
stockage ne répond pas, conservation imposée par PostgreSQL (rôle applicatif et
propriétaire), lecteur sans droit d'écriture, isolation entre dossiers. E2E desktop +
mobile : PDF, photo de 1 Mo réduite en JPEG, réessai sans doublon, faux PDF refusé,
téléchargement, retrait, conservation après validation.

- `make storage-check` / `python -m kora.scripts.check_storage` : vérification d'un stockage
  (écriture, relecture, chiffrement, suppression de toutes les versions), alerte si http
  ou clé non restreinte. L'utilisateur crée un bucket Backblaze B2 pour la production.

**Reste** : configurer le bucket B2 de production (privé, sans Object Lock, « Keep only the
last version », clé limitée au bucket) et lancer la vérification ; quota de stockage par dossier (avec les abonnements, phase 8) ; aperçu des PDF
dans le navigateur selon sa politique CSP (le téléchargement fonctionne partout) ;
purge des objets orphelins si worker et stockage sont tous deux indisponibles (journalisé
en erreur) ; 2g2 saisie guidée, 2g3 brouillons hors connexion.

## 2026-10-25 — Phase 2g2 : saisie guidée

**Livré**
- `accounting/guided.py` : 7 opérations (vente encaissée, facture client, règlement client,
  dépense payée, facture fournisseur, règlement fournisseur, virement entre comptes) →
  écriture en partie double. Natures des recettes (5) et des dépenses (14) dans
  `data/saisie_guidee_v1.csv` (compte, TVA possible, note), référence `SAISIE_GUIDEE_V1`.
- Comptes proposés = comptes d'imputation actifs du dossier (un sous-compte 5521 remplace
  552) ; trésorerie 52/55/57, clients 411, fournisseurs 401 ; journal VT/AC ou BQ/MM/CA.
- TVA : montant TTC, taux TVA_NORMAL daté du dossier, comptes du taux (4431 / 4452),
  avertissement tant que le taux n'est pas vérifié auprès de la DGI.
- API `GET /guided-entries/options`, `POST /guided-entries/preview`, `POST /guided-entries`
  (brouillon, idempotent par identifiant client) ; permission `entries:write`.
- Web : page « Saisie guidée » (choix de l'opération en cartes, formulaire, aperçu de
  l'écriture, enregistrement en brouillon ou validation directe si `entries:post`).

**Vérifié** : chaque opération (lignes, journal, libellé), ventilation de la TVA, sous-comptes,
refus des choix incohérents (nature d'un autre sens, compte client utilisé comme fournisseur,
TVA sur une assurance, virement vers le même compte, journal désactivé, date hors exercice),
idempotence, droits ; propriété : toute opération, tout montant, tout taux → écriture
équilibrée. E2E desktop + mobile.

**Reste** : salaires et emprunts (non couverts : charges sociales et intérêts à paramétrer),
choix de 4432/4454 pour la TVA sur services, validation de toutes les correspondances par
un expert-comptable ; 2g3 brouillons hors connexion.

## 2026-10-25 — Déploiement sur VPS (préparation)

**Décisions de l'utilisateur** : VPS OVH dédié à Kora (le serveur de dev héberge
gestion-scolaire-pro, dont le Caddy tient les ports 80/443 : on n'y touche pas), pas
encore de domaine, emails plus tard.

**Livré**
- `KORA_EMAIL_BACKEND=disabled` : aucun envoi, avertissement journalisé (sujet seulement) ;
  page « mot de passe oublié » et bandeau d'adresse non confirmée le signalent.
- `deploy/vps/` : pile de production (Caddy 2.11.6 seul exposé, HSTS, corps limité à
  12 Mo), modèle `env.example` + `init-env.sh` (secrets générés, champs à remplir),
  `bootstrap-server.sh` (Docker officiel, ufw, unattended-upgrades, fail2ban, swap, SSH
  par clé), `deploy.sh` (main, build, vérification du stockage, migrations, démarrage),
  `backup.sh` / `restore.sh` / minuterie systemd quotidienne.
- `kora.scripts.backup` : envoi chiffré vérifié, liste, téléchargement, purge.
- `scripts/init-env.sh` accepte un modèle et une cible. Guide `docs/DEPLOIEMENT.md`.

**Vérifié** : 4 tests de sauvegarde (Garage) ; cycle réel sur la base de dev (dump de
16 Mo → chiffré → téléchargé identique → restauré deux fois dans une base séparée, mêmes
comptages, 6 déclencheurs et RLS forcée présents) ; pile de production lancée à blanc en
`KORA_ENV=production` derrière Caddy (HTTPS local) : services sains, en-têtes de sécurité,
API non joignable de l'extérieur, 6 parcours Playwright réussis, emails non envoyés
journalisés sans adresse ; Caddyfile validé par Caddy.

**Reste (côté utilisateur)** : commander le VPS, créer la clé B2 limitée au bucket,
suivre docs/DEPLOIEMENT.md. Ensuite : vrai domaine, fournisseur SMTP, bucket de
sauvegardes séparé avec Object Lock, supervision (alertes si la sauvegarde échoue).

## 2026-10-26 — Mise en production sur le VPS partagé, proxy commun

**Décisions de l'utilisateur** : finalement le même VPS que gestion-scolaire-pro
(51.75.248.4), à l'adresse `kora.51-75-248-4.sslip.io` ; puis séparation complète des deux
projets : les ports 80/443 passent à un proxy commun indépendant (`~/vps-proxy`, hors de
ce dépôt) au lieu du Caddy de gestion-scolaire-pro.

**En service** : pile `kora` (version 4ecdcb9) en mode proxy commun, stockage B2
`kora-bucket` avec une clé limitée au bucket (`kora-production`, sans droit sur les clés
ni les buckets), première sauvegarde chiffrée vérifiée, minuterie quotidienne installée.

**Livré** : `compose.proxy-externe.yml` rejoint le réseau externe `edge` (au lieu de
`kora-edge`, propre à l'ancien montage) ; `deploy.sh` le crée s'il manque ; section 3 bis
de docs/DEPLOIEMENT.md réécrite.

## 2026-10-26 — Phase 2g3a : saisie hors connexion (KF-17)

**Contexte** : travail externe fusionné entre-temps (audit de production PR #12 et
correctifs KF-01, KF-02, KF-04, KF-06, KF-10 : PR #13, #15 à #18), déployé en production
après sauvegarde (migration 0009, API et worker sans identifiant propriétaire).
L'utilisateur a choisi de faire 2g3 avant les P1 restants de l'audit.

**Livré**
- Page de dossier « Hors connexion » : préparer l'appareil (comptes d'imputation,
  journaux, options de saisie guidée, exercices ouverts ; valable 7 jours), suivre la file,
  synchroniser, corriger ou supprimer une saisie refusée.
- Page publique `/hors-connexion/saisie` (statique, mise en cache par le service worker) :
  saisie libre (éditeur existant) et guidée (formulaire existant, sans aperçu), rangées
  dans une file IndexedDB chiffrée (AES-256-GCM, clé non exportable, par utilisateur).
- Synchronisation automatique sur toute page connectée (chargement et retour du réseau),
  bandeau de suivi, verrou entre onglets ; brouillons créés une seule fois (identifiant de
  la saisie = clé d'idempotence déjà prévue par l'API). Aucune validation hors connexion.
- Déconnexion : avertissement s'il reste des saisies non synchronisées, puis effacement
  de tout ce que l'appareil conserve.
- Code commun extrait : `lib/payloads.ts` (corps d'écriture libre/guidée, revérifiés côté
  serveur), `components/guided/options.ts` (choix et libellés de la saisie guidée).

**Vérifié** : 16 nouveaux tests Vitest (corps, modèle de file, chiffrement) ; 4 scénarios
Playwright (ordinateur + mobile) avec coupure réelle du réseau : saisie libre et guidée
hors ligne, refus serveur (date hors exercice) puis correction, trois brouillons sans
doublon, validation en ligne (TVA calculée par le serveur) ; avertissement et effacement à
la déconnexion. Suite E2E complète : 60/60. API inchangée (idempotence et périodes déjà
couvertes par pytest).

**Reste** : 2g3b (photos de pièces hors connexion) ; P1 de l'audit (KF-03, 05, 07, 08,
09, 11, 12, 13).

## 2026-10-27 — 2h : tableau de bord et accueil

**Demande** : « je ne vois rien sur le frontend quand je me connecte ». Constat : aucune
erreur, mais un tableau de bord réduit à une liste de mise en route et une phrase
périmée (KF-18). Ordre validé par l'utilisateur : tableau de bord, puis phases 3 → 8.

**Livré**
- API `GET /companies/{id}/dashboard?on=` (`accounting/dashboard.py`, une requête
  agrégée) : trésorerie par compte (52, 53, 55, 57), chiffre d'affaires, produits,
  charges et résultat provisoire du mois et de l'exercice, clients et fournisseurs,
  évolution mensuelle, nombre de brouillons. Écritures validées uniquement.
- Page du dossier : raccourcis de saisie guidée, indicateurs, graphique mensuel
  (palette catégorielle validée, info-bulle souris et clavier, tableau des chiffres),
  trésorerie par compte, dernières écritures, mise en route seulement si incomplète.
  Phrase « … arrivent avec les prochaines étapes » supprimée (KF-18).
- Accueil : un seul dossier ⇒ arrivée directe sur son tableau de bord ; « Changer de
  dossier » ouvre la liste (`?liste=1`).

**Vérifié** : 4 tests pytest (dossier vide, indicateurs avec à-nouveaux, brouillon et
écriture postérieure exclus, date sans exercice, isolation) ; E2E tableau de bord
(ordinateur + mobile) ; rendu vérifié sur captures (ordinateur et téléphone).

## 2026-11-09 — Audit de suivi, déroutage de `main` (E2E) et revalidation locale

**Contexte** : audit de prolongement de l'audit initial (réf. `7a51c45`) demandé après
les phases 2g2, 2g3 et 2h. Premier constat : le run CI #44 (2026-10-27) est rouge sur
`main` depuis le merge de la PR #20 — `main` bloqué pour toute fusion.

**Constat et cause (E2E)** : échec déterministe de `hors-connexion.spec.ts` (profil
mobile, run #44 ; puis échec déterministe du premier itéral de correctif, run #45, les
deux profils). `LogoutButton` appelle `window.confirm` après une lecture IndexedDB : le
dialogue peut s'ouvrir après la résolution du clic. Deux `page.once("dialog")`
consécutifs recevaient alors le même dialogue — le second échouait « Cannot accept
dialog which is already handled! » et la déconnexion était annulée. Le motif retenu,
valable pour un confirm synchrone comme asynchrone :
`page.waitForEvent("dialog").then(dialog => dialog.accept()|dismiss())`, créé avant le
clic, achevé après — plus aucun `page.once` dans le fichier. Comportement produit
inchangé. → PR #21 (`fix/kora-e2e-dialog-deconnexion`).

**Revalidation locale (inédite : la suite API n'avait jamais tourné hors CI)** :
PostgreSQL 16 réel (rôles `kora_owner`/`kora_app`, extensions contrib), Redis réel,
Garage v2.4.1, Mailpit — migrations 0001→0009 puis **pytest 540/540 verts** (336 s),
Vitest 60/60, `tsc` strict et ESLint verts.

**Audit** : `AUDIT_SUIVI_20261109.md` — correctifs KF-01/02/04/06/10/17/18 vérifiés
fusionnés ; KF-03/05/07/08/09/11/12/13/15/16 toujours ouverts ; 14 constats nouveaux
(N-B1…N-I4) dont le réjeu idempotent sans comparaison de payload (P2) et les en-têtes
Caddy (P2) ; score de maturité pondéré **65/100** (plafonné par le périmètre produit :
phases 3-8 non commencées) et backlog mis à jour (§8).

**Reste** : fusionner la PR #21 ; ensuite, ordre recommandé : KF-08 (réauthentification
MFA), KF-03 (verrou d'exercice dans le trigger 0007), KF-05 (snapshot REPEATABLE READ
des rapports), KF-07 (verrou société), puis phase 3 (trésorerie/Mobile Money).

**KF-08 livré dans la foulée (même journée)** : réauthentification obligatoire pour
l'enrôlement de la 2FA (`/auth/mfa/setup` et `/enable` exigent le mot de passe ; les
quatre transitions du second facteur sont désormais sérialisées par verrou utilisateur,
comme la connexion). Web mis à jour (mot de passe demandé à l'activation et à la
confirmation, libellé fr/en explicite), contrat régénéré, 3 tests pytest nouveaux et
E2E 2FA complété — PR #23. Deux correctifs de tests ont suivi, poussés par la CI :
- le scénario de restauration synthétique envoie désormais le mot de passe aux deux
  appels d'enrôlement (422 depuis KF-08) — PR #24 ;
- le test de limitation de débit fige la fenêtre de comptage (frontière de minute :
  le compteur repartait à zéro entre deux requêtes) et purge Redis au départ — PR #24.
Suite API locale : 540/540 puis 542/542 avec les nouveaux cas. CI verte sur les deux
PRs avant fusion ; `main` vert après (#48 puis, à la clôture, run du merge #24).

## 2026-11-09 — KF-03 : verrou d'exercice contre la course clôture/validation

**Anomalie (audit de suivi, §4)** : le déclencheur `journal_entries_protect` (0005,
redéfini par 0007) relisait `fiscal_years` **sans verrou**, alors que `close()` verrouille
l'exercice (`closing._lock_year`) avant d'agréger les écritures validées pour générer les
à-nouveaux. Une validation engagée dans la fenêtre pouvait donc être commitée après le
calcul des à-nouveaux : l'exercice se fermait sans que ses lignes y figurent. Même course
pour `lock_period()` (période verrouillée).

**Preuve de la course** : `tests/test_closing_concurrency.py` — deux connexions réelles
(`kora_app`, RLS), barrières déterministes (`pg_blocking_pids`). Les deux tests « clôture
d'abord » et « verrouillage d'abord » étaient **rouges avant correctif** (la validation
concurrente ne bloquait pas), puis verts après.

**Correctif** (branche `feature/kora-kf03-verrou-exercice`) :
- migration `20261109_0010_verrou_exercice_cloture.py` : `CREATE OR REPLACE FUNCTION
  kora_ledger_protect_entry` recompile le déclencheur avec `SELECT … FOR UPDATE` sur
  `fiscal_years` (0007 inchangé ; downgrade vers la version 0007). La validation
  concurrente attend le commit de la clôture puis relit la version validée (READ
  COMMITTED) : CLOSED ou période verrouillée ⇒ refus, brouillon conservé ;
- `entries._fiscal_year_for(…, lock=True)` dans `_post` : même verrou côté application
  **avant** la numérotation — ordre de verrous uniforme « exercice puis séquence de
  journal » dans toutes les transactions (clôture, à-nouveaux, réouverture, validation),
  excluant tout interblocage avec `_next_number` ;
- un troisième test garantit l'interleaving inverse : une validation qui gagne la course
  figure dans les à-nouveaux (`ouv:521 = 5 050 000` vérifié via la balance).

**Vérifié** : suite API complète 545/545 (dont 3 nouveaux) sur l'environnement réel
(PostgreSQL 16, Redis, Garage, Mailpit) ; ruff, ruff format, mypy strict ; aucun changement
de contrat d'API (aucune route ni schéma modifié).

## 2026-11-09 — KF-05 : instantané REPEATABLE READ pour les rapports

**Anomalie (audit de suivi, §4)** : `account_ledger` (totaux puis lignes, `reports.py:192-199`
puis `:243-255`) et `full_ledger` (balance puis lignes, `:307` puis `:310-350`) lisaient
en READ COMMITTED : chaque requête voit son propre état de la base. Une écriture
validée entre deux requêtes produisait un rapport qui mélangeait deux instants —
soldes incohérents avec les lignes, voire `KeyError` quand un compte n'apparaissait que
dans les lignes (500 sur l'export de grand livre). Même risque pour les états
financiers N/N-1 et les quatre exports.

**Correctif** (branche `feature/kora-kf05-instantane-rapports`) :
- `db/snapshot.py` : `lecture_instantanee(tenant_id)` — transaction REPEATABLE READ
  dédiée sur une connexion neuve du pool ; l'option d'isolation est posée avant toute
  instruction (portée par le `BEGIN`), donc sans conflit avec le `set_config` du
  contexte tenant posé par le hook `after_begin`. Lecture seule, jamais commitée.
- `GET /ledger` (totaux+lignes), `GET /financial-statements` (N et N-1) et les quatre
  exports lisent leurs données sous un unique instantané ; le journal d'audit des
  exports et le commit restent sur la session de requête. `GET /trial-balance` tient
  en une requête : atomique, inchangé.

**Preuve** : `tests/test_reports_concurrency.py` — deux connexions réelles, barrières
déterministes (écoute `after_cursor_execute` sur la connexion du rapport ; validation
SQL directe intercalée, comme le test de clôture KF-03). Rouge avant correctif :
`KeyError(UUID('…'))` sur `full_ledger` ; totaux 5 000 000 vs lignes 7 000 000 sur
`account_ledger`. Vert après : 522 absent, totaux = lignes, solde exact.

**Vérifié** : suite API complète 547/547 (dont 2 nouveaux) sur l'environnement réel
(PostgreSQL 16.2, Redis 7.4.2, Garage v2.4.1, Mailpit v1.31.3) ; ruff, ruff format,
mypy strict. Aucun changement de contrat d'API. Score porté à 72,25/100.

**Reste** : KF-07 (verrou société), KF-09, KF-11, KF-12, KF-13, arbitrage
expert-comptable (KF-15/16), puis phase 3 (trésorerie/Mobile Money).

## 2026-11-09 — KF-07 : verrou de société contre les départs concurrents de dirigeants

**Anomalie (audit de suivi, §4)** : `_ensure_a_director_remains`
(`organization/service.py:268-283` au moment du constat) comptait les dirigeants
**sans verrou** sur la société (`session.get(Company, …)` simple, puis comptage des
`PME_DIRIGEANT`). Deux rétrogradations — ou deux retraits — simultanés de deux
dirigeants distincts comptaient chacun deux dirigeants : l'autre transaction n'était
pas encore commitée, donc invisible dans l'instantané READ COMMITTED de la première.
Les deux passes pouvaient aboutir : **dossier sans aucun dirigeant**, plus personne
autorisé à réinviter ou gérer les membres.

**Correctif** (branche `feature/kora-kf07-verrou-societe`) :
- `_ensure_a_director_remains` relit la société en `SELECT … FOR UPDATE` avant le
  comptage. La transaction concurrente attend le commit de la première, relit le
  comptage dans un instantané frais (READ COMMITTED : une requête = un instantané) et
  est refusée (`BusinessRuleError`) s'il ne reste que le membre qui part.
- Ordre de verrous « membership (via `_get_membership`) puis société » : uniforme dans
  les deux cas d'usage (`change_member_role`, `remove_member`), sans interblocage — le
  verrou de société est le dernier acquis, jamais détenu avant un autre verrou métier.
- Couvre aussi le retrait (`remove_member`) qui emprunte la même vérification.

**Preuve** : `tests/test_director_concurrency.py`, deux connexions réelles et barrière
déterministe (`pg_blocking_pids`), même motif que les tests KF-03 et KF-06.
**Rouge avant correctif** : la seconde rétrogradation ne bloquait pas et le dossier se
retrouvait avec 0 dirigeant. Vert après : la seconde démotion attend le verrou, est
refusée (`Le dossier doit conserver au moins un dirigeant.`) et le second dirigeant
est conservé. Un second test garantit le comportement séquentiel inchangé (retrait du
dernier dirigeant restant refusé après commit de la première démotion).

**Vérifié** : suite API complète **549/549** (dont 2 nouveaux) sur l'environnement réel
hors Docker (PostgreSQL 16.2, Redis 7.4.2, Garage v2.4.1, Mailpit v1.31.3) ; ruff,
ruff format, mypy strict. Aucun changement de contrat d'API (aucune route ni schéma
modifié).

**Déductions levées (§7)** : sécurité socle, seconde moitié de la course KF-03/KF-07
(−0,75) → socle 23. **Score : 73/100.** Reste prioritaire (§8) : KF-09 (bucket de
sauvegarde séparé), KF-11 (tags d'image + sauvegarde avant déploiement), KF-12
(supervision des sauvegardes), KF-13 (budgets et quotas), l'arbitrage
expert-comptable (KF-15/16) et la phase 3 (trésorerie/Mobile Money).

## 2026-11-09 — KF-09 : bucket et clé de sauvegarde séparés, purge sous clé d'administration

**Anomalie (audit de suivi, §4)** : les sauvegardes utilisaient `objects._client()` —
le même client S3, le même bucket et la même clé que les pièces justificatives
(`scripts/backup.py`, `storage/objects.py`, `deploy/vps/compose.yml` transmettant ces
identifiants à API et worker) ; `prune --keep-days 30` était même appelé
automatiquement chaque nuit par backup.sh. Le chiffrement protégeait la
confidentialité, pas la suppression : une application compromise (API ou worker)
pouvait détruire les pièces ET toutes leurs sauvegardes.

**Correctif** (branche `feature/kora-kf09-bucket-sauvegarde`) :

- `storage/backups_store.py` : client boto3 dédié, construit sur `BackupSettings`
  (`KORA_BACKUP_S3_*`, préfixe disjoint de la configuration runtime) — autre bucket,
  autre clé, et volontairement **aucune fonction de suppression**.
- `core/config.py` : classes séparées `BackupSettings` et `BackupAdminSettings`,
  lues uniquement par les outils de sauvegarde ; l'API et le worker ne reçoivent
  jamais ces variables.
- `scripts/backup.py` : upload/list/download passent par le stockage dédié (relecture
  SHA-256 inchangée) ; la purge `prune` exige désormais la clé d'administration
  **distincte** `KORA_BACKUP_ADMIN_S3_*` (jamais déployée sur le VPS) et garde le
  plancher des sept plus récentes ; sans cette clé elle est refusée, rien n'est
  supprimé.
- Compose (local et VPS) : service one-shot `backup` sous profil, seul destinataire
  de `KORA_BACKUP_S3_*` ; `backup.sh` et `restore.sh` passent par ce service.
- `backup.sh` : purge automatique supprimée — la rétention est administrée côté
  fournisseur (cycle de vie du bucket, Object Lock B2/S3 à dimensionner).
- `infra/garage/bootstrap.py` : bucket `kora-backups` et clé de sauvegarde dédiés, la
  clé de l'API n'y a jamais accès (étape sautée sans `S3_BACKUP_*`) ; `.env.example`
  et `deploy/vps/env.example` complétés ; `docs/DEPLOIEMENT.md` §5 réécrit (prérequis
  fournisseur : second bucket, clé sans droit de suppression, clé admin séquestrée
  hors serveur).

**Preuve** : `tests/test_backup.py` (7 tests contre le Garage réel, bucket de
sauvegarde distinct du bucket des pièces) et `tests/test_backup_isolation.py`
(6 tests de contrat : aucune composition ne transmet `KORA_BACKUP_*` aux services
applicatifs — api, worker, migrate, web, ni l'ancrage `x-api-env` ; le service
`backup` ne reçoit pas les identifiants des pièces ; `backup.sh` ne purge plus ;
modèles d'env complets ; préfixes de configuration disjoints). Le test d'acceptation
de l'audit est codé : avec les identifiants de l'application, la suppression d'une
sauvegarde (même clé d'objet) la laisse intacte ; sans clé d'administration, la purge
est refusée. Suite API exécutée intégralement sur l'environnement réel hors Docker
(PostgreSQL 16.15, Redis via fakeredis 2.34.1, Garage v2.4.1, Mailpit) :
**558/558** (dont 9 nouveaux), ruff, ruff format, mypy strict. Aucun changement de
contrat d'API (aucune route ni schéma modifié).

**Déductions levées (§7)** : sécurité socle, KF-09 (−1,5) → socle 24,5. **Score :
74,5/100.** Reste prioritaire (§8) : KF-11 (tags d'image + sauvegarde vérifiée avant
déploiement), KF-12 (supervision des sauvegardes), KF-13 (budgets et quotas),
l'arbitrage expert-comptable (KF-15/16) et la phase 3 (trésorerie/Mobile Money).

## 2026-11-09 — KF-11 : déploiement versionné, sauvegarde pré-migration imposée, rollback

**Anomalie (audit de suivi, §4 et §6)** : `deploy.sh` avançait `main`, reconstruisait
les images **sous le même tag mobile** `kora-api:prod` / `kora-web:prod` puis lançait
`compose up` et les migrations — sans copie git propre exigée, sans sauvegarde
pré-migration imposée, sans consignation de version, sans procédure de retour
arrière. Une migration refusée ou un healthcheck échoué laissait les conteneurs
précédents en place mais les tags locaux déjà écrasés : redémarrer (crash, reboot)
relançait la nouvelle image sans avoir validé la bascule, et revenir en arrière
dépendait des registres du moment.

**Correctif** (branche `feature/kora-kf11-deploiement-versionne`) :

- `deploy/vps/compose.yml` : images applicatives étiquetées par
  `${KORA_IMAGE_TAG:-prod}` (migrate, api, worker, backup, web).
- `deploy.sh` réécrit : pré-vols (`.env`, `main`, **copie git propre**, ff-only
  origin/main — commit déployé = commit CI-vert par protection de branche) ; release
  = SHA court 12 (`kora-api:<sha>`, `kora-web:<sha>`) ; `check_storage` sur la
  nouvelle version ; **sauvegarde pré-migration vérifiée imposée** (`backup.sh` sur
  l'image en cours ; première installation passée avec avertissement) ;
  `up -d --wait` ; **retour automatique** à la version précédente en cas d'échec ;
  consignation `releases.log` + `.release` / `.previous-release` ; rétention des cinq
  dernières releases.
- `rollback.sh` (nouveau) : retour à `.previous-release`, refus sans version connue,
  inspection des images avant relance.
- `backup.sh` / `restore.sh` : image épinglée sur `.release` (fallback `:prod`).
- `scripts/check-deploy-versioning.py` (nouveau, CI job API) : contrats mécaniques
  (tags paramétrés, `:prod` en dur interdit, étapes obligatoires, `bash -n`).
- `.gitignore` : `releases.log`, `.release`, `.previous-release`.
- `docs/DEPLOIEMENT.md` : §4 réécrit (release en cinq étapes, rollback, convention
  **expand/contract**), Dépannage complété.

**Vérifié**
- `python3 scripts/check-deploy-versioning.py` → code 0 (contrats + `bash -n` des
  quatre scripts).
- Suite API complète sur l'environnement réel hors Docker (PostgreSQL 16.4, Redis
  7.4.5, Garage v2.4.1 — bucket `kora-backups` créé —, Mailpit v1.33.1 aligné sur le
  Compose : variables `MP_SMTP_AUTH_*`) : **558/558**. Au passage, l'environnement de
  test local a été reconstruit après recyclage du sandbox (binaires PostgreSQL/Redis/
  Garage/Mailpit réinstallés, `scripts/api-test-env.sh` ajouté) ; l'échec initial de
  `test_envoi_smtp_reel` était un défaut d'environnement (Mailpit sans AUTH
  accepté), pas du code.
- Aucun changement de contrat d'API (aucun endpoint touché).

**Reste** : exercice complet sur staging réel (migration refusée, build indisponible,
healthcheck échoué → retour à la version connue) en attente d'accès hébergeur ;
déduction résiduelle −0,5 maintenue dans le suivi (§15). Prochaines priorités :
**KF-12** (supervision des sauvegardes), **KF-13** (budgets et quotas).

## 2026-11-10 — KF-12 : supervision des sauvegardes et de l'application

**Constat** (audit §4, P1) : la supervision se limitait aux healthchecks Compose et aux
logs. L'unité `kora-backup.service` était un oneshot sans `OnFailure=` : l'échec de la
sauvegarde quotidienne restait dans le journal sans prévenir — des jours sans sauvegarde
pouvaient s'accumuler en silence (panne du fournisseur S3, disque plein, image cassée).
Aucune sonde externe de l'application, aucun contrôle de fraîcheur de la dernière
sauvegarde (timer désactivé = sauvegardes qui s'arrêtent sans aucune erreur nulle part).

**Correctif** (branche `feature/kora-kf12-supervision-sauvegardes`) :

- `OnFailure=kora-alert@%n.service` sur `kora-backup.service` ;
- `kora-alert@.service` + `alert.sh` : trace horodatée locale
  (`backups/alertes/journal.log`) puis email d'exploitation via le conteneur `backup`
  (`python -m kora.scripts.notify`, nouveau script ; destinataire `KORA_ALERT_EMAIL`,
  nouveau réglage `alert_email`) ; anti-tempête 1 email / unité / 4 h ;
- contrôle de fraîcheur quotidien 03:45 UTC (`kora-freshness.timer` →
  `backup-status.sh` → nouvelle sous-commande `backup status --max-age-hours 26` :
  la plus récente sauvegarde du bucket dédié doit dater de moins de 26 h) ;
- sonde externe toutes les 5 minutes (`kora-probe.timer` → `probe.sh` →
  `https://<domaine>/health/ready`, deux échecs consécutifs → alerte, compteur remis à
  zéro au premier succès) ; `Caddyfile` : route étroite `handle /health/*` vers l'API —
  les sondes sont le seul chemin d'API exposé publiquement (statut ok|erreur, aucune
  donnée métier) ; le certificat TLS est couvert par la sonde ;
- `install-backup-timer.sh` : installe les sept unités d'un geste ;
- `scripts/check-supervision.py` (nouveau, CI) : contrats mécaniques (`OnFailure=`,
  timers, épinglage de release, `notify`, route Caddy, `KORA_ALERT_EMAIL` partout où
  requis, `bash -n`) ; `notify.py` honnête (ne prétend pas envoyer sans destinataire ou
  avec le backend désactivé ; HTML échappé) ;
- `deploy/vps/env.example` + `compose.yml` + `docker-compose.yml` :
  `KORA_ALERT_EMAIL` documenté et transmis au conteneur `backup`.

**Vérifié** : `python3 scripts/check-supervision.py` → code 0 ; suite API complète sur
l'environnement réel hors Docker (PostgreSQL 16.4, Redis 8.0.2, Garage v2.4.1 — bucket
`kora-backups` + clé dédiée —, Mailpit v1.33.1) : **567/567** dont 9 nouveaux (fraîcheur
: récent OK, trop ancienne refusée en fonction et en CLI, bucket vide refusé ;
notification : destinataire, échappement HTML, refus sans destinataire, refus honnête
backend désactivé, usage incomplet). Aucun changement de contrat d'API.

**Reste** : recevoir réellement un email d'alerte sur un VPS (arrêt de
`kora-backup.timer`, sonde rouge pendant une coupure) — accès hébergeur requis ; même
limite que KF-09 (Object Lock) et KF-11 (staging) ; déduction résiduelle −0,5.
Suivi : `AUDIT_SUIVI_20261109.md` §16. **Score : 77,5/100** (KF-12 : −2 → −0,5).
Prochaines priorités : **KF-13** (quota Redis des exports, `mem_limit`/`cpus`), KF-23
(contrôles taille/chemin des sauvegardes), KF-20 (SCA en CI), arbitrage expert-comptable
(KF-15/16), phase 3 (trésorerie/Mobile Money).

## 2026-11-10 — KF-13 : budgets de ressources et quotas d'exports

**Constat** (audit §4, P1) : exports synchrones sans rate limit ni quota (seule borne
`MAX_PDF_ROWS`), rendu PDF/Excel entièrement en mémoire ; aucun `mem_limit`/`cpus` sur
les conteneurs. Quelques requêtes automatisées suffisaient à saturer l'API ; un
conteneur fugueur pouvait affamer ses voisins ou l'hôte.

**Correctif** (branche `feature/kora-kf13-budgets-quotas`) :

- compteur Redis à fenêtre fixe généralisé : `kora/core/quota.py` (nouveau, fail-closed
  — panne Redis = exception, jamais de contournement silencieux), `email/quota.py`
  supprimé (invitations et récupération passent par le module commun, sans changement
  de comportement) ;
- exports : compteurs `export-user` (30/h) puis `export-company` (120/h), réglages
  `KORA_EXPORTS_PER_USER_PER_HOUR` / `KORA_EXPORTS_PER_COMPANY_PER_HOUR` ; dépassement
  → `429` + `Retry-After`, documenté dans le contrat des 4 endpoints exports ;
- les deux Compose : `deploy.resources.limits` (mémoire + CPU) sur chaque service de
  production (postgres 1g, redis 256m + `--maxmemory 200mb noeviction`, api/worker/
  backup/storage 512m, web 512m, migrate 256m, mailpit/storage-init/caddy bornés) ;
  outils de développement (profils tools/e2e) explicitement hors budget ;
  `KORA_EXPORTS_*` documentés dans `.env.example` et `deploy/vps/env.example` ;
- `scripts/check-compose-budgets.py` (nouveau, CI) : budgets attendus par service
  (changement = décision explicite au diff), maxmemory Redis, contrat quota.

**Vérifié** : suite API complète hors Docker : **573/573** dont 6 nouveaux
(`tests/test_exports_quota.py` : 429 + Retry-After, second membre bloqué par le quota
du dossier, dossiers comptés séparément, panne Redis échoue fermé, comptage par
fenêtre, panne Redis sur le module). `python3 scripts/check-compose-budgets.py` →
code 0. Contrat régénéré : `429` sur les 4 endpoints exports (openapi.json +
schema.ts, aucun autre changement). Aucune migration de base.

**Reste** : budgets à affiner avec la charge réelle de staging (déjà compté sous
KF-11) ; déduction résiduelle 0. Suivi : `AUDIT_SUIVI_20261109.md` §17.
**Score : 79/100** (KF-13 : −1,5 → 0). Prochaines priorités : KF-23 (contrôles
taille/chemin des sauvegardes), KF-20 (SCA/SBOM en CI), arbitrage expert-comptable
(KF-15/16), phase 3 (trésorerie/Mobile Money).

## 2026-11-10 — KF-23 : contrôles de taille et de chemin des sauvegardes

**Constat** (audit §4, P2) : sauvegarde chargée intégralement avant contrôle de
taille ; chemin de restauration sans contrôle ; aucun test de dépassement.

**Correctif** (branche `feature/kora-kf23-controles-sauvegarde`) :

- `backup.py` : `stat()` avant toute lecture (fichier régulier exigé, taille comparée
  au plafond AVANT chargement) ; plafond réglable `KORA_BACKUP_S3_MAX_BYTES`
  (défaut 400 Mo, aligné sur le conteneur « backup » de KF-13) ; clés imposées au
  préfixe `backups/` ; téléchargement atomique (`.partiel` + `os.replace`) ;
- `restore.sh` : clé validée par expression régulière, signature `PGDMP` vérifiée
  avant la confirmation destructrice, `trap` qui efface le dump en clair à la sortie ;
- nouveaux réglages : `backup_max_bytes` dans `BackupSettings`.

**Vérifié** : suite API complète : **578/578** dont 5 nouveaux (plafond sans lecture,
fifo refusé, clé hors préfixe refusée, répertoire refusé + atomicité, contrat
restore.sh). `bash -n` OK, garde-fous CI verts. Aucun changement de contrat d'API,
aucune migration.

**Reste** : streaming chiffré vers S3 si les dumps dépassent un jour le plafond
(documenté dans le module). Suivi : `AUDIT_SUIVI_20261109.md` §18.
**Score : 80/100** (KF-23 : −1 → 0). Prochaines priorités : KF-20 (SCA/SBOM en CI),
arbitrage expert-comptable (KF-15/16), phase 3 (trésorerie/Mobile Money).

## 2026-11-11 — KF-20 : SCA, SBOM et scan d'images dans la CI

**Constat** (audit §4, P2) : aucun audit de dépendances dans la CI (pip-audit, npm
audit, Dependabot, trivy absents). Par ailleurs le CLI `shadcn` (générateur de code,
jamais importé à l'exécution) traînait dans les dépendances de production et y
tirait 6 vulnérabilités (deepmerge, ts-morph, minimatch).

**Correctif** (branche `feature/kora-kf20-sca-sbom`) :

- `shadcn` déplacé en devDependencies → arbre de production propre (`npm audit
  --omit=dev` : 6 → 0) ;
- Makefile : `api-audit` (pip-audit sur l'environnement verrouillé `/opt/venv`),
  `web-audit` (production sans tolérance, dev sans haut ni critique), `sbom`
  (CycloneDX API + Web), cible agrégée `sca` ;
- CI : job `sca` bloquant (SBOM en artefacts 30 jours) ajouté au « Résultat » ;
- `.github/dependabot.yml` : pip, npm, github-actions, hebdomadaire lundi 04:00
  Europe/Paris ;
- `.github/workflows/security-scan.yml` : scan hebdomadaire trivy 0.65.0 des images
  runtime (HIGH/CRITICAL corrigées uniquement, rapports 90 jours, informationnel au
  départ — documenté).

**Vérifié** : pip-audit sur l'environnement verrouillé : 0 vulnérabilité connue ;
`npm audit --omit=dev --audit-level=low` : 0 (exit 0) ; `--audit-level=high` : exit 0
(2 low, 10 moderate restantes dans l'outillage dev, aucune version corrigée
publiée) ; la gate moderate échoue (exit 1) — le verrou bloque bien. SBOM : API 76
composants (CycloneDX 1.6), Web 670 (1.7). Suite web après le déplacement de shadcn :
ESLint 0 avertissement, tsc strict, Vitest 60/60, build Next OK. YAML validés ;
`make -n sca` conforme à la CI. Aucun changement Python, aucune migration, aucun
changement de contrat d'API.

**Reste** : 12 advisories dev sous verrou haut/critique + Dependabot ; trivy
informationnel jusqu'à stabilisation de la baseline. Suivi :
`AUDIT_SUIVI_20261109.md` §19. **Score : 81/100** (KF-20 : −1 → 0).
Prochaines priorités : arbitrage expert-comptable (KF-15/16), phase 3 (trésorerie /
Mobile Money), KF-14 (CSP).

## 2026-11-11 — KF-15 : arbitrage expert-comptable et TFT en méthode directe

**Constat** (audit §4, P1) : pas de TFT ni notes annexes ; la phase 2e-bis attendait
une validation de méthode avant implémentation.

**Arbitrage** (`docs/ARBITRAGE_COMPTABLE.md`) : TFT en méthode directe — flux mesurés
sur la classe 5, classés par contrepartie ligne à ligne ; ouverture portée par les
à-nouveaux ; contrôle indépendant avec le solde réel (coherent/unmapped). Notes
annexes : livraison progressive à partir de la phase 3. KF-16 : aucun taux en dur,
mentions factures en phase 4, conservation sans suppression.

**Correctif** (branche `feature/kora-kf15-tft-arbitrage`) : référentiels
`tft_syscohada_2017.csv` + `tft_affectations_2017.csv` (76 préfixes, toutes classes
hors 5) ; `accounting/cashflows.py` ; route `/cash-flow-statement` (N et N-1 sous
instantané) ; onglet TFT dans la page états-financiers (synthèse, badge de cohérence,
N-1, sections) ; i18n fr/en ; contrat régénéré.

**Vérifié** : suite API complète hors Docker : **591/591**, dont 10 nouveaux
(`tests/test_cashflows.py` : couverture du plan, expansion des totaux, classe 5
exclue, référence, multi-contreparties, cessions/subventions, à-nouveaux + comparatif,
troncature à date, invariant sur 40 écritures aléatoires, garde-fou). Ruff, mypy
strict, ESLint, tsc strict, Vitest 60/60, build Next OK. Aucune migration de base.

**Reste** : export PDF/Excel du TFT ; charges financières payées à confirmer en revue
finale. Suivi : `AUDIT_SUIVI_20261109.md` §20. **Score : 82/100** (TFT absent :
−1 → 0). Prochaines priorités : phase 3 (trésorerie/Mobile Money), revue expert
(KF-15/16), KF-14 (CSP).

## 2026-11-11 — N-B6 : plafonds de session PostgreSQL au runtime

**Constat** (audit §5, P3) : aucun statement_timeout/lock_timeout au runtime.

**Correctif** (branche `feature/kora-nb6-timeouts-session`) : réglages
`KORA_STATEMENT_TIMEOUT_MS` (défaut 60 000) / `KORA_LOCK_TIMEOUT_MS` (défaut 5 000),
0 = désactivé ; options psycopg transmises à chaque connexion du moteur runtime
(API et worker) ; migrations non concernées ; .env.example et env.example VPS
complétés.

**Vérifié** : 4 tests nouveaux, dont l'annulation réelle d'un `pg_sleep` sous
`statement_timeout=100` ; moteur de test détruit explicitement pour éviter une
ResourceWarning « unraisable » imputée au test suivant. 35/35 sur les fichiers
concernés ; ruff, mypy strict. Aucune migration, aucun changement de contrat.

**Reste** : rien. Suivi : `AUDIT_SUIVI_20261109.md` §21. **Score : 82,5/100**
(N-B6 : −0,5 → 0). Prochaines priorités : phase 3 (trésorerie/Mobile Money), revue
expert (KF-15/16), KF-14 (CSP).

## 2026-11-11 — Phase 3A : comptes financiers (banques, caisses, Mobile Money)

**Constat** (`docs/PLAN.md`, phase 3) : aucune notion de compte bancaire, de caisse ou
de portefeuille Mobile Money ; les opérations de trésorerie ne sont saisies qu'en
écritures comptables libres, sans suivi opérationnel ni contrôle de concurrence.

**Livré** (branche `feature/kora-3a-comptes-financiers`) :
- migration `0011` : `financial_accounts` (nom, type BANQUE/CAISSE/MOBILE_MONEY,
  opérateur Mobile Money normalisé ORANGE_MONEY_GN / MTN_MOMO_GN, numéro masqué,
  compte comptable lié 52x/57x) et `financial_movements` (dépôt, retrait, frais
  bancaires, virement interne) ; RLS sur les deux tables ; mouvements en ajout seul
  (déclencheur) ; contraintes de cohérence type ↔ sens ↔ liens portées par la base ;
- service `treasury/` : chaque mouvement crée **dans une même transaction** une
  écriture validée du journal de trésorerie (BQ/CA/MM selon le type de compte) et sa
  trace immuable ; le solde n'est jamais stocké — recalculé depuis le grand livre
  (une seule source de vérité, le TFT ne peut pas diverger) ; la contrepartie
  comptable est toujours fournie (capital, ventes, fournisseurs, charges…) ;
- virement interne : une écriture, deux mouvements liés (`opposite_movement_id`),
  verrous des deux comptes dans l'ordre de leurs identifiants (anti-interblocage) ;
- `entries.post_pending()` : validation sans commit pour la transaction atomique ;
- permissions `treasury:read` / `treasury:manage` (dirigeant, cabinet admin,
  comptables : gestion ; lecteur : lecture), `docs/PERMISSIONS.md` régénéré ;
- API `/treasury/accounts`, `/treasury/accounts/{id}/movements`,
  `/treasury/transfers` ; contrat + types TS régénérés ;
- page Trésorerie (liste des comptes avec soldes, historique par compte, formulaires
  compte/mouvement/virement), actions serveur, i18n fr/en, lien de navigation.

**Vérifié** (environnement réel hors Docker : PG 16.15, Redis 8.0.2, Garage 2.4.1,
Mailpit) : suite API **623/623** — dont 14 nouveaux (`tests/test_treasury.py` :
création et validations de compte, dépôt/retrait/frais avec écriture validée et
solde exact, virement lié, **immutabilité par déclencheur**, période verrouillée
refusée, isolation multi-tenant 404, lecteur 200 en lecture / 403 en écriture,
journal d'audit tracé, **deux dépôts concurrents sérialisés par le verrou de ligne
avec solde final exact**) ; matrice des permissions sondée pour les 2 permissions
nouvelles (7 rôles) ; ruff, mypy strict, contrat, ESLint, tsc, Vitest 60/60, build
Next OK. CI GitHub en attente : quota de minutes Actions épuisé (dépôt privé), PR
ouverte avec validation locale documentée.

**Reste** : sous-phases 3B (import de relevés), 3C (rapprochement), 3D (connecteurs
Mobile Money), 3E (prévisions) ; classes 52/57 portant les portefeuilles Mobile Money
à confirmer par la revue expert (KF-15/16). Suivi : `AUDIT_SUIVI_20261109.md` §22.
**Score : 83,5/100** (périmètre fonctionnel : phase 3 entamée, 3A livrée et testée :
+1). Prochaines priorités : 3B import de relevés, revue expert (KF-15/16), KF-14 (CSP).

## 2026-11-11 — Phase 3B : import de relevés bancaires (OFX/CSV)

**Contexte** : 3A en PR (#58) vérifiée localement (quota Actions toujours épuisé) ;
la priorité d'audit suivante est l'import de relevés. Branche
`feature/kora-3b-import-releves` (empilée sur la 3A).

**Livré** :
- migration `0012` (`bank_statements`, `bank_statement_lines`) : RLS + FORCE RLS,
  FKs composites tenant, empreinte SHA-256 du fichier **unique par couple
  (dossier, compte)** — le réimport du même relevé est refusé en base (première
  barrière contre le double comptage) ; lignes avec montant signé du point de vue
  du titulaire, empreinte métier (date, montant, libellé, référence) pour signaler
  les doublons entre relevés successifs, statut de rapprochement
  PENDING/MATCHED/IGNORED avec contrainte de cohérence (MATCHED ⇔ mouvement lié) ;
- parseur sur mesure sans dépendance nouvelle (`treasury/parsing.py`) : OFX 1.x
  SGML (balises souvent non fermées — BCRG, Ecobank), OFX 2.x XML, CSV à
  détection de colonnes (en-tête FR par mots-clés, sinon inférence par nature des
  données) ; montants « 2 500 000 » (espaces insécables), virgule décimale,
  colonnes débit/crédit séparées (débit = sortie), formats JJ/MM/AAAA, BOM UTF-8
  et cp1252 ; arrondi à l'unité (GNF sans sous-unité) ; format détecté au contenu
  jamais à l'extension ;
- service `treasury/statements.py` : import atomique (objet chiffré au stockage
  d'abord, base ensuite, purge à l'échec — même ordre que les pièces), verrou de
  compte sérialisant les imports concurrents, plafonds réglables
  (`KORA_STATEMENT_MAX_BYTES` = 5 Mo, `KORA_STATEMENT_MAX_LINES` = 5000) ;
  lignes ignorées/remises en attente (idempotent, MATCHED interdit hors 3C),
  suppression de relevé non rapproché avec purge de l'objet ; audit tracé à
  chaque opération (`treasury.statement.*`) ;
- API : `POST /treasury/accounts/{id}/statements` (corps brut, `filename` en
  requête, 413/409 documentés), `GET …/statements`, `GET
  /treasury/statements/{id}/lines` (doublons signalés), `POST …/lines/{id}/ignore`,
  `POST …/lines/{id}/restore`, `DELETE /treasury/statements/{id}` ; contrat +
  types TS régénérés ; permissions 3A réutilisées (aucune permission nouvelle) ;
- page Trésorerie : section « Relevés importés » (liste, import avec formulaire
  fichier dédié, consultation ligne à ligne, badges doublon et statut, tri
  écarter/remettre, suppression avec confirmation), i18n fr/en.

**Vérifié** (même environnement réel hors Docker) : **667/667** tests API — 44
nouveaux : 14 tests parseur (OFX SGML/XML, CSV en-tête FR, débit/crédit, inférence
sans en-tête, cp1252, décimales arrondies, formats refusés) + 12 tests API (import,
réimport refusé 409, même fichier sur deux comptes accepté, doublons symétriques,
ignorer/remettre idempotent, suppression, lecteur 200/403, isolation 404, 413,
plafond de lignes) + ajustements ; ruff, mypy strict, contrat, ESLint, tsc, Vitest
60/60, build Next OK, **E2E Playwright 31/31 chromium + 31/31 mobile** contre la
pile native (PG 16, Redis, Garage, Mailpit).

**Reste** : 3C rapprochement (match ligne ↔ mouvement avec confirmation humaine),
3D connecteurs, 3E prévisions ; suivi : `AUDIT_SUIVI_20261109.md` §23.

## 2026-11-12 — Fusion des PRs 55-59, `main` revalidé de bout en bout

**Diagnostic CI** : les 5 PRs (#55 React 19.3.1, #56 Playwright 1.65, #57 export TFT
(KF-15), #58 trésorerie 3A, #59 import relevés 3B) restaient rouges sans aucun défaut
de code : quota GitHub Actions épuisé (dépôt privé, spending limit 0 $) — les jobs
sont rejetés à la file en 2-3 s avec **0 étape exécutée** (sonde : re-run du job
gitleaks → même échec immédiat, aucun step).

**Fusion** : séquence **#57 → #55 → #56 → #58 → #59** par l'API GitHub (commits de
merge, aucun conflit ; #59 contient la 3A). Le #59 a été intégralement revalidé sur
sa branche avant fusion (667/674 pytest, contrat, web, E2E 62/62).

**Revalidation complète de `main` composé**, pile rootless native (PG 16.4, Redis
7.4.6, Mailpit 1.31.3 — AUTH activé pour le test SMTP réel —, Garage 2.4.1, buckets
kora/kora-test/kora-backups) :
- ruff (check + format), mypy strict : OK (156 fichiers) ;
- **674/674** tests pytest (dont test SMTP réel corrigé côté pile locale) ;
- contrat OpenAPI : `openapi.json` identique, types TS sans diff ;
- 4 checks transverses (runtime/migration, KF-11, KF-12, KF-13) : OK ;
- Web : ESLint 0 warning, tsc, **Vitest 60/60**, build Next OK ;
- E2E Playwright **62/62** (31 desktop + 31 mobile) avec React **19.3.1** et
  Playwright **1.65.0** appairés (chromium 1254) ;
- `npm audit` production : 0 vulnérabilité.

**Reste à la CI** (daemon Docker indisponible en local) : restauration synthétique
(restore-drill), pip-audit et SBOM — à rejouer dès que le quota Actions est
restauré (spending limit > 0 ou reset du 1er décembre). Suivi :
`AUDIT_SUIVI_20261109.md` §24.

## 2026-11-12 — Phase 3C : rapprochement bancaire assisté

- Migration `0013` : unicité (dossier, mouvement) — le double rapprochement est
  refusé par la base, y compris en concurrence réelle (test à deux threads :
  200 + 409).
- Moteur de propositions conservateur (même compte, montant égal, direction
  cohérente, ±180 j, jamais rapprochés ; score date/libellé ; 5 candidats) ;
  confirmation humaine obligatoire, réversible, auditée.
- API `/candidates` `/match` `/unmatch` `/reconciliation` + contrat + types TS ;
  page Trésorerie : vue d'ensemble, candidats, confirmer/retirer ; i18n fr/en.
- **698/698** pytest (12 dédiés + 12 isolation auto), contrat, 4 checks
  transverses, ESLint/tsc, Vitest 60/60, build, **E2E 64/64** (desktop + mobile,
  parcours complet de rapprochement). Fusionné via PR #67.
- Suivi : `AUDIT_SUIVI_20261109.md` §25 (score 84,5/100).

## 2026-11-12 — Jeu de données fictif pour les tests locaux (démonstration)

- `kora.scripts.seed_demo` : dossier fictif « Djouma Distribution SARL » (SARL
  guinéenne, GNF, exercice 2026), 3 utilisateurs (directeur/comptable/lecteur),
  sous-comptes tiers et trésorerie, 3 comptes financiers (banque, caisse,
  Orange Money), 74 écritures validées + 1 brouillon à valider, 36 mouvements,
  lettrage automatique de 10 factures. Tout passe par les services applicatifs.
- Génération de 3 relevés fictifs **depuis les mouvements réels** (CSV octobre,
  OFX novembre, CSV Orange Money) + 5 anomalies garanties sans candidat pour
  tester l'import 3B et le rapprochement 3C (dont une ligne à ignorer).
- `--reset` : purge via connexion propriétaire (déclencheurs d'immuabilité
  désactivés le temps de la cascade, tenant fixé, puis réactivés) — le conteneur
  `api` ne porte pas KORA_DATABASE_MIGRATION_URL par séparation des rôles.
- Guide `docs/DEMO.md` (prérequis, scénario complet, réinitialisation).
- Preuve locale : seed exécuté sur PG 16.4 réel, relevés lus par le parseur
  applicatif, importés par le service (déduplication vérifiée), **17 propositions
  de rapprochement** confirmées cohérentes, 5 anomalies sans candidat ; ruff,
  mypy strict, **698/698** pytest, contrat OpenAPI inchangé, gitleaks sans
  nouveau signalement. Suivi : `AUDIT_SUIVI_20261109.md` §26.

## 2026-11-13 — Phase 3D : import Mobile Money étiqueté (frais [FRAIS] + Excel)

- Point d'honnêteté : le document d'architecture (PR #80) décrivait la ligne
  `[FRAIS]` comme « livré » sans qu'aucune colonne frais ne soit reconnue —
  corrigé par implémentation réelle et testée (doc remise au niveau du code).
- Parseur : rôle d'en-tête `fee` (« frais », « commission », « fee ») prioritaire
  sur débit/crédit/montant ; commission non nulle → ligne distincte `[FRAIS] …`
  (montant toujours négatif, date/référence partagées, jamais de solde inventé) ;
  même cycle que toute ligne : `PENDING`, rapprochement humain, zéro écriture auto.
- Excel `.xlsx` : détection par contenu (ZIP + `xl/workbook.xml`), `.xlsm` refusé
  explicitement, lecture openpyxl `read_only`/`data_only` (formules jamais
  évaluées), lecture tabulaire partagée avec le CSV (`_lines_from_rows`).
- Migration 0015 : contrainte `format` élargie à `XLSX` ; descente purge
  explicitement les relevés Excel (RLS forcée levée le temps de la purge,
  rétablie dans la même transaction) ; aller-retour complet testé.
- API : `format: XLSX` dans la réponse ; OpenAPI régénéré (86 chemins/141
  schémas) + types TS. Front : accept `.xlsx`, i18n fr/en (commission → ligne
  distincte `[FRAIS]`).
- Aucun connecteur activé ni simulé : la CI opérateur reste suspendue à un
  contrat marchand (cf. `docs/PHASE_3D_MOMO.md` §2/§4).
- Validation : **794/794** pytest (16 nouveaux), ruff, mypy strict, ESLint 0,
  `tsc` 0, Vitest **69/69**. CI toujours bloquée (facturation GitHub).
- Suivi : `AUDIT_SUIVI_20261109.md` §31 ; doc `docs/PHASE_3D_MOMO.md` à jour.

## 2026-11-13 — Phase 4A : référentiel des tiers (clients et fournisseurs)

- Socle de la facturation : table `partners` par dossier — un tier est client et/ou
  fournisseur (au moins un sens exigé), jamais supprimé (désactivation seule, les
  factures et lettrages à venir restent rattachés à la fiche).
- Mentions obligatoires des factures portées dès la fiche (ARBITRAGE_COMPTABLE.md) :
  raison sociale (nom, unique par dossier sans tenir compte de la casse), NIU/NCC ou
  NIF, RCCM, adresse ; coordonnées des relances (email, téléphone, contact) pour 4D.
- Comptes de tiers par défaut (411x client, 401x fournisseur) : pré-remplissage
  validé par le service (classe + compte actif + appartenance au dossier), jamais une
  écriture automatique — le lettrage et les sous-comptes du dossier restent libres.
- Migration 0016 : contraintes en base (au moins un sens, champs non vides), index
  fonctionnel d'unicité du nom, RLS `tenant_isolation` forcée ; aller-retour complet
  et `alembic check` (parité modèle/migrations) testés.
- Permissions : `partners:read` (tous les rôles de dossier) et `partners:manage`
  (dirigeant, comptable, cabinet) ; docs/PERMISSIONS.md régénéré.
- API : GET (filtres q/kind/active + pagination), POST, GET/{id}, PATCH partiel
  (convention du dépôt) ; audit chaîné `partner.created`/`partner.updated` ;
  OpenAPI régénéré (**88 chemins / 144 schémas**, pur ajout) + types TS.
- Front : page « Tiers » fr/en (recherche, filtres client/fournisseur, affichage des
  désactivés, création, édition préremplie, désactivation/réactivation avec
  confirmation) ; entrée de navigation visible avec `partners:read`.
- Garde-fou testé : créer ou modifier un tier n'écrit **aucune** écriture
  (journal des écritures vérifié vide après créations).
- Validation : **825/825** pytest (19 nouveaux), ruff, mypy strict, ESLint 0,
  `tsc` 0, Vitest **69/69**. CI toujours bloquée (facturation GitHub) — à rejouer.
- Suivi : `AUDIT_SUIVI_20261109.md` §32.

## 2026-11-14 — Phase 4B : devis, factures et avoirs à numérotation sans trou

- Socle du cycle ventes (PR #83) : migration 0017 — `document_sequences` (dernier
  numéro par type de document et par exercice), `sales_documents` (en-tête unique
  devis/facture/avoir), `sales_document_lines` (quantités en millièmes, remise en
  points de base, taux de TVA daté figé à l'émission) ; RLS `tenant_isolation`
  forcée sur les trois tables.
- Numérotation sans trou : réplique du protocole des journaux comptables
  (`JournalSequence`) — upsert inoffensif, verrou FOR UPDATE, incrément dans la
  même transaction que l'émission. Un brouillon n'est jamais numéroté (modifiable
  et supprimable sans consommer de numéro) ; une annulation conserve le numéro
  (jamais de réutilisation) ; un échec après l'incrément est un ROLLBACK qui
  restaure le compteur — propriété prouvée par test.
- Critère du PLAN vérifié : **100 émissions concurrentes = 100 numéros consécutifs**
  (connexions PostgreSQL réelles, fils concurrents, ensemble exact 1..100 vérifié,
  compteur final = 100).
- Cycles de vie : devis numéroté à l'envoi (accepté/refusé garde son numéro,
  conversion en facture brouillon), facture émise irréversible (annulation par
  avoir de contrepassation → CANCELLED dans la même transaction, ou annulation
  directe), avoir partiel ou annulateur (unicité du lien de contrepassation,
  second refus propre 409 dès la création).
- Mentions légales des factures guinéennes figées à l'émission dans des
  instantanés JSONB (tier : nom/NIU/RCCM/adresse ; émetteur : dossier) ;
  avertissements non bloquants si mentions manquantes (règle dure avec le PDF
  en 4B-bis).
- Montants HT/TVA/TTC toujours recalculés par le service à partir des lignes
  (jamais saisis) ; taux datés re-résolus à la date du document ; arrondis
  comptables demi-point vers +∞, cas tabulés testés.
- Permissions `sales:read` (tous les rôles de dossier) et `sales:manage`
  (dirigeant, comptable, cabinet) ; matrice sondée via l'API,
  docs/PERMISSIONS.md régénéré.
- API `/companies/{id}/sales` : liste filtrable (type, statut), création,
  PATCH partiel du brouillon, émission, envoi, décision, conversion, annulation,
  suppression de brouillon ; audit chaîné (`sales_document.created/.updated/
  .issued/.sent/.decided/.cancelled/.deleted`) ; OpenAPI régénéré
  (**95 chemins / 154 schémas**, pur ajout) + types TypeScript.
- Front fr/en : page « Ventes » (filtres type/statut, création en 3 lignes avec
  taux ou exonération motivée, émission/envoi avec confirmation explicite que le
  numéro est définitif, décision, conversion, annulation, suppression) ;
  navigation visible avec `sales:read`.
- Garde-fou testé : aucun chemin du module ventes n'écrit en comptabilité
  (journal des écritures vérifié vide après le cycle complet) — l'intégration
  comptable reste la Phase 4E avec validation humaine.
- Validation : **878/878** pytest sur la pile réelle hors Docker (PostgreSQL 16.2
  + btree_gist compilé, fakeredis serveur, Moto S3, Mailpit v1.31.3 — procédure
  reconstruite après recyclage du bac à sable) = 825 existants + **23 nouveaux**
  (ventes) + 30 sondes d'isolation automatiques pour les 10 nouvelles routes ;
  ruff, mypy strict (179 fichiers), ESLint 0, `tsc` 0, Vitest **69/69** ;
  migrations aller-retour + `alembic check`. Dérive de format préexistante sur
  la migration 0016 corrigée au passage (ruff format, CI jamais passée).
- CI toujours bloquée (facturation GitHub) — à rejouer après régularisation.
- Suivi : `AUDIT_SUIVI_20261109.md` §33.

## 2026-11-15 — Phase 4B-bis : PDF conforme des ventes et règle dure des mentions

**Objet** — rendre le produit vendable : les documents de vente numérotés (4B)
deviennent des documents remis au client — PDF conforme avec les mentions légales
exigées (ARBITRAGE_COMPTABLE.md, KF-16 : raison sociale, NIU/NCC ou NIF, adresse,
montants HT / TVA / TTC, référence de l'exercice), et règle dure à l'émission.

**Livré** :
- `kora/sales/pdf.py` : rendu PDF consommant exclusivement les données figées à la
  numérotation (instantanés JSONB émetteur/tier, numéro, dates, lignes, taux datés) —
  jamais les fiches vivantes ; blocs émetteur/client, timbre des documents hors usage
  (« FACTURE ANNULÉE », « DEVIS REFUSÉ »), mentions d'origine (« Devis d'origine »,
  « Annule et remplace la facture »), tableau des lignes (millièmes et points de base
  convertis sans flottant, motif d'exonération), totaux décomposés par taux, notes,
  référence de l'exercice ; numéro d'affichage « FAC-2026-00042 » (l'entier sans trou
  reste stocké) ; polices et conventions partagées avec les exports comptables.
- Route `GET /api/v1/companies/{id}/sales/{doc}/pdf` : `sales:read`, brouillon refusé,
  quota d'exports KF-13 (compteurs partagés), audit `sales_document.exported` ; nom de
  fichier commercial (`facture-FAC-2026-00042-acme.pdf`) ; contrat régénéré
  (**96 chemins**, pur ajout), types TS à jour.
- Front fr/en : bouton PDF sur les documents numérotés via BFF
  `/dossiers/{id}/ventes/{doc}/pdf` (le navigateur n'appelle jamais l'API), avis sur
  la règle dure dans le formulaire de création.
- **Règle dure à l'émission** : facture et avoir refusent de naître sans NIU/NCC et
  adresse du client, NIF et adresse de l'émetteur (422 AVANT le compteur : aucun
  numéro consommé) ; le devis, document commercial, reste averti sans être bloqué.
- **Corrections d'hygiène héritées de main** : registre Alembic sans `kora.models.sales`
  (`alembic check` échouait depuis le merge 4B — tables 4B vues comme « à supprimer »)
  corrigé ; `uv.lock` désynchronisé de `pyproject.toml` réaligné (`make api-lock`) ;
  pypdf ajouté au groupe dev pour l'extraction du texte des PDF dans les tests.

**Validation** : pytest **891/891** sur la pile réelle hors Docker (PG 16.2 + btree_gist,
fakeredis, Moto S3 + buckets, Mailpit AUTH — pile reconstruite après recyclage) =
878 existants + **10 nouveaux** (PDF et règle dure) + 3 sondes d'isolation de la
nouvelle route ; ruff 0 ; mypy strict 0 (181 fichiers) ; ESLint 0 ; tsc 0 ;
Vitest **69/69** ; migrations aller-retour 0017 → base → 0017 + `alembic check` ;
aperçus visuels relus (facture complète, facture annulée, devis refusé, avoir
annulateur).

**Reste** : CI toujours bloquée (facturation GitHub) — à rejouer après régularisation ;
envoi du PDF par email/WhatsApp, règlements et lettrage (4C), balance âgée (4C/4D).
- Suivi : `AUDIT_SUIVI_20261109.md` §34.

## 2026-11-17 — Phase 4C : règlements clients, lettrage commercial et balance âgée

**Objet** — rendre le produit vendable : les factures numérotées (4B) deviennent
encaissables, avec le solde restant dû et la balance âgée — le suivi des créances
exigé par le cahier des charges (§51), cœur commercial du SaaS.

**Livré** :
- `kora/sales/payments.py` : règlement = encaissement d'un montant strictement
  positif affecté à une ou plusieurs factures émises du même tier (lettrage
  commercial). Le montant n'est jamais saisi : recalculé = somme des
  affectations. Solde restant dû = TTC − affectations − avoirs partiels émis,
  **calculé en lecture** (aucun statut dérivé stocké, aucune dérive possible).
  Contrôle du solde sous verrou FOR UPDATE des factures, ordre trié par
  identifiant (pas d'interblocage) : deux règlements concurrents ne peuvent pas
  excéder le TTC ensemble. Date d'encaissement dans un exercice ouvert, mode de
  paiement borné (Mobile Money en premier usage réel), règlement immuable
  (correction = suppression journalisée puis re-saisie).
- Interlock 4B/4C : une facture qui porte des règlements ne s'annule plus — ni
  sans avoir (`cancel`), ni par avoir annulateur (`issue` avec
  `reverses_document_id`) : les règlements se suppriment d'abord.
- Migration 0018 : `sales_payments` + `sales_payment_allocations` (RLS
  `tenant_isolation` forcée, FK composites, unicité (règlement, facture),
  CASCADE au règlement / RESTRICT à la facture ; suppression par CASCADE de la
  base — sans relation ORM, l'ordre de suppression appartient à PostgreSQL).
- Routes API : `GET/POST /payments`, `GET/DELETE /payments/{id}` (filtres tier,
  facture, dates), `GET /receivables/aging` (buckets à-échoir / 1-30 / 31-60 /
  61-90 / 90+ à une date arbitraire) ; `DocumentOut` enrichi additivement
  (`outstanding_ttc`, `payment_status` — None hors facture émise). Contrat
  régénéré : **99 chemins** (3 ajoutés, 0 supprimés), 161 schémas (7 ajoutés,
  0 supprimés) — diff strictement additif.
- Permissions `sales:read`/`sales:manage` réutilisées (aucune nouvelle entrée) ;
  audit `sales_payment.created` / `sales_payment.deleted` dans la chaîne SHA-256.
- Front fr/en : page Ventes avec colonne « Solde dû » (badge Non lettré /
  Partiel / Payé), formulaire d'encaissement (facture non soldée, montant, date,
  mode Mobile Money en tête, référence), liste des règlements avec factures
  lettrées et suppression confirmée, balance âgée en cinq buckets ; actions via
  BFF, 38 clés i18n, types TS régénérés.

**Validation** : pytest **921/921** sur la pile réelle hors Docker (PG 16.2 +
btree_gist, fakeredis, Moto S3 + buckets, Mailpit AUTH — pile reconstruite après
le 5e recyclage du sandbox) = 891 existants + **15 nouveaux** (règlements,
course concurrente, interlock, RLS, audit, balance âgée, zéro-écriture) + 15 de
marge de comptage des suites existantes ; course critique : **20 règlements
concurrents de 1 000 sur TTC 10 000 → exactement 10 succès + 10 refus 422,
somme lettrée 10 000, solde zéro** ; ruff 0 ; mypy strict 0 (183 fichiers) ;
ESLint 0 ; tsc 0 ; Vitest 69/69 ; migrations aller-retour 0018 → 0017 → 0018 +
`alembic check` propre ; contrat et types TS committés.

**Reste** : CI toujours bloquée (facturation GitHub — jobs tués à ~3 s) : à
rejouer après régularisation du compte ; PDF de bordereau de règlement (4C-bis
éventuel), envoi par email/WhatsApp, relances (4D), intégration comptable (4E).
- Suivi : `AUDIT_SUIVI_20261109.md` §35.

## 2026-11-17 — Phase 4D : relances de factures échues

**Objet** — compléter le cycle commercial : les factures échues non soldées
(4B/4C) deviennent relançables, avec un historique immuable et un email réel au
client — exigence du cahier des charges (relances), cœur du suivi de recouvrement.

**Livré** :
- `kora/sales/reminders.py` : une relance vise une facture ÉMISE, ÉCHUE
  (échéance strictement passée à la date du rappel ; sans échéance = jamais
  échue, convention balance âgée) et NON SOLDÉE (solde 4C : TTC − affectations −
  avoirs partiels émis). Le niveau (1re, 2e relance…) est compté sous verrou
  FOR UPDATE de la facture — jamais saisi. Doublon du jour intercepté par
  relecture sous verrou + unicité (dossier, facture, jour) en base : deux
  courses concurrentes se sérialisent, traduites en 409. Relance immuable :
  aucune suppression ni modification ; adresse destinataire figée à l'envoi.
- Migration 0019 `sales_reminders` : RLS `tenant_isolation` forcée, FK
  composites (facture, tier) RESTRICT, canal borné à EMAIL par CHECK (WhatsApp
  = évolution après contrat opérateur, même discipline que la 3D).
- Worker : `send_sales_reminder` compose l'email depuis l'état persisté (tenant
  lié explicitement — RLS ferme toute session sans tenant) puis le confie à
  `deliver_email` ; gabarit `invoice_reminder` fr/en (montant, retard, échéance,
  message personnalisé). La panne de la file n'annule pas la relance :
  `email_queued` porté par la réponse, renvoi journalisé
  (`sales_reminder.resent`) via `POST /reminders/{id}/resend`.
- Routes : `GET /receivables/overdue` (candidates à date arbitraire : solde dû,
  retard, historique, email du tier), `GET/POST /reminders` (filtres facture,
  tier, fenêtre de dates, pagination) ; `DocumentOut` enrichi additivement
  (`reminders_count`). Contrat régénéré : **102 chemins** (3 ajoutés, 0
  supprimés), 168 schémas (7 ajoutés, 0 supprimés) — diff strictement additif.
- Permissions `sales:read`/`sales:manage` réutilisées ; audit
  `sales_reminder.created` / `sales_reminder.resent` dans la chaîne SHA-256 ;
  zéro écriture comptable (garde-fou testé — 4E à venir).
- Front fr/en : page Ventes avec carte « Relances de factures échues »
  (candidates : retard, relances déjà envoyées, avertissement email manquant),
  formulaire de relance (facture échue, message personnalisé facultatif),
  historique immuable avec renvoi confirmé ; actions via BFF, 33 clés i18n,
  types TS régénérés.

**Validation** : pytest **934 verts** en tranches sur la pile réelle hors Docker
(PG 16.2 + btree_gist, fakeredis, Moto S3, Mailpit) = **12 nouveaux** dans
`test_sales_reminders.py` ; course critique : **20 relances concurrentes le
même jour → 1 × 201 + 19 × 409**, historique à une ligne ; le test de
synchronisation modèles/migrations a intercepté le contraignant d'unicité
absent du modèle (corrigé avant merge) ; ruff 0 ; mypy strict 0 (185 fichiers) ;
ESLint 0 ; tsc 0 ; Vitest 69/69 ; build Next.js OK ; migrations aller-retour
0019 → 0018 → 0019 + `alembic check` propre ; contrat et types TS committés.
`test_isolation_tenants` (313 paramètres = toutes les routes) scindé en 7 lots
sous la limite de 10 min du sandbox — vert intégralement.

**Reste** : CI toujours bloquée (facturation GitHub) : à rejouer après
régularisation du compte ; planification automatique des relances hors périmètre
(acte commercial humain et journalisé) ; intégration comptable (4E) avec
validation humaine, envoi des documents par email/WhatsApp (4D-bis éventuel),
achats (phase suivante).
- Suivi : `AUDIT_SUIVI_20261109.md` §36.

## 2026-11-18 — Phase 4E : intégration comptable des ventes (acte explicite du comptable)

**Objet** — fermer le cycle de vente ouvert en 4B : les documents émis et les
règlements deviennent des écritures validées du grand livre. La comptabilisation
est un acte explicite (permission `entries:post`), jamais un effet de bord : le
garde-fou testé depuis la 4A reste vrai, la 4E n'ajoute que l'action délibérée
qui le rompt.

**Livré** :
- Migration 0020 : colonnes `entry_id` NULLables sur `sales_documents` et
  `sales_payments`, FK composites RESTRICT vers `journal_entries` (pattern des
  mouvements de trésorerie) — NULL tant que non comptabilisé ; RLS déjà forcée
  sur les tables (0017/0018), rien à ajouter.
- `kora/sales/accounting.py` : facture émise → journal des ventes VT (débit
  411x au TTC, crédit du compte de produits au HT par groupe de taux, crédit du
  compte collecté de chaque taux — 4431 TVA normale) ; avoir → écriture inverse ;
  règlement → journal de trésorerie selon le mode (571 caisse au journal CA,
  521 banque au journal BQ ou MM) créancier du compte de tiers. Comptes résolus
  dans le plan du dossier : compte client par défaut de la fiche sinon 411,
  produits 701 sauf choix explicite, TVA = compte collecté du taux daté (refus
  clair si le réglage manque). Date = fait générateur (émission / encaissement) :
  exercice ouvert et non verrouillé exigé. Montants issus des instantanés
  d'émission — jamais recalculés. Exonération → HT au compte de produits, sans
  ligne de TVA.
- Course critique : 20 comptabilisations concurrentes de la même facture =
  1 écriture + 19 refus 409 (verrou du document, la seconde lecture voit
  `entry_id` rempli avant tout INSERT).
- Interlocks symétriques : règlement comptabilisé → suppression refusée jusqu'à
  la contre-passation de son écriture ; facture comptabilisée → annulation
  refusée jusqu'à la contre-passation ; après contre-passation, la correction
  passe (audit complet conservé).
- Routes `POST /sales/{id}/entry` et `POST /payments/{id}/entry`
  (`entries:post`) ; audit `sales_document.posted` / `sales_payment.posted` ;
  `DocumentOut`/`PaymentOut` enrichis additivement (`entry_id`). Contrat :
  **104 chemins** (2 ajoutés), 170 schémas (2 ajoutés) — pur ajout (3 champs
  `entry_id` nullables sur des réponses + une description), types TS régénérés.
- Front fr/en : colonne « Compta » avec badges « Comptabilisée » /
  « Comptabilisé », bouton Comptabiliser (confirmation d'acte définitif) visible
  avec `entries:post`, avis d'en-tête réécrit ; actions via BFF, types TS.

**Validation** : pytest **18 nouveaux** (`test_sales_accounting.py` : écritures
attendues au compte près, exonération, avoir inverse, refus devis/brouillon/
annulée, double comptabilisation, course 20 fils, règlements CA/MM/BQ,
interlocks avec contre-passation, exercice verrouillé, compte de regroupement
refusé / sous-compte accepté, taux sans compte collecté, garde-fou « cycle sans
action → grand livre vide », isolation, lecteur 403) ; régression par tranches
sur la pile réelle hors Docker (PG 16.2 + btree_gist recompilé contre les
binaires pgserver — `PG_CONFIG` en argument make, l'option d'environnement
prenait le pg_config système PG 17 —, fakeredis 2.34.1 serveur TCP (2.40 perd
son CLI), Moto S3 + buckets, Mailpit v1.33.1 ; pile et scripts reconstruits
après recyclage du bac à sable : `scripts/stack.py` + `scripts/test-env.sh`) ;
ruff 0 ; mypy strict 0 ; ESLint 0 ; tsc 0 ; Vitest 69/69 ; build Next.js OK ;
migrations aller-retour 0020 → 0019 → 0020 + `alembic check` propre.

**Reste** : CI toujours bloquée (facturation GitHub) : à rejouer après
régularisation du compte ; envoi des documents par email/WhatsApp (4D-bis
éventuel) ; imputation par famille de produits (plusieurs comptes 70x par
document) = évolution future ; achats (phase suivante) ; arbitrage
expert-comptable KF-15/16 avant données réelles.
- Suivi : `AUDIT_SUIVI_20261109.md` §37.

## 2026-11-18 — Phase 4F : achats fournisseurs (factures, décaissements, lettrage, comptabilisation)

**Objet** — fermer le titre « Ventes et achats » de la Phase 4 : porter aux
dépenses le cycle éprouvé côté recettes. Un miroir délibéré du module ventes
(4B/4C/4E), pas une réinvention : mêmes protocoles de verrous, même sans-trou,
même règle de mentions fiscales, même comptabilisation explicite du comptable.

**Livré** :
- Migration 0021 : `purchase_documents`/`purchase_document_lines` (factures et
  avoirs fournisseurs), `purchase_payments`/`purchase_payment_allocations`
  (décaissements et lettrage fournisseurs) — RLS `tenant_isolation` forcée sur
  les quatre tables, FK composites partout, `entry_id` (FK RESTRICT vers
  `journal_entries`) créé d'emblée sur le modèle 0020 (NULL tant que le
  comptable n'a pas comptabilisé). Le compteur `document_sequences` s'ouvre aux
  types d'achat : CHECK élargie et colonne `doc_kind` passée de 16 à 24
  caractères (`supplier_credit_note` = 20) — le downgrade purge les compteurs
  d'achat (RLS levée le temps du DELETE : le rôle de migration ne voit rien
  sous FORCE RLS, la validation de la CHECK scanne physiquement la table) et
  rétablit la largeur d'origine.
- `kora/purchases/service.py` : brouillon jamais numéroté, émission
  transactionnelle (verrou document → verrou exercice FOR UPDATE → verrou
  compteur → numéro → instantanés), numérotation interne sans trou FACH/AVF
  partagée avec les ventes (types distincts de la même table) ; le numéro
  imprimé du fournisseur est conservé séparément (`reference`, pièce
  justificative du classeur d'achats) ; règle dure des mentions fiscales
  (4B-bis étendue) : NIU/NCC et adresse du fournisseur, NIF et adresse du
  dossier exigés avant le compteur ; le tier doit être fournisseur ; annulation
  conserve le numéro ; avoir annulateur clôt la facture dans la même
  transaction (unicité de `reverses_document_id`).
- `kora/purchases/payments.py` : décaissement = somme stricte des affectations
  (recalculée, jamais saisie), factures verrouillées FOR UPDATE triées par id
  avant contrôle des soldes, solde restant dû calculé en lecture (TTC −
  affectations − avoirs partiels émis), règlement immuable (correction =
  suppression journalisée puis re-saisie), échéancier fournisseurs `payables_aging`
  en cinq buckets (à-échoir, 1-30, 31-60, 61-90, 90+).
- `kora/purchases/accounting.py` : comptabilisation explicite du comptable
  (`entries:post`) — facture → écriture validée du journal des achats AC (débit
  du compte de charge 601 choisi au HT par groupe de taux, débit du compte
  récupérable de chaque taux daté — 4452 pour la TVA normale, crédit du compte
  de tiers 401x au TTC), avoir → écriture inverse, décaissement → écriture du
  journal de trésorerie selon le mode (571 caisse au journal CA, 521 banque au
  journal BQ ou MM) débitée au crédit du compte de tiers ; comptes résolus dans
  le plan du dossier (401x par défaut de la fiche sinon 401, 601 sinon choix
  explicite 60x) ; taux sans compte récupérable refusé avec un message clair ;
  date de l'écriture = fait générateur (date du document fournisseur / date de
  décaissement), exercice ouvert et non verrouillé exigé ; montants issus des
  instantanés d'émission, jamais recalculés ; 20 comptabilisations concurrentes
  = 1 écriture + 19 refus 409 (verrou du document/règlement).
- Interlocks symétriques de la 4E : un décaissement comptabilisé ne se supprime
  qu'après contre-passation de son écriture ; une facture comptabilisée ne
  s'annule qu'après contre-passation ; une facture lettrée par des décaissements
  ne s'annule pas (décaissements à supprimer d'abord, journalisés).
- Routes `api/v1/purchases.py` (tag « achats ») : `/purchases` CRUD + `issue` +
  `cancel` + `entry`, `/purchase-payments` CRUD + `entry`, `/payables/aging` —
  9 nouveaux chemins ; permissions `purchases:read`/`purchases:manage` (matrice
  mise à jour, `docs/PERMISSIONS.md` régénéré), `entries:post` pour la
  comptabilisation. Contrat : **113 chemins** (+9), **188 schémas** (+18) —
  vérifié par script : aucune définition existante modifiée (les classes
  Pydantic des achats sont préfixées `Purchase*`/`Payables*` pour éviter tout
  re-préfixage FastAPI des schémas homonymes des ventes) ; types TS régénérés.
- Front fr/en : page Achats (`dossiers/[companyId]/achats`) — liste filtrable
  (badge « Comptabilisée », solde dû, n° fournisseur), émission, annulation,
  suppression de brouillon, formulaire de décaissement en tête, historique des
  décaissements avec comptabilisation, échéancier fournisseurs, formulaire de
  création (3 lignes, taux actifs datés) ; Server Actions `lib/actions/purchases.ts`,
  lecteurs `dal.ts`, entrée de navigation conditionnée par `purchases:read`.

**Validation** : pytest **30 nouveaux** (`test_purchases.py` : 100 émissions
concurrentes = numéros 1..100, échec post-incrément restauré, mentions
bloquantes avant le compteur, tier client refusé, avoir annulateur, lecteur 403,
isolation RLS, référence figée ; `test_purchases_payments.py` : 20 décaissements
concurrents de 1 000 sur TTC 10 000 = 10 succès + 10 refus 422, somme lettrée
exacte, avoir partiel réduit le solde, facture lettrée non annulable puis
libérée, échéancier ; `test_purchases_accounting.py` : écritures attendues au
compte près (601/4452/401 au journal AC, FACH/AVF en référence), exonéré sans
ligne TVA, avoir inverse, compte de charge 602 explicite, taux sans compte
récupérable, garde-fou « grand livre vide sans action », double
comptabilisation 409, course 20 fils, décaissements CA/BQ/MM, interlocks avec
contre-passation, exercice verrouillé, lecteur 403) ; matrice des permissions
étendue aux deux nouvelles permissions (sondes achats) et correction d'une
annotation mypy défaillante préexistante (`test_sales_accounting.py`,
`Callable[..., UserFixture]`) ; régression par tranches sur la pile réelle hors
Docker (PG 16.2 + btree_gist recompilé, fakeredis 2.34.1, Moto S3 + buckets,
Mailpit v1.34.0 — pile reconstruite après recyclage du bac à sable :
`scripts/stack.py`, venv, Mailpit, répertoires PGDATA manquants) : ventes
78/78, auth/audit/emails/worker 86/86, comptabilité et grand livre 117/117,
tableau de bord/trésorerie/cashflow/rapports 120/120, pièces/exports/états/tiers
153/153, sauvegardes 22/22, isolation des tenants 359/359 (toutes les routes,
y compris les 14 nouvelles instances achats), garde-fous/rôles 21/21 —
**654 préexistants verts + 30 nouveaux** ; ruff 0 ; mypy strict 0 (196 fichiers) ;
ESLint 0 ; tsc 0 ; Vitest 69/69 ; build Next.js OK (route `/achats` fr/en) ;
migrations aller-retour 0021 → 0020 → 0021 + `alembic check` propre.

**Reste** : CI toujours bloquée (facturation GitHub) : à rejouer après
régularisation du compte ; envoi des documents de vente par email/WhatsApp
(4D-bis éventuel) ; imputation par famille de produits (plusieurs comptes 70x)
et de charges (plusieurs comptes 60x par document) = évolution future ;
phase 5 (import FEC/Excel, balance d'ouverture) ; arbitrage expert-comptable
KF-15/16 avant données réelles.
- Suivi : `AUDIT_SUIVI_20261109.md` §38.

## 2026-11-18 — Audit de sécurité Phase A de la mission (post-4F)

Audit d'entrée de la mission DataSphere Innovation Guinée, exécuté sur le `main`
réel `43a4cf2` (merge PR #97) après synchronisation du clone. Objectif : état
des lieux complet avant les phases B (finalisation du cycle commercial) et 5
(import/migration). Douze vérifications exécutées le jour même, chacune appuyée
par une preuve :

- Dépôt : `main` = `origin/main` = `43a4cf2`, arbre propre ; PR #97 confirmée
  fusionnée (API GitHub) ; aucun PR ouvert ; migrations 0001 → 0021 complètes.
- Contrat d'API : `openapi.json` à **113 chemins / 144 opérations**, synchronisé
  avec le code (142 décorateurs v1 + 2 endpoints health).
- Secrets : `gitleaks` 8.24.3 sur les **136 commits** — 5 trouvailles, toutes des
  faux positifs de fixtures (mots de passe factices : `test_mfa.py` ×3,
  `test_auth.py`, `emails.spec.ts`) ; allowlist trop étroite pour la forme JSONB
  de ces chaînes (lot d'hygiène à prévoir) ; **aucun vrai secret dans
  l'historique** ; `.env.example` seul fichier d'environnement jamais commis
  (placeholders `__GENERATE__`).
- CI GitHub Actions : run du jour 10:42 UTC — 8 jobs, **0 step exécutée**,
  échec immédiat : signature inchangée du **blocage de facturation** du compte.
  Aucun contournement appliqué ; régularisation côté Settings → Billing
  attendue (P0 utilisateur).
- Front : 15 pages métier sous `dossiers/[companyId]`, chaque entrée de
  navigation conditionnée à sa permission ; RBAC **7 rôles / 27 permissions**
  (`docs/PERMISSIONS.md` régénéré en 4F).
- Documentation de gouvernance relue intégralement (CLAUDE.md, PLAN.md,
  CAHIER_DES_CHARGES.md, worklog, AUDIT_SUIVI) ; anomalie relevée : le tableau
  « État d'avancement » de `CLAUDE.md` était figé à la phase 2h — **corrigé dans
  ce même lot** (lignes 2/3/4 à jour + note de durcissement KF/N-B6).
- Score de maturité maintenu à **84,5/100** (discipline « preuve avant points » :
  la CI GitHub restant indisponible, aucun point crédité ni décrédité).
- Décision : **GO** pour les phases suivantes (branches `feature/kora-*`,
  validations locales complètes hors Docker, PRs avec preuves) ; **NO-GO** sur
  tout contournement de la CI et sur toute intégration externe simulée
  présentée comme opérationnelle. Tokens personnels ayant transité en clair
  dans les échanges : **à révoquer après la mission**.

**Prochaine étape** : Phase B lot 1 — envoi du document de vente par email
(PDF en pièce jointe, worker, audit, page fr/en) ; puis relances automatiques
configurables ; puis acomptes/avances (migration 0022) ; puis phase 5 import.
- Suivi : `AUDIT_SUIVI_20261109.md` §39.

## 2026-11-18 — Phase 4D-bis : envoi du document de vente par email avec son PDF

Dernier manque majeur du cycle commercial (mission Phase B lot 1) : le client ne
recevait son document que par téléchargement manuel. Désormais, un document
numéroté peut être envoyé par email avec son PDF conformé en pièce jointe, dans
la même discipline que les relances (4D) : l'envoi est un acte commercial
documenté et immuable, l'email part du worker, aucune écriture comptable.

- Migration **0022** `sales_document_emails` (RLS `tenant_isolation` forcée, FK
  composites, envoi immuable — aucune suppression ni modification) : adresse
  destinataire **figée à la demande** (traçabilité), message personnalisé
  facultatif, auteur. Contrairement à la relance, **pas d'unicité quotidienne** :
  le client peut redemander l'exemplaire, chaque envoi est enregistré et
  journalisé (`sales_document.emailed`).
- Règles : un envoi vise un document **numéroté** (facture/avoir ÉMIS, devis
  envoyé/accepté/refusé) ; brouillon refusé 409 (ni numéro ni PDF), facture
  annulée refusée 409, et un envoi déjà en file pour une facture annulée
  entre-temps est **abandonné dans le worker sans réessai** (renvoyer une
  facture annulée serait trompeur) ; destinataire = adresse explicite de la
  demande, sinon l'email de la fiche du tier — sans l'un ni l'autre, refus avec
  un message clair.
- Le **PDF joint est rendu dans le worker** depuis les instantanés figés à
  l'émission (4B-bis), jamais depuis les fiches vivantes : le test change
  l'email du tier après la mise en file et l'envoi reste figé à l'adresse
  d'origine. `OutgoingEmail` porte désormais des **pièces jointes**
  (`OutgoingAttachment`, base64 dans la file JSON, réhydratation dans le
  worker, composition MIME testée) — extension rétrocompatible (les anciens
  messages sans pièces jointes restent valides).
- Routes `POST /sales/{id}/email` (201, `email_queued` False si la file est
  injoignable — l'envoi reste enregistré et renvoyable) et
  `GET /sales/{id}/emails` (historique immuable). Contrat : **115 chemins / 146
  opérations, 192 schémas** (113/144/188 → +2/+2/+4, pur ajout) ; permissions
  réutilisées (`sales:manage` envoi, `sales:read` historique), gabarit d'email
  fr/en.
- Front fr/en : carte « Envoyer un document par email » sur la page Ventes
  (document numéroté, destinataire facultatif avec placeholder « email de la
  fiche du tier », message facultatif) ; Server Action
  `sendDocumentEmailAction` ; type `email` sur le champ destinataire.
- Pile locale reconstruite après recyclage du bac à sable (bootstrap idempotent
  réécrit) : PG 16.2 + btree_gist **recompilé contre la distribution pgserver**
  (contrib absent du binaire téléchargé, installé dans `lib/postgresql/`),
  fakeredis via `TcpFakeServer` (la console `fakeredis-server` n'est plus
  fournie par les versions récentes), Moto S3, Mailpit v1.33.1 avec les mêmes
  réglages AUTH que le compose (`--smtp-auth-accept-any`). **Correction
  importante du harnais** : `kora_app` est désormais créé
  NOSUPERUSER/NOBYPASSRLS avec les privilèges DML du protocole
  `infra/postgres/init-roles.sh` — l'ancien bootstrap le créait SUPERUSER, ce
  qui faisait **échouer les tests de refus RLS** de l'audit journal (détectés
  puis corrigés : les 5 tests d'audit et 2 SMTP réels repassent).

**Validation** : pytest **11 nouveaux** (`test_sales_emails.py` : chemin heureux
avec PDF joint vérifié au contenu `%PDF-`, destinataire explicite prioritaire,
plusieurs envois le même jour (pas d'unicité 4D), brouillon et annulée refusés,
tier sans email refusé, isolation RLS (404 + historique vide), lecteur lit mais
ne sert pas, facture annulée après mise en file = abandon sans réessai (worker
différé), état persisté figé après changement de fiche, journal d'audit,
garde-fou comptable, composition MIME de la pièce jointe) ; régression par
tranches sur la pile réelle hors Docker : ventes 89/89 (11 inclus),
emails/worker/audit/notify/migrations 44/44, auth/MFA/permissions/garde-fous/
dossiers/tiers 100/100, **isolation des tenants 365/365** (359 + 6 nouvelles
instances des routes email), achats 29/29, comptabilité/grand livre/saisie
guidée/lettrage/clôture 94/94, tableau de bord/trésorerie/cashflow 39/39,
pièces/exports/états/rapports/sauvegardes/santé 115/115 — **675 tests verts** ;
ruff 0 (format appliqué) ; mypy strict 0 (198 fichiers) ; ESLint 0 ;
tsc 0 ; Vitest 69/69 ; build Next.js OK (115 pages, route `/ventes` fr/en) ;
migrations aller-retour 0022 → 0021 → 0022 + `alembic check` propre
(« No new upgrade operations detected ») ; contrat OpenAPI réexporté =
committé (vérifié par diff).

**Reste** : relances automatiques configurables (lot 2) ; acomptes clients,
avances fournisseurs, trop-perçus et remboursements (lot 3, migration 0023) ;
échéanciers clients et export PDF/Excel de la balance âgée ; imputation multi-
comptes ; WhatsApp (compte Business officiel requis — aucune intégration
simulée ne sera présentée comme opérationnelle) ; phase 5 import/migration ;
CI GitHub Actions toujours bloquée par la facturation du compte (aucune
exécution GitHub n'a validé cette phase).
- Suivi : `AUDIT_SUIVI_20261109.md` §40.
## 2026-11-19 — Phase B lot 2 : relances automatiques configurables

Chantier suivant de la mission (après 4D-bis lot 1, PR #99) : les relances
restaient manuelles. Désormais chaque dossier porte une politique d'escalade
activable : le planificateur balaye périodiquement et le worker crée les
relances dues — dans la discipline 4D (acte documenté, immuable, aucun doublon,
aucune écriture comptable), avec l'origine système tracée.

- Migration **0023** : table `sales_reminder_policies` (RLS forcée, une
  politique au plus par dossier, upsert audité `sales_reminder_policy.updated`)
  et `sales_reminders.created_by_user_id` rendu nullable — la relance
  automatique n'a pas d'auteur humain (distinction structurelle) ; le
  downgrade retire la fonctionnalité et ses données (relances auto supprimées,
  explicite et assumé), après levure temporaire du FORCE RLS — le FORCE
  s'applique aussi au propriétaire et un DELETE nu depuis la session de
  migration (sans tenant) ne verrait rien : échec silencieux puis NOT NULL
  refusé (découvert en aller-retour, corrigé et commenté).
- Politique : `enabled` + `offsets_days` (1 à 6 seuils, entiers 1..365,
  strictement croissants — chaque seuil déclenche le niveau suivant, ex.
  [1, 7, 15]). Validation service (BusinessRuleError) + contraintes SQL
  (tableau, taille bornée) ; GET renvoie les défauts d'affichage tant que rien
  n'est enregistré (jamais appliqués sans PUT explicite).
- Exécution : le balayage (`scan_automatic_reminders`, max_retries=0, idempotent)
  enfile une exécution par dossier depuis `companies` (racine, hors RLS) ;
  `run_reminder_policy` lie explicitement le tenant (RLS, échec fermé) puis
  réutilise les règles 4D via `overdue_invoices` : facture ÉMISE, échue et non
  soldée ; niveau compté sous verrou FOR UPDATE ; unicité (dossier, facture,
  jour) — le rattrapage progresse d'un niveau par jour et s'arrête au dernier
  seuil ; re-contrôles à l'instant du verrou (statut, échéance, solde, email)
  avec point de sauvegarde par relance (une course perdue n'abîme pas les
  autres) ; audit `sales_reminder.auto_created` (origine « automatique ») ;
  emails enfilés après commit (`send_sales_reminder`, 4D) — une panne de file
  laisse la relance enregistrée (renvoi depuis l'historique).
- Planificateur : `python -m kora.worker.scheduler` — boucle horloge séparée
  du worker (un redémarrage du worker ne la touche pas), tick
  `KORA_REMINDER_SCAN_INTERVAL_SECONDS` (3 600 s par défaut), file injoignable
  journalisée (réessai au tick suivant). Service compose `scheduler` ajouté
  (128 m / 0.25 CPU) dans les deux Compose + budgets KF-13 déclarés
  (check-compose-budgets vert).
- Routes `GET /reminders/policy` (lecture) et `PUT /reminders/policy` (upsert,
  `sales:manage`, audité) : contrat **116 chemins / 148 opérations / 194
  schémas** (115/146/192 → +1/+2/+2, pur ajout) ; le test d'immutabilité 4D
  est étendu explicitement (PUT réservé au chemin policy, DELETE/PATCH
  toujours interdits partout).
- Front fr/en : carte « Relances automatiques » sur la page Ventes — état
  courant pour tous (défauts si jamais réglé), formulaire activation +
  échéancier (`sales:manage`) avec aide explicite ; Server Action
  `updateReminderPolicyAction` (parsing « 1, 7, 15 », erreur claire si vide).

**Hygiène de la pile de tests (hors produit)** : le cluster local violait le
protocole des rôles — `initdb -U kora_owner` fait du rôle de migration le
superutilisateur du cluster (`test_role_de_migration_n_est_pas_superutilisateur`
échouait). Bootstrap corrigé : superuser dédié `kora_bootstrap` (cluster
uniquement), `kora_owner` recréé rôle ORDINAIRE propriétaire de la base et du
schéma (DDL par propriété), `kora_app` inchangé (DML, NOBYPASSRLS), extension
`btree_gist` installée PAR `kora_owner` (extension trusted, propriété requise —
`ALTER EXTENSION ... OWNER` n'existe pas). Cluster reconstruit ; les tranches
RLS-critiques et les sauvegardes revalidées dessus.

**Validation** : pytest **15 nouveaux** (`test_sales_reminders_auto.py` :
défauts effectifs, création/mise à jour auditées, refus d'échéanciers
invalides (vide, décroissant, doublon, 0, >365, >6 seuils, non entier),
lecteur lit mais ne règle pas, isolation RLS de la politique, création niveau
1 avec audit origine système, rattrapage un niveau par jour jusqu'au dernier
seuil, doublon balayage redoublé, relance manuelle du jour bloque l'auto
(aucune `auto_created` au journal), facture soldée ignorée, tier sans email
compté, politique absente/désactivée sans effet, chaîne complète balayage →
worker → email reçu (time-machine), garde-fou comptable, contrat immuable) ;
régression par tranches sur la pile réelle : ventes 104/104 (48+56),
isolation des tenants **371/371** (dont revalidation complète sur le cluster
reconstruit), auth/MFA/permissions/garde-fous 64/64, dossiers/tiers/
invitations/IP 53/53, achats 29/29, comptabilité/grand livre/saisie guidée
85/85, lettrage/clôture/dashboard/trésorerie 50/50, cashflow/trésorerie 89/89,
pièces/exports/rapports/worker 75/75, relevés/sauvegardes/santé/emails/audit
102/102, transverse (rôles, config, concurrences, migrations, outils) 59/59 —
migrations aller-retour 0023 → base → 0023 + `alembic check` propre ; ruff 0 ;
mypy strict 0 (137 fichiers + 64 tests) ; ESLint 0 ; tsc 0 ; Vitest 69/69 ;
build Next.js OK (115 pages, `/ventes` fr/en) ; contrat OpenAPI réexporté =
committé (diff nul).

**Reste** : acomptes clients, avances fournisseurs, trop-perçus,
remboursements et affectation ultérieure (lot 3, migration 0024) ; échéanciers
clients et export PDF/Excel de la balance âgée ; indicateurs de recouvrement
et DSO ; imputation multi-comptes ; phase 5 import Excel/CSV/FEC (100 000
lignes) ; WhatsApp (compte Business officiel requis — aucune intégration
simulée) ; CI GitHub Actions toujours bloquée par la facturation du compte
(aucune exécution GitHub n'a validé cette phase).
- Suivi : `AUDIT_SUIVI_20261109.md` §41.


- **Lot B-3 — acomptes clients, avances fournisseurs, trop-perçus, remboursements
  et affectation ultérieure** (2026-11-19, branche `feature/kora-b3-acomptes-avances`,
  base `3d9a233` = PR #100). Migration **0024** : tables `sales_refunds` et
  `purchase_refunds` (montant > 0, méthode bornée, FK composites, `entry_id`
  RESTRICT, RLS `tenant_isolation` forcée) et colonne `entry_id` sur
  `sales_payment_allocations` / `purchase_payment_allocations` (la couverture
  comptable de chaque affectation : posée à la comptabilisation du règlement ou au
  transfert d'acompte, NULL tant que non couverte) ; aller-retour 0023 → base → 0024
  + `alembic check` propre.
- Service : un règlement porte désormais un **reste non affecté** — acompte reçu
  sans facture (le tier client est exigé : `is_client`, miroir `is_supplier` côté
  achats) ou trop-perçu sur facture (montant saisi ≥ somme des affectations,
  contrôlé) ; l'invariant `affectations + remboursements ≤ montant` est maintenu
  sous verrou FOR UPDATE par chaque mutation. **Affectation ultérieure** : cibles
  absolues par facture (répéter la même demande = no-op idempotent), hausse seule
  (réduction = suppression du règlement, journalisée), disponible = montant −
  remboursements, delta ≤ solde restant dû — dix affectations concurrentes sur le
  même acompte ne dépassent jamais le disponible (course réelle testée).
  **Remboursements** : immuables, bornés au reste non affecté, supprimables tant
  que non comptabilisés.
- Comptabilisation (acte explicite `entries:post`, garde-fou maintenu) : règlement
  mixte = débit de trésorerie, crédit du compte de tiers pour la part affectée et
  du **4191** (sinon parent **419** du référentiel préchargé) pour le reste —
  jamais au 411 ; miroir achats **4091**/**409** ; **transfert d'acompte**
  (journal OD : débit 4191, crédit 411x) couvre les affectations ajoutées après
  comptabilisation (idempotence refusée 409) ; écriture de remboursement (débit
  4191, crédit trésorerie) exigeant un règlement porteur comptabilisé à l'écriture
  vivante ; interlocks : règlement porteur d'un remboursement comptabilisé
  insupprimable, remboursement insupprimable tant que son écriture vit.
- Routes : `/payments/{id}/allocations`, `/payments/{id}/refund`,
  `/payment-refunds/{id}` (DELETE) et `/payment-refunds/{id}/entry`,
  `/payments/{id}/allocation-entry` + cinq miroirs achats — contrat
  **116→126 chemins / 148→158 opérations / 194→200 schémas** (pur ajout) ;
  `PaymentIn` évolue rétrocompatiblement (`allocations` devient facultatif,
  `amount` et `partner_id` facultatifs) ; `PaymentOut`/`PurchasePaymentOut`
  gagnent `unallocated` et `refunds`, `AllocationOut` gagne `entry_id` ;
  contrat réexporté = committé (diff nul).
- Front fr/en : page Ventes — carte « Acompte client reçu » (tier client, montant,
  date, mode), colonne « Non affecté » avec badge, affectation ultérieure inline
  (factures émises du tier, cible absolue), remboursement inline, transfert OD,
  comptabilisation/suppression des remboursements ; page Achats — miroir complet
  « Avance fournisseur versée » ; Server Actions B-3 (7 ventes + 7 achats) ;
  i18n fr/en (26 clés par langue).
- **Tests datés corrigés à la racine** : `test_balance_agee_buckets` et
  `test_payables_aging_buckets` écrivaient l'échéance en dur (18/11 et 31/12) —
  la création refuse une échéance passée, donc ils cassaient chaque jour suivant ;
  échéances désormais dynamiques (aujourd'hui ± N jours) et `as_of` relatifs.
- **Validation** : pytest **1130 verts** (22 nouveaux : acompte/trop-perçu,
  affectation ultérieure idempotente et concurrente, remboursements, interlocks,
  isolation RLS, permissions, routage 419/4191, transfert OD, écriture de
  remboursement ; régression par tranches : ventes 119, achats+tiers 55, isolation
  RLS + garde-fous + permissions 419, comptabilité 135, trésorerie/cashflow 144,
  auth/emails/worker 110, transverse 148) ; migrations 3/3 ; ruff 0 (format 0) ;
  mypy strict 0 (src+tests) ; ESLint 0 ; tsc 0 (typegen) ; Vitest 69/69 ;
  build Next.js OK (pages `/ventes` et `/achats` fr/en régénérées).
- **Reste** : échéanciers clients et export PDF/Excel de la balance âgée ;
  indicateurs de recouvrement et DSO ; imputation multi-comptes ; phase 5 import
  Excel/CSV/FEC (100 000 lignes) ; WhatsApp (compte Business officiel requis —
  aucune intégration simulée) ; CI GitHub Actions toujours bloquée par la
  facturation du compte (aucune exécution GitHub n'a validé cette phase).
- Suivi : `AUDIT_SUIVI_20261109.md` §42.

## 2026-11-20 — Phase B lot 4 : échéanciers clients, export de la balance âgée,
indicateurs de recouvrement et DSO

**Objet** — volet recouvrement validé au §42 de l'audit de suivi : planifier les
tranches de règlement convenues avec le client, exporter la balance âgée,
mesurer le recouvrement (DSO, taux, débiteurs prioritaires). Trois
livraisons d'un même lot, toutes calculées en lecture depuis les seules
sources de vérité existantes (factures 4B, règlements 4C, avoirs, remboursements B-3).

**Échéanciers (migration 0025)** — `sales_payment_schedule_lines` : RLS forcée,
FK composite CASCADE, unicité (dossier, facture, tranche), montant attendu
strictement positif (unités mineures), note facultative. Le plan d'une facture
émise est remplacé en bloc (PUT idempotent — répéter le même plan laisse le
même état), tranches renumérotées 1..N (maximum 24) ; la somme planifiée ne
dépasse jamais le solde restant dû, contrôle sous **verrou FOR UPDATE du
document** — le même verrou que les règlements 4C, donc la course
règlement/échéancier est sérialisée (testée : les deux chemins aboutissent
selon l'ordre, jamais d'excédent planifié ni de double lettrage). Refus :
brouillon, devis, avoir, facture annulée, plan vide, plan excédentaire, note
blanche, plus de 24 tranches. Statut des tranches **calculé en lecture** : les
encaissements lettrés couvrent les lignes dans l'ordre — réglée (cumul
encaissé atteint), en retard (date passée), à venir, à un as_of arbitraire.
Routes `GET/PUT /sales/{id}/schedule`, `GET /receivables/schedules` (liste
groupée du dossier : lignes, factures, soldes et noms de tiers en trois
requêtes, jamais N+1) ; audit `sales_schedule.updated`.

**Indicateurs** — `GET /receivables/kpis?as_of=&lookback_days=` (7..365, 90 par
défaut) : encours, part échue en points de base, retard moyen pondéré par les
soldes, **DSO en jours de ventes** = encours ÷ facturé(fenêtre) × jours,
arrondi au plus proche et **borné à la fenêtre** (un encours antérieur ne
gonfle pas le DSO au-delà de la période observée), **taux de recouvrement** =
encaissements **nets des remboursements B-3** ÷ factures émises de la fenêtre
(en points de base), top débiteurs (cinq tiers au plus fort solde, retard
maximum par tier). Arithmétique entièrement entière ; une fenêtre sans ventes
facturées donne DSO 0 et taux 0 (jamais de division par zéro).

**Export balance âgée** — `GET /receivables/aging/export?format=pdf|xlsx` ( permission
`sales:read`) : une section par bucket, une ligne par facture non soldée
(numéro, tier, émission, échéance, retard, solde), sous-totaux et total ; la
même répartition que la route JSON 4C (calcul refactorisé en
`receivables_aging_rows`, partagé par les deux chemins — les buckets ne peuvent
pas diverger) ; quota d'exports KF-13 partagé, instantané de lecture KF-05,
audit `export.generated`.

**Front fr/en** — page Ventes : carte « Échéanciers clients » (plans statués
avec badges réglée/en retard/à venir + formulaire de trois tranches avec
sélection de facture émise non soldée), carte « Indicateurs de recouvrement »
(quatre chiffres clés + top débiteurs), boutons PDF/Excel sur la balance âgée
(lien BFF `/exports/balance-agee`, liste blanche `as_of` dans `lib/exports.ts`,
téléchargement en flux sans mémoire) ; Server Action `updateScheduleAction` ;
i18n fr/en (~40 clés).

**Validation** — pytest 1147 verts (17 nouveaux : plan statué, ordre de
couverture des encaissements, refus de statuts et de bornes, RLS, permissions,
audit, course sur le verrou du document, dataset de KPIs à dates relatives —
aucun jour calendaire en dur, DSO borné à la fenêtre, remboursements nets,
export PDF/Excel et traçabilité) ; migrations 3/3 ; ruff 0 (format 0) ; mypy
strict 0 (src + tests) ; ESLint 0 ; tsc 0 (typegen) ; Vitest 81/81 ; build
Next.js OK ; contrat réexporté = committé (130 chemins, 164 opérations, 208
schémas, pur ajout). Première phase validée **directement par la CI GitHub
Actions** (repository passée en publique le 2026-11-19 : minutes Actions
illimitées, pytest sur PostgreSQL réel + E2E Playwright + pip-audit — cf. §43
de l'audit de suivi).

**Reste** — imputation multi-comptes ; phase 5 import FEC/Excel (100 000
lignes) ; WhatsApp (compte Business officiel requis — aucune intégration
simulée).

- Suivi : `AUDIT_SUIVI_20261109.md` §43.

## UX Ventes — 20 novembre 2026

L’accueil du dossier donne la priorité aux soldes et ouvre le formulaire de facture
selon le rôle. Ventes répartit les écrans existants entre Documents, Encaissements et
Recouvrement, accessibles par URL. La création réutilise la Server Action existante.
Les documents et factures échues se lisent en fiches sous le seuil md. Les soldes
de trésorerie reçus en chaînes passent directement en BigInt pour l’affichage.

Recette ajoutée dans `apps/web/e2e/ventes.spec.ts` pour le parcours de création
depuis un dossier neuf et la consultation par un lecteur. La suite Playwright
décline ces scénarios sur ordinateur et mobile.

## UX Premium — lot 6A : trésorerie et rapprochement

Migration des cinq tables vers DataTable, indicateurs de rapprochement KpiCard,
montants tabulaires, compte sélectionné et libellés mobiles. Consultation des
relevés sans droit d'écriture ; actions et précision BigInt inchangées. Correction
des identifiants de champs et extension de la recette E2E avec captures avant et
après confirmation du rapprochement. Prévisionnel : prochain lot.

## UX Premium — lot 6B : prévisions

Filtres horizon/scénario explicites, KPI, graphique hebdomadaire interactif
avec valeurs précises accessibles et avertissement sur les échelles distinctes,
DataTable et montants journaliers formatés dans la devise du dossier. Vitest
vérifie les montants au-delà de MAX_SAFE_INTEGER et Playwright couvre le choix
du scénario et de l'horizon. Aucun changement des calculs ni de l'API.

## UX Premium — lot 7 : états financiers SYSCOHADA

Navigation, cartes de synthèse, densité persistante, DataTable et fiches mobiles
N/N-1. Recette Playwright étendue au TFT et aux captures des trois états. Les
totaux proviennent de l'API et les exports, contrôles et droits sont conservés.

## UX Premium — lot 8 : administration et paramètres

Tables harmonisées, pagination et densité du plan comptable, fiche entreprise
responsive, exercices et contraste de l'alerte fiscale. Le parcours E2E
existant vérifie la pagination et les restrictions du comptable invité.

## UX Premium — lot 9 : audit et sécurité

Journal d'audit DataTable, densité et pagination, détails déjà autorisés
dépliables, état de vérification accessible. Sécurité du compte harmonisée,
identifiants MFA distincts et codes de secours adaptés au thème sombre.
Les tests E2E couvrent les nouveaux contrôles sans exposer de secrets dans
des captures supplémentaires. Aucun changement des actions ni des droits.

## UX Premium — lot 10 : hors connexion

Indicateur réseau, synthèse des statuts locaux, cartes de file et contrôles
tactiles. Recette E2E étendue aux compteurs et à la perte de réseau. Aucun
changement de l'API, du service worker ou du stockage chiffré.

## UX Premium — lot 11A : accessibilité et reflow

Lien d'évitement, repères main et focus clavier, cibles tactiles et recette
Playwright sur six largeurs. Aucun changement des appels API ou des permissions.
Audit WCAG exhaustif et mesures de performance terrain restent à effectuer.

## UX Premium — lot 11B : baseline axe et performance

Rapports axe-core et laboratoire sous réseau/CPU ralentis, export CI également
en cas de succès ; préchargement des liens du menu désactivé. Les mesures
terrain et la correction des violations restent conditionnées aux résultats.

## UX Premium — lot 13A : recette responsive financière

PR #130 fusionnée, CI #300 verte. Extension de la recette Playwright à douze
écrans financiers, six largeurs, captures et rapport de débordement global.
Baseline informative pour identifier les corrections suivantes ; la présence
des pages est bloquante. Aucun changement du métier, des API ou des permissions.

## UX Premium — lot 13B : garde responsive et administration

CI #302 verte : 72/72 mesures financières sans débordement global. Garde
bloquante sur ces cas et extension à neuf écrans administratifs (baseline).
Rapport CI et limites consignés dans AUDIT_KORA_PREMIUM.md.

## UX Premium — lot 14 : en-tête mobile compact

PR #132 fusionnée, CI #304 verte et 126 mesures sans écart. Garde étendue
à tous les écrans de la recette. En-tête mobile compact, accès compte et
déconnexion tactiles et nommés, espacement du dossier réduit. Contrôle de
hauteur et disponibilité des commandes dans Playwright ; alertes conservées.

## UX Premium — lot 15A : colonnes du journal des écritures

PR #133 fusionnée, CI #306 verte. Choix indépendant des colonnes facultatives
Pièce et Statut, avec préférence URL conservée lors de la pagination. Les
quatre colonnes essentielles restent visibles ; exports et calculs inchangés.
Tests de validation des préférences et recette desktop/mobile enrichis.

## Phase 5A — précontrôle import comptable

PR #134 fusionnée, CI #309 verte. Premier moteur CSV normalisé indépendant
de la base, limites communes avec le journal, contrôle des groupes et rapport
sans valeurs source. Quatre tests purs exécutés en local, dont 100 000 lignes
et dépassement de plafond ; CI backend complète encore requise. Aucun import
persistant, API ni migration : les étapes suivantes sont décrites dans le plan.

## Phase 5D2b2 — stockage temporaire chiffré

PR #140 (schéma staging) fusionnée, CI #326 verte. Service interne de dépôt
et lecture, chiffrement AES-GCM, contrôle SHA-256, idempotence par dossier,
autorisation à chaque accès et expiration à 24 h. Tests de service ajoutés
pour la CI PostgreSQL ; 16 tests purs d'import toujours passants en local.
Purge et réconciliation S3 à livrer avant toute route publique.

## Phase 5D2b3a — purge des imports expirés

PR #141 fusionnée, CI #329 verte. Purge interne bornée avec verrouillage,
isolation tenant, reprise sur panne S3 et protection des imports actifs.
Tests PostgreSQL ajoutés ; 16 tests purs d'import réussis en local.
Réconciliation des objets orphelins et planification à livrer séparément.

## Phase 5D2b3b — réconciliation des objets orphelins

PR #142 fusionnée, CI #331 verte (1193 tests API, 93 Vitest, 88 E2E).
Réconciliation S3 paginée par dossier avec délai de grâce de 48 heures,
clé canonique et vérification de référence sous verrou. Tests ajoutés ;
16 tests purs d'import réussis localement. Planification à livrer ensuite.

## Phase 5D2b3c — maintenance périodique des imports

PR #143 fusionnée, CI #333 verte. Scheduler et workers existants réutilisés
pour purge par dossier et pagination S3. Tests de distribution et chaînage
ajoutés ; les préfixes de dossiers supprimés restent hors purge automatique.

## Phase 5D2c1 — précontrôle du fichier déposé

PR #144 fusionnée, CI #335 verte. Liaison du staging chiffré au moteur de
précontrôle métier : options persistées, contrôle de droits renouvelé et
rapport sans écritures comptables. Test d'intégration ajouté ; les routes
HTTP et le contrat frontend restent à livrer.

## Phase 5D2c2 — quotas des imports

PR #145 fusionnée, CI #337 verte. Quotas transactionnels par dossier et
limitation horaire Redis par utilisateur et dossier. Tests ajoutés pour
rejeu, isolation, capacité et panne Redis. 16 tests purs réussis en local.

Correction CI de la PR #146 fusionnée sur main, CI #340 verte.

## Phase 5D2c3 — API de dépôt et précontrôle

Dépôt brut borné à 10 Mio et rapport de précontrôle via deux routes protégées
par `entries:write`. Totaux monétaires en chaînes, 200 anomalies maximum avec
compteur complet, contrat OpenAPI et TypeScript régénéré. Tests HTTP ajoutés
pour le dépôt, le précontrôle, l'isolation IDOR et la limite de taille.
L'intégration comptable et l'assistant UX restent distincts.

## Phase 5D2c4 — interface de précontrôle

Accès depuis les écritures pour les dossiers GNF et rôles autorisés, formulaire
CSV/Excel/FEC FR/EN, dépôt brut puis précontrôle par Server Action et rapport
borné avec totaux exacts. Aucun changement de l'API ni création d'écriture.
Recette Playwright ajoutée : fichier déséquilibré, fichier équilibré, journal
inchangé. La génération des brouillons reste un chantier distinct.

## Modularité — M3a (2026-11-22)

PR #149 (catalogue) et #150 (persistance) fusionnées, CI de #150 verte (#349).
Préparation du service d'administration plateforme : annuaire minimal paginé,
vérification du droit courant, contexte RLS dédié et instantané du catalogue
avec choix explicites et révisions. Tests d'autorisation et d'isolation ajoutés.
Aucune route publique ni modification des autorisations métier ; M3b reste à
livrer avec génération des contrats OpenAPI et TypeScript.

## Modularité — M3b (2026-11-22)

Routes plateforme pour l'annuaire, la lecture et la mutation versionnée ;
lecture des capacités tenant via le contrôle d'accès existant. Tests HTTP sur
les droits et les conflits, l'isolation et la validation stricte. Les contrats
doivent être régénérés avec le générateur épinglé avant fusion.

## Modularité — M4d1 : trésorerie

Garde serveur sur les nouveaux comptes, mouvements autonomes, virements et
imports de relevés. Historique et rapprochement existants préservés ; test de
désactivation, réactivation et isolation entre dossiers.

## Modularité — M4a (2026-11-22)

Garde serveur prévisionnel après contrôle RBAC et tenant : calculs, exports,
paramètres et nouveaux instantanés. Historique préservé ; tests HTTP sur la
désactivation, la réactivation, les dépendances et l'isolation des entreprises.

## Modularité — M4b (2026-11-22)

Contrôle de la préparation et de la synchronisation hors connexion (libre et
guidée), y compris les rejeux idempotents. Conservation de la file locale et
tests de réactivation, dépendance comptable et saisie interactive inchangée.

## Modularité — M4c2 : relances automatiques

Garde Ventes à l'activation de politique et à chaque exécution du worker ;
configuration et historique conservés, recouvrement manuel préservé.
Test d'intégration de suspension, réactivation et isolation entre dossiers.

## Modularité — M5b : accueil plateforme (2026-11-22)

PR #160 fusionnée, CI verte. Ajout de l'accueil administrateur avec le total réel
des dossiers et accès aux modules, sans nouvelle API ni migration. Test E2E de
refus d'accès étendu. CI et recette positive à valider.

## Modularité — M6a1 : offres commerciales (2026-11-22)

PR #161 fusionnée, CI #375 verte. Définition pure des versions d'offres,
validation de disponibilité et dépendances, sans attribution de droits ni prix.
Dix scénarios directs validés localement ; tests pytest ajoutés pour la CI.
Licences et persistance à livrer séparément.

## Modularité — M6a2 : licences (2026-11-22)

PR #162 fusionnée, CI #378 verte. Modèle pur des périodes de licence et calcul
explicite des états, sans mutation des droits. Treize contrôles directs réussis ;
pytest et CI complète requis avant fusion. Persistance et audit restent M6b.

## Modularité — M6b1 : stockage des offres (2026-11-22)

PR #163 fusionnée, CI #380 verte. Migration additive 0028, modèle enregistré,
contraintes et lecture seule du runtime. Tests de privilèges et de clé composée
ajoutés ; validation PostgreSQL en CI requise. Aucun changement de droits.

## Modularité — M6b2a : stockage des licences (2026-11-22)

PR #164 fusionnée, CI #384 verte. Migration additive 0029, référence à une
offre, périodes disjointes et RLS. Tests PostgreSQL de privilèges, périodes
adjacentes, chevauchement et isolement ajoutés ; CI requise avant fusion.
Aucun changement des droits métier ni création de licence initiale.

## Modularité — M6b2b : publication (2026-11-23)

PR #165 fusionnée, CI #387 verte. Service de publication immuable et auditée,
migration 0030, tests de privilèges, refus, conflit, audit et rollback.
CI complète requise avant fusion ; attribution des licences à livrer ensuite.

## Rattrapage du suivi — PR #166 à #194 (2026-11-24)

Le journal s'arrêtait à M6b2b (#165). Entrées reconstituées depuis GitHub ;
chaque PR listée est fusionnée avec le job CI « Résultat » en succès.

- **Commercial (M6)** : #166 publication auditée des offres ; #179 attribution
  contrôlée des licences (M6b3) ; #182 consultation des abonnements ; #183
  préparation pure des renouvellements ; #184 suspension/réactivation auditée
  (service) ; #186 renouvellement persisté ; #187 à #189 consultation HTTP
  sécurisée des licences, y compris à date choisie (M6b6a-c) ; #190 filtre par
  état (M6c1) ; #191 synthèse des états par dossier (M6c2).
- **Sécurité avant mutations HTTP** : #192 verrou de structure des routes
  (M6c3) ; #193 refus HTTP des verbes d'écriture sur les licences (M6c4,
  correctif Ruff I001 en `f83d47f`) ; #194 relecture verrouillée
  (`populate_existing`) et audit `commercial.license_renewed` dans
  `renew_license` (M6c5) : un renouvellement pouvait ignorer une suspension
  concurrente, défaut démontré par un test rouge avant correctif.
- **CI** : #180 blocage des mises à jour ESLint 10 incompatibles ; #185
  rapports Trivy API et Web rétablis.
- **Dépendances (Dependabot)** : #167 à #177, #181.

Points ouverts : question métier sur le renouvellement d'une période expirée
(début dans le passé) ; interface FR/EN des mutations de licences ; rôle SQL
dédié aux mutations plateforme. Aucune mise en production associée à ces lots.

## Session du 2026-11-24/25 — licences HTTP, 2FA admin, charge (PR #195 à #205)

Toutes fusionnées, CI « Résultat » verte (9 contrôles).

- **Licences (M6c6 à M6c10)** : #195 API de suspension/réactivation (motif
  obligatoire audité, 409 sur état obsolète, tests 401/403/404 IDOR) ; #197
  refus du renouvellement rétroactif (décision métier du 2026-11-24) ; #198
  écran FR/EN de suspension ; #199 API de renouvellement (201, 409 double
  envoi, 422 suspendue/rétroactif) ; #200 écran FR/EN de renouvellement.
  Rôle SQL partagé avec privilège colonne conservé (décision du 2026-11-24).
- **Sécurité** : #202 2FA exigible des admins plateforme
  (`KORA_PLATFORM_ADMIN_REQUIRE_MFA`, désactivée par défaut, procédure
  DEPLOIEMENT §6 bis) ; #205 message FR/EN au lieu d'une page d'erreur.
- **Qualité** : #201 plancher de couverture backend à 90 % (mesurée 90,64 %).
- **Performance** : #203 test de charge k6 en lecture seule (`make load`) ;
  #204 journal des requêtes lentes et pool PostgreSQL 10 + 20 : les pics de
  plusieurs secondes étaient des attentes de connexion (pool 15/15 saturé) ;
  après correctif, max 338-500 ms et 0 requête lente sur 3 essais à 20 VU.
- #196 : rattrapage du journal pour #166 à #194.

Reste à faire : recette manuelle FR/EN des écrans de licences et de l'avis 2FA
(#198, #200, #205 fusionnées par la fusion automatique avant recette) ;
activation de la 2FA admin en production ; M6d/M6e bloqués (prix, entité
facturante, opérateurs Mobile Money, règles d'essai à fournir) ; production
non vérifiée dans cette session.

## Recette locale des écrans d'administration (2026-11-25, #207, #208)

Recette Playwright sur la pile locale (directeur de démonstration rendu admin
plateforme en base LOCALE ; script non versionné `apps/web/recette-locale/`).

- **#207** : la page `/administration/licences` plantait pour tout admin
  plateforme depuis #200 (fonctions appelées côté serveur depuis un module
  "use client"), invisible en CI. Corrigé ; garde-fou Vitest
  `client-boundary.test.ts` (contre-épreuve faite). Type de licence traduit,
  libellé « Motif du renouvellement » distinct. Recette FR/EN, ordinateur et
  mobile : suspension, annulation sans envoi, conflit entre deux sessions,
  réactivation, renouvellement ; audit vérifié (aucune trace des demandes
  annulées ou refusées, chaîne valide).
- **#208** : `deploy/vps/compose.yml` ne transmettait pas
  KORA_PLATFORM_ADMIN_REQUIRE_MFA, le pool (KORA_DB_*), KORA_SLOW_REQUEST_MS
  ni les plafonds N-B6 : réglés dans `.env`, ils étaient ignorés en silence
  (l'activation de la 2FA admin n'aurait rien fait). Corrigé ; contrôle CI
  `scripts/check-compose-env.py`.
- Avis 2FA (#205) validé en recette : avertissement sans exigence, refus clair
  sur les trois pages avec exigence, accès aux dossiers intact.

Le prochain déploiement doit inclure #204, #207 et #208.

## Audit de suivi du 2026-11-27 (référence `71b2952`)

Prolongement de `AUDIT_SUIVI_20261109.md` : vérification des lots #195→#210,
cartographie de complétude par domaine, environnements, backlog dédoublonné
P0–P3 et tableau de pilotage (`AUDIT_SUIVI_20261127.md`).

- Vérifié dans le code : #202 (2FA admin exigible), #204 (requêtes lentes +
  pool), #207 (page licences + garde-fou client-boundary), #208 (passthrough
  compose + contrôle CI), #210 (preview embed, production inchangée). CI 9/9
  verte sur PR #210, couverture ≥ 90 % (#201).
- Constats principaux : PROD en retard sur main (#204/#207/#208 non déployés,
  action opérateur) ; aucun E2E Playwright licences admin (seuls modules) ;
  pipeline d'import arrêté après le précontrôle (prévisualisation,
  confirmation, brouillons transactionnels, annulation, inter-entreprises à
  construire) ; espace cabinet sans frontend ; facturation bloquée sur
  validation métier (tarifs, entité facturante, PSP).
- Pile de recette locale sans Docker rétablie après incident de bac à sable
  (venv corrompu, répertoires runtime PG manquants) ; version générique et
  paramétrable ajoutée au dépôt (`scripts/recette-sans-docker/`, PR séparée).
- Limites assumées : aucun accès VPS/REC, score de maturité = 78/100 justifié
  dans l'audit.

## IMP-1 du 2026-11-27 (référence `9907466`)

Rapport de précontrôle persisté et relu par pages (#214, branch
`feature/import-precheck-report`). Le rapport ne se perd plus en quittant
l'écran de dépôt et la revue dépasse les 200 premières anomalies.

- API : synthèse sur le batch (`precheck_*`, CHECK tout-rien), anomalies
  bornées à 1 000 dans `accounting_import_issues` (RLS tenant), migration
  0033 ; `precheck_and_persist` sérialise les précontrôles concurrents sur le
  verrou de ligne (idempotent) ; `GET .../precheck` relit par pages
  (autorisation + RLS à chaque lecture, batch expiré = 404).
- Web : `ImportIssuesView` + `loadMoreIssuesAction` — « Afficher plus
  d'anomalies » relit le rapport conservé ; le fichier source n'est jamais
  rechargé ni redéchiffré. i18n fr/en.
- Tests : 7 API (`test_import_report.py` : persistance, pagination,
  remplacement, plafond, isolation 404/403, expiration, bornes 422), 4 vitest,
  1 E2E paginé > 200 anomalies. CI 9/9 verte avant fusion.
- Recette sans Docker consolidée : `btree_gist` sous `kora_owner` (alembic le
  recrée), buckets S3 séparés pièces/sauvegardes, `/health/live`, lancement
  web sans `-p` (même PR, commit séparé).
- Aucune écriture créée : le pipeline s'arrête toujours avant la comptabilisation
  (IMP-2 reste le prochain lot).

Suivi : `AUDIT_SUIVI_20261127B.md` (maturité 82/100).

## IMP-2 du 2026-11-27 (branche `feature/import-confirm-drafts`)

Confirmation humaine d'un import → génération transactionnelle de brouillons.
Le pipeline d'import va désormais jusqu'au journal, sans jamais valider ni
numéroter automatiquement.

- API : `POST .../accounting-imports/{batch_id}/confirm` (`ENTRIES_WRITE`) ;
  service `confirm_staged_import` — redéchiffrement et empreinte avant
  transaction, parsing hors connexion, puis **une seule** transaction :
  brouillons (`create_draft`, `commit=False` nouveau paramètre, défaut
  inchangé), liens de traçabilité, marqueurs du batch, trace d'audit.
  Référentiel relu sous le verrou (`_catalog` + `ImportCatalog.check`) :
  journal désactivé ou période verrouillée depuis le dépôt → 422 sans écriture.
  Idempotence : verrou de ligne + `confirmed_at/confirmed_by_user_id/
  confirmed_entries` (CHECK tout-rien) ; second appel → 409.
- Modèle : `confirmed_*` sur `accounting_import_batches` ; table
  `accounting_import_entries` (migration 0034, RLS FORCE, clé composite vers
  `journal_entries`, CASCADE, une écriture n'appartient qu'à un batch).
  Aucune modification du modèle comptable existant.
- Web : `ImportConfirmSection` (bouton uniquement après précontrôle vert,
  état d'attente, panneau de confirmation avec comptes et lien vers les
  écritures), `confirmImportAction`, i18n fr/en.
- Tests : 8 API (`test_import_confirm.py`), 4 vitest, 1 E2E (brouillons
  visibles, `statut=POSTED` vide) ; suite API complète locale sans échec
  (3 segments), vitest 113/113, eslint, typecheck, build, contrat
  openapi↔schema.ts régénéré déterministe.
- Recette : pile rétablie après recyclage du bac à sable ; Mailpit autonome
  (`scripts` hors dépôt) pour `test_email_smtp.py` ; pytest exige
  `KORA_EMAIL_BACKEND=memory` (le `.env` de recette reste `disabled`).

Suivi : `AUDIT_SUIVI_20261127C.md` (maturité 85/100 ; IMP-3 déverrouillé).

## IMP-4 du 2026-11-28 (référence `6642a26`)

Isolation inter-entreprises du pipeline d'import prouvée de bout en bout
(#217, branche `test/imp4-import-cross-tenant-end-to-end`). Le même fichier
(SHA identique) déposé dans deux dossiers ne traverse jamais la frontière :
dépôt, précontrôle POST/GET et confirmation renvoient 404 au voisin, sans
jamais entraver le parcours du propriétaire (200 puis 409 au second appel).

- Test unique volontairement complet dans `test_import_confirm.py`
  (+58 lignes, aucun code produit modifié) : ids de batches et objets de
  stockage distincts malgré le SHA identique ; refus 404 croisés des trois
  routes (`precheck` POST/GET, `confirm`) dans les deux sens ; parcours
  complet de chaque dossier (précontrôle 200 `valid:true`, rapport 200
  `entries=2`, confirmation 200 `entries=2`, idempotence 409) ; sous RLS de
  chaque tenant, exactement 2 écritures `DRAFT` + 2 liens de traçabilité au
  bon `tenant_id`.
- Premier tour de CI 8/9 : échec `ruff format --check` (trois lignes vides
  avant le test), corrigé par `89f85e0` (une ligne supprimée) vérifié en
  local avec les outils du dépôt (ruff 301 fichiers, mypy 266). Second tour
  **9/9 vert** (run `46119608278`), fusion ensuite.
- Recette sans Docker : après recyclage du bac à sable, `pgdata` réanimé en
  recréant les répertoires runtime — dont `pg_logical/snapshots` et
  `pg_logical/mappings`, nouveaux pièges du copier-coller de `pgdata`.

Suivi : `AUDIT_SUIVI_20261128.md` (maturité 86/100 ; reste IMP-3 puis CAB-1).

## 2026-11-28 — IMP-3 : annulation d'un batch d'import non validé (#219 + #220)

Ref `5fad681` (main après fusion de #220 ; #219 fusionnée en `a944b29`,
base `f5df450`). Branche `feature/import-batch-cancel` puis
`feature/import-cancel-ui`.

- **Backend (#219)** : route `POST .../accounting-imports/{batch_id}/cancel`
  et service `import_cancel` — dépôt simple effacé (référence + objet
  chiffré, capacité libérée) ; batch confirmé : seuls les brouillons encore
  présents et encore `DRAFT` partent, lignes en CASCADE, pièces jointes
  détachées puis purgées après commit ; écriture validée → 409 intégral
  (contre-passation obligatoire) ; verrou de ligne du batch (sérialisation
  avec la confirmation, prouvée via `pg_locks`) ; reprise immédiate du même
  SHA sur un batch neuf ; audit `import.cancelled` (brouillons, lignes,
  confirmés) ; idempotence par disparition (404 ensuite). Aucune migration.
- **Contrat** : premier tour CI 8/9 — « Contrat d'API à jour » rouge comme
  attendu (nouvelle route) ; `openapi.json` + `schema.ts` régénérés
  (`f71087f`), second tour **9/9 vert**.
- **UI/E2E (#220)** : action serveur `cancelImportAction`, composant
  `ImportCancelSection` (avertissement définitif, bandeau compteur après
  annulation, 409 en alerte réessayable), libellés FR/EN, 5 tests vitest,
  parcours E2E complet (confirmer → annuler → journal vide → redéposer le
  même fichier → reconfirmer). Premier tour **9/9 vert**, fusion.
- **Tests backend** : 7 nouveaux (`test_import_cancel.py`) — dépôt libéré,
  brouillons supprimés (2 écritures / 4 lignes), refus après validation
  (rien d'entamé), reprise, isolation dossiers/lecteur, inconnu/expiré 404,
  sérialisation verrou. Local : ruff 303, mypy 268, pytest ciblé 58 verts
  (imports) + 88 verts (voisinage partagé) ; suite intégrale hors fenêtre
  du bac à sable, portée par le job API de la CI (couverture ≥ 90 %).
- Recette : `moto_server` lent à se lier (attente robuste ajoutée au
  script) ; cache d'identité SQLAlchemy dans un test (statut modifié hors
  session → `expire_all()` avant relecture).

Suivi : `AUDIT_SUIVI_20261128B.md` (maturité 87/100 ; reste CAB-1 puis
CAB-2 ; PROD-1 attend l'autorisation opérateur).

## 2026-11-29 — CAB-2 clôturé : écrans cabinet, parcours E2E, révocation et journaux d'audit (#236–#240)

Ref `b5e4a9e` (main après fusion de #240). Quatre PR fusionnées en
parallèle contrôlé, aucune régression : CI 9/9 sur chaque fusion.

- **#236 — révocation effective après renouvellement de session (CAB-2)** :
  les tests prouvent qu'une session révoquée ne survit pas à un
  renouvellement (chaîne de cookies `kora_at`/`kora_rt`, fraîcheur
  `exp - now > 60 s`).
- **#237 — écran de création d'un cabinet comptable (CAB-2)** : formulaire
  serveur, label `t.cabinets.name`, création via `POST /api/v1/firms`,
  retour portefeuille.
- **#239 — dossier client rattaché à son cabinet (CAB-2)** : création d'un
  dossier `company.firm_id` depuis l'espace cabinet.
- **#238 — parcours E2E cabinets** : création, membres (ajout/retrait via
  dialogue natif), interdits, états vides. Premier tour rouge **à cause du
  test, pas de l'app** : les 5 parcours naviguaient sans se connecter
  (proxy → 307 `/connexion`, champ jamais rendu) ; diagnostic par artefacts
  Playwright (rapport zip + trace : `newPage`→`goto` sans login, cookie
  absent), correction `1bfe91a` (`registerAndLogin` en tête de chaque
  parcours), second tour **9/9 vert**, fusion.
- **#240 — journaux d'audit du volet cabinet** : `firm.created`
  (`tenant_id NULL`, payload `{"nom"}`, acteur créateur) et
  `firm.member_added` (`{"user_id", "role"}`) lus via `bind_tenant(db,
  None)` ; un doublon d'ajout répond 409 **sans second événement**.
  Premier tour **9/9 vert** (le job API de la CI rejoue la suite intégrale
  sur la vraie base `kora_test`), fusion immédiate.

Recette : le bac à sable a recyclé pendant le diagnostic (perte du fichier
non commité d'audit, recréé à l'identique) ; Redis de recette
(`fakeredis TcpFakeServer`) refusait de se lier sur 63790 — port occupé par
un daemon setsid orphelin ; validation reportée sur le job API CI.

Suivi : `AUDIT_SUIVI_20261129.md`.

## 2026-11-29 — M6c10 : activation essai → payé, cycle commercial complet (#241, fusionnée 9/9)

Ref `ee326c7` (main après fusion de #241). Branche `feat/m6-license-activation` (base `cca7708`). Même gabarit que la
suspension (M6c6) et le renouvellement (M6c9) : aucune régression possible
(fichiers disjoints de #240).

- **Migration 0035** : `GRANT UPDATE (kind)` sur
  `commercial_license_periods` — colonne seule, symétrique de `suspended`
  (0032) ; dates, tenant, offre et DELETE toujours verrouillées (test de
  privilèges étendu : `kind=True`, tout le reste `False`).
- **Service `license_activation.py`** : conversion auditée sous RLS +
  verrou `FOR UPDATE` + relecture `populate_existing` ; motif obligatoire
  (3–500 car., partagé avec la suspension) ; déjà payé = succès sans effet
  ni audit (`False`) ; essai suspendu refusé (422, réactiver d'abord) ;
  irréversible (pas de retour paid → trial) ; **aucun paiement constaté**,
  aucune date ni offre modifiée ; audit `commercial.license_activated`
  (`previous_kind`, `kind`, `reason`) dans la chaîne du dossier.
- **Route** `PUT /platform/module-clients/{client_id}/licenses/{license_id}/activation`
  : admin plateforme (RBAC), IDOR par paire client+licence (404), double
  envoi idempotent (200 `changed:false`) ; test d'exposition des routes
  étendu après revue explicite (M6c10).
- **Contrat** : `openapi.json` + `schema.ts` régénérés (145 chemins).
- Premier tour de CI **7/8** : le job API (pytest intégral) a attrapé
  deux vraies fautes de test, l'app restait saine — la contrainte
  d'exclusion refuse deux périodes de mêmes dates sur un même dossier
  (deuxième seed du test idempotence → dates décalées) et la lecture
  d'audit de la chaîne du dossier exige le contexte de ce dossier
  (`bind_tenant` mémorise le tenant dans `session.info`, état qui survit
  au rollback SQL ; RLS fermée en contexte plateforme). Corrections
  `10437b4` + `c1296bf`, validées en local après réparation de la pile
  de recette (backend zombie en boucle CPU → redémarrage PG, base
  `kora_test` recréée, extension `btree_gist` rendue à `kora_owner`,
  GRANTs du bootstrap réappliqués) : **8/8 activation + 43/43
  voisinage licences** ; second tour **9/9 vert**, fusion.

## 2026-11-30 — Deux lots parallèles disjoints : écran d'activation (M6c10-UI) et outbox durable des emails (HYG-1/KF-22) (#254, #255)

Ref `1bb89d3` (main après fusions de #254 puis #255, chacune 9/9 avant
fusion). Deux PR lancées en même temps sur des fichiers complètement
disjoints (worker/email vs console web) : zéro conflit, zéro régression
croisée, arbitrage CI intégral sur chaque PR.

- **#254 — outbox durable (HYG-1, KF-22)** : chaque email préparé par le
  worker est doublé dans `email_outbox` (JSONB, même forme que la file
  Dramatiq) AVANT l'enfilage — une coupure de Redis entre commit et
  enfilage ne perd plus la notification. Migration **0036** (status
  pending/dispatched/dead, attempts, index status+created_at ; **ajout
  seul pour kora_app** : DELETE/TRUNCATE révoqués, la purge est un choix
  d'exploitation) ; service `email/outbox.py` (`record_pending`,
  `sweep_pending` : délai de sécurité 120 s, plafond 20 tentatives,
  `FOR UPDATE SKIP LOCKED`, lots bornés ; `mark_dispatched` idempotent) ;
  nouvel acteur `sweep_email_outbox` branché sur le tick du planificateur ;
  `deliver_email` confirme `dispatched` après envoi ; messages pré-outbox
  (sans `outbox_id`) restent livrables sans écriture. **Aucune route,
  aucun changement de contrat, aucun service `prepare_*` modifié.**
  Correctif de revue : les acteurs commitent explicitement les marqueurs
  (sinon rollback implicite à la fermeture de session = compteur perdu,
  attrapé par le test KF-22).
- **#255 — écran d'activation (M6c10-UI)** : bouton « Activer » sur les
  périodes d'essai de la console licences ; action serveur `activateLicenseAction`
  (PUT activation : idempotent côté API `changed:false`, suspendu → 422,
  aucun paiement enregistré) ; composant `LicenseActivationForm` (gabarit
  suspension : motif 3–500, confirmation native sur l'irréversibilité) ;
  note FR/EN « Réactiver la période avant de la convertir. » ; seed
  recette : **vagues consommables** « A Recette Licences Activation {n} »
  (nouvelle vague seulement si aucune période d'essai du préfixe reste
  disponible) ; parcours E2E de conversion définitive avec skip propre si
  la vague courante est déjà consommée. Contrat inchangé (route déjà dans
  `openapi.json`/`schema.ts` depuis #241).

Recette locale : pile sans Docker reconstruite après recyclage du bac à
sable — la roue `pgserver` ne livre plus `btree_gist` ; le module a été
**recompilé depuis les sources officielles 16.2** contre le `pg_config`
embarqué (le .so PGDG 16.15 était incompatible : symbole `pg_mblen_range`
absent du serveur 16.2). Validations : `test_email_outbox.py` **11/11**
dont le scénario KF-22 de bout en bout (file coupée → balayage → livraison
unique → confirmation durable), voisinage **87 verts** (worker, audit,
licences, emails ; les 2 erreurs `test_email_smtp` exigent Mailpit du
compose CI, préexistantes), vitest **13/13**, `tsc --noEmit` et eslint
verts, mypy strict **0 erreur**. CI : #254 et #255 **9/9**, fusions
`642039d` puis `1bb89d3`, CI post-fusion relancée.

Suivi : `AUDIT_SUIVI_20261130.md`.

## 2026-11-30 — Hotfix E2E : rendu différé de la liste des vagues d'activation (#257, fusionnée 9/9)

Ref `cb18074` (main après fusion de #257). Le run CI **post-fusion** de
`1bb89d3` a exposé une course au rendu que les CI des PR (#255, 9/9)
n'avaient pas vu : `allTextContents()` sur une page Server Component pas
encore rendue (Suspense) renvoie une liste vide **sans attendre** — le
parcours d'activation levait « Aucun dossier » alors que le seed avait
créé la vague (journaux du job). Correctif : collecte des noms pollée via
`waitForState` (8 s), délai élargi pour le contrôle « Type : Essai » +
bouton « Activer » (premier démarrage lent de la pile). Fichier unique
`administration-licences.spec.ts`, aucun code applicatif. Job E2E réel
vert sur la PR, fusion ; CI post-fusion relancée sur `cb18074`.

Leçon retenue : tout nouveau helper Playwright qui lit le DOM doit poller
comme les états d'écran existants — une lecture immédiate peut passer
plusieurs tours de CI (pile chaude) et n'éclater qu'au premier run sur
pile fraîche.

## 2026-11-30 — Tour parallèle : quatre PRs fusionnées sans conflit de contrat (#259, #260, #261, #262)

Ref `1e6f7a8` (main après les quatre fusions). Périmètres strictement
disjoints, contrat `openapi.json`/`schema.ts` intouché par les quatre lots
(le job « Contrat d'API à jour » passé 4 fois sans diff) :

- **#259** HYG-1 étape 2 (`80eb9a3`) : outbox écrite dans la transaction du
  jeton (`prepare_*` ne commettent plus le succès) et chemins 4D doublés
  durablement — une file Redis injoignable ne perd plus une relance ni un
  envoi de document. 2 tests nouveaux (atomicité tout-ou-rien ; relance
  perdue rattrapée par le balayage sur chaîne réelle).
- **#260** UX-2 (`9801083`) : 5 `loading.tsx` (PageSkeleton) sur les
  segments lourds — plus d'écran blanc sur balance/grand-livre/ventes/
  achats/trésorerie. Fichiers nouveaux uniquement.
- **#261** (`1e6f7a8`) : 6 fichiers de test vitest nouveaux sur les
  composants transverses (NavLink, SkipLink, DataTable, TableDensitySelect,
  ErrorScreen, EmailsDisabledNotice) — 16 assertions, aucun composant
  modifié. Le lot « e2e annulation d'import » prévu a été recalibré avant
  toute écriture : le parcours existait déjà dans `imports.spec.ts`.
- **#262** (`8cd5398`) : `docs/M6_QUOTAS_CADRAGE.md` — option recommandée
  (plafonds nullables par offre versionnée), garanties, découpage Q1/Q2/Q3,
  questions ouvertes opérateur. Rien d'implémenté, aucun seuil inventé.

Leçon de robustesse réaffirmée : le bac à sable a recyclé le working tree
en pleine session (modifications du lot A perdues et réécrites) — tout lot
est commité et poussé immédiatement après validation locale, la CI 9/9
arbitre avant fusion. Prochaine étape dev : arbitrage M6-quotas puis Q1 ;
P2.2 en lot web indépendant.

## 2026-12-02 — Connexion KFG V2 premium (#265, #266) et revalidation locale

PR #265 (`dff0eee`) : logo officiel KFG servi publiquement sans redirection
du proxy, test E2E de chargement. PR #266 (`9ea8892`, CI 9/9 verte) :
connexion V2 — texte « Kora Finance » retiré de l'en-tête public, sélecteur
FR/EN segmenté, sélecteur de thème compact, carte agrandie et rééquilibrée,
charte marine et or limitée à la page, bouton afficher/masquer le mot de
passe. Signature DSIG Consulting conservée. Authentification, routes,
Server Actions et traductions existantes inchangées (clés
`auth.showPassword` / `auth.hidePassword` ajoutées). Détail : `docs/STYLE_UI.md`
§10, lot 12.

Revalidation locale sur `9ea8892` (poste Windows) : eslint, tsc, vitest
140/140 et build OK sous Node 24. Playwright desktop + mobile : 90 réussis,
34 échecs, 8 ignorés avec 4 workers — dépassements de délai sur des écrans non
touchés, liés à la lenteur de Docker Desktop ; les 18 fichiers concernés
repassent à 69/69 (9 ignorés) avec `--workers=1`. Tous les tests de connexion
passent dès le premier passage.

Pièges du poste Windows (hors CI) : lancer `make` depuis la racine ; le
conteneur Playwright ne peut ni vider ni relire un `apps/web/test-results`
existant (EACCES) → le supprimer côté Windows ou passer `--output=/tmp/pw` ;
une pile Compose d'une autre session peut occuper les ports.

Reste : recette visuelle humaine (clair/sombre, téléphone, focus clavier) à
confirmer ici.

## 2026-12-02 — CI de main réparée, recette emails réels, déploiement VPS `d0d80dc`

**CI de main** : rouge depuis la fusion de #266 à cause d'un test daté
(`test_sales_reminders.py`, documents créés à J+30 = année suivante hors
exercice). #268 crée les documents avant le saut d'horloge ; CI verte.
#269 : `docs/DOSSIER_EXPERT_COMPTABLE.md` (grille de revue KF-15/KF-16 et
modèle de PV).

**Recette emails réels (pile locale)** : surcharge locale non versionnée
`compose.smtp.local.yml` (API, worker, scheduler) vers la boîte LWS
`infos@koro-finance.com` (`mail98.lwspanel.com:465`, TLS implicite ; le nom
`mail.koro-finance.com` présente un certificat `*.lwspanel.com` et serait
refusé). SPF et DMARC (`quarantine`) présents ; DKIM non vérifié. Validés :
vérification d'adresse, mot de passe oublié + notification de changement,
envoi de l'invitation. Restent : acceptation de l'invitation, facture PDF par
email, relance.

**Déploiement VPS** (51.75.248.4, serveur partagé, `~/kora-production`) :
production en `c0849da` (2026-11-22), 313 commits / 108 PR / 9 migrations
de retard. Préalables : 2FA activée sur l'unique administrateur plateforme,
`git pull --ff-only` avant `deploy.sh` (l'ancien script se mettait à jour en
cours d'exécution), `KORA_PLATFORM_ADMIN_REQUIRE_MFA=true`. Surcharge locale
`compose.kora-prod.yml` conservée (URL interne de l'API par nom de
conteneur). Résultat : `d0d80dc8f9b6` en ligne, schéma `0036`, sauvegarde
pré-migration vérifiée `kora-20261202T190255Z`, ligne `releases.log`.
Un second `deploy.sh` sur le même SHA fait que `rollback.sh` pointe
désormais sur `d0d80dc8f9b6` ; images `c0849da72ddd` encore présentes.

Préflight : timers `kora-freshness` / `kora-probe` jamais installés
(`install-backup-timer.sh` à relancer) ; sonde `/health/ready` en 307 car le
proxy commun ne publie que le web — route API à ajouter dans
`~/vps-proxy/sites/kora.caddy` avant d'activer la sonde.

Suite : favicon KFG (#270), supervision, domaine (`koro-finance.com`
existant ou `kora-finance.com` à acheter), emails en production après la
fin de la recette.

## 2026-12-07 — Programme Excellence 99 : audit, V07c (#385), accueil public L15a

Audit de `main` `ec93b7d` : #384 déjà fusionnée, aucune PR en erreur. Immobilisations
et analytique : services seuls (ni API de données ni écran) ; modules budgets,
analytique, immobilisations non livrés au catalogue ; pas de paie, de facturation
d'abonnement ni de page publique (`/` redirigeait vers `/dossiers`).

PR #385 (V07c, refs #352) : routes HTTP des exports budget, analytique (module requis)
et échéancier d'amortissement (module requis), bouton PDF/Excel sur l'écran Budgets,
ressource invalide refusée avant le quota. 491 tests pytest ciblés verts en local.

L15a (branche `feat/l15-landing-publique`) : accueil public FR/EN, robots et sitemap,
voir `docs/STYLE_UI.md` §10 lot L15a. Pile locale isolée : projet Compose `kora-audit`
(worktree `~/kora-audit`), jamais le projet `kora` de production.

### 2026-12-07 (suite) — V09c immobilisations utilisables, lien Budgets

#385 et #386 fusionnées par l'utilisateur. V09c : API HTTP du registre (module
`assets` livré, désactivé par défaut), écrans registre et échéancier FR/EN, export
PDF/Excel de l'échéancier depuis la fiche, groupe de navigation « Pilotage »
(Budgets — jusque-là sans aucun lien — et Immobilisations si module actif).
Tests : pytest 568 ciblés verts, vitest 162, E2E immobilisations (activation par
l'administrateur de recette puis création et export) vert desktop et mobile.
## 2026-12-07 — L15b : demande de démonstration

Branche `feat/l15b-demande-demo` depuis `main` `093393c`. Formulaire public
`#demo` sur l'accueil (FR/EN, fonctionne sans JavaScript), appels à l'action
« Demander une démonstration » (accroche, offres « Nous contacter », appel final).

API : `POST /api/v1/demo-requests` (202, limitation de débit par IP
`KORA_DEMO_REQUESTS_PER_MINUTE`=5, champ piège ignoré en silence, consentement
obligatoire, schéma strict), table plateforme `demo_requests` (migration 0046, sans
`tenant_id`, DELETE/TRUNCATE retirés au runtime), audit sans donnée personnelle.
Emails par le worker : accusé sans aucune donnée saisie, borné à 2 par adresse et
par 24 h (clé Redis hachée) ; notification interne à `KORA_SALES_EMAIL` si
renseignée (HTML échappé). Suivi plateforme : `GET /platform/demo-requests`,
`PUT /platform/demo-requests/{id}/status` (admin plateforme + 2FA selon réglage,
audité), écran `/administration/prospects`.

À décider : durée de conservation et purge des demandes (données personnelles),
texte de consentement et politique de confidentialité validés par DSIG.

## 2026-12-07 — V08c : comptabilité analytique utilisable

Branche `feat/v08c-analytique-ui` depuis `main` `fd19478` (#388 fusionnée).
Module `analytics` livré **désactivé par défaut** (comme `assets`), activé dossier
par dossier par l'administration plateforme. Routes `/companies/{id}/analytics` :
centres (liste, création auditée, code unique), lignes validées des classes 6 et 7
avec statut de ventilation (`pending_only`), ventilation d'une ligne au prorata de
poids entiers (plus forts restes, montant conservé, une seule ventilation par ligne,
409 sinon), lecture d'une ventilation, totaux par centre. Le grand livre n'est
jamais modifié (table séparée, sans UPDATE/DELETE pour le runtime).

Écran `/dossiers/{id}/analytique` : exercice, indicateurs, totaux par centre et
export PDF/Excel (route V07c), centres, lignes « à ventiler » avec formulaire de
poids sans JavaScript. Accueil public : immobilisations et analytique passent
« Disponible » avec la mention « sur activation ».

À valider par un expert-comptable guinéen : périmètre ventilable (classes 6 et 7
seulement), signe des totaux (débit - crédit), absence de modification d'une
ventilation enregistrée (correction à concevoir : contre-ventilation auditée).
## 2026-12-07 — Performance : accueil public sans squelette de chargement

Constat : `app/[lang]/loading.tsx` enveloppait aussi la page d'accueil. Même le HTML
prérendu au build (`.next/server/app/fr.html`) livrait le squelette, le vrai contenu
étant placé dans un segment `<div hidden>` révélé par script : page vide sans
JavaScript, affichage principal retardé, contenu moins lisible pour les robots.
Correction : suppression de ce `loading.tsx` racine, doublon de
`app/[lang]/(app)/loading.tsx` (l'espace connecté garde ses squelettes). Le titre et
le formulaire de démonstration sont désormais dans le HTML statique (FR et EN) ;
connexion, inscription et hors connexion inchangées (déjà rendues directement).
Garde-fou E2E : accueil affiché avec JavaScript désactivé.

## 2026-12-07 — V07d : budgets révisables, rythme et réalisé mensuel

Branche `feat/v07d-budgets-periodiques`. Migration **0047** : table
`expense_budget_revisions` (RLS forcée, runtime SELECT + INSERT seulement), contrainte
unique `(tenant_id, id)` ajoutée à `expense_budgets` pour la clé étrangère composite.
Le montant initial n'est jamais modifié ; le budget courant est la dernière révision
(lecture, écran et export PDF/Excel). Révision : `POST /budgets/{id}/revisions`
(motif 3–500 caractères, concurrence optimiste `expected_revision` → 409, exercice
ouvert, verrou de l'exercice, audit `expense_budget.revised` avec ancien et nouveau
montant). `GET /budget-actuals` étendu (additif) : `budget_id`, `revision`,
`prorata_budget` (linéaire en jours, `as_of` optionnel, défaut aujourd'hui UTC) et
`pace` (dépassé / rythme élevé / conforme). `GET /budget-actuals/monthly` : réalisé
par mois des comptes budgétés.

Écran Budgets : badge de rythme, « Budget à date », alerte de synthèse, révision
avec motif, tableau du réalisé mensuel ; saisie des montants en unités de la devise
(`parseAmount`) au lieu des « unités mineures ». Premier E2E des budgets.

À valider : le prorata linéaire ignore la saisonnalité (signal de pilotage affiché
comme tel) ; un budget mensualisé (phasage saisi) reste à concevoir.

## 2026-12-07 — L13 : panneau « Pilotage » du tableau de bord

Branche `feat/l13-pilotage-tableau-de-bord` (après V07d). Tableau de bord du dossier :
panneau Pilotage (exercice courant) qui réutilise les API existantes, sans nouvelle
route : budgets conformes / total avec tonalité (dépassé > rythme élevé > conforme),
lignes analytiques ventilées / total (module actif uniquement, lien filtré « à
ventiler »), immobilisations et base amortissable (module actif uniquement). Calcul
pur `lib/steering.ts` testé ; lectures sous `<Suspense>` ; une source en erreur masque
son seul indicateur (aucune valeur inventée). E2E : budgets et analytique vérifient
l'indicateur du tableau de bord.

## 2026-12-07 — V07e : saisonnalité des budgets (profil mensuel)

Branche `feat/v07e-budget-mensualise`. Migration 0048 `expense_budget_phasings` :
profils versionnés (poids relatifs, un par mois de l'exercice, 0 à 1 000 000, au
moins un non nul), RLS forcée, runtime sans UPDATE/DELETE. Service `set_phasing`
(verrou de l'exercice, exercice ouvert, concurrence optimiste, audit
`expense_budget.phased`). Répartition par plus forts restes (`allocate_amount`) du
montant courant : une révision conserve le profil. « Budget à date » = mois échus du
profil + prorata du mois en cours ; sans profil, prorata linéaire V07d inchangé.
API : `POST /budgets/{id}/phasings` ; `phasing_version` dans le suivi ; budget
mensuel, version et poids dans `/budget-actuals/monthly`. Web : formulaire « Répartir
par mois », tableau budget/réalisé mensuel (dépassement du mois en rouge). Signal de
pilotage uniquement, aucune écriture comptable.

## 2026-12-07 — V07e, V07f, L13b, V11b, V10b (lots parallèles)

- **V07e (#393)** : saisonnalité des budgets ; migration 0048 `expense_budget_phasings`
  (profils versionnés, audités, RLS forcée, runtime sans UPDATE/DELETE). Budget à date
  selon le profil ; sans profil, prorata linéaire V07d inchangé.
- **V07f (#395)** et **L13b (#394)** : section « Budget et réalisé mensuels » dans
  l'export budgétaire ; alerte « au-dessus du budget du mois » sur le panneau Pilotage.
  Empilées sur V07e, fusionnées par erreur dans la branche intermédiaire
  (`gh pr edit --base` en échec) puis portées dans `main` par #398.
- **V11b (#396)** : tests des droits d'offres et licences. Constat : les licences ne
  pilotent pas les modules (expiration, suspension, rétrogradation) ; seule la
  configuration plateforme le fait. Décision produit DSIG requise.
- **V10b (#397)** : reflow 360–1440 px et audit axe bloquant (noms accessibles,
  structure) sur budgets, Pilotage et formulaire de démonstration.

## 2026-12-07 — V08d : correction versionnée des ventilations analytiques

Branche `feat/v08d-correction-ventilation`. Migration 0049 :
`analytic_allocation_corrections` (version, motif ≥ 3 caractères, auteur) et
`analytic_correction_shares`, RLS forcée, runtime SELECT/INSERT seulement. La
ventilation initiale n'est jamais modifiée ; la ventilation courante est la dernière
correction, sinon l'initiale (totaux, lecture, export). Exercice clôturé : correction
refusée ; correction identique refusée ; concurrence optimiste (409) ; audit
`analytic_allocation.corrected` (de/vers). Grand livre intact. Web : « Corriger la
ventilation » avec motif ; identifiants de champs uniques par ligne (corrige des
`id` dupliqués entre lignes dans le formulaire de ventilation). Décision prise sans
règle comptable nouvelle : la comptabilité analytique est un outil de gestion,
hors grand livre ; à confirmer par l'expert-comptable.

## 2026-12-09 — Phase 7, lot 7A : lecture assistée des pièces (passerelle IA DSIG)

Plan approuvé le jour même. Branche `feat/kora-7a-lecture-pieces-ia`, API seule
(l'écran viendra en 7A-2). Désactivée par défaut (`KORA_AI_READING_ENABLED`) :
aucun appel réseau sinon. `POST /companies/{id}/attachments/{aid}/reading`
(entries:write, 202) met en file `read_attachment` ; le worker déchiffre la
pièce, l'envoie à la passerelle IA DSIG (`/v1/documents/extract`, OCR local,
nom de fichier générique, bibliothèque standard : aucune dépendance ajoutée),
puis enregistre le texte reconnu (borné), la confiance (entier) et des
**suggestions** déterministes (dates, montants GNF en chaînes ; ni téléphone ni
numéro de facture). `GET …/reading` (entries:read) les relit. Une lecture par
pièce, relance d'un échec, aucune transaction ouverte pendant l'appel.
Migration 0051 : `attachment_readings` (RLS forcée, SELECT/INSERT/UPDATE pour
`kora_app`, FK composite vers la pièce du même dossier, cascade) et unicité
`attachments (tenant_id, id)`. Règle de phase 7 testée : la lecture ne crée ni
ne modifie aucune écriture (parcours complet + garde-fou d'imports).
Vérifié en local (poste sans Docker) : ruff, ruff format, mypy strict (seule
erreur : `os.mkfifo` de test_backup.py sous Windows, antérieure), 29 tests sans
base (`--noconftest`, vrai serveur HTTP local), contrat OpenAPI et
`schema.ts` régénérés (openapi-typescript 7.13.0). Tests avec base
(`test_ai_lecture_pieces.py`, isolation, `alembic check`) : **en CI uniquement**.
Non activé : activation subordonnée à la qualification OVH de la passerelle, à
l'ajout des variables `KORA_AI_*` aux Compose et à une décision DSIG (données
comptables de clients envoyées à un service DSIG distinct).

## 2026-12-30 — 7I v2 : le dossier lui-même écarté de la fiche tiers

- Essai sur la démo (37c606c) : signature d'e-mail parfaite ; sur un en-tête de facture
  reçue, qwen3:8b a proposé le destinataire (« Djouma Distribution », le dossier) comme
  contact du fournisseur.
- `partner_drafting.drop_own_company` / `is_own_company` : nom ou contact dont tous les mots
  significatifs (formes juridiques ignorées) appartiennent à la raison sociale ou au nom
  commercial du dossier → champ vidé, notes `nom_est_le_dossier` / `contact_est_le_dossier`
  (FR/EN). Le nom du dossier n'est pas envoyé à l'IA : comparaison faite par Kora après l'appel.
- Ni schéma ni consignes modifiés : registre DSIG inchangé.
- 3 tests v2 ; 60 tests sans base OK, ruff, mypy.
## 2026-12-30 — 7H v3 : quantités et prix retrouvés par Kora

- Essai v2 sur la démo (37c606c) : TVA 18 % retenue par Kora, mais qwen3:8b laisse
  encore vides des quantités (« 3 tables », « 2 jours ») et un prix (« 600 000 GNF »).
- `sales_drafting.quantity_from_text` / `price_from_text` : seulement quand l'IA laisse le
  champ vide ; quantité = l'unique nombre sans devise ni % suivi (≤ 4 mots) d'un mot de
  la désignation ; prix = l'unique montant suivi d'une devise entre la désignation et la
  ligne suivante ; jamais avec TTC ni « total ». Notes `quantite_reprise_du_texte`,
  `prix_repris_du_texte` (FR/EN). Valeur de l'IA absente de la phrase : toujours non reprise.
- Ni schéma ni consignes modifiés : registre DSIG inchangé (pas de script Contabo).
- 6 tests v3 ; 74 tests sans base OK, ruff, mypy.
## 2026-12-30 — SCA : avis npm du 30-12 corrigés

- `npm audit` (CI SCA) rouge sur toutes les PR : js-yaml (GHSA-2xrw-5p2q-h55j, haute, via
  @redocly/openapi-core), minimatch (GHSA-p9q2-3w37-w9wr, -49wm-jrhm-7jr8, -2mvf-44v5-7m6v),
  postcss-selector-parser (GHSA-67xj-gfww-g738).
- `npm audit fix --package-lock-only --ignore-scripts` (Node 24) : dépendances transitives
  seulement, montées de correctif/mineures ; package.json inchangé ; 0 vulnérabilité.

## 2026-12-31 — 7H v4 : « un site web » = quantité 1

- Premier essai réel en production : « facture de creation d'un site web de 11000000gnf »
  → prix repris, mais quantité laissée à saisir (aucun chiffre devant la désignation).
- `quantity_from_text` : article singulier (un, une, a, an, one) juste avant un mot de la
  désignation = 1, seulement si la phrase ne contient aucun autre nombre nu (sans devise
  ni %) ; une quantité du modèle hors phrase est gardée seulement si la phrase la confirme.
- 4 tests `test_v4_*`. Logique côté Kora seulement : pas de changement de registre Contabo.

## 2026-12-31 — Rôles métier du dossier (commercial, achats, caisse, paie)

- Demande de l'utilisateur : plusieurs types d'utilisateur. Cinq rôles ajoutés à
  `COMPANY_ROLES` : `PME_COMMERCIAL`, `PME_ACHETEUR`, `PME_APPROBATEUR`, `PME_CAISSIER`,
  `PME_RH` (matrice dans `tenancy/permissions.py`, `docs/PERMISSIONS.md` régénéré).
- Aucun rôle métier n'a members:manage, audit:read, entries:write/post, exercices,
  plan comptable/taxes en écriture, fiche entreprise en écriture ni dossier de
  financement. Séparation des tâches achats : l'acheteur crée et paie sans approuver,
  l'approbateur approuve sans créer ni payer.
- Points assumés : `sales:manage` inclut l'enregistrement des encaissements clients
  (le commercial encaisse, le caissier non) ; `purchases:manage` inclut les paiements
  fournisseurs (l'acheteur paie) ; `treasury:manage` crée l'écriture validée des
  dépôts/retraits/frais et permet le rapprochement (le caissier les passe).
- Migration 0080 : contraintes `role_valid` de `company_memberships` et `invitations`
  remplacées ; retour arrière refusé tant qu'un rôle métier est attribué.
- Web : `lib/company-roles.ts` (liste unique, valeur inconnue → lecture seule),
  libellés FR/EN, aide « Ce que chaque rôle peut faire » dans Paramètres →
  Utilisateurs, profil d'accueil `metier` (modules autorisés seulement).
- Tests : matrice de bout en bout étendue aux 5 rôles (`test_matrice_des_permissions`,
  recherches de préparation faites avec le propriétaire du dossier),
  `test_roles_metier.py` (invariants sans base), vitest cockpit/actions/rôles.

## 2026-12-31 — Permission `sales:collect` : le caissier encaisse

- Décision de l'utilisateur (PR #620) : le caissier doit pouvoir encaisser une facture.
- Nouvelle permission `sales:collect` (« enregistrer et supprimer les encaissements
  clients, les affecter, rembourser un trop-perçu »), distincte de `sales:manage`
  (création, émission, annulation des devis/factures/avoirs).
- Routes passées de `sales:manage` à `sales:collect` : `POST /payments`,
  `DELETE /payments/{id}`, `POST /payments/{id}/allocations`,
  `POST /payments/{id}/refund`, `DELETE /payment-refunds/{id}`. La comptabilisation
  (`…/entry`) reste `entries:post`.
- Accordée à dirigeant et administrateur de cabinet (toutes permissions), comptable et
  collaborateur de cabinet, commercial, caissier. Le caissier ne crée, n'émet ni
  n'annule aucun document. Aucune migration (permissions dans le code).
- Web : vue Encaissements et actions du tableau des règlements sur `sales:collect`.
- Tests : sonde `sales:collect` dans la matrice de bout en bout, garde des routes et
  liste des rôles encaisseurs (`test_roles_metier.py`), vitest du tableau des règlements.

## 2026-12-31 — A11 : corpus et outil de qualification des modèles

- `kora/ai/qualification/` : 127 cas FICTIFS (dossier « Kankan Négoce SARL », GNF, FR et
  quelques EN) sur les huit schémas du registre DSIG (pièces 25, relevés 15, questions 18,
  revue 8, relances 8, saisie guidée 20, ventes 18, tiers 15), vérité champ par champ et
  champs à laisser vides (non-invention) ; pièges : TVA absente, montants collés, OCR
  bruité, > 2^53, nom du dossier, injection, ambiguïtés.
- `python -m kora.scripts.qualification liste | executer | rapport` : vrai chemin Kora
  (consigne + schéma du module, `provider.structured`, contrôle du module), pause entre
  cas, tranches, délai d'appel, durée maximale, reprise par `resultats.jsonl`, arrêt
  propre sur signal ; rapport Markdown (exactitude par schéma et par champ,
  non-invention, refus à tort, fausses acceptations, p50/p90, jetons) recalculé depuis
  les réponses brutes. Aucune base lue ni écrite.
- `tests/test_a11_qualification.py` (sans modèle ni base) : empreintes des consignes =
  registre, réponses parfaites écrites à la main pour chaque famille (vérité atteignable),
  notation, reprise, erreurs, arrêt, rapport, commandes.
- Rapport 07 §7 (commande, durée estimée, coordination). **Aucune exécution réelle** :
  elle se fera sur la démo, hors heures d'usage, après accord et en prévenant GSP/DSIG.
## 2026-12-31 — A12 : supervision du moteur IA par Kora

- Planificateur : sonde `GET /readyz` de la passerelle (même sonde que l'état des agents,
  aucune clé, aucune redirection, 3 s) toutes les `KORA_AI_MONITOR_INTERVAL_SECONDS`
  (300 par défaut) ; l'horloge bat au plus court des deux intervalles, les balayages
  métier gardent le leur (`tick_seconds`, `scans_due`).
- `ai_engine_probes` (migration 0081) : donnée plateforme sans `tenant_id` ni RLS, comme
  `demo_requests` ; état générique (prêt, pas prêt, injoignable) et durée, jamais d'URL ni
  d'erreur brute ; purge par lots au-delà de 30 jours ; TRUNCATE retiré au rôle applicatif.
- Bascules (`monitor.decide`) : tombé après `KORA_AI_MONITOR_FAILURE_THRESHOLD` échecs
  consécutifs (3), rétabli à la première sonde prête ; une alerte par bascule, décision
  sérialisée par verrou consultatif ; e-mails FR/EN aux administrateurs plateforme actifs
  par l'outbox durable, dans la transaction de la ligne de bascule.
- `GET /api/v1/platform/ai-engine/availability` (administration plateforme, 2FA selon
  réglage) et écran `/administration/moteur-ia` : disponibilité 24 h / 7 jours, durée
  médiane et maximale des sondes, 10 dernières pannes.
- Supervision active seulement si `KORA_AI_GATEWAY_URL` est renseignée ;
  `KORA_AI_MONITOR_ENABLED=false` la coupe. Hors Kora (non fait) : supervision du tunnel,
  du relais TLS et de Contabo côté serveurs.

## 2026-12-31 — A09 : questions sur les pièces du dossier (recherche plein texte)

- Choix validé par l'utilisateur : A09 sans bge-m3 ni pgvector (pgvector absent de la base
  de production). Recherche plein texte PostgreSQL (`to_tsvector('simple',
  unaccent(text))`, requête par préfixes) sur `attachment_readings.text` du dossier, sous
  RLS ; 5 pièces au plus, 6 passages de 500 caractères au plus envoyés à l'IA.
- `ai/doc_answering.py` (pur) : mots de la question sans accents ni mots vides, passages,
  consigne, contrôle (citations inconnues retirées ; réponse écartée sans source ou avec
  un chiffre absent des passages cités ; aucun appel si rien n'est trouvé).
- `attachments/ai_questions.py` + `api/v1/ai_doc_questions.py` (POST 202 / GET, permission
  `entries:read`, module IA), acteur `answer_doc_question`, migration 0082
  (`ai_doc_questions`, RLS forcée, extension `unaccent`), parente 0081 (supervision
  A12).
- Schéma DSIG `kora.doc_answer` v1 : registre régénéré ; script Contabo à lancer par
  l'utilisateur avant tout usage en dsig.
- Web : encart « Question sur vos pièces » sur la page Assistant, sources cliquables
  (pièce + écriture). Tests : 16 sans base, 6 API (CI), 6 vitest.
- Corpus A11 : 8 cas `kora.doc_answer` (`corpus/pieces_questions.py`, adaptateur sur le
  vrai chemin Kora) ; 135 cas sur neuf schémas, rapport 07 §7 mis à jour.

## 2027-01-01 — A09 : nombres écrits en lettres dans les pièces

- Essai réel sur la démo (qwen3:8b) : « Quel est le préavis pour résilier le bail ? » →
  réponse refusée `chiffre_non_trouve`, le bail disant « trois mois » et la réponse « 3 ».
- `doc_answering.check` : les nombres écrits en lettres dans les extraits cités (FR/EN,
  mots entiers : un…seize, vingt…soixante, cent) comptent comme présents ; un autre
  chiffre reste refusé ; « dixième », « trentaine » ne comptent pas.
- 3 tests. Logique Kora seulement : pas de changement de registre Contabo.

## 2027-01-01 — Test de retour à 0008 robuste aux rôles métier

- `test_migration_ferme_un_contournement_reproduit_sur_0008` : le `downgrade` était hors du
  `try` ; bloqué par la garde de 0080 (rôle métier laissé par un autre test), il laissait
  la base sur un schéma partiel → cascade de 473 erreurs (vu sur #626).
- Le retour passe dans le `try` (remontée à head toujours faite) ; les rôles métier sont
  mis de côté (lecteur) le temps du test puis restaurés à l'identique. Assertions inchangées.

## 2027-01-01 — Numéro complet dans les écrans de ventes (#630)

- API : `display_number` (« FAC-2027-00042 », année de début d'exercice) ajouté à
  `DocumentOut`/`DocumentDetailOut`, `OverdueItemOut` et `ReminderDraftOut`. Calcul par
  `sales.pdf.display_numbers` (une requête pour une liste, même fonction que le PDF,
  les e-mails et les exports) ; None pour un brouillon.
- Web : `salesDocNumber()` remplace les raccourcis `FAC-42` (liste, formulaires, règlements,
  relances, brouillons IA, échéanciers).
- Tests : liste, détail et factures échues = numéro du PDF pour un exercice civil et un
  exercice décalé ; brouillon sans numéro ; brouillons IA citent le numéro complet.
- Reste : les achats (`FACH-42`) gardent le raccourci — même traitement à faire.
## 2027-01-01 — Numéro complet dans les écrans d'achats (#630, volet achats)

- API : `display_number` (« FACH-2027-00042 ») sur `PurchaseDocumentOut` et sur les factures
  d'un bon de commande ; calcul groupé `purchases.service.display_numbers` (même
  `format_document_number` que l'écriture comptable).
- Web : `purchasesDisplayNumber()` préfère le numéro complet (liste, règlements, formulaires,
  détail du bon de commande).
- Tests : détail et liste = référence de l'écriture d'achat ; vitest du libellé.
