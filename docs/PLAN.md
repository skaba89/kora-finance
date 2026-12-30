# Plan de livraison Kora Finance

Plan validé par l'utilisateur le 2026-10-23. Cahier des charges : `docs/CAHIER_DES_CHARGES.md`.
Chaque phase se termine par : CI verte, build OK, `CLAUDE.md` et `worklog.md` à jour,
résumé livré/restant. Les phases 1 et 2 sont découpées en sous-livrables testables ;
les phases suivantes sont détaillées au moment de les démarrer.

## Phase 0 — Fondations du dépôt ✅
Monorepo, docker-compose, CI bloquante, linters, harnais de tests (pytest sur vrai
Postgres, Vitest, Playwright), `CLAUDE.md`, `worklog.md`.
- Critère : `docker compose up` démarre la pile ; un test cassé fait échouer la CI.

## Phase 1 — Socle ✅ (2026-10-23)
Auth (JWT + refresh tokens rotatifs avec détection de réutilisation, 2FA TOTP,
verrouillage après N échecs), rate limiting, tenants + memberships + RBAC 7 rôles,
création d'entreprise (RCCM, NIF, forme juridique, devise), exercices, plan SYSCOHADA
révisé préchargé et personnalisable, taxes paramétrables datées, journal d'audit chaîné
SHA-256, squelette PWA fr/en.
- Tests cross-tenant sur 100 % des routes.
- Une ligne d'audit altérée en base est détectée par le vérificateur.
- Le N-ième mot de passe erroné verrouille le compte.
- Matrice rôle × permission entièrement testée.

## Phase 2 — Comptabilité générale et états financiers
Journaux, saisie en partie double, saisie guidée, pièces jointes, lettrage, verrouillage
de période, clôture/réouverture, à-nouveaux, balance, grand livre, bilan, compte de
résultat, TFT, exports PDF/Excel, saisie hors-ligne des brouillons.
- Tests par propriétés : aucune séquence d'opérations ne produit de déséquilibre.
- Bilan actif = passif ; résultat du CR = résultat du bilan.
- Les à-nouveaux reproduisent exactement le bilan de clôture.
- Jeu de données de référence validé par un expert-comptable.

Découpage (2026-10-24) :
- ✅ **2a** Journaux, écritures en partie double (brouillon → validée), numérotation sans
  trou par journal et exercice, écritures validées immuables (contre-passation), saisie web.
- ✅ **2b** Balance générale et grand livre (agrégats SQL paginés).
- ✅ **2c** Lettrage des comptes de tiers.
- ✅ **2d** Verrouillage de période, clôture / réouverture d'exercice, à-nouveaux.
- ✅ **2e** Bilan et compte de résultat (référentiel d'affectation versionné, à valider par un expert).
- ✅ **2e-bis** Tableau des flux de trésorerie, méthode directe (arbitrage : `docs/ARBITRAGE_COMPTABLE.md`).
- ✅ **2f** Exports PDF et Excel.
- **2g1** Pièces justificatives (stockage S3 chiffré). ✅
- **2g2** Saisie guidée pour non-comptables (« j'ai payé une facture », « j'ai reçu un paiement »). ✅
- **2g3a** ✅ Saisie hors connexion (libre et guidée) avec synchronisation en brouillons.
- **2g3b** Photos de pièces justificatives prises hors connexion — livrée en PR (L3, 2026-12-15) : chiffrées sur l'appareil, jointes au brouillon à la synchronisation.
- **2h** ✅ Tableau de bord (indicateurs, trésorerie par compte, évolution mensuelle, raccourcis) et accueil direct (2026-10-27).

Ordre validé le 2026-10-27 : tableau de bord, puis phases 3 → 8 dans l'ordre.

## Phase 3 — Trésorerie, Mobile Money et rapprochement
Comptes bancaires, caisses, portefeuilles (adaptateur par opérateur), import CSV/Excel
avec détection du format (PDF au cas par cas, limites signalées explicitement),
rapprochement avec score de confiance et validation manuelle, frais et retraits,
prévisionnel 30/60/90 jours.
- Précision/rappel du rapprochement mesurés sur des relevés réels anonymisés.
- Réimport du même relevé = zéro doublon.
- **3E — Prévisionnel 30/60/90 jours** ✅ (2026-11-12, branche `feature/kora-cashflow-forecast` :
  moteur OBSERVE + ENGAGE + ESTIME à trois scénarios, détection de tension, instantanés
  figés comparables au réalisé, exports PDF/Excel audités, page mobile-first fr/en ;
  arithmétique 100 % entière, aucun flux futur inventé).

## Phase 4 — Ventes et achats
Devis, factures, avoirs à numérotation sans trou, PDF avec mentions légales, envoi
email/WhatsApp, relances, balance âgée.
- 100 créations concurrentes = 100 numéros consécutifs.
- **4A — Référentiel des tiers** ✅ (2026-11-13, branche `feature/kora-4a-referentiel` :
  table `partners` (client et/ou fournisseur, jamais supprimé, nom unique insensible à la
  casse), mentions obligatoires des factures dès la fiche (NIU/NCC ou NIF, RCCM, adresse),
  comptes de tiers par défaut 411x/401x validés par le service, RLS par dossier,
  permissions `partners:read`/`partners:manage`, page fr/en avec recherche, filtres et
  désactivation ; créer ou modifier un tier n'écrit rien en comptabilité).
- **4B — Devis, factures et avoirs à numérotation sans trou** ✅ (2026-11-14, branche
  `feature/kora-4b-factures` : migration 0017 `document_sequences`/`sales_documents`/
  `sales_document_lines`, compteur verrouillé FOR UPDATE et incrément dans la même
  transaction que l'émission — 100 émissions concurrentes = 100 numéros consécutifs
  testés sur PostgreSQL réel, ROLLBACK après échec post-incrément = compteur restauré ;
  brouillons jamais numérotés, annulation numéro conservé, avoir annulateur ;
  mentions légales figées dans des instantanés JSONB à l'émission ; permissions
  `sales:read`/`sales:manage`, page Ventes fr/en ; aucun chemin n'écrit en
  comptabilité — l'intégration est la Phase 4E).
- **4B-bis — PDF conforme des documents de vente** ✅ (2026-11-15, branche
  `feature/kora-4b-bis-pdf` : PDF des documents numérotés rendu exclusivement depuis
  les instantanés figés (émetteur, tier, taux datés, montants) — raison sociale,
  NIU/NCC, RCCM, adresses, HT / TVA / TTC décomposés par taux, référence de
  l'exercice, timbre des documents annulés/refusés, mention « Annule et remplace »,
  numéro d'affichage FAC/DEV/AV-année-00042 ; route API `sales:read` avec quota
  d'exports et audit `sales_document.exported`, bouton PDF fr/en via BFF ;
  **règle dure à l'émission** : facture et avoir refusent de naître sans NIU/NCC et
  adresse du client, NIF et adresse de l'émetteur — le devis reste averti ;
  corrections d'hygiène : registre Alembic complet (`alembic check` rétabli) et
  `uv.lock` réaligné).
- **4C — Règlements clients et lettrage commercial** ✅ (2026-11-17, branche
  `feature/kora-4c-reglements-lettrage` : migration 0018 `sales_payments`/
  `sales_payment_allocations` (RLS, FK composites), règlement = encaissement
  affecté à une ou plusieurs factures émises du même tier, montant recalculé =
  somme des affectations, solde restant dû TTC − affectations − avoirs partiels
  émis calculé en lecture (aucun statut dérivé stocké) ; contrôle du solde sous
  verrou FOR UPDATE des factures, ordre trié sans interblocage — 20 règlements
  concurrents de 1 000 sur TTC 10 000 = 10 succès + 10 refus, somme lettrée
  exactement 10 000 ; interlock : une facture lettrée ne s'annule pas (règlements
  à supprimer d'abord, journalisés) ; routes `/payments` et `/receivables/aging`
  (balance âgée en cinq buckets à date arbitraire), `DocumentOut` enrichi
  additivement (`outstanding_ttc`, `payment_status`) ; permissions
  `sales:read`/`sales:manage` réutilisées, audit `sales_payment.created`/`deleted`,
  zéro écriture comptable (4E à venir) ; page Ventes fr/en : solde dû, règlements,
  formulaire d'encaissement Mobile Money en tête, balance âgée).
- **4D — Relances de factures échues** ✅ (2026-11-17, branche
  `feature/kora-4d-relances` : migration 0019 `sales_reminders` (RLS forcée, FK
  composites, unicité (dossier, facture, jour du rappel)) ; une relance vise une
  facture ÉMISE, ÉCHUE (échéance passée à la date du rappel) et non soldée
  (même calcul du solde qu'en 4C) ; le niveau (1re, 2e, 3e relance…) est compté
  par le service sous verrou FOR UPDATE de la facture — jamais saisi ; deux
  courses concurrentes se sérialisent sur le verrou : 20 relances concurrentes
  le même jour = 1 création + 19 refus 409 ; relance immuable (aucune
  suppression ni modification — le contrat n'expose que GET/POST) ; l'email
  français au client part dans le worker (jamais pendant la requête) : une panne
  de la file n'annule pas la relance, `email_queued` porté par la réponse et
  renvoi journalisé depuis l'historique ; adresse destinataire figée à l'envoi
  (traçabilité) ; routes `/receivables/overdue` (candidates : retard, historique,
  email du tier), `/reminders` et `/reminders/{id}/resend`, `DocumentOut`
  enrichi additivement (`reminders_count`) ; WhatsApp : évolution future (canal
  borné à EMAIL par CHECK) ; zéro écriture comptable (4E à venir) ; page Ventes
  fr/en : factures échues candidates, formulaire de relance (message
  personnalisé facultatif), historique avec renvoi).
- **4D-bis — Envoi du document de vente par email avec son PDF** ✅ (2026-11-18,
  branche `feature/kora-4d-bis-email-document` : migration 0022
  `sales_document_emails` (RLS forcée, FK composites, envoi immuable) ; un envoi
  vise un document numéroté (facture/avoir ÉMIS, devis envoyé/accepté/refusé) —
  un brouillon n'a ni numéro ni PDF (409), une facture annulée ne part pas (409)
  et un envoi déjà en file pour une facture annulée entre-temps est abandonné
  dans le worker sans réessai ; destinataire = adresse explicite de la demande,
  sinon l'email de la fiche du tier (sans l'un ni l'autre : refus clair) ;
  contrairement à la relance (4D), pas d'unicité quotidienne — le client peut
  redemander l'exemplaire, chaque envoi est enregistré et journalisé
  (`sales_document.emailed`) ; le PDF joint est rendu dans le worker depuis les
  instantanés figés à l'émission (4B-bis, jamais les fiches vivantes) ;
  `OutgoingEmail` porte désormais des pièces jointes (base64 dans la file JSON,
  réhydratation dans le worker) ; routes `POST /sales/{id}/email` et
  `GET /sales/{id}/emails` (contrat 113→115 chemins, 188→192 schémas, pur
  ajout), permissions `sales:manage` (envoi) et `sales:read` (historique) ;
  gabarit d'email fr/en ; aucune écriture comptable (garde-fou retesté) ; page
  Ventes fr/en : carte « Envoyer un document par email » (document, destinataire
  facultatif, message facultatif) avec renvoi possible).
- **B2 — Relances automatiques configurables** ✅ (2026-11-19, branche
  `feature/kora-b2-relances-auto` : Phase B lot 2 de la mission DataSphere ;
  migration 0023 `sales_reminder_policies` (RLS forcée, UNE politique par
  dossier — upsert audité `sales_reminder_policy.updated`) et
  `sales_reminders.created_by_user_id` rendu nullable (origine système) ;
  échéancier d'escalade `offsets_days` — 1 à 6 seuils, entiers 1..365,
  strictement croissants, ex. [1, 7, 15] = 1re relance à J+1, 2e à J+7, 3e à
  J+15 ; le planificateur (`python -m kora.worker.scheduler`, service compose
  `scheduler`, `KORA_REMINDER_SCAN_INTERVAL_SECONDS` 3 600 s) enfile un
  balayage (`scan_automatic_reminders`, fan-out depuis `companies` hors RLS)
  qui exécute la politique de chaque dossier sous tenant lié
  (`run_reminder_policy`, échec fermé) ; réutilise TOUTES les règles 4D :
  facture ÉMISE/ÉCHUE/non soldée, niveau compté sous verrou FOR UPDATE,
  unicité (dossier, facture, jour) — un balayage doublé ou une relance
  manuelle du même jour ne crée jamais de doublon, rattrapage d'un niveau par
  jour, arrêt au dernier seuil ; re-contrôles sous verrou (statut, échéance,
  solde, email) avec points de sauvegarde par relance ; audit
  `sales_reminder.auto_created` (origine "automatique", auteur NULL) ;
  routes `GET/PUT /reminders/policy` (contrat 115→116 chemins, 146→148
  opérations, 192→194 schémas, pur ajout) ; aucune écriture comptable
  (garde-fou retesté) ; page Ventes fr/en : carte « Relances automatiques »
  (lecture pour tous, réglage `sales:manage`).
- **4E — Intégration comptable des ventes** ✅ (2026-11-18, branche
  `feature/kora-4e-comptabilisation` : migration 0020 colonnes de liaison
  `sales_documents.entry_id` et `sales_payments.entry_id` (FK composites RESTRICT
  vers `journal_entries`, NULL tant que non comptabilisé) ; la comptabilisation
  est un **acte explicite du comptable** (permission `entries:post`), jamais
  automatique — aucune émission, aucun règlement, aucune relance n'écrit en
  comptabilité (garde-fou maintenu et retesté) ; facture émise → écriture
  validée du journal des ventes (débit 411x au TTC, crédit du compte de produits
  701 choisi au HT, crédit du compte collecté de chaque taux — 4431 pour la TVA
  normale), avoir → écriture inverse, règlement → écriture du journal de
  trésorerie selon le mode (571 caisse au journal CA, 521 banque aux journaux
  BQ/MM) créditée au compte de tiers ; comptes résolus dans le plan du dossier :
  compte client par défaut de la fiche (411x), sinon 411 ; la date de l'écriture
  est le fait générateur (issued_on / paid_on) — exercice ouvert exigé (refus
  dans un exercice clôturé ou verrouillé) ; montants issus des instantanés
  d'émission, jamais recalculés ; 20 comptabilisations concurrentes de la même
  facture = 1 écriture + 19 refus 409 (verrou du document) ; interlocks : un
  règlement comptabilisé ne se supprime qu'après contre-passation de son
  écriture, une facture comptabilisée ne s'annule qu'après contre-passation ;
  routes `POST /sales/{id}/entry` et `POST /payments/{id}/entry`, `DocumentOut`/
  `PaymentOut` enrichis additivement (`entry_id`) ; taux sans compte collecté
  refusé avec un message clair ; page Ventes fr/en : badge « Comptabilisée » et
  bouton Comptabiliser sur les documents émis et les encaissements).
- **4F — Achats : factures fournisseurs, décaissements et lettrage** ✅ (2026-11-18,
  branche `feature/kora-4f-achats` : miroir complet du cycle de vente appliqué aux
  dépenses — migration 0021 `purchase_documents`/`purchase_document_lines`/
  `purchase_payments`/`purchase_payment_allocations` (RLS forcée, FK composites,
  `entry_id` dès la création sur le modèle 0020) ; le compteur `document_sequences`
  s'élargit aux types `supplier_invoice`/`supplier_credit_note` (doc_kind 16→24
  caractères), même numérotation sans trou (FACH/AVF) : 100 émissions concurrentes =
  100 numéros consécutifs, ROLLBACK après échec = compteur restauré ; le numéro
  imprimé par le fournisseur est conservé séparément (`reference`, pièce
  justificative) ; règle dure des mentions fiscales étendue aux achats (NIU/NCC et
  adresse du fournisseur, NIF et adresse du dossier) ; le tier doit être
  fournisseur ; décaissements = somme stricte des affectations, solde restant dû
  TTC − affectations − avoirs partiels émis calculé en lecture, échéancier
  fournisseurs en cinq buckets ; comptabilisation explicite du comptable
  (`entries:post`) : facture → journal des achats AC (débit du compte de charge
  601 choisi au HT, débit du compte récupérable de chaque taux — 4452, crédit du
  compte de tiers 401x au TTC), avoir → écriture inverse, décaissement → journal
  de trésorerie selon le mode (CA/BQ/MM) débité au crédit du compte de tiers ;
  20 comptabilisations concurrentes = 1 écriture + 19 refus 409 ; interlocks
  symétriques avec contre-passation ; routes `/purchases`, `/purchase-payments`,
  `/payables/aging`, `/purchases/{id}/entry`, `/purchase-payments/{id}/entry`
  (contrat 104→113 chemins, 170→188 schémas, pur ajout strict : aucune définition
  existante modifiée) ; permissions `purchases:read`/`purchases:manage` réutilisant
  le modèle des ventes ; page Achats fr/en (documents, décaissements, échéancier,
  bouton Comptabiliser avec `entries:post`) ; garde-fou retesté : aucun chemin
  d'émission ni de décaissement n'écrit en comptabilité).
- **B3 — Acomptes clients, avances fournisseurs, trop-perçus, remboursements et
  affectation ultérieure** ✅ (2026-11-19, branche `feature/kora-b3-acomptes-avances` :
  migration 0024 `sales_refunds`/`purchase_refunds` (RLS forcée, `entry_id` RESTRICT)
  + colonne `entry_id` sur les affectations (couverture comptable) ; un règlement
  porte désormais un **reste non affecté** : acompte reçu sans facture (tier client
  exigé) ou trop-perçu sur facture — comptabilisé au 4191 (sinon parent 419 du
  référentiel préchargé), jamais au 411 ; miroir achats 4091/409 ; **affectation
  ultérieure** à cibles absolues idempotentes (répéter = no-op, hausse seule,
  disponible = montant − remboursements, soldes sous verrou FOR UPDATE, course
  concurrente testée) ; **remboursements** immuables bornés au disponible, interlocks
  contre-passation ; écritures explicites du comptable : règlement mixte (411x +
  419/4191), **transfert d'acompte** (débit 4191/crédit 411x, journal OD) et
  écriture de remboursement (débit 4191, crédit trésorerie) ; routes
  `/payments/{id}/allocations`, `/payments/{id}/refund`, `/payment-refunds/{id}`
  (+ `/entry`), `/payments/{id}/allocation-entry` et miroirs achats
  (contrat 116→126 chemins, 148→158 opérations, 194→200 schémas, pur ajout) ;
  pages Ventes et Achats fr/en (formulaire acompte/avance, badge « Non affecté »,
  affectation/remboursement inline, transfert OD) ; PaymentIn évolue
  rétrocompatiblement (allocations facultatif, amount et partner_id facultatifs) ;
  22 tests nouveaux + deux tests datés en dur corrigés à la racine (échéances
  dynamiques).)

- **B4 — Échéanciers clients, export de la balance âgée, indicateurs de
  recouvrement et DSO** ✅ (2026-11-20, branche `feature/kora-b4-recouvrement` :
  Phase B lot 4 de la mission DataSphere ; migration 0025
  `sales_payment_schedule_lines` (RLS forcée, FK composite CASCADE vers
  `sales_documents`, unicité (dossier, facture, tranche), montants strictement
  positifs) ; l'échéancier est un **outil de planification du recouvrement** —
  il n'écrit jamais en comptabilité et ne modifie jamais le solde ; le plan
  d'une facture est remplacé en bloc (PUT idempotent, tranches renumérotées
  1..N, maximum 24 tranches), la somme planifiée ne dépasse pas le solde
  restant dû (contrôlé sous verrou FOR UPDATE du document — sérialisé avec les
  règlements 4C : la course règlement/échéancier est testée) ; le statut des
  tranches est calculé en lecture : les encaissements lettrés couvrent les
  lignes dans l'ordre — réglée / en retard / à venir, à un as_of arbitraire ;
  routes `GET/PUT /sales/{id}/schedule` et `GET /receivables/schedules` (liste
  groupée du dossier, jamais N+1 requêtes), audit `sales_schedule.updated` ;
  indicateurs de recouvrement calculés en lecture depuis les mêmes soldes que
  la balance âgée 4C (`GET /receivables/kpis`) : encours, part échue en points
  de base, retard moyen pondéré, **DSO en jours de ventes** borné à la fenêtre
  (7..365 jours, 90 par défaut), **taux de recouvrement** = encaissements nets
  des remboursements B-3 ÷ factures émises de la fenêtre, top débiteurs (cinq
  tiers au plus fort solde avec leur retard maximum) ; export PDF/Excel de la
  balance âgée (`GET /receivables/aging/export`, permission `sales:read`) :
  une section par bucket, une ligne par facture non soldée, la même répartition
  que la route JSON, sous quota d'exports KF-13 et journalisé
  `export.generated` (contrat 126→130 chemins, 158→164 opérations, 200→208
  schémas, pur ajout) ; page Ventes fr/en : carte Échéanciers clients (plans
  statués + formulaire de planification de trois tranches), carte Indicateurs
  de recouvrement (DSO, taux, part échue, top débiteurs), boutons PDF/Excel
  sur la balance âgée ; 17 tests nouveaux (plan statué, ordre de couverture,
  refus de statuts, bornes, RLS, permissions, audit, course sur le verrou du
  document, dataset de KPIs à dates relatives, DSO borné, remboursements nets,
  export PDF/Excel et traçabilité).)
## Phase 5 — Import et migration
FEC, Excel, balance d'ouverture en tâche de fond, rapport de contrôle.
- 100 000 lignes importées sans timeout, rapport exhaustif.

**5A — Précontrôle structurel (premier incrément).** CSV normalisé UTF-8,
séparateur `;`, en-tête exact `journal;ecriture;date;compte;libelle;debit;credit`.
Dates ISO, montants en unités mineures entières (GNF sans décimale), identifiant
source unique par journal sur le fichier. Le libellé est celui de l'écriture,
identique sur ses lignes. Le groupe peut être non contigu. Les bornes de montant
et de lignes par écriture sont partagées avec le modèle comptable.
Le moteur de contrôle est sans effet de bord, limité à 100 000 lignes, et
retourne compteurs, totaux exacts des lignes structurellement valides et erreurs
numérotées sans données source. Une erreur de groupe invalide le rapport entier.
Rapport valide ne signifie pas écritures importables : il reste à vérifier le
plan comptable, les journaux, dates, exercices, droits et doublons en base.
Les adaptateurs FEC/Excel, limites de taille en octets et décodage des fichiers,
staging isolé, exécution asynchrone, idempotence et validation humaine sont
les incréments suivants ; aucun endpoint d'import ni écriture n'est ajouté en 5A.

**5B — Précontrôle FEC textuel.** Profil limité à 18 colonnes dans l'ordre
documenté par `FEC_COLUMNS`, UTF-8 avec BOM facultatif, tabulation ou barre
verticale choisie explicitement, sans échappement de séparateur. Limite de
32 Mio et de 100 000 lignes. Dates `AAAAMMJJ`, montants positifs ou nuls,
virgule ou point décimal, conversion exacte en unités mineures selon l'échelle
choisie (0 ou 2), sans arrondi. Les sept champs normalisés réutilisent le
contrôle 5A, dont le libellé identique par écriture. Les onze autres champs
ne sont pas validés et ne sont pas importés. Ce profil ne certifie pas la
conformité d'un FEC ; correspondances SYSCOHADA, devises, métadonnées et
conservation des pièces nécessitent un contrôle métier avant tout import.
Excel, staging et exécution restent à livrer.

**5C — Précontrôle Excel normalisé.** Classeur `.xlsx` à une seule feuille,
sept colonnes comme le CSV, identifiants et dates ISO en texte, montants en
unités mineures entières (cellules entières ou texte). Pas de conversion
flottante, formule, cellule fusionnée, macro ni lien externe. Plafonds de
16 Mio compressés, 64 Mio décompressés, 128 parties ZIP et 100 000 lignes.
Contrôle XML UTF-8 sans DTD ni entités avant lecture seule ; rejet des lignes
hors bornes et des colonnes supplémentaires. Réutilisation du contrôle 5A.
Ce lot n'expose aucune route et ne persiste aucune donnée ; le staging,
les droits, les contrôles métier et l'assistant d'import restent nécessaires.

**5D1 — Contrôle métier commun.** Le moteur structurel peut transmettre une
ligne normalisée à un contrôle pur (jamais une écriture en base). Un catalogue
en mémoire des journaux, comptes et exercices distingue codes inconnus,
désactivés, comptes de regroupement, exercices absents ou clôturés et périodes
verrouillées. Le rapport reste sans valeurs source ; les totaux restent ceux
du contrôle structurel. Le CSV en octets bénéficie aussi du plafond 32 Mio.
Le futur service doit charger le catalogue dans le contexte tenant autorisé,
contrôler les doublons persistants, la devise et revalider sous transaction
avant import. Aucun endpoint ni stockage ajouté dans ce lot.

**5D2a — Catalogue réel et accès tenant.** Le service de précontrôle résout
le rôle effectif sous un instantané REPEATABLE READ avec RLS et exige
`entries:write`. Tous les référentiels sont filtrés par tenant ; un dossier
inaccessible retourne 404, une permission insuffisante 403. Le premier
profil tenant exige une devise source explicitement déclarée GNF, identique
à la devise du dossier. Le parsing ne retient pas la connexion PostgreSQL.
Ce service ne crée aucune écriture ni route publique ; staging, doublons,
exécution et revalidation des droits restent à livrer.

**5D2b1 — Schéma de staging.** Migration additive 0026 : table tenant
`accounting_import_batches` sous RLS forcée, métadonnées de format, taille,
devise, empreinte SHA-256, clé d'objet canonique `imports/<tenant>/<id>`,
clé de chiffrement enveloppée et date d'expiration. Unicité du couple
tenant/fichier/options ; les mêmes fichiers dans deux dossiers restent
indépendants. Contraintes de taille et de format en base. Aucun fichier
n'est encore déposé : le service suivant implémentera chiffrement S3,
contrôle de droits, idempotence et purge des objets expirés/abandonnés.
La migration ne modifie aucune table métier existante.

**5D2b2 — Dépôt et lecture chiffrés.** Service interne de staging avec
permission `entries:write`, RLS, devise GNF, plafonds par format et durée de
vie de 24 heures. Le verrou du dossier sérialise les dépôts concurrents ;
le rejeu identique conserve l'identifiant et l'expiration. Le contenu est
chiffré avant dépôt S3, puis authentifié et contrôlé en taille et SHA-256
à la lecture. Une erreur de dépôt annule les métadonnées. La purge des
références expirées et des objets orphelins reste indispensable avant
l'exposition de ce service par une API. Aucune écriture comptable créée.

**5D2b3a — Purge des références expirées.** Service interne borné à 100
imports par appel et dossier, sous RLS. Suppression S3 avant suppression
de la référence, avec verrou de dossier commun au dépôt et verrou de ligne
commun à la lecture. En cas d'échec S3, les métadonnées persistent pour
réessai. Le même fichier peut être redéposé après purge. Le balayage des
objets orphelins et la planification du worker restent à intégrer avant
l'ouverture du service aux utilisateurs.

**5D2b3b — Réconciliation des objets orphelins.** Balayage S3 paginé
du préfixe canonique d'un dossier existant. Seuls les objets vieux de 48 h
au moins, sans référence en base après acquisition du verrou de dépôt,
sont supprimés. Les clés non canoniques, les objets récents et les imports
référencés sont préservés. Le curseur permet de poursuivre page par page.
La planification automatique et le traitement opérationnel des préfixes
de dossiers supprimés restent à livrer ; aucune purge globale n'est activée.

**5D2b3c — Maintenance périodique.** Le scheduler existant enfile un
balayage indépendant des relances à chaque tick (3600 s par défaut).
Une tâche par dossier purge au plus 100 références expirées ; les pages
S3 sont traitées par messages distincts. Les échecs transitoires sont
repris au prochain tick, sans multiplier les retries. Aucun préfixe de
dossier supprimé n'est purgé automatiquement. Aucun endpoint ajouté.

**5D2c1 — Précontrôle du fichier déposé.** Chargement authentifié sous
verrou, vérification d'intégrité et utilisation des options persistées
(format, devise, séparateur FEC). Le précontrôle recharge le catalogue et
revérifie les droits ; aucune écriture produite. Le service interne ne
permet pas de substituer des options au moment du contrôle. Les endpoints
et leur contrat généré, les quotas et la restitution UX restent à livrer.

**5D2c2 — Quotas avant exposition HTTP.** Au plus 10 fichiers et 128 Mio
de contenu référencé par dossier, y compris les références expirées non
purgées. Contrôle transactionnel sous le verrou de dépôt, après dédoublonnage.
Pour chaque opération (dépôt ou lecture), 20 appels par utilisateur et 60
par dossier par fenêtre horaire Redis ; le dépassement renvoie 429 avec
Retry-After, une panne Redis bloque avec 503. Les nouveaux dépôts dépassant
la capacité renvoient 409. Aucune route publique n'est encore ajoutée.

**5D2c3 — API de dépôt et précontrôle.** Deux routes POST sous
`/companies/{company_id}/accounting-imports`, protégées par `entries:write` :
dépôt brut de 10 Mio maximum (plafond compatible proxy), puis `/{batch_id}/precheck`.
Le dépôt renvoie l'identifiant et l'expiration, y compris en cas de rejeu.
Le rapport donne les totaux exacts en chaînes, le nombre total d'anomalies et
les 200 premières seulement. Les options du fichier sont persistées au dépôt.
Aucune écriture comptable n'est créée ; l'assistant frontend reste à livrer.

**5D2c4 — Interface de précontrôle.** ✅ Depuis le journal des écritures des
dossiers GNF, dépôt CSV/Excel/FEC et précontrôle via Server Action authentifiée,
rapport des totaux exacts, anomalies bornées et expiration du dépôt.

**IMP-2 — Confirmation → brouillons.** ✅ `POST …/accounting-imports/{id}/confirm`
crée des écritures **DRAFT** uniquement (jamais validées ni numérotées
automatiquement), avec traçabilité batch ↔ écritures, idempotence 409 et
recontrôle du catalogue sous verrou. UI : panneau de confirmation après
précontrôle vert.

**IMP-3 — Annulation.** ✅ `POST …/cancel` : dépôt non confirmé effacé ;
batch confirmé = suppression des seuls brouillons encore DRAFT ; écriture
validée → 409 (contre-passation obligatoire).

**IMP-4 — Isolation inter-dossiers.** ✅ Même fichier (SHA identique) dans deux
dossiers : parcours propriétaire intact, voisin systématiquement en 404.

**Reste phase 5.** Import massif asynchrone (objectif 100 000 lignes sans
timeout), validation humaine optionnelle en masse, et photos de pièces hors
connexion (2g3b). Les lots 5A–5D2c2 ci-dessus décrivent l'historique des
incréments ; leur texte « reste à livrer » est caduc une fois le lot suivant
livré.

## Phase 6 — Dossier de financement
Pack généré en un clic, lien signé, révocable et expirable, journal des consultations.
- Un lien révoqué renvoie 410 et ne donne plus accès à aucun document.

**État (2026-12-11).** Pack / instantané / ratios **internes** (`funding_*`)
présents côté API. **Absent** : routes HTTP de partage, lien signé révocable,
expiration et journal des consultations. Le rôle `PARTENAIRE_FINANCIER` reste
préparé sans permission dossier de financement opérationnelle.

## Phase 7 — Assistant IA
Catégorisation avec apprentissage, agent d'audit et verdict de signabilité, questions en
langage naturel via des métriques paramétrées (jamais de SQL libre).
- Aucun chemin de code ne crée d'écriture depuis l'IA sans confirmation humaine (testé).

**État (2026-12-11).** ✅ **7A** API lecture assistée (passerelle DSIG) + ✅ **7A-2**
panneau UI sur les pièces (`reading-panel`). Désactivée par défaut
(`KORA_AI_READING_ENABLED`) ; suggestions (dates, montants) jamais appliquées
à la comptabilité. **Reste** : catégorisation, agent d'audit, Q&A métriques.

**État (2026-12-16).** ✅ **7B** proposition d'écriture par l'IA générative (Claude,
texte reconnu seulement) : contrôles déterministes, application par une personne
au seul brouillon de la pièce, désactivée par défaut (`KORA_AI_CLAUDE_ENABLED` +
module « Assistant IA »), plafonds de coût. ✅ **7C** catégorisation en lot des
relevés (liste fermée de comptes, application ligne par ligne par une personne :
mouvement validé puis rapprochement, une seule fois). ✅ **7D** questions en langage
naturel : l'IA choisit un indicateur d'un catalogue fermé sans voir aucun montant,
Kora calcule sur les écritures validées. ✅ **7E** (2026-12-17) revue commentée :
l'IA reçoit les seuls constats de la revue L5a (code de règle, gravité, nombre), les
hiérarchise et propose une démarche de vérification ; tout texte contenant un chiffre
est refusé, rien n'est corrigé automatiquement. Les quatre tâches IA choisies sont
livrées, toutes désactivées par défaut. ✅ **7F1** déclenchements automatiques par dossier (pièce déposée →
lecture puis proposition ; relevé importé → catégorisation), désactivés par défaut.
✅ **7F2** déclenchements planifiés : revue commentée chaque lundi, messages de relance
rédigés chaque jour pour les factures échues (sans chiffre ni donnée client transmise à
l'IA, champs remplis par Kora), relus puis envoyés par une personne via la relance 4D.
✅ **7F3** relances automatiques rédigées par l'IA : option `ai_message` de la politique
de relance (B2), désactivée par défaut, exigeant le module « Assistant IA » et une IA
ouverte sur le serveur. Chaque relance due part sans relecture avec le paragraphe de
l'IA (sans chiffre ni menace, refusés par Kora ; montant, numéro et échéance écrits par
Kora) ; tout échec (IA en panne, message refusé, plafond, personne disparue) laisse
partir le texte standard ; l'audit indique `message` = `ia` ou `standard`.

**État (2026-12-29).** ✅ **7G** saisie en langage naturel (`ai/guided_drafting.py`,
`accounting/ai_guided.py`, `POST/GET /companies/{id}/ai/guided-drafts`, migration 0077
`ai_guided_drafts`, permission `entries:write`). La personne décrit l'opération en une
phrase sur la page Saisie guidée ; en tâche de fond, le moteur des sorties structurées
(claude ou dsig, schéma `kora.guided_draft` v1) reçoit la phrase, les 7 opérations et des
listes fermées numérotées (natures de la saisie guidée, comptes de trésorerie, comptes de
tiers : numéros et libellés, jamais un solde ni un identifiant interne ; 60 natures, 40
comptes de trésorerie et 50 comptes par type de tiers au plus). Kora contrôle sa réponse :
montant repris seulement s'il est écrit en chiffres dans la phrase (v1–v2 : refus
`amount_not_in_text` ; **v3** : jamais pré-rempli, signalé `montant_non_repris`, le reste
de la proposition gardé), date
reprise seulement si elle figure dans la phrase (`_date_in_text` de 7B). **Depuis le
v2 (essai sur la démo du 29-12 : qwen3:8b remplissait des champs inutiles et choisissait
parfois une nature du mauvais sens, d'où 3 refus sur 4 phrases valides)**, un choix
douteux n'entraîne plus le refus de toute la demande : numéro hors liste, champ sans
objet pour l'opération, nature du mauvais sens, tiers du mauvais type ou **dont le nom
ne figure pas dans la phrase** sont laissés vides et signalés (`checks` :
`compte_hors_liste`, `champ_sans_objet`, `nature_a_choisir`, `tiers_a_choisir`,
`tresorerie_a_choisir`, `arrivee_a_choisir`) ; la personne les choisit dans le
formulaire. Consignes v2 : champs à remplir par opération, dépense payée = achat
comptant ; v3 : « facture à » quelqu'un = facture client. TVA décochée si la nature retenue n'en comporte pas (mention TTC gardée si la
nature reste à choisir), référence absente de la phrase écartée,
reformulation contenant un chiffre non affichée. Le résultat **pré-remplit seulement**
le formulaire guidé par l'URL (valeurs revalidées par le web : opération connue, montant
en chiffres, date ISO réelle, identifiants présents dans les choix) ; la personne vérifie
(« l'IA peut se tromper »), puis l'aperçu et le brouillon idempotent existants créent
l'écriture. Rien n'est validé par l'IA, aucun montant n'est calculé ni aucun taux fixé
par elle. Mêmes garde-fous que 7D : désactivée par défaut (serveur + module), plafonds
communs, aucune transaction ouverte pendant l'appel, historique propre à chaque personne,
audit `ai_guided_draft.requested` (longueur seule). En mode `dsig`, l'entrée
`kora.guided_draft` du registre `docs/ai/REGISTRE_DSIG_STRUCTURED.json` doit être ajoutée
au registre de la passerelle par son opérateur avant usage (sinon échec explicite).

**État (2026-12-30).** ✅ **7H** facture ou devis depuis une phrase (`ai/sales_drafting.py`,
`sales/ai_drafts.py`, `POST/GET /companies/{id}/ai/sales-drafts`, `POST
…/ai/sales-drafts/{id}/apply`, migration 0078 `ai_sales_drafts`, permission
`sales:manage`, module Ventes requis). La personne décrit la vente en une phrase dans
l'encadré « Décrire la facture en une phrase » de la page Ventes ; en tâche de fond, le
moteur des sorties structurées (schéma `kora.sales_draft` v1) reçoit la phrase, la liste
fermée numérotée des clients actifs (noms seulement, 80 au plus) et celle des taux de
taxe actifs (libellé, taux et code, 20 au plus) ; jamais un montant, un solde ni un
identifiant interne. L'IA rend le type (facture ou devis), un numéro de client, et par
ligne une désignation, la quantité et le prix unitaire recopiés tels qu'écrits et un
numéro de taux ; elle ne calcule ni total, ni taxe, ni remise. Contrôles de Kora :
quantité et prix repris seulement s'ils sont écrits en chiffres dans la phrase
(`amounts_in_text` de 7G ; quantité en millièmes, prix en unités mineures, chaînes dans
l'API) ; prix écrit « TTC » jamais repris comme prix HT (aucune conversion) ; le mot
« total » fait vérifier les prix unitaires ; client gardé seulement s'il est nommé dans
la phrase, sinon l'unique client dont tous les mots du nom y figurent, sinon « client à
choisir » ; taux repris seulement si la phrase parle de taxe ; numéro hors liste jamais
suivi ; échéance reprise seulement si elle est écrite dans la phrase et non passée ; 10
lignes au plus. Seule une phrase hors champ fait refuser la demande (`out_of_scope`).
Si tout est complet, « Créer le brouillon » appelle `sales.service.create_document` :
brouillon jamais émis, numéroté ni envoyé, montants et taxes calculés par le service,
une seule fois par proposition (`applied_at` sous verrou, second clic = même
brouillon, audit `ai_sales_draft.applied`). Sinon, « Compléter dans le formulaire »
ouvre le formulaire de création pré-rempli (`?vue=nouveau&proposition=<id>` : la
proposition est relue côté serveur, rien dans l'URL que son identifiant ; 3 lignes au
plus, les suivantes signalées). Mêmes garde-fous que 7G : désactivée par défaut
(serveur + module IA), plafonds communs, aucun appel externe sous transaction,
historique propre à chaque personne, audit `ai_sales_draft.requested` (longueur seule).
En mode `dsig`, l'entrée `kora.sales_draft` du registre doit être ajoutée à la
passerelle par son opérateur avant usage.

**État (2026-12-30).** ✅ **7I** fiche tiers depuis un texte collé
(`ai/partner_drafting.py`, `partners/ai_drafts.py`, `POST/GET
/companies/{id}/ai/partner-drafts`, migration 0079 `ai_partner_drafts`, permission
`partners:manage`). La personne colle une signature d'e-mail, un en-tête de facture ou
une carte de visite recopiée (1 000 caractères au plus) dans l'encadré « Créer la fiche
depuis un texte collé » de la page Tiers ; en tâche de fond, le moteur des sorties
structurées (schéma `kora.tier_draft` v1) reçoit **ce texte seulement** : aucune donnée
du dossier, pas même la liste des tiers. L'IA recopie le nom, le contact, un téléphone,
un e-mail, l'adresse, le NIF et le RCCM, et propose client, fournisseur ou les deux.
Contrôles de Kora : chaque valeur reprise seulement si elle figure dans le texte (sans
casse, accents ni espaces superflus ; chiffres seuls pour le téléphone ; lettres et
chiffres seuls pour le NIF et le RCCM), sinon note `x_non_repris` ; e-mail et téléphone
(8 à 15 chiffres) de forme valide ; nom manquant → `nom_a_saisir`, type absent →
`type_a_choisir` ; seul un texte hors champ fait refuser la demande (`out_of_scope`).
Après l'appel, Kora signale les doublons possibles (`doublon_possible`, 5 au plus) : tier
actif au même nom normalisé, au même e-mail ou au même téléphone (8 derniers chiffres).
« Ouvrir le formulaire pré-rempli » mène au formulaire « Nouveau tier »
(`?proposition=<id>#fiche-tiers` : la proposition est relue côté serveur) ; la fiche
n'est créée que par l'enregistrement habituel. Mêmes garde-fous que 7G/7H : désactivée
par défaut (serveur + module IA), plafonds communs, aucun appel externe sous
transaction, historique propre à chaque personne, audit `ai_partner_draft.requested`
(longueur seule). En mode `dsig`, l'entrée `kora.tier_draft` du registre doit être
ajoutée à la passerelle par son opérateur avant usage.

## Phase 8 — Espace cabinet et abonnements
Tableau de bord de portefeuille, affectation des collaborateurs, plans et limites,
période d'essai, paiement Mobile Money et carte, webhooks idempotents.
- 10 rejeux du même webhook = 1 seul débit.

**État (2026-12-11).** ✅ Écrans cabinet / membres / affectations ; ✅ cycle
offres-licences-quotas (observation) ; ✅ facturation abonnements manuelle (C02 :
reçus, impayés, MRR). **Absent** : paiement en ligne MoMo/carte, webhooks
idempotents, portefeuille cabinet avancé.
