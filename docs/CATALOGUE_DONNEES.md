# Catalogue des données

> Fichier généré depuis les modèles SQLAlchemy (`apps/api/src/kora/db/catalogue.py`, `make data-catalogue`). Ne pas modifier à la main.

108 tables. Isolation « Dossier (RLS) » : la table porte `tenant_id`, filtrée par l'application et par une politique RLS PostgreSQL (FORCE), vérifiée par `test_toute_table_avec_tenant_id_est_sous_rls`. « Plateforme » : table hors dossier, accédée par des services testés. Montants : entiers en unités mineures (`BIGINT`).

## Vue d'ensemble

| Table | Domaine | Isolation | Description |
|---|---|---|---|
| [`accounts`](#accounts) | accounting | Dossier (RLS) | Compte du plan comptable d'un dossier. |
| [`tax_rates`](#tax_rates) | accounting | Dossier (RLS) | Taux de taxe daté. Un changement de taux crée une nouvelle version (l'ancienne reste applicable à ses dates) : les déclarations passées restent recalculables. |
| [`ai_agent_pauses`](#ai_agent_pauses) | agents | Dossier (RLS) | Agent mis en pause pour un dossier (A10b) : tant que la ligne existe, aucune exécution de cet agent n'est créée ni lancée pour le dossier. La reprise supprime la ligne ; l'historique est dans le journal d'audit. |
| [`ai_agent_proposals`](#ai_agent_proposals) | agents | Dossier (RLS) | Proposition écrite par un outil « brouillon » d'agent (A03b), séparée des objets métier : rien n'est appliqué tant qu'une personne habilitée ne l'a pas approuvée, et l'approbation est refusée si l'objet visé a changé depuis (version figée). |
| [`ai_agent_run_events`](#ai_agent_run_events) | agents | Dossier (RLS) | Journal des transitions d'une exécution d'agent, en ajout seul (droits PostgreSQL) : qui a fait passer l'exécution d'un état à l'autre, quand et pourquoi. L'identifiant croissant donne l'ordre exact des transitions, même dans une seule transaction. |
| [`ai_agent_runs`](#ai_agent_runs) | agents | Dossier (RLS) | Exécution d'un agent IA sur un objet du dossier : état persistant, bail du worker, réessais bornés, budgets consommés, politique et modèle figés à la création. |
| [`ai_automation_settings`](#ai_automation_settings) | ai | Dossier (RLS) | Lot 7F : déclenchements automatiques de l'assistant IA, par dossier. Tout est désactivé par défaut ; chaque changement est audité. Un déclenchement automatique ne fait que **demander** ce qu'une personne aurait demandé d'un clic (lecture, proposition, catégorisation) : rien n'est validé ni appliqué en comptabilité. |
| [`ai_doc_questions`](#ai_doc_questions) | ai | Dossier (RLS) | Lot A09 : question en langage courant sur les pièces du dossier. Kora cherche lui-même les extraits pertinents (recherche plein texte PostgreSQL sur le texte déjà lu des pièces) ; l'IA ne voit que ces extraits bornés. `result` contient la réponse **contrôlée par Kora** et ses citations (pièce + extrait). Historique propre à chaque personne ; jamais supprimé par l'application. |
| [`ai_guided_drafts`](#ai_guided_drafts) | ai | Dossier (RLS) | Lot 7G : phrase décrivant une opération courante. L'IA n'en tire que les paramètres de la saisie guidée (opération, éléments de listes fermées, montant et date recopiés de la phrase) ; `result` contient ces paramètres **contrôlés par Kora**, qui pré-remplissent le formulaire. Aucune écriture n'est créée ici. Historique propre à chaque personne ; jamais supprimé par l'application. |
| [`ai_partner_drafts`](#ai_partner_drafts) | ai | Dossier (RLS) | Lot 7I : texte collé (signature d'e-mail, en-tête de facture, carte de visite) dont l'IA ne tire que des valeurs recopiées ; `result` contient ces valeurs **contrôlées par Kora** et les doublons possibles. La fiche tiers n'est créée que par le formulaire habituel, sur un clic de la personne. Historique propre à chaque personne ; jamais supprimé par l'application. |
| [`ai_proposals`](#ai_proposals) | ai | Dossier (RLS) | Lot 7B : proposition d'écriture rédigée par l'IA à partir de la lecture d'une pièce. Jamais appliquée seule : la personne la corrige puis la confirme, ce qui remplace le brouillon de l'écriture de la pièce (`applied_at`). |
| [`ai_questions`](#ai_questions) | ai | Dossier (RLS) | Lot 7D : question en langage naturel sur les chiffres du dossier. L'IA ne produit qu'un plan (indicateur du catalogue, période, préfixe de compte) ; `answer` contient les chiffres **calculés par Kora** sur les écritures validées au moment de la réponse. Historique propre à chaque personne ; jamais supprimé par l'application. |
| [`ai_reminder_drafts`](#ai_reminder_drafts) | ai | Dossier (RLS) | Lot 7F2 : message de relance rédigé par l'IA pour une facture échue et un niveau de relance. `message` est un modèle sans chiffre, dont les champs {client}, {facture} et {echeance} sont remplis par Kora à l'affichage. Jamais envoyé par l'IA : une personne le relit et crée la relance. |
| [`ai_review_commentaries`](#ai_review_commentaries) | ai | Dossier (RLS) | Lot 7E : commentaire de l'IA sur la revue automatique d'une période. `review` fige les constats commentés (codes de règle, gravité, nombre, période, seuils) au moment de la demande ; `commentary` contient la synthèse et un commentaire par constat, **sans aucun chiffre** (contrôlé). Partagé par les membres du dossier ; jamais supprimé par l'application. |
| [`ai_sales_drafts`](#ai_sales_drafts) | ai | Dossier (RLS) | Lot 7H : phrase décrivant une facture ou un devis. L'IA n'en tire que le type, un client et des taux de listes fermées, et les désignations, quantités et prix recopiés de la phrase ; `result` contient ces valeurs **contrôlées par Kora**. Le brouillon de vente n'est créé que sur un clic de la personne (`applied_at`, une seule fois ; `document_id` = brouillon créé, simple référence : un brouillon peut être supprimé ensuite). Historique propre à chaque personne ; jamais supprimé par l'application. |
| [`ai_statement_categorizations`](#ai_statement_categorizations) | ai | Dossier (RLS) | Lot 7C : contreparties proposées par l'IA pour les lignes en attente d'un relevé. Jamais appliquées seules : chaque ligne attend le clic d'une personne, qui crée alors le mouvement (écriture validée) et le rapproche ; `proposals[ligne] ["applied_movement_id"]` le trace et empêche une seconde application. |
| [`attachment_readings`](#attachment_readings) | ai | Dossier (RLS) | Lecture assistée d'une pièce par la passerelle IA : texte reconnu, confiance et suggestions jamais appliquées seules. |
| [`ai_engine_probes`](#ai_engine_probes) | ai_monitor | Plateforme | Une sonde `GET /readyz` de la passerelle IA ; `alert` marque une bascule notifiée. |
| [`analytic_allocation_corrections`](#analytic_allocation_corrections) | analytics | Dossier (RLS) | Version motivée de la ventilation d'une ligne (V08d) ; l'initiale reste intacte. |
| [`analytic_allocations`](#analytic_allocations) | analytics | Dossier (RLS) | Ventilation séparée du grand livre, non modifiable par le rôle runtime. |
| [`analytic_axes`](#analytic_axes) | analytics | Dossier (RLS) | Catalogue d'axes (identité) ; aucune ventilation stockée ici (pas de double comptage). |
| [`analytic_axis_allocations`](#analytic_axis_allocations) | analytics | Dossier (RLS) | Version de la ventilation d'une ligne sur un axe (1 = initiale, sans motif). |
| [`analytic_axis_shares`](#analytic_axis_shares) | analytics | Dossier (RLS) | Part d'une ventilation analytique attribuée à une valeur d'axe (poids et montant en unités mineures). |
| [`analytic_axis_template_weights`](#analytic_axis_template_weights) | analytics | Dossier (RLS) | Poids d'une valeur d'axe dans un modèle de ventilation analytique. |
| [`analytic_axis_templates`](#analytic_axis_templates) | analytics | Dossier (RLS) | Modèle de ventilation réutilisable d'un axe (poids par valeur). |
| [`analytic_axis_values`](#analytic_axis_values) | analytics | Dossier (RLS) | Valeur d'un axe (PROJET → P1, P2…) ; code normalisé, unique dans l'axe. |
| [`analytic_centers`](#analytic_centers) | analytics | Dossier (RLS) | Centre analytique du dossier, cible des ventilations de charges et de produits. |
| [`analytic_correction_shares`](#analytic_correction_shares) | analytics | Dossier (RLS) | Part d'une correction analytique attribuée à un centre (montant en unités mineures). |
| [`fixed_assets`](#fixed_assets) | assets | Dossier (RLS) | Immobilisation du dossier : coût d'acquisition, valeur résiduelle et nombre de périodes d'amortissement (montants en unités mineures). |
| [`attachments`](#attachments) | attachments | Dossier (RLS) | Pièce justificative d'une écriture, chiffrée dans le stockage objet (type lu dans le contenu, empreinte SHA-256). |
| [`audit_chain_heads`](#audit_chain_heads) | audit | Dossier (RLS) | Tête de chaîne : verrouillée (FOR UPDATE) pour sérialiser les ajouts par chaîne. |
| [`audit_events`](#audit_events) | audit | Dossier (RLS) | Événement du journal d'audit, chaîné par empreinte SHA-256 (hash du précédent) pour détecter toute altération. |
| [`subscription_billing_counters`](#subscription_billing_counters) | billing | Plateforme | Compteur de numérotation sans trou des factures d'abonnement, par série et par année. |
| [`subscription_invoices`](#subscription_invoices) | billing | Plateforme | Facture d'abonnement émise par la plateforme à un dossier : offre, période, montants HT, TVA et TTC, annulation tracée. |
| [`subscription_payments`](#subscription_payments) | billing | Plateforme | Règlement enregistré d'une facture d'abonnement, idempotent, avec numéro de reçu. |
| [`budget_dimensions`](#budget_dimensions) | budgets | Dossier (RLS) | Valeur de dimension budgétaire (catalogue) ; non liée aux expense_budgets. |
| [`expense_budget_phasings`](#expense_budget_phasings) | budgets | Dossier (RLS) | Profil mensuel versionné (V07e) : poids relatifs, un par mois de l'exercice. |
| [`expense_budget_revisions`](#expense_budget_revisions) | budgets | Dossier (RLS) | Révision additive (V07d) : le montant courant est celui de la dernière révision. |
| [`expense_budgets`](#expense_budgets) | budgets | Dossier (RLS) | Budget de charges d'un compte pour un exercice (montant en unités mineures). |
| [`cashflow_settings`](#cashflow_settings) | cashflow | Dossier (RLS) | Seuils d'alerte et défauts d'affichage de la prévision (une ligne par dossier). |
| [`cashflow_snapshot_lines`](#cashflow_snapshot_lines) | cashflow | Dossier (RLS) | Une ligne par jour et par source de l'horizon d'un instantané. |
| [`cashflow_snapshots`](#cashflow_snapshots) | cashflow | Dossier (RLS) | Instantané de prévision figé : base de la comparaison prévisionnel/réalisé. |
| [`commercial_scope_attachments`](#commercial_scope_attachments) | commercial_scopes | Plateforme | Rattachement explicite d'un dossier ; la ligne est conservée après détachement. |
| [`commercial_scope_events`](#commercial_scope_events) | commercial_scopes | Plateforme | Historique en ajout seul : qui, quand, motif. |
| [`commercial_scope_subscriptions`](#commercial_scope_subscriptions) | commercial_scopes | Plateforme | Abonnement d'un cabinet ou d'une entreprise à une version d'offre. |
| [`email_outbox`](#email_outbox) | email_outbox | Plateforme | File d'envoi des emails préparés par l'API et distribués par le worker, avec réessais tracés. |
| [`export_jobs`](#export_jobs) | exports | Dossier (RLS) | Export demandé (balance, grand livre, états…) produit en tâche de fond, fichier chiffré et expirant. |
| [`funding_pack_documents`](#funding_pack_documents) | funding | Dossier (RLS) | Pièce figée d'un dossier de financement, chiffrée dans le stockage objet (clé enveloppée, empreinte SHA-256). |
| [`funding_packs`](#funding_packs) | funding | Dossier (RLS) | Dossier de financement figé sur un exercice et une période, partageable avec un partenaire financier. |
| [`funding_share_accesses`](#funding_share_accesses) | funding | Dossier (RLS) | Consultation tracée d'un lien de partage de dossier de financement (document consulté, IP, navigateur). |
| [`funding_share_links`](#funding_share_links) | funding | Plateforme | Lien de partage expirable et révocable d'un dossier de financement ; seule l'empreinte du jeton est conservée. |
| [`companies`](#companies) | identity | Plateforme | Dossier d'entreprise = tenant. Toutes les données comptables y sont rattachées. |
| [`company_memberships`](#company_memberships) | identity | Plateforme | Rôle d'un utilisateur de la PME sur son dossier. |
| [`email_tokens`](#email_tokens) | identity | Plateforme | Jeton à usage unique envoyé par email (réinitialisation, vérification d'adresse). |
| [`firm_assignments`](#firm_assignments) | identity | Plateforme | Affectation d'un collaborateur de cabinet à un dossier client du cabinet. |
| [`firm_memberships`](#firm_memberships) | identity | Plateforme | Appartenance d'un utilisateur à un cabinet comptable, avec son rôle dans le cabinet. |
| [`firms`](#firms) | identity | Plateforme | Cabinet comptable : gère plusieurs dossiers d'entreprises. |
| [`invitations`](#invitations) | identity | Plateforme | Invitation d'une personne sans compte Kora à rejoindre un dossier. |
| [`recovery_codes`](#recovery_codes) | identity | Plateforme | Code de secours 2FA à usage unique (stocké haché). |
| [`refresh_tokens`](#refresh_tokens) | identity | Plateforme | Jeton de rafraîchissement opaque, stocké haché, avec rotation par famille. |
| [`users`](#users) | identity | Plateforme | Compte utilisateur de la plateforme : identité, mot de passe argon2id, second facteur TOTP chiffré et verrouillage. |
| [`accounting_import_batches`](#accounting_import_batches) | imports | Dossier (RLS) | Référence d'un objet chiffré, jamais le contenu du fichier en clair. |
| [`accounting_import_entries`](#accounting_import_entries) | imports | Dossier (RLS) | Traçabilité d'un batch confirmé : une ligne par brouillon généré. |
| [`accounting_import_issues`](#accounting_import_issues) | imports | Dossier (RLS) | Anomalie persistée d'un rapport de précontrôle, bornée et ordonnée. |
| [`accounting_import_jobs`](#accounting_import_jobs) | imports | Dossier (RLS) | Tâche de fond d'un import (lot L2) : précontrôle, confirmation ou validation en masse exécutés par le worker, jamais dans la requête HTTP. |
| [`accounting_import_mapping_runs`](#accounting_import_mapping_runs) | imports | Dossier (RLS) | Trace durable d'une correspondance appliquée : empreinte du fichier source, réglages, totaux et issue. Survit à la purge des fichiers (24 h), d'où l'absence de clé étrangère vers les batches. |
| [`accounting_import_profiles`](#accounting_import_profiles) | imports | Dossier (RLS) | Correspondance réutilisable d'un dossier. `version` augmente à chaque modification ; chaque migration conserve la copie exacte des réglages qu'elle a employés. |
| [`integrity_runs`](#integrity_runs) | integrity | Dossier (RLS) | Passage du contrôle d'intégrité d'un exercice (manuel ou hebdomadaire) : résultat des six contrôles conservé en ajout seul, avec le lignage de chaque contrôle. |
| [`journal_entries`](#journal_entries) | ledger | Dossier (RLS) | Écriture comptable. Brouillon : modifiable, sans numéro. Validée : numérotée (séquence sans trou par journal et par exercice) et immuable. |
| [`journal_lines`](#journal_lines) | ledger | Dossier (RLS) | Ligne d'écriture : un montant au débit *ou* au crédit, en unités mineures. |
| [`journal_sequences`](#journal_sequences) | ledger | Dossier (RLS) | Dernier numéro attribué par journal et par exercice. Verrouillée (FOR UPDATE) à chaque validation : deux validations simultanées ne peuvent pas obtenir le même numéro, et un numéro n'est consommé que si la validation aboutit (pas de trou). |
| [`journals`](#journals) | ledger | Dossier (RLS) | Journal comptable du dossier (achats, ventes, banque, caisse, Mobile Money, opérations diverses, à-nouveaux). |
| [`lettering_lines`](#lettering_lines) | ledger | Dossier (RLS) | Ligne d'écriture rattachée à un lettrage ; les lignes validées restent immuables. |
| [`letterings`](#letterings) | ledger | Dossier (RLS) | Lettrage : rapprochement de lignes validées d'un compte de tiers dont la somme (débits - crédits) est nulle (ex. facture et règlement). Les lignes restent immuables ; le lettrage est stocké à part et peut être défait. |
| [`commercial_license_periods`](#commercial_license_periods) | licenses | Dossier (RLS) | Période de licence commerciale d'un dossier : offre versionnée, bornes de dates et suspension éventuelle. |
| [`license_expiry_notices`](#license_expiry_notices) | licenses | Dossier (RLS) | Alerte d'expiration déjà envoyée pour une période (D2-a) : une seule par palier. |
| [`tenant_module_overrides`](#tenant_module_overrides) | modules | Dossier (RLS) | Choix administratif d'activation d'un module pour un dossier, versionné et audité. |
| [`commercial_offer_versions`](#commercial_offer_versions) | offers | Plateforme | Version d'une offre commerciale : modules inclus et plafonds de dossiers actifs et de collaborateurs. |
| [`fiscal_years`](#fiscal_years) | organization | Dossier (RLS) | Exercice comptable du dossier : bornes, statut (ouvert, clôturé), verrouillage de période et auteur de la clôture. |
| [`partners`](#partners) | partners | Dossier (RLS) | Tiers du dossier (client, fournisseur ou les deux) : mentions fiscales et comptes de tiers par défaut. |
| [`payroll_contracts`](#payroll_contracts) | payroll | Dossier (RLS) | Contrat daté ; seule la date de fin peut évoluer (déclencheur PostgreSQL). |
| [`payroll_employees`](#payroll_employees) | payroll | Dossier (RLS) | Salarié du dossier pour la paie : matricule, poste, catégorie, numéro CNSS, dates d'entrée et de sortie. |
| [`payroll_items`](#payroll_items) | payroll | Dossier (RLS) | Élément variable saisi en montant (aucun taux, aucune exonération supposée). |
| [`payroll_runs`](#payroll_runs) | payroll | Dossier (RLS) | Lot mensuel : DRAFT (recalculable) → FINALIZED (immuable) → CANCELLED (motivé). |
| [`payroll_slips`](#payroll_slips) | payroll | Dossier (RLS) | Bulletin simulé : identité, contrat, montants et règles figés dans le lot. |
| [`demo_requests`](#demo_requests) | prospects | Plateforme | Demande de démonstration reçue du site public, avec consentement daté et suivi de statut. |
| [`purchase_approval_rules`](#purchase_approval_rules) | purchases | Dossier (RLS) | Règles d'approbation des bons de commande (L04), datées et versionnées : une nouvelle version s'ajoute, aucune n'est modifiée ni supprimée (déclencheur, migration 0061). La version qui fait foi est la plus récente dont la date d'effet précède ou égale la date du bon. |
| [`purchase_document_lines`](#purchase_document_lines) | purchases | Dossier (RLS) | Ligne d'un document d'achat : désignation, quantité (millièmes), prix unitaire HT, remise en points de base et taux de TVA figé à l'émission (le taux daté porte son compte de TVA récupérable — 4452 par défaut). Les montants sont recalculés par le service à chaque mutation — jamais saisis. |
| [`purchase_documents`](#purchase_documents) | purchases | Dossier (RLS) | En-tête d'un document d'achat. Les mentions du fournisseur (NIU/NCC, RCCM, adresse) et du dossier émetteur (NIF, adresse) sont figées à l'émission dans `partner_snapshot` et `issuer_snapshot` : le document enregistré reste fidèle même si les fiches changent ensuite — même règle dure qu'en ventes (l'émission refuse de naître sans les mentions obligatoires du fournisseur). `reference` porte le numéro imprimé sur la facture du fournisseur (pièce justificative du classeur d'achats) ; la numérotation interne Kora reste sans trou. |
| [`purchase_order_lines`](#purchase_order_lines) | purchases | Dossier (RLS) | Ligne d'un bon de commande : mêmes règles de calcul qu'une facture fournisseur (quantité en millièmes, prix HT en unités mineures, remise en points de base, taux de TVA daté ou motif d'exonération). Modifiable seulement tant que le bon est en brouillon (déclencheur, migration 0060). |
| [`purchase_orders`](#purchase_orders) | purchases | Dossier (RLS) | Bon de commande fournisseur (L03) : engagement d'achat soumis à approbation, avant toute facture. Il n'écrit jamais en comptabilité ; une fois approuvé, il devient une ou plusieurs factures fournisseurs en brouillon (rattachées par `purchase_documents.purchase_order_id`). Le numéro (BC) est attribué à la soumission par le compteur verrouillé partagé avec les ventes et les achats. Les montants dérivent des lignes, recalculés par le service à chaque mutation. |
| [`purchase_payment_allocations`](#purchase_payment_allocations) | purchases | Dossier (RLS) | Affectation d'un décaissement à une facture fournisseur (lettrage commercial fournisseurs) : le lien qui porte le solde restant dû. Un règlement ne s'affecte qu'une fois à une même facture (unicité), et jamais au-delà de son solde (contrôle du service, sous verrou FOR UPDATE de la facture — deux règlements concurrents ne peuvent pas excéder le TTC ensemble). |
| [`purchase_payments`](#purchase_payments) | purchases | Dossier (RLS) | Décaissement versé à un fournisseur (Phase 4F, avances au lot B-3) : un règlement d'un montant strictement positif, affecté à une ou plusieurs factures fournisseurs émises du même tier (affectations `PurchasePaymentAllocation` — le lettrage commercial fournisseurs). Le montant du règlement est au moins la somme de ses affectations : le service contrôle chaque affectation sous verrou FOR UPDATE de la facture (jamais au-delà du solde restant dû) ; la différence entre le montant et les affectations est le **reste non affecté** — avance versée sans facture ou trop-versé sur une facture — remboursable et affectable ultérieurement (lot B-3), jamais comptabilisé comme un décaissement lettré. |
| [`purchase_refunds`](#purchase_refunds) | purchases | Dossier (RLS) | Remboursement reçu d'un fournisseur (lot B-3) : le retour d'une avance ou d'un trop-versé qui n'est pas lettré (le disponible au remboursement = montant du règlement - affectations - remboursements déjà saisis). La date est le fait générateur : l'exercice couvrant `refunded_on` doit être ouvert (même règle que les décaissements). Immuable après création — une erreur se corrige en supprimant le remboursement (journalisé) puis en le re-saisissant ; une fois comptabilisé (débit trésorerie, crédit 4091 — acte explicite, `entries:post`), la suppression exige d'abord la contre-passation de son écriture. La suppression du règlement porteur est refusée tant qu'un de ses remboursements reste comptabilisé. |
| [`document_sequences`](#document_sequences) | sales | Dossier (RLS) | Dernier numéro attribué par type de document et par exercice. Verrouillée (FOR UPDATE) à chaque émission : deux émissions simultanées ne peuvent pas obtenir le même numéro, et un numéro n'est consommé que si l'émission aboutit (pas de trou, même en cas d'annulation de la transaction). |
| [`sales_document_emails`](#sales_document_emails) | sales | Dossier (RLS) | Envoi d'un document de vente par email avec son PDF en pièce jointe (Phase 4D-bis) : un envoi est un acte commercial documenté et immuable (un email parti ne se « désend » pas — aucune suppression ni modification). L'adresse destinataire est figée au moment de la demande (traçabilité : le tier peut changer d'email ensuite). Contrairement à la relance (4D), un même document peut être renvoyé plusieurs fois le même jour (le client redemande l'exemplaire) : pas d'unicité quotidienne — le journal d'audit et l'historique de la page portent la trace de chaque envoi. Le PDF joint est rendu dans le worker depuis les instantanés figés à l'émission. Aucune écriture comptable : l'envoi n'est pas un fait financier. |
| [`sales_document_lines`](#sales_document_lines) | sales | Dossier (RLS) | Ligne d'un document : désignation, quantité (millièmes), prix unitaire HT, remise en points de base et taux de TVA figé à l'émission. Les montants sont recalculés par le service à chaque mutation — jamais saisis par l'appelant. |
| [`sales_documents`](#sales_documents) | sales | Dossier (RLS) | En-tête d'un document de vente : devis, facture ou avoir. Les mentions légales exigées sur les factures guinéennes sont figées à l'émission dans `partner_snapshot` (fiche tier) et `issuer_snapshot` (dossier émetteur) : les documents émis restent fidèles même si les fiches changent ensuite. |
| [`sales_payment_allocations`](#sales_payment_allocations) | sales | Dossier (RLS) | Affectation d'un règlement à une facture (lettrage commercial) : le lien qui porte le solde restant dû. Un règlement ne s'affecte qu'une fois à une même facture (unicité), et jamais au-delà de son solde (contrôle du service, sous verrou FOR UPDATE de la facture — deux règlements concurrents ne peuvent pas excéder le TTC ensemble). La colonne `entry_id` porte la couverture comptable de l'affectation : remplie à la comptabilisation du règlement (le crédit du compte de tiers couvre ces affectations) ou à l'écriture de transfert de l'acompte (débit 4191, crédit 411x) quand l'affectation ultérieure arrive après comptabilisation — NULL tant que non couverte. |
| [`sales_payment_schedule_lines`](#sales_payment_schedule_lines) | sales | Dossier (RLS) | Une échéance prévue du règlement d'une facture (lot B-4) : la date et le montant attendus d'une tranche, convenue avec le client. L'échéancier est un **outil de planification du recouvrement** : il n'écrit rien en comptabilité, ne modifie jamais le solde (calculé en lecture depuis les affectations et les avoirs, comme partout) et ne déclenche aucune écriture automatique. |
| [`sales_payments`](#sales_payments) | sales | Dossier (RLS) | Règlement reçu d'un client (Phase 4C, acomptes au lot B-3) : un encaissement d'un montant strictement positif, affecté à une ou plusieurs factures émises du même tier (affectations `SalesPaymentAllocation` — le lettrage commercial). Le montant du règlement est au moins la somme de ses affectations : le service contrôle chaque affectation sous verrou FOR UPDATE de la facture (jamais au-delà du solde restant dû) ; la différence entre le montant et les affectations est le **reste non affecté** — acompte reçu sans facture ou trop-perçu sur une facture — remboursable (affectation ultérieure et remboursement, lot B-3), jamais comptabilisé comme un encaissement lettré. |
| [`sales_refunds`](#sales_refunds) | sales | Dossier (RLS) | Remboursement versé à un client (lot B-3) : le retour d'un acompte ou d'un trop-perçu qui n'est pas lettré (le disponible au remboursement = montant du règlement - affectations - remboursements déjà saisis). La date est le fait générateur : l'exercice couvrant `refunded_on` doit être ouvert (même règle que les règlements). Immuable après création — une erreur se corrige en supprimant le remboursement (journalisé) puis en le re-saisissant ; une fois comptabilisé (débit 4191, crédit trésorerie — acte explicite, `entries:post`), la suppression exige d'abord la contre-passation de son écriture. La suppression du règlement porteur est refusée tant qu'un de ses remboursements reste comptabilisé. |
| [`sales_reminder_policies`](#sales_reminder_policies) | sales | Dossier (RLS) | Politique de relance automatique du dossier (Phase B, lot 2) : une ligne au plus par dossier (upsert — même patron que les réglages de trésorerie). `offsets_days` porte l'échéancier d'escalade : les retards (jours après l'échéance) auxquels une relance est due — ex. [1, 7, 15] = 1re relance à J+1, 2e à J+7, 3e à J+15. Le planificateur (worker) balaye les dossiers et crée les relances dues ; la sémantique fine (entiers >= 1, strictement croissants, 1 à 6 seuils) est validée par le service. Aucune écriture comptable : une relance reste un acte commercial, pas un fait financier. |
| [`sales_reminders`](#sales_reminders) | sales | Dossier (RLS) | Relance d'une facture échue adressée au client (Phase 4D) : un rappel documenté, immuable (un email envoyé ne se « désend » pas — aucune suppression ni modification), d'un niveau compté par le service (1re, 2e, 3e relance…) sous verrou de la facture — jamais saisi par l'appelant. Une même facture ne reçoit qu'une relance par jour (unicité en base) : pas de bombardement du client, et une course concurrente ne crée pas de doublon. L'adresse destinataire est figée au moment de l'envoi (traçabilité). Aucune écriture comptable : la relance est un acte commercial, pas un fait financier. |
| [`bank_statement_lines`](#bank_statement_lines) | treasury | Dossier (RLS) | Ligne d'un relevé importé : opération vue par la banque, pas encore comptable. |
| [`bank_statements`](#bank_statements) | treasury | Dossier (RLS) | Relevé bancaire importé pour un compte financier (sous-phase 3B). |
| [`financial_accounts`](#financial_accounts) | treasury | Dossier (RLS) | Compte financier d'un dossier : banque, caisse ou portefeuille Mobile Money. |
| [`financial_movements`](#financial_movements) | treasury | Dossier (RLS) | Mouvement de trésorerie : trace opérationnelle d'une écriture validée. |

## Domaine `accounting`

### <a id="accounts"></a>`accounts`

Modèle `Account` — Dossier (RLS). Compte du plan comptable d'un dossier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `number` | VARCHAR(12) | non |  |
| `label` | VARCHAR(200) | non |  |
| `reference` | VARCHAR(40) | oui |  |
| `is_active` | BOOLEAN | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="tax_rates"></a>`tax_rates`

Modèle `TaxRate` — Dossier (RLS). Taux de taxe daté. Un changement de taux crée une nouvelle version (l'ancienne reste applicable à ses dates) : les déclarations passées restent recalculables.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `code` | VARCHAR(40) | non |  |
| `label` | VARCHAR(200) | non |  |
| `kind` | VARCHAR(16) | non |  |
| `rate_basis_points` | INTEGER | non |  |
| `valid_from` | DATE | non |  |
| `valid_to` | DATE | oui |  |
| `collected_account_number` | VARCHAR(12) | oui |  |
| `deductible_account_number` | VARCHAR(12) | oui |  |
| `verified_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `verified_by_user_id` | UUID | oui | `users.id` |
| `note` | TEXT | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `agents`

### <a id="ai_agent_pauses"></a>`ai_agent_pauses`

Modèle `AiAgentPause` — Dossier (RLS). Agent mis en pause pour un dossier (A10b) : tant que la ligne existe, aucune exécution de cet agent n'est créée ni lancée pour le dossier. La reprise supprime la ligne ; l'historique est dans le journal d'audit.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `agent` | VARCHAR(64) | non |  |
| `paused_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="ai_agent_proposals"></a>`ai_agent_proposals`

Modèle `AiAgentProposal` — Dossier (RLS). Proposition écrite par un outil « brouillon » d'agent (A03b), séparée des objets métier : rien n'est appliqué tant qu'une personne habilitée ne l'a pas approuvée, et l'approbation est refusée si l'objet visé a changé depuis (version figée).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `ai_agent_runs.tenant_id`, `companies.id` |
| `run_id` | UUID | non | `ai_agent_runs.id` |
| `tool` | VARCHAR(64) | non |  |
| `kind` | VARCHAR(64) | non |  |
| `target_type` | VARCHAR(64) | non |  |
| `target_id` | UUID | oui |  |
| `target_version` | VARCHAR(64) | oui |  |
| `payload` | JSONB | non |  |
| `idempotency_key` | VARCHAR(64) | non |  |
| `required_permission` | VARCHAR(64) | non |  |
| `approvals_required` | INTEGER | non |  |
| `status` | VARCHAR(16) | non |  |
| `first_approver_user_id` | UUID | oui | `users.id` |
| `decided_by_user_id` | UUID | oui | `users.id` |
| `decided_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `decision_reason` | TEXT | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="ai_agent_run_events"></a>`ai_agent_run_events`

Modèle `AiAgentRunEvent` — Dossier (RLS). Journal des transitions d'une exécution d'agent, en ajout seul (droits PostgreSQL) : qui a fait passer l'exécution d'un état à l'autre, quand et pourquoi. L'identifiant croissant donne l'ordre exact des transitions, même dans une seule transaction.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | BIGINT | non |  |
| `tenant_id` | UUID | non | `ai_agent_runs.tenant_id`, `companies.id` |
| `run_id` | UUID | non | `ai_agent_runs.id` |
| `kind` | VARCHAR(32) | non |  |
| `from_status` | VARCHAR(16) | oui |  |
| `to_status` | VARCHAR(16) | non |  |
| `actor` | VARCHAR(128) | non |  |
| `detail` | JSONB | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="ai_agent_runs"></a>`ai_agent_runs`

Modèle `AiAgentRun` — Dossier (RLS). Exécution d'un agent IA sur un objet du dossier : état persistant, bail du worker, réessais bornés, budgets consommés, politique et modèle figés à la création.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `agent` | VARCHAR(64) | non |  |
| `agent_version` | INTEGER | non |  |
| `subject_key` | VARCHAR(160) | non |  |
| `status` | VARCHAR(16) | non |  |
| `policy_version` | VARCHAR(32) | non |  |
| `model_digest` | VARCHAR(128) | oui |  |
| `input_snapshot` | JSONB | non |  |
| `requested_by_user_id` | UUID | oui | `users.id` |
| `attempts` | INTEGER | non |  |
| `max_attempts` | INTEGER | non |  |
| `steps_used` | INTEGER | non |  |
| `max_steps` | INTEGER | non |  |
| `calls_used` | INTEGER | non |  |
| `max_calls` | INTEGER | non |  |
| `not_before` | TIMESTAMP WITH TIME ZONE | non |  |
| `deadline_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `lease_owner` | VARCHAR(128) | oui |  |
| `lease_expires_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `heartbeat_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `last_error_code` | VARCHAR(64) | oui |  |
| `finished_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `ai`

### <a id="ai_automation_settings"></a>`ai_automation_settings`

Modèle `AiAutomationSettings` — Dossier (RLS). Lot 7F : déclenchements automatiques de l'assistant IA, par dossier. Tout est désactivé par défaut ; chaque changement est audité. Un déclenchement automatique ne fait que **demander** ce qu'une personne aurait demandé d'un clic (lecture, proposition, catégorisation) : rien n'est validé ni appliqué en comptabilité.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `companies.id` |
| `draft_from_attachment` | BOOLEAN | non |  |
| `categorize_statements` | BOOLEAN | non |  |
| `weekly_review` | BOOLEAN | non |  |
| `reminder_drafts` | BOOLEAN | non |  |
| `weekly_review_ran_on` | DATE | oui |  |
| `reminder_drafts_ran_on` | DATE | oui |  |
| `revision` | INTEGER | non |  |
| `updated_by_user_id` | UUID | non | `users.id` |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="ai_doc_questions"></a>`ai_doc_questions`

Modèle `AiDocQuestion` — Dossier (RLS). Lot A09 : question en langage courant sur les pièces du dossier. Kora cherche lui-même les extraits pertinents (recherche plein texte PostgreSQL sur le texte déjà lu des pièces) ; l'IA ne voit que ces extraits bornés. `result` contient la réponse **contrôlée par Kora** et ses citations (pièce + extrait). Historique propre à chaque personne ; jamais supprimé par l'application.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `question` | TEXT | non |  |
| `status` | VARCHAR(16) | non |  |
| `result` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="ai_guided_drafts"></a>`ai_guided_drafts`

Modèle `AiGuidedDraft` — Dossier (RLS). Lot 7G : phrase décrivant une opération courante. L'IA n'en tire que les paramètres de la saisie guidée (opération, éléments de listes fermées, montant et date recopiés de la phrase) ; `result` contient ces paramètres **contrôlés par Kora**, qui pré-remplissent le formulaire. Aucune écriture n'est créée ici. Historique propre à chaque personne ; jamais supprimé par l'application.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `text` | TEXT | non |  |
| `status` | VARCHAR(16) | non |  |
| `result` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="ai_partner_drafts"></a>`ai_partner_drafts`

Modèle `AiPartnerDraft` — Dossier (RLS). Lot 7I : texte collé (signature d'e-mail, en-tête de facture, carte de visite) dont l'IA ne tire que des valeurs recopiées ; `result` contient ces valeurs **contrôlées par Kora** et les doublons possibles. La fiche tiers n'est créée que par le formulaire habituel, sur un clic de la personne. Historique propre à chaque personne ; jamais supprimé par l'application.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `text` | TEXT | non |  |
| `status` | VARCHAR(16) | non |  |
| `result` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="ai_proposals"></a>`ai_proposals`

Modèle `AiProposal` — Dossier (RLS). Lot 7B : proposition d'écriture rédigée par l'IA à partir de la lecture d'une pièce. Jamais appliquée seule : la personne la corrige puis la confirme, ce qui remplace le brouillon de l'écriture de la pièce (`applied_at`).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `attachments.tenant_id`, `companies.id` |
| `attachment_id` | UUID | non | `attachments.id` |
| `status` | VARCHAR(16) | non |  |
| `proposal` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `applied_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `applied_by_user_id` | UUID | oui | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="ai_questions"></a>`ai_questions`

Modèle `AiQuestion` — Dossier (RLS). Lot 7D : question en langage naturel sur les chiffres du dossier. L'IA ne produit qu'un plan (indicateur du catalogue, période, préfixe de compte) ; `answer` contient les chiffres **calculés par Kora** sur les écritures validées au moment de la réponse. Historique propre à chaque personne ; jamais supprimé par l'application.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `question` | TEXT | non |  |
| `status` | VARCHAR(16) | non |  |
| `plan` | JSONB | oui |  |
| `answer` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="ai_reminder_drafts"></a>`ai_reminder_drafts`

Modèle `AiReminderDraft` — Dossier (RLS). Lot 7F2 : message de relance rédigé par l'IA pour une facture échue et un niveau de relance. `message` est un modèle sans chiffre, dont les champs {client}, {facture} et {echeance} sont remplis par Kora à l'affichage. Jamais envoyé par l'IA : une personne le relit et crée la relance.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `sales_documents.tenant_id` |
| `document_id` | UUID | non | `sales_documents.id` |
| `level` | INTEGER | non |  |
| `message` | TEXT | non |  |
| `model` | VARCHAR(64) | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="ai_review_commentaries"></a>`ai_review_commentaries`

Modèle `AiReviewCommentary` — Dossier (RLS). Lot 7E : commentaire de l'IA sur la revue automatique d'une période. `review` fige les constats commentés (codes de règle, gravité, nombre, période, seuils) au moment de la demande ; `commentary` contient la synthèse et un commentaire par constat, **sans aucun chiffre** (contrôlé). Partagé par les membres du dossier ; jamais supprimé par l'application.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `date_from` | DATE | non |  |
| `date_to` | DATE | non |  |
| `status` | VARCHAR(16) | non |  |
| `review` | JSONB | non |  |
| `commentary` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="ai_sales_drafts"></a>`ai_sales_drafts`

Modèle `AiSalesDraft` — Dossier (RLS). Lot 7H : phrase décrivant une facture ou un devis. L'IA n'en tire que le type, un client et des taux de listes fermées, et les désignations, quantités et prix recopiés de la phrase ; `result` contient ces valeurs **contrôlées par Kora**. Le brouillon de vente n'est créé que sur un clic de la personne (`applied_at`, une seule fois ; `document_id` = brouillon créé, simple référence : un brouillon peut être supprimé ensuite). Historique propre à chaque personne ; jamais supprimé par l'application.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `text` | TEXT | non |  |
| `status` | VARCHAR(16) | non |  |
| `result` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `applied_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `applied_by_user_id` | UUID | oui | `users.id` |
| `document_id` | UUID | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="ai_statement_categorizations"></a>`ai_statement_categorizations`

Modèle `AiStatementCategorization` — Dossier (RLS). Lot 7C : contreparties proposées par l'IA pour les lignes en attente d'un relevé. Jamais appliquées seules : chaque ligne attend le clic d'une personne, qui crée alors le mouvement (écriture validée) et le rapproche ; `proposals[ligne] ["applied_movement_id"]` le trace et empêche une seconde application.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `bank_statements.tenant_id`, `companies.id` |
| `statement_id` | UUID | non | `bank_statements.id` |
| `status` | VARCHAR(16) | non |  |
| `proposals` | JSONB | oui |  |
| `lines_sent` | INTEGER | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `input_tokens` | INTEGER | oui |  |
| `output_tokens` | INTEGER | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="attachment_readings"></a>`attachment_readings`

Modèle `AttachmentReading` — Dossier (RLS). Lecture assistée d'une pièce par la passerelle IA : texte reconnu, confiance et suggestions jamais appliquées seules.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `attachments.tenant_id`, `companies.id` |
| `attachment_id` | UUID | non | `attachments.id` |
| `status` | VARCHAR(16) | non |  |
| `text` | TEXT | oui |  |
| `text_truncated` | BOOLEAN | non |  |
| `pages` | INTEGER | oui |  |
| `confidence_pct` | INTEGER | oui |  |
| `suggestions` | JSONB | oui |  |
| `error_code` | VARCHAR(40) | oui |  |
| `model` | VARCHAR(64) | oui |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `completed_at` | TIMESTAMP WITH TIME ZONE | oui |  |

## Domaine `ai_monitor`

### <a id="ai_engine_probes"></a>`ai_engine_probes`

Modèle `AiEngineProbe` — Plateforme. Une sonde `GET /readyz` de la passerelle IA ; `alert` marque une bascule notifiée.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `probed_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `status` | VARCHAR(16) | non |  |
| `latency_ms` | INTEGER | non |  |
| `alert` | VARCHAR(8) | oui |  |

## Domaine `analytics`

### <a id="analytic_allocation_corrections"></a>`analytic_allocation_corrections`

Modèle `AnalyticAllocationCorrection` — Dossier (RLS). Version motivée de la ventilation d'une ligne (V08d) ; l'initiale reste intacte.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `journal_lines.tenant_id` |
| `line_id` | UUID | non | `journal_lines.id` |
| `version` | INTEGER | non |  |
| `reason` | VARCHAR(500) | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="analytic_allocations"></a>`analytic_allocations`

Modèle `AnalyticAllocation` — Dossier (RLS). Ventilation séparée du grand livre, non modifiable par le rôle runtime.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `analytic_centers.tenant_id`, `companies.id`, `journal_lines.tenant_id` |
| `line_id` | UUID | non | `journal_lines.id` |
| `center_id` | UUID | non | `analytic_centers.id` |
| `amount` | BIGINT | non |  |

### <a id="analytic_axes"></a>`analytic_axes`

Modèle `AnalyticAxis` — Dossier (RLS). Catalogue d'axes (identité) ; aucune ventilation stockée ici (pas de double comptage).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `code` | VARCHAR(64) | non |  |
| `label` | VARCHAR(200) | non |  |
| `is_active` | BOOLEAN | non |  |

### <a id="analytic_axis_allocations"></a>`analytic_axis_allocations`

Modèle `AnalyticAxisAllocation` — Dossier (RLS). Version de la ventilation d'une ligne sur un axe (1 = initiale, sans motif).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `analytic_axes.tenant_id`, `analytic_axis_templates.tenant_id`, `companies.id`, `journal_lines.tenant_id` |
| `axis_id` | UUID | non | `analytic_axes.id`, `analytic_axis_templates.axis_id` |
| `line_id` | UUID | non | `journal_lines.id` |
| `version` | INTEGER | non |  |
| `reason` | VARCHAR(500) | oui |  |
| `template_id` | UUID | oui | `analytic_axis_templates.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="analytic_axis_shares"></a>`analytic_axis_shares`

Modèle `AnalyticAxisShare` — Dossier (RLS). Part d'une ventilation analytique attribuée à une valeur d'axe (poids et montant en unités mineures).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `analytic_axis_allocations.tenant_id`, `analytic_axis_values.tenant_id`, `companies.id` |
| `axis_id` | UUID | non | `analytic_axis_allocations.axis_id`, `analytic_axis_values.axis_id` |
| `allocation_id` | UUID | non | `analytic_axis_allocations.id` |
| `value_id` | UUID | non | `analytic_axis_values.id` |
| `weight` | INTEGER | non |  |
| `amount` | BIGINT | non |  |

### <a id="analytic_axis_template_weights"></a>`analytic_axis_template_weights`

Modèle `AnalyticAxisTemplateWeight` — Dossier (RLS). Poids d'une valeur d'axe dans un modèle de ventilation analytique.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `analytic_axis_templates.tenant_id`, `analytic_axis_values.tenant_id`, `companies.id` |
| `axis_id` | UUID | non | `analytic_axis_templates.axis_id`, `analytic_axis_values.axis_id` |
| `template_id` | UUID | non | `analytic_axis_templates.id` |
| `value_id` | UUID | non | `analytic_axis_values.id` |
| `weight` | INTEGER | non |  |

### <a id="analytic_axis_templates"></a>`analytic_axis_templates`

Modèle `AnalyticAxisTemplate` — Dossier (RLS). Modèle de ventilation réutilisable d'un axe (poids par valeur).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `analytic_axes.tenant_id`, `companies.id` |
| `axis_id` | UUID | non | `analytic_axes.id` |
| `name` | VARCHAR(120) | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="analytic_axis_values"></a>`analytic_axis_values`

Modèle `AnalyticAxisValue` — Dossier (RLS). Valeur d'un axe (PROJET → P1, P2…) ; code normalisé, unique dans l'axe.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `analytic_axes.tenant_id`, `companies.id` |
| `axis_id` | UUID | non | `analytic_axes.id` |
| `code` | VARCHAR(64) | non |  |
| `label` | VARCHAR(200) | non |  |

### <a id="analytic_centers"></a>`analytic_centers`

Modèle `AnalyticCenter` — Dossier (RLS). Centre analytique du dossier, cible des ventilations de charges et de produits.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `code` | VARCHAR(64) | non |  |
| `label` | VARCHAR(200) | non |  |

### <a id="analytic_correction_shares"></a>`analytic_correction_shares`

Modèle `AnalyticCorrectionShare` — Dossier (RLS). Part d'une correction analytique attribuée à un centre (montant en unités mineures).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `analytic_allocation_corrections.tenant_id`, `analytic_centers.tenant_id`, `companies.id` |
| `correction_id` | UUID | non | `analytic_allocation_corrections.id` |
| `center_id` | UUID | non | `analytic_centers.id` |
| `amount` | BIGINT | non |  |

## Domaine `assets`

### <a id="fixed_assets"></a>`fixed_assets`

Modèle `FixedAsset` — Dossier (RLS). Immobilisation du dossier : coût d'acquisition, valeur résiduelle et nombre de périodes d'amortissement (montants en unités mineures).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `code` | VARCHAR(64) | non |  |
| `label` | VARCHAR(200) | non |  |
| `acquired_on` | DATE | non |  |
| `currency` | VARCHAR(3) | non |  |
| `cost` | BIGINT | non |  |
| `residual` | BIGINT | non |  |
| `periods` | INTEGER | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `attachments`

### <a id="attachments"></a>`attachments`

Modèle `Attachment` — Dossier (RLS). Pièce justificative d'une écriture, chiffrée dans le stockage objet (type lu dans le contenu, empreinte SHA-256).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `journal_entries.tenant_id` |
| `entry_id` | UUID | non | `journal_entries.id` |
| `filename` | VARCHAR(200) | non |  |
| `content_type` | VARCHAR(40) | non |  |
| `size_bytes` | INTEGER | non |  |
| `sha256` | VARCHAR(64) | non |  |
| `storage_key` | VARCHAR(200) | non |  |
| `wrapped_key` | BYTEA | non |  |
| `uploaded_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `audit`

### <a id="audit_chain_heads"></a>`audit_chain_heads`

Modèle `AuditChainHead` — Dossier (RLS). Tête de chaîne : verrouillée (FOR UPDATE) pour sérialiser les ajouts par chaîne.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | BIGINT | non |  |
| `tenant_id` | UUID | oui |  |
| `last_seq` | BIGINT | non |  |
| `last_hash` | VARCHAR(64) | non |  |

### <a id="audit_events"></a>`audit_events`

Modèle `AuditEvent` — Dossier (RLS). Événement du journal d'audit, chaîné par empreinte SHA-256 (hash du précédent) pour détecter toute altération.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | BIGINT | non |  |
| `tenant_id` | UUID | oui |  |
| `seq` | BIGINT | non |  |
| `occurred_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `actor_user_id` | UUID | oui |  |
| `action` | VARCHAR(100) | non |  |
| `entity_type` | VARCHAR(100) | non |  |
| `entity_id` | VARCHAR(100) | oui |  |
| `payload` | JSONB | non |  |
| `ip_address` | VARCHAR(45) | oui |  |
| `prev_hash` | VARCHAR(64) | non |  |
| `hash` | VARCHAR(64) | non |  |

## Domaine `billing`

### <a id="subscription_billing_counters"></a>`subscription_billing_counters`

Modèle `BillingCounter` — Plateforme. Compteur de numérotation sans trou des factures d'abonnement, par série et par année.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `series` | VARCHAR(8) | non |  |
| `year` | INTEGER | non |  |
| `last_value` | INTEGER | non |  |

### <a id="subscription_invoices"></a>`subscription_invoices`

Modèle `SubscriptionInvoice` — Plateforme. Facture d'abonnement émise par la plateforme à un dossier : offre, période, montants HT, TVA et TTC, annulation tracée.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `number` | VARCHAR(32) | non |  |
| `company_id` | UUID | non | `companies.id` |
| `offer_code` | VARCHAR(64) | oui | `commercial_offer_versions.code` |
| `offer_version` | INTEGER | oui | `commercial_offer_versions.version` |
| `label` | VARCHAR(200) | non |  |
| `period_start` | DATE | non |  |
| `period_months` | INTEGER | non |  |
| `period_end` | DATE | non |  |
| `issue_date` | DATE | non |  |
| `due_date` | DATE | non |  |
| `currency` | VARCHAR(3) | non |  |
| `amount_ht` | BIGINT | non |  |
| `vat_rate_bp` | INTEGER | non |  |
| `vat_amount` | BIGINT | non |  |
| `amount_ttc` | BIGINT | non |  |
| `paid_amount` | BIGINT | non |  |
| `cancelled_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `cancel_reason` | VARCHAR(500) | oui |  |
| `cancelled_by_user_id` | UUID | oui | `users.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="subscription_payments"></a>`subscription_payments`

Modèle `SubscriptionPayment` — Plateforme. Règlement enregistré d'une facture d'abonnement, idempotent, avec numéro de reçu.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `invoice_id` | UUID | non | `subscription_invoices.id` |
| `receipt_number` | VARCHAR(32) | non |  |
| `amount` | BIGINT | non |  |
| `method` | VARCHAR(16) | non |  |
| `reference` | VARCHAR(80) | oui |  |
| `received_on` | DATE | non |  |
| `note` | VARCHAR(500) | oui |  |
| `idempotency_key` | VARCHAR(64) | non |  |
| `recorded_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `budgets`

### <a id="budget_dimensions"></a>`budget_dimensions`

Modèle `BudgetDimension` — Dossier (RLS). Valeur de dimension budgétaire (catalogue) ; non liée aux expense_budgets.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `kind` | VARCHAR(32) | non |  |
| `code` | VARCHAR(64) | non |  |
| `label` | VARCHAR(200) | non |  |
| `is_active` | BOOLEAN | non |  |

### <a id="expense_budget_phasings"></a>`expense_budget_phasings`

Modèle `ExpenseBudgetPhasing` — Dossier (RLS). Profil mensuel versionné (V07e) : poids relatifs, un par mois de l'exercice.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `expense_budgets.tenant_id` |
| `budget_id` | UUID | non | `expense_budgets.id` |
| `version` | INTEGER | non |  |
| `weights` | BIGINT[] | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="expense_budget_revisions"></a>`expense_budget_revisions`

Modèle `ExpenseBudgetRevision` — Dossier (RLS). Révision additive (V07d) : le montant courant est celui de la dernière révision.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `expense_budgets.tenant_id` |
| `budget_id` | UUID | non | `expense_budgets.id` |
| `revision` | INTEGER | non |  |
| `amount` | BIGINT | non |  |
| `reason` | VARCHAR(500) | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="expense_budgets"></a>`expense_budgets`

Modèle `ExpenseBudget` — Dossier (RLS). Budget de charges d'un compte pour un exercice (montant en unités mineures).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id`, `fiscal_years.tenant_id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `account_id` | UUID | non | `accounts.id` |
| `amount` | BIGINT | non |  |

## Domaine `cashflow`

### <a id="cashflow_settings"></a>`cashflow_settings`

Modèle `CashflowSettings` — Dossier (RLS). Seuils d'alerte et défauts d'affichage de la prévision (une ligne par dossier).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `critical_floor_minor` | BIGINT | non |  |
| `warning_floor_minor` | BIGINT | oui |  |
| `default_horizon_days` | SMALLINT | non |  |
| `default_scenario` | VARCHAR(16) | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="cashflow_snapshot_lines"></a>`cashflow_snapshot_lines`

Modèle `CashflowSnapshotLine` — Dossier (RLS). Une ligne par jour et par source de l'horizon d'un instantané.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `cashflow_snapshots.tenant_id`, `companies.id` |
| `snapshot_id` | UUID | non | `cashflow_snapshots.id` |
| `flow_date` | DATE | non |  |
| `source` | VARCHAR(8) | non |  |
| `inflow_minor` | BIGINT | non |  |
| `outflow_minor` | BIGINT | non |  |
| `projected_balance_minor` | BIGINT | non |  |

### <a id="cashflow_snapshots"></a>`cashflow_snapshots`

Modèle `CashflowSnapshot` — Dossier (RLS). Instantané de prévision figé : base de la comparaison prévisionnel/réalisé.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `generated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `generated_by_user_id` | UUID | oui | `users.id` |
| `as_of` | DATE | non |  |
| `horizon_days` | SMALLINT | non |  |
| `scenario` | VARCHAR(16) | non |  |
| `opening_total_minor` | BIGINT | non |  |
| `status` | VARCHAR(24) | non |  |
| `first_critical_date` | DATE | oui |  |
| `lowest_balance_minor` | BIGINT | non |  |
| `lowest_balance_date` | DATE | non |  |
| `beyond_horizon_inflow_minor` | BIGINT | non |  |
| `beyond_horizon_outflow_minor` | BIGINT | non |  |
| `insufficient_data` | BOOLEAN | non |  |
| `history_months_used` | SMALLINT | non |  |
| `assumptions_jsonb` | JSONB | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `commercial_scopes`

### <a id="commercial_scope_attachments"></a>`commercial_scope_attachments`

Modèle `CommercialScopeAttachment` — Plateforme. Rattachement explicite d'un dossier ; la ligne est conservée après détachement.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `subscription_id` | UUID | non | `commercial_scope_subscriptions.id` |
| `company_id` | UUID | non | `companies.id` |
| `attached_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `attached_by_user_id` | UUID | non | `users.id` |
| `detached_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `detached_by_user_id` | UUID | oui | `users.id` |

### <a id="commercial_scope_events"></a>`commercial_scope_events`

Modèle `CommercialScopeEvent` — Plateforme. Historique en ajout seul : qui, quand, motif.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | BIGINT | non |  |
| `subscription_id` | UUID | non | `commercial_scope_subscriptions.id` |
| `company_id` | UUID | oui | `companies.id` |
| `action` | VARCHAR(64) | non |  |
| `actor_user_id` | UUID | non | `users.id` |
| `reason` | VARCHAR(500) | oui |  |
| `payload` | JSONB | non |  |
| `occurred_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="commercial_scope_subscriptions"></a>`commercial_scope_subscriptions`

Modèle `CommercialScopeSubscription` — Plateforme. Abonnement d'un cabinet ou d'une entreprise à une version d'offre.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `kind` | VARCHAR(16) | non |  |
| `firm_id` | UUID | oui | `firms.id` |
| `company_id` | UUID | oui | `companies.id` |
| `offer_code` | VARCHAR(64) | non | `commercial_offer_versions.code` |
| `offer_version` | INTEGER | non | `commercial_offer_versions.version` |
| `starts_on` | DATE | non |  |
| `ends_on` | DATE | non |  |
| `closed_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `email_outbox`

### <a id="email_outbox"></a>`email_outbox`

Modèle `EmailOutbox` — Plateforme. File d'envoi des emails préparés par l'API et distribués par le worker, avec réessais tracés.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `payload` | JSONB | non |  |
| `status` | VARCHAR(16) | non |  |
| `attempts` | INTEGER | non |  |
| `last_error` | TEXT | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `dispatched_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `exports`

### <a id="export_jobs"></a>`export_jobs`

Modèle `ExportJob` — Dossier (RLS). Export demandé (balance, grand livre, états…) produit en tâche de fond, fichier chiffré et expirant.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id` |
| `kind` | VARCHAR(32) | non |  |
| `file_format` | VARCHAR(8) | non |  |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `date_from` | DATE | non |  |
| `date_to` | DATE | non |  |
| `account_id` | UUID | oui |  |
| `status` | VARCHAR(16) | non |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `ip_address` | VARCHAR(45) | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `started_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `finished_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `rows` | INTEGER | oui |  |
| `filename` | VARCHAR(200) | oui |  |
| `size_bytes` | BIGINT | oui |  |
| `storage_key` | VARCHAR(200) | oui |  |
| `wrapped_key` | BYTEA | oui |  |
| `error_detail` | VARCHAR(500) | oui |  |

## Domaine `funding`

### <a id="funding_pack_documents"></a>`funding_pack_documents`

Modèle `FundingPackDocument` — Dossier (RLS). Pièce figée d'un dossier de financement, chiffrée dans le stockage objet (clé enveloppée, empreinte SHA-256).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `funding_packs.tenant_id` |
| `pack_id` | UUID | non | `funding_packs.id` |
| `kind` | VARCHAR(32) | non |  |
| `filename` | VARCHAR(200) | non |  |
| `media_type` | VARCHAR(100) | non |  |
| `size_bytes` | INTEGER | non |  |
| `sha256` | VARCHAR(64) | non |  |
| `storage_key` | VARCHAR(200) | non |  |
| `wrapped_key` | BYTEA | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="funding_packs"></a>`funding_packs`

Modèle `FundingPack` — Dossier (RLS). Dossier de financement figé sur un exercice et une période, partageable avec un partenaire financier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `date_from` | DATE | non |  |
| `date_to` | DATE | non |  |
| `currency` | VARCHAR(3) | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="funding_share_accesses"></a>`funding_share_accesses`

Modèle `FundingShareAccess` — Dossier (RLS). Consultation tracée d'un lien de partage de dossier de financement (document consulté, IP, navigateur).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `funding_share_links.company_id` |
| `link_id` | UUID | non | `funding_share_links.id` |
| `document_kind` | VARCHAR(32) | oui |  |
| `ip_address` | VARCHAR(45) | oui |  |
| `user_agent` | VARCHAR(200) | oui |  |
| `accessed_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="funding_share_links"></a>`funding_share_links`

Modèle `FundingShareLink` — Plateforme. Lien de partage expirable et révocable d'un dossier de financement ; seule l'empreinte du jeton est conservée.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `company_id` | UUID | non | `companies.id`, `funding_packs.tenant_id` |
| `pack_id` | UUID | non | `funding_packs.id` |
| `recipient` | VARCHAR(200) | non |  |
| `token_hash` | VARCHAR(64) | non |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `revoked_by_user_id` | UUID | oui | `users.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `identity`

### <a id="companies"></a>`companies`

Modèle `Company` — Plateforme. Dossier d'entreprise = tenant. Toutes les données comptables y sont rattachées.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `legal_name` | VARCHAR(200) | non |  |
| `trade_name` | VARCHAR(200) | oui |  |
| `legal_form` | VARCHAR(16) | non |  |
| `rccm` | VARCHAR(64) | oui |  |
| `nif` | VARCHAR(64) | oui |  |
| `currency` | VARCHAR(3) | non |  |
| `address` | VARCHAR(500) | oui |  |
| `city` | VARCHAR(120) | oui |  |
| `phone` | VARCHAR(32) | oui |  |
| `firm_id` | UUID | oui | `firms.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `archived_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `archived_by_user_id` | UUID | oui | `users.id` |
| `archive_reason` | VARCHAR(500) | oui |  |

### <a id="company_memberships"></a>`company_memberships`

Modèle `CompanyMembership` — Plateforme. Rôle d'un utilisateur de la PME sur son dossier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `company_id` | UUID | non | `companies.id` |
| `user_id` | UUID | non | `users.id` |
| `role` | VARCHAR(32) | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="email_tokens"></a>`email_tokens`

Modèle `EmailToken` — Plateforme. Jeton à usage unique envoyé par email (réinitialisation, vérification d'adresse).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `user_id` | UUID | non | `users.id` |
| `purpose` | VARCHAR(32) | non |  |
| `email` | VARCHAR(320) | non |  |
| `token_hash` | VARCHAR(64) | non |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `used_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="firm_assignments"></a>`firm_assignments`

Modèle `FirmAssignment` — Plateforme. Affectation d'un collaborateur de cabinet à un dossier client du cabinet.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `firm_membership_id` | UUID | non | `firm_memberships.id` |
| `company_id` | UUID | non | `companies.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="firm_memberships"></a>`firm_memberships`

Modèle `FirmMembership` — Plateforme. Appartenance d'un utilisateur à un cabinet comptable, avec son rôle dans le cabinet.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `firm_id` | UUID | non | `firms.id` |
| `user_id` | UUID | non | `users.id` |
| `role` | VARCHAR(32) | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="firms"></a>`firms`

Modèle `Firm` — Plateforme. Cabinet comptable : gère plusieurs dossiers d'entreprises.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `name` | VARCHAR(200) | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="invitations"></a>`invitations`

Modèle `Invitation` — Plateforme. Invitation d'une personne sans compte Kora à rejoindre un dossier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `company_id` | UUID | non | `companies.id` |
| `email` | VARCHAR(320) | non |  |
| `role` | VARCHAR(32) | non |  |
| `invited_by_user_id` | UUID | non | `users.id` |
| `locale` | VARCHAR(5) | non |  |
| `token_hash` | VARCHAR(64) | oui |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `sent_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `accepted_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `accepted_user_id` | UUID | oui | `users.id` |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="recovery_codes"></a>`recovery_codes`

Modèle `RecoveryCode` — Plateforme. Code de secours 2FA à usage unique (stocké haché).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `user_id` | UUID | non | `users.id` |
| `code_hash` | VARCHAR(64) | non |  |
| `used_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="refresh_tokens"></a>`refresh_tokens`

Modèle `RefreshToken` — Plateforme. Jeton de rafraîchissement opaque, stocké haché, avec rotation par famille.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `user_id` | UUID | non | `users.id` |
| `family_id` | UUID | non |  |
| `token_hash` | VARCHAR(64) | non |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `used_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `revoked_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `user_agent` | VARCHAR(300) | oui |  |
| `ip_address` | INET | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="users"></a>`users`

Modèle `User` — Plateforme. Compte utilisateur de la plateforme : identité, mot de passe argon2id, second facteur TOTP chiffré et verrouillage.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `email` | VARCHAR(320) | non |  |
| `password_hash` | VARCHAR(255) | non |  |
| `full_name` | VARCHAR(200) | non |  |
| `locale` | VARCHAR(5) | non |  |
| `is_active` | BOOLEAN | non |  |
| `is_platform_admin` | BOOLEAN | non |  |
| `email_verified_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `failed_login_count` | INTEGER | non |  |
| `locked_until` | TIMESTAMP WITH TIME ZONE | oui |  |
| `token_version` | INTEGER | non |  |
| `totp_secret_encrypted` | BYTEA | oui |  |
| `totp_enabled_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `totp_last_used_step` | BIGINT | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `imports`

### <a id="accounting_import_batches"></a>`accounting_import_batches`

Modèle `ImportBatch` — Dossier (RLS). Référence d'un objet chiffré, jamais le contenu du fichier en clair.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `uploaded_by_user_id` | UUID | non | `users.id` |
| `format` | VARCHAR(8) | non |  |
| `currency` | VARCHAR(3) | non |  |
| `delimiter` | VARCHAR(4) | non |  |
| `size_bytes` | INTEGER | non |  |
| `sha256` | VARCHAR(64) | non |  |
| `storage_key` | VARCHAR(200) | non |  |
| `wrapped_key` | BYTEA | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `expires_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `precheck_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `precheck_rows` | BIGINT | oui |  |
| `precheck_entries` | BIGINT | oui |  |
| `precheck_debit` | BIGINT | oui |  |
| `precheck_credit` | BIGINT | oui |  |
| `precheck_valid` | BOOLEAN | oui |  |
| `precheck_issue_count` | INTEGER | oui |  |
| `precheck_stored_issues` | INTEGER | oui |  |
| `confirmed_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `confirmed_by_user_id` | UUID | oui | `users.id` |
| `confirmed_entries` | BIGINT | oui |  |

### <a id="accounting_import_entries"></a>`accounting_import_entries`

Modèle `ImportBatchEntry` — Dossier (RLS). Traçabilité d'un batch confirmé : une ligne par brouillon généré.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `batch_id` | UUID | non | `accounting_import_batches.id` |
| `tenant_id` | UUID | non | `companies.id`, `journal_entries.tenant_id` |
| `entry_id` | UUID | non | `journal_entries.id` |

### <a id="accounting_import_issues"></a>`accounting_import_issues`

Modèle `ImportBatchIssue` — Dossier (RLS). Anomalie persistée d'un rapport de précontrôle, bornée et ordonnée.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `batch_id` | UUID | non | `accounting_import_batches.id` |
| `tenant_id` | UUID | non | `companies.id` |
| `seq` | INTEGER | non |  |
| `row_number` | INTEGER | non |  |
| `code` | VARCHAR(64) | non |  |

### <a id="accounting_import_jobs"></a>`accounting_import_jobs`

Modèle `ImportJob` — Dossier (RLS). Tâche de fond d'un import (lot L2) : précontrôle, confirmation ou validation en masse exécutés par le worker, jamais dans la requête HTTP.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounting_import_batches.tenant_id`, `companies.id` |
| `batch_id` | UUID | non | `accounting_import_batches.id` |
| `kind` | VARCHAR(16) | non |  |
| `status` | VARCHAR(16) | non |  |
| `requested_by_user_id` | UUID | non | `users.id` |
| `ip_address` | VARCHAR(45) | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `started_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `finished_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `result` | JSONB | oui |  |
| `error_detail` | VARCHAR(500) | oui |  |
| `error_samples` | JSONB | oui |  |

### <a id="accounting_import_mapping_runs"></a>`accounting_import_mapping_runs`

Modèle `ImportMappingRun` — Dossier (RLS). Trace durable d'une correspondance appliquée : empreinte du fichier source, réglages, totaux et issue. Survit à la purge des fichiers (24 h), d'où l'absence de clé étrangère vers les batches.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `source_batch_id` | UUID | non |  |
| `batch_id` | UUID | non |  |
| `kind` | VARCHAR(16) | non |  |
| `source_format` | VARCHAR(8) | non |  |
| `source_sha256` | VARCHAR(64) | non |  |
| `mapped_sha256` | VARCHAR(64) | non |  |
| `config` | JSONB | non |  |
| `config_sha256` | VARCHAR(64) | non |  |
| `profile_id` | UUID | oui |  |
| `profile_version` | INTEGER | oui |  |
| `source_rows` | INTEGER | non |  |
| `ignored_rows` | INTEGER | non |  |
| `entries` | INTEGER | non |  |
| `debit` | BIGINT | non |  |
| `credit` | BIGINT | non |  |
| `warnings` | INTEGER | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `confirmed_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `cancelled_at` | TIMESTAMP WITH TIME ZONE | oui |  |

### <a id="accounting_import_profiles"></a>`accounting_import_profiles`

Modèle `ImportProfile` — Dossier (RLS). Correspondance réutilisable d'un dossier. `version` augmente à chaque modification ; chaque migration conserve la copie exacte des réglages qu'elle a employés.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `name` | VARCHAR(80) | non |  |
| `kind` | VARCHAR(16) | non |  |
| `version` | INTEGER | non |  |
| `config` | JSONB | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `updated_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `integrity`

### <a id="integrity_runs"></a>`integrity_runs`

Modèle `IntegrityRun` — Dossier (RLS). Passage du contrôle d'intégrité d'un exercice (manuel ou hebdomadaire) : résultat des six contrôles conservé en ajout seul, avec le lignage de chaque contrôle.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `origin` | VARCHAR(16) | non |  |
| `run_date` | DATE | non |  |
| `requested_by_user_id` | UUID | oui | `users.id` |
| `ok` | BOOLEAN | non |  |
| `anomaly_count` | INTEGER | non |  |
| `results` | JSONB | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `ledger`

### <a id="journal_entries"></a>`journal_entries`

Modèle `JournalEntry` — Dossier (RLS). Écriture comptable. Brouillon : modifiable, sans numéro. Validée : numérotée (séquence sans trou par journal et par exercice) et immuable.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journal_entries.tenant_id`, `journals.tenant_id` |
| `journal_id` | UUID | non | `journals.id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `entry_date` | DATE | non |  |
| `number` | INTEGER | oui |  |
| `reference` | VARCHAR(60) | oui |  |
| `label` | VARCHAR(200) | non |  |
| `status` | VARCHAR(8) | non |  |
| `origin` | VARCHAR(16) | non |  |
| `reversal_of_id` | UUID | oui | `journal_entries.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `posted_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `posted_by_user_id` | UUID | oui | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="journal_lines"></a>`journal_lines`

Modèle `JournalLine` — Dossier (RLS). Ligne d'écriture : un montant au débit *ou* au crédit, en unités mineures.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id`, `journal_entries.tenant_id` |
| `entry_id` | UUID | non | `journal_entries.id` |
| `line_no` | SMALLINT | non |  |
| `account_id` | UUID | non | `accounts.id` |
| `label` | VARCHAR(200) | oui |  |
| `debit` | BIGINT | non |  |
| `credit` | BIGINT | non |  |

### <a id="journal_sequences"></a>`journal_sequences`

Modèle `JournalSequence` — Dossier (RLS). Dernier numéro attribué par journal et par exercice. Verrouillée (FOR UPDATE) à chaque validation : deux validations simultanées ne peuvent pas obtenir le même numéro, et un numéro n'est consommé que si la validation aboutit (pas de trou).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journals.tenant_id` |
| `journal_id` | UUID | non | `journals.id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `last_number` | INTEGER | non |  |

### <a id="journals"></a>`journals`

Modèle `Journal` — Dossier (RLS). Journal comptable du dossier (achats, ventes, banque, caisse, Mobile Money, opérations diverses, à-nouveaux).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `code` | VARCHAR(8) | non |  |
| `label` | VARCHAR(120) | non |  |
| `kind` | VARCHAR(24) | non |  |
| `is_active` | BOOLEAN | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="lettering_lines"></a>`lettering_lines`

Modèle `LetteringLine` — Dossier (RLS). Ligne d'écriture rattachée à un lettrage ; les lignes validées restent immuables.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `companies.id`, `journal_lines.tenant_id`, `letterings.tenant_id` |
| `lettering_id` | UUID | non | `letterings.id` |
| `line_id` | UUID | non | `journal_lines.id` |

### <a id="letterings"></a>`letterings`

Modèle `Lettering` — Dossier (RLS). Lettrage : rapprochement de lignes validées d'un compte de tiers dont la somme (débits - crédits) est nulle (ex. facture et règlement). Les lignes restent immuables ; le lettrage est stocké à part et peut être défait.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id` |
| `account_id` | UUID | non | `accounts.id` |
| `sequence` | INTEGER | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `licenses`

### <a id="commercial_license_periods"></a>`commercial_license_periods`

Modèle `CommercialLicensePeriod` — Dossier (RLS). Période de licence commerciale d'un dossier : offre versionnée, bornes de dates et suspension éventuelle.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `offer_code` | VARCHAR(64) | non | `commercial_offer_versions.code` |
| `offer_version` | INTEGER | non | `commercial_offer_versions.version` |
| `kind` | VARCHAR(16) | non |  |
| `starts_on` | DATE | non |  |
| `ends_on` | DATE | non |  |
| `suspended` | BOOLEAN | non |  |

### <a id="license_expiry_notices"></a>`license_expiry_notices`

Modèle `LicenseExpiryNotice` — Dossier (RLS). Alerte d'expiration déjà envoyée pour une période (D2-a) : une seule par palier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `license_id` | UUID | non | `commercial_license_periods.id` |
| `threshold_days` | INTEGER | non |  |
| `sent_on` | DATE | non |  |

## Domaine `modules`

### <a id="tenant_module_overrides"></a>`tenant_module_overrides`

Modèle `TenantModuleOverride` — Dossier (RLS). Choix administratif d'activation d'un module pour un dossier, versionné et audité.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `companies.id` |
| `module` | VARCHAR(32) | non |  |
| `enabled` | BOOLEAN | non |  |
| `revision` | INTEGER | non |  |
| `updated_by_user_id` | UUID | non | `users.id` |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `offers`

### <a id="commercial_offer_versions"></a>`commercial_offer_versions`

Modèle `CommercialOfferVersion` — Plateforme. Version d'une offre commerciale : modules inclus et plafonds de dossiers actifs et de collaborateurs.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `code` | VARCHAR(64) | non |  |
| `version` | INTEGER | non |  |
| `modules` | VARCHAR(32)[] | non |  |
| `active_dossiers` | INTEGER | oui |  |
| `collaborators` | INTEGER | oui |  |

## Domaine `organization`

### <a id="fiscal_years"></a>`fiscal_years`

Modèle `FiscalYear` — Dossier (RLS). Exercice comptable du dossier : bornes, statut (ouvert, clôturé), verrouillage de période et auteur de la clôture.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `start_date` | DATE | non |  |
| `end_date` | DATE | non |  |
| `status` | VARCHAR(16) | non |  |
| `closed_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `closed_by_user_id` | UUID | oui | `users.id` |
| `locked_until` | DATE | oui |  |
| `renewal_reminded_on` | DATE | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `partners`

### <a id="partners"></a>`partners`

Modèle `Partner` — Dossier (RLS). Tiers du dossier (client, fournisseur ou les deux) : mentions fiscales et comptes de tiers par défaut.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id` |
| `name` | VARCHAR(200) | non |  |
| `is_client` | BOOLEAN | non |  |
| `is_supplier` | BOOLEAN | non |  |
| `tax_id` | VARCHAR(50) | oui |  |
| `rccm` | VARCHAR(50) | oui |  |
| `address` | VARCHAR(300) | oui |  |
| `email` | VARCHAR(254) | oui |  |
| `phone` | VARCHAR(30) | oui |  |
| `contact_name` | VARCHAR(120) | oui |  |
| `default_client_account_id` | UUID | oui | `accounts.id` |
| `default_supplier_account_id` | UUID | oui | `accounts.id` |
| `notes` | TEXT | oui |  |
| `is_active` | BOOLEAN | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `payroll`

### <a id="payroll_contracts"></a>`payroll_contracts`

Modèle `PayrollContract` — Dossier (RLS). Contrat daté ; seule la date de fin peut évoluer (déclencheur PostgreSQL).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `payroll_employees.tenant_id` |
| `employee_id` | UUID | non | `payroll_employees.id` |
| `kind` | VARCHAR(16) | non |  |
| `base_salary` | BIGINT | non |  |
| `starts_on` | DATE | non |  |
| `ends_on` | DATE | oui |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="payroll_employees"></a>`payroll_employees`

Modèle `PayrollEmployee` — Dossier (RLS). Salarié du dossier pour la paie : matricule, poste, catégorie, numéro CNSS, dates d'entrée et de sortie.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `matricule` | VARCHAR(32) | non |  |
| `full_name` | VARCHAR(200) | non |  |
| `job_title` | VARCHAR(120) | oui |  |
| `department` | VARCHAR(120) | oui |  |
| `category` | VARCHAR(120) | oui |  |
| `cnss_number` | VARCHAR(40) | oui |  |
| `hired_on` | DATE | non |  |
| `left_on` | DATE | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="payroll_items"></a>`payroll_items`

Modèle `PayrollItem` — Dossier (RLS). Élément variable saisi en montant (aucun taux, aucune exonération supposée).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `payroll_slips.tenant_id` |
| `slip_id` | UUID | non | `payroll_slips.id` |
| `kind` | VARCHAR(24) | non |  |
| `label` | VARCHAR(200) | non |  |
| `amount` | BIGINT | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="payroll_runs"></a>`payroll_runs`

Modèle `PayrollRun` — Dossier (RLS). Lot mensuel : DRAFT (recalculable) → FINALIZED (immuable) → CANCELLED (motivé).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `period` | DATE | non |  |
| `status` | VARCHAR(16) | non |  |
| `revision` | INTEGER | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `finalized_by_user_id` | UUID | oui | `users.id` |
| `finalized_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `cancelled_by_user_id` | UUID | oui | `users.id` |
| `cancelled_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `cancel_reason` | VARCHAR(500) | oui |  |

### <a id="payroll_slips"></a>`payroll_slips`

Modèle `PayrollSlip` — Dossier (RLS). Bulletin simulé : identité, contrat, montants et règles figés dans le lot.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `payroll_contracts.tenant_id`, `payroll_runs.tenant_id` |
| `run_id` | UUID | non | `payroll_runs.id` |
| `employee_id` | UUID | non | `payroll_contracts.employee_id` |
| `contract_id` | UUID | non | `payroll_contracts.id` |
| `matricule` | VARCHAR(32) | non |  |
| `full_name` | VARCHAR(200) | non |  |
| `job_title` | VARCHAR(120) | oui |  |
| `department` | VARCHAR(120) | oui |  |
| `category` | VARCHAR(120) | oui |  |
| `cnss_number` | VARCHAR(40) | oui |  |
| `contract_kind` | VARCHAR(16) | non |  |
| `base_salary` | BIGINT | non |  |
| `gains` | BIGINT | non |  |
| `absences` | BIGINT | non |  |
| `gross` | BIGINT | non |  |
| `cnss_base` | BIGINT | non |  |
| `cnss_employee` | BIGINT | non |  |
| `cnss_employer` | BIGINT | non |  |
| `rts_base` | BIGINT | non |  |
| `rts` | BIGINT | non |  |
| `vf` | BIGINT | non |  |
| `net` | BIGINT | non |  |
| `advances` | BIGINT | non |  |
| `other_deductions` | BIGINT | non |  |
| `net_payable` | BIGINT | non |  |
| `employer_cost` | BIGINT | non |  |
| `rules` | JSONB | non |  |
| `warnings` | JSONB | non |  |

## Domaine `prospects`

### <a id="demo_requests"></a>`demo_requests`

Modèle `DemoRequest` — Plateforme. Demande de démonstration reçue du site public, avec consentement daté et suivi de statut.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `full_name` | VARCHAR(120) | non |  |
| `company` | VARCHAR(160) | non |  |
| `job_title` | VARCHAR(120) | oui |  |
| `email` | VARCHAR(254) | non |  |
| `phone` | VARCHAR(32) | oui |  |
| `sector` | VARCHAR(32) | non |  |
| `company_size` | VARCHAR(16) | non |  |
| `need` | TEXT | oui |  |
| `locale` | VARCHAR(2) | non |  |
| `consent_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `status` | VARCHAR(16) | non |  |
| `status_changed_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `purchases`

### <a id="purchase_approval_rules"></a>`purchase_approval_rules`

Modèle `PurchaseApprovalRule` — Dossier (RLS). Règles d'approbation des bons de commande (L04), datées et versionnées : une nouvelle version s'ajoute, aucune n'est modifiée ni supprimée (déclencheur, migration 0061). La version qui fait foi est la plus récente dont la date d'effet précède ou égale la date du bon.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `effective_from` | DATE | non |  |
| `dual_approval_threshold_ttc` | BIGINT | oui |  |
| `budget_alert_bp` | INTEGER | non |  |
| `currency` | VARCHAR(3) | non |  |
| `note` | TEXT | oui |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="purchase_document_lines"></a>`purchase_document_lines`

Modèle `PurchaseDocumentLine` — Dossier (RLS). Ligne d'un document d'achat : désignation, quantité (millièmes), prix unitaire HT, remise en points de base et taux de TVA figé à l'émission (le taux daté porte son compte de TVA récupérable — 4452 par défaut). Les montants sont recalculés par le service à chaque mutation — jamais saisis.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id`, `purchase_documents.tenant_id` |
| `document_id` | UUID | non | `purchase_documents.id` |
| `line_no` | SMALLINT | non |  |
| `label` | VARCHAR(200) | non |  |
| `quantity` | BIGINT | non |  |
| `unit_price_ht` | BIGINT | non |  |
| `discount_bp` | INTEGER | non |  |
| `tax_rate_id` | UUID | oui | `tax_rates.id` |
| `tax_bp_snapshot` | INTEGER | oui |  |
| `line_ht` | BIGINT | non |  |
| `line_tax` | BIGINT | non |  |
| `line_ttc` | BIGINT | non |  |
| `tax_exempt_reason` | VARCHAR(200) | oui |  |
| `account_id` | UUID | oui | `accounts.id` |

### <a id="purchase_documents"></a>`purchase_documents`

Modèle `PurchaseDocument` — Dossier (RLS). En-tête d'un document d'achat. Les mentions du fournisseur (NIU/NCC, RCCM, adresse) et du dossier émetteur (NIF, adresse) sont figées à l'émission dans `partner_snapshot` et `issuer_snapshot` : le document enregistré reste fidèle même si les fiches changent ensuite — même règle dure qu'en ventes (l'émission refuse de naître sans les mentions obligatoires du fournisseur). `reference` porte le numéro imprimé sur la facture du fournisseur (pièce justificative du classeur d'achats) ; la numérotation interne Kora reste sans trou.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journal_entries.tenant_id`, `partners.tenant_id`, `purchase_documents.tenant_id`, `purchase_orders.tenant_id` |
| `doc_kind` | VARCHAR(24) | non |  |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `status` | VARCHAR(16) | non |  |
| `number` | INTEGER | oui |  |
| `issued_on` | DATE | oui |  |
| `due_on` | DATE | oui |  |
| `partner_id` | UUID | non | `partners.id` |
| `reference` | VARCHAR(100) | oui |  |
| `partner_snapshot` | JSONB | oui |  |
| `issuer_snapshot` | JSONB | oui |  |
| `currency` | VARCHAR(3) | non |  |
| `total_ht` | BIGINT | non |  |
| `total_tax` | BIGINT | non |  |
| `total_ttc` | BIGINT | non |  |
| `notes` | TEXT | oui |  |
| `origin_document_id` | UUID | oui | `purchase_documents.id` |
| `reverses_document_id` | UUID | oui | `purchase_documents.id` |
| `entry_id` | UUID | oui | `journal_entries.id` |
| `purchase_order_id` | UUID | oui | `purchase_orders.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `issued_by_user_id` | UUID | oui | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="purchase_order_lines"></a>`purchase_order_lines`

Modèle `PurchaseOrderLine` — Dossier (RLS). Ligne d'un bon de commande : mêmes règles de calcul qu'une facture fournisseur (quantité en millièmes, prix HT en unités mineures, remise en points de base, taux de TVA daté ou motif d'exonération). Modifiable seulement tant que le bon est en brouillon (déclencheur, migration 0060).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `purchase_orders.tenant_id` |
| `order_id` | UUID | non | `purchase_orders.id` |
| `line_no` | SMALLINT | non |  |
| `label` | VARCHAR(200) | non |  |
| `quantity` | BIGINT | non |  |
| `unit_price_ht` | BIGINT | non |  |
| `discount_bp` | INTEGER | non |  |
| `tax_rate_id` | UUID | oui | `tax_rates.id` |
| `tax_bp_snapshot` | INTEGER | oui |  |
| `line_ht` | BIGINT | non |  |
| `line_tax` | BIGINT | non |  |
| `line_ttc` | BIGINT | non |  |
| `tax_exempt_reason` | VARCHAR(200) | oui |  |

### <a id="purchase_orders"></a>`purchase_orders`

Modèle `PurchaseOrder` — Dossier (RLS). Bon de commande fournisseur (L03) : engagement d'achat soumis à approbation, avant toute facture. Il n'écrit jamais en comptabilité ; une fois approuvé, il devient une ou plusieurs factures fournisseurs en brouillon (rattachées par `purchase_documents.purchase_order_id`). Le numéro (BC) est attribué à la soumission par le compteur verrouillé partagé avec les ventes et les achats. Les montants dérivent des lignes, recalculés par le service à chaque mutation.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `expense_budgets.tenant_id`, `fiscal_years.tenant_id`, `partners.tenant_id` |
| `fiscal_year_id` | UUID | non | `expense_budgets.fiscal_year_id`, `fiscal_years.id` |
| `status` | VARCHAR(16) | non |  |
| `number` | INTEGER | oui |  |
| `partner_id` | UUID | non | `partners.id` |
| `order_date` | DATE | non |  |
| `expected_on` | DATE | oui |  |
| `reference` | VARCHAR(100) | oui |  |
| `notes` | TEXT | oui |  |
| `currency` | VARCHAR(3) | non |  |
| `total_ht` | BIGINT | non |  |
| `total_tax` | BIGINT | non |  |
| `total_ttc` | BIGINT | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `submitted_by_user_id` | UUID | oui | `users.id` |
| `submitted_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `decided_by_user_id` | UUID | oui | `users.id` |
| `decided_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `decision_comment` | TEXT | oui |  |
| `self_approved` | BOOLEAN | non |  |
| `cancelled_by_user_id` | UUID | oui | `users.id` |
| `cancelled_at` | TIMESTAMP WITH TIME ZONE | oui |  |
| `cancel_reason` | TEXT | oui |  |
| `budget_id` | UUID | oui | `expense_budgets.id` |
| `over_budget` | BOOLEAN | non |  |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="purchase_payment_allocations"></a>`purchase_payment_allocations`

Modèle `PurchasePaymentAllocation` — Dossier (RLS). Affectation d'un décaissement à une facture fournisseur (lettrage commercial fournisseurs) : le lien qui porte le solde restant dû. Un règlement ne s'affecte qu'une fois à une même facture (unicité), et jamais au-delà de son solde (contrôle du service, sous verrou FOR UPDATE de la facture — deux règlements concurrents ne peuvent pas excéder le TTC ensemble).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `journal_entries.tenant_id`, `purchase_documents.tenant_id`, `purchase_payments.tenant_id` |
| `payment_id` | UUID | non | `purchase_payments.id` |
| `document_id` | UUID | non | `purchase_documents.id` |
| `amount` | BIGINT | non |  |
| `entry_id` | UUID | oui | `journal_entries.id` |

### <a id="purchase_payments"></a>`purchase_payments`

Modèle `PurchasePayment` — Dossier (RLS). Décaissement versé à un fournisseur (Phase 4F, avances au lot B-3) : un règlement d'un montant strictement positif, affecté à une ou plusieurs factures fournisseurs émises du même tier (affectations `PurchasePaymentAllocation` — le lettrage commercial fournisseurs). Le montant du règlement est au moins la somme de ses affectations : le service contrôle chaque affectation sous verrou FOR UPDATE de la facture (jamais au-delà du solde restant dû) ; la différence entre le montant et les affectations est le **reste non affecté** — avance versée sans facture ou trop-versé sur une facture — remboursable et affectable ultérieurement (lot B-3), jamais comptabilisé comme un décaissement lettré.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journal_entries.tenant_id`, `partners.tenant_id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `paid_on` | DATE | non |  |
| `method` | VARCHAR(16) | non |  |
| `reference` | VARCHAR(100) | oui |  |
| `notes` | TEXT | oui |  |
| `amount` | BIGINT | non |  |
| `currency` | VARCHAR(3) | non |  |
| `partner_id` | UUID | non | `partners.id` |
| `entry_id` | UUID | oui | `journal_entries.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="purchase_refunds"></a>`purchase_refunds`

Modèle `PurchaseRefund` — Dossier (RLS). Remboursement reçu d'un fournisseur (lot B-3) : le retour d'une avance ou d'un trop-versé qui n'est pas lettré (le disponible au remboursement = montant du règlement - affectations - remboursements déjà saisis). La date est le fait générateur : l'exercice couvrant `refunded_on` doit être ouvert (même règle que les décaissements). Immuable après création — une erreur se corrige en supprimant le remboursement (journalisé) puis en le re-saisissant ; une fois comptabilisé (débit trésorerie, crédit 4091 — acte explicite, `entries:post`), la suppression exige d'abord la contre-passation de son écriture. La suppression du règlement porteur est refusée tant qu'un de ses remboursements reste comptabilisé.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journal_entries.tenant_id`, `purchase_payments.tenant_id` |
| `payment_id` | UUID | non | `purchase_payments.id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `refunded_on` | DATE | non |  |
| `method` | VARCHAR(16) | non |  |
| `reference` | VARCHAR(100) | oui |  |
| `notes` | TEXT | oui |  |
| `amount` | BIGINT | non |  |
| `currency` | VARCHAR(3) | non |  |
| `entry_id` | UUID | oui | `journal_entries.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `sales`

### <a id="document_sequences"></a>`document_sequences`

Modèle `DocumentSequence` — Dossier (RLS). Dernier numéro attribué par type de document et par exercice. Verrouillée (FOR UPDATE) à chaque émission : deux émissions simultanées ne peuvent pas obtenir le même numéro, et un numéro n'est consommé que si l'émission aboutit (pas de trou, même en cas d'annulation de la transaction).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id` |
| `doc_kind` | VARCHAR(24) | non |  |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `last_number` | INTEGER | non |  |

### <a id="sales_document_emails"></a>`sales_document_emails`

Modèle `SalesDocumentEmail` — Dossier (RLS). Envoi d'un document de vente par email avec son PDF en pièce jointe (Phase 4D-bis) : un envoi est un acte commercial documenté et immuable (un email parti ne se « désend » pas — aucune suppression ni modification). L'adresse destinataire est figée au moment de la demande (traçabilité : le tier peut changer d'email ensuite). Contrairement à la relance (4D), un même document peut être renvoyé plusieurs fois le même jour (le client redemande l'exemplaire) : pas d'unicité quotidienne — le journal d'audit et l'historique de la page portent la trace de chaque envoi. Le PDF joint est rendu dans le worker depuis les instantanés figés à l'émission. Aucune écriture comptable : l'envoi n'est pas un fait financier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `partners.tenant_id`, `sales_documents.tenant_id` |
| `document_id` | UUID | non | `sales_documents.id` |
| `partner_id` | UUID | non | `partners.id` |
| `email_to` | VARCHAR(254) | non |  |
| `note` | TEXT | oui |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="sales_document_lines"></a>`sales_document_lines`

Modèle `SalesDocumentLine` — Dossier (RLS). Ligne d'un document : désignation, quantité (millièmes), prix unitaire HT, remise en points de base et taux de TVA figé à l'émission. Les montants sont recalculés par le service à chaque mutation — jamais saisis par l'appelant.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id`, `sales_documents.tenant_id` |
| `document_id` | UUID | non | `sales_documents.id` |
| `line_no` | SMALLINT | non |  |
| `label` | VARCHAR(200) | non |  |
| `quantity` | BIGINT | non |  |
| `unit_price_ht` | BIGINT | non |  |
| `discount_bp` | INTEGER | non |  |
| `tax_rate_id` | UUID | oui | `tax_rates.id` |
| `tax_bp_snapshot` | INTEGER | oui |  |
| `line_ht` | BIGINT | non |  |
| `line_tax` | BIGINT | non |  |
| `line_ttc` | BIGINT | non |  |
| `tax_exempt_reason` | VARCHAR(200) | oui |  |
| `account_id` | UUID | oui | `accounts.id` |

### <a id="sales_documents"></a>`sales_documents`

Modèle `SalesDocument` — Dossier (RLS). En-tête d'un document de vente : devis, facture ou avoir. Les mentions légales exigées sur les factures guinéennes sont figées à l'émission dans `partner_snapshot` (fiche tier) et `issuer_snapshot` (dossier émetteur) : les documents émis restent fidèles même si les fiches changent ensuite.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journal_entries.tenant_id`, `partners.tenant_id`, `sales_documents.tenant_id` |
| `doc_kind` | VARCHAR(16) | non |  |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `status` | VARCHAR(16) | non |  |
| `number` | INTEGER | oui |  |
| `issued_on` | DATE | oui |  |
| `due_on` | DATE | oui |  |
| `valid_until` | DATE | oui |  |
| `partner_id` | UUID | non | `partners.id` |
| `partner_snapshot` | JSONB | oui |  |
| `issuer_snapshot` | JSONB | oui |  |
| `currency` | VARCHAR(3) | non |  |
| `total_ht` | BIGINT | non |  |
| `total_tax` | BIGINT | non |  |
| `total_ttc` | BIGINT | non |  |
| `notes` | TEXT | oui |  |
| `origin_document_id` | UUID | oui | `sales_documents.id` |
| `reverses_document_id` | UUID | oui | `sales_documents.id` |
| `entry_id` | UUID | oui | `journal_entries.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `issued_by_user_id` | UUID | oui | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="sales_payment_allocations"></a>`sales_payment_allocations`

Modèle `SalesPaymentAllocation` — Dossier (RLS). Affectation d'un règlement à une facture (lettrage commercial) : le lien qui porte le solde restant dû. Un règlement ne s'affecte qu'une fois à une même facture (unicité), et jamais au-delà de son solde (contrôle du service, sous verrou FOR UPDATE de la facture — deux règlements concurrents ne peuvent pas excéder le TTC ensemble). La colonne `entry_id` porte la couverture comptable de l'affectation : remplie à la comptabilisation du règlement (le crédit du compte de tiers couvre ces affectations) ou à l'écriture de transfert de l'acompte (débit 4191, crédit 411x) quand l'affectation ultérieure arrive après comptabilisation — NULL tant que non couverte.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `journal_entries.tenant_id`, `sales_documents.tenant_id`, `sales_payments.tenant_id` |
| `payment_id` | UUID | non | `sales_payments.id` |
| `document_id` | UUID | non | `sales_documents.id` |
| `amount` | BIGINT | non |  |
| `entry_id` | UUID | oui | `journal_entries.id` |

### <a id="sales_payment_schedule_lines"></a>`sales_payment_schedule_lines`

Modèle `SalesPaymentScheduleLine` — Dossier (RLS). Une échéance prévue du règlement d'une facture (lot B-4) : la date et le montant attendus d'une tranche, convenue avec le client. L'échéancier est un **outil de planification du recouvrement** : il n'écrit rien en comptabilité, ne modifie jamais le solde (calculé en lecture depuis les affectations et les avoirs, comme partout) et ne déclenche aucune écriture automatique.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `sales_documents.tenant_id` |
| `document_id` | UUID | non | `sales_documents.id` |
| `line_no` | INTEGER | non |  |
| `expected_on` | DATE | non |  |
| `expected_amount` | BIGINT | non |  |
| `note` | TEXT | oui |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="sales_payments"></a>`sales_payments`

Modèle `SalesPayment` — Dossier (RLS). Règlement reçu d'un client (Phase 4C, acomptes au lot B-3) : un encaissement d'un montant strictement positif, affecté à une ou plusieurs factures émises du même tier (affectations `SalesPaymentAllocation` — le lettrage commercial). Le montant du règlement est au moins la somme de ses affectations : le service contrôle chaque affectation sous verrou FOR UPDATE de la facture (jamais au-delà du solde restant dû) ; la différence entre le montant et les affectations est le **reste non affecté** — acompte reçu sans facture ou trop-perçu sur une facture — remboursable (affectation ultérieure et remboursement, lot B-3), jamais comptabilisé comme un encaissement lettré.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journal_entries.tenant_id`, `partners.tenant_id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `paid_on` | DATE | non |  |
| `method` | VARCHAR(16) | non |  |
| `reference` | VARCHAR(100) | oui |  |
| `notes` | TEXT | oui |  |
| `amount` | BIGINT | non |  |
| `currency` | VARCHAR(3) | non |  |
| `partner_id` | UUID | non | `partners.id` |
| `entry_id` | UUID | oui | `journal_entries.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="sales_refunds"></a>`sales_refunds`

Modèle `SalesRefund` — Dossier (RLS). Remboursement versé à un client (lot B-3) : le retour d'un acompte ou d'un trop-perçu qui n'est pas lettré (le disponible au remboursement = montant du règlement - affectations - remboursements déjà saisis). La date est le fait générateur : l'exercice couvrant `refunded_on` doit être ouvert (même règle que les règlements). Immuable après création — une erreur se corrige en supprimant le remboursement (journalisé) puis en le re-saisissant ; une fois comptabilisé (débit 4191, crédit trésorerie — acte explicite, `entries:post`), la suppression exige d'abord la contre-passation de son écriture. La suppression du règlement porteur est refusée tant qu'un de ses remboursements reste comptabilisé.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `fiscal_years.tenant_id`, `journal_entries.tenant_id`, `sales_payments.tenant_id` |
| `payment_id` | UUID | non | `sales_payments.id` |
| `fiscal_year_id` | UUID | non | `fiscal_years.id` |
| `refunded_on` | DATE | non |  |
| `method` | VARCHAR(16) | non |  |
| `reference` | VARCHAR(100) | oui |  |
| `notes` | TEXT | oui |  |
| `amount` | BIGINT | non |  |
| `currency` | VARCHAR(3) | non |  |
| `entry_id` | UUID | oui | `journal_entries.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="sales_reminder_policies"></a>`sales_reminder_policies`

Modèle `SalesReminderPolicy` — Dossier (RLS). Politique de relance automatique du dossier (Phase B, lot 2) : une ligne au plus par dossier (upsert — même patron que les réglages de trésorerie). `offsets_days` porte l'échéancier d'escalade : les retards (jours après l'échéance) auxquels une relance est due — ex. [1, 7, 15] = 1re relance à J+1, 2e à J+7, 3e à J+15. Le planificateur (worker) balaye les dossiers et crée les relances dues ; la sémantique fine (entiers >= 1, strictement croissants, 1 à 6 seuils) est validée par le service. Aucune écriture comptable : une relance reste un acte commercial, pas un fait financier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id` |
| `enabled` | BOOLEAN | non |  |
| `offsets_days` | JSONB | non |  |
| `ai_message` | BOOLEAN | non |  |
| `ai_message_user_id` | UUID | oui | `users.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="sales_reminders"></a>`sales_reminders`

Modèle `SalesReminder` — Dossier (RLS). Relance d'une facture échue adressée au client (Phase 4D) : un rappel documenté, immuable (un email envoyé ne se « désend » pas — aucune suppression ni modification), d'un niveau compté par le service (1re, 2e, 3e relance…) sous verrou de la facture — jamais saisi par l'appelant. Une même facture ne reçoit qu'une relance par jour (unicité en base) : pas de bombardement du client, et une course concurrente ne crée pas de doublon. L'adresse destinataire est figée au moment de l'envoi (traçabilité). Aucune écriture comptable : la relance est un acte commercial, pas un fait financier.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `partners.tenant_id`, `sales_documents.tenant_id` |
| `document_id` | UUID | non | `sales_documents.id` |
| `partner_id` | UUID | non | `partners.id` |
| `level` | SMALLINT | non |  |
| `reminded_on` | DATE | non |  |
| `channel` | VARCHAR(16) | non |  |
| `email_to` | VARCHAR(254) | non |  |
| `note` | TEXT | oui |  |
| `created_by_user_id` | UUID | oui | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

## Domaine `treasury`

### <a id="bank_statement_lines"></a>`bank_statement_lines`

Modèle `BankStatementLine` — Dossier (RLS). Ligne d'un relevé importé : opération vue par la banque, pas encore comptable.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `bank_statements.tenant_id`, `companies.id`, `financial_movements.tenant_id` |
| `statement_id` | UUID | non | `bank_statements.id` |
| `line_no` | BIGINT | non |  |
| `value_date` | DATE | non |  |
| `amount` | BIGINT | non |  |
| `label` | VARCHAR(200) | non |  |
| `reference` | VARCHAR(60) | oui |  |
| `balance_after` | BIGINT | oui |  |
| `content_hash` | VARCHAR(64) | non |  |
| `status` | VARCHAR(12) | non |  |
| `matched_movement_id` | UUID | oui | `financial_movements.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="bank_statements"></a>`bank_statements`

Modèle `BankStatement` — Dossier (RLS). Relevé bancaire importé pour un compte financier (sous-phase 3B).

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `companies.id`, `financial_accounts.tenant_id` |
| `financial_account_id` | UUID | non | `financial_accounts.id` |
| `filename` | VARCHAR(200) | non |  |
| `format` | VARCHAR(8) | non |  |
| `size_bytes` | BIGINT | non |  |
| `sha256` | VARCHAR(64) | non |  |
| `line_count` | BIGINT | non |  |
| `period_start` | DATE | non |  |
| `period_end` | DATE | non |  |
| `storage_key` | VARCHAR(300) | non |  |
| `wrapped_key` | BYTEA | non |  |
| `uploaded_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="financial_accounts"></a>`financial_accounts`

Modèle `FinancialAccount` — Dossier (RLS). Compte financier d'un dossier : banque, caisse ou portefeuille Mobile Money.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id` |
| `name` | VARCHAR(120) | non |  |
| `kind` | VARCHAR(16) | non |  |
| `operator` | VARCHAR(24) | oui |  |
| `account_number_masked` | VARCHAR(40) | oui |  |
| `gl_account_id` | UUID | non | `accounts.id` |
| `is_active` | BOOLEAN | non |  |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
| `updated_at` | TIMESTAMP WITH TIME ZONE | non |  |

### <a id="financial_movements"></a>`financial_movements`

Modèle `FinancialMovement` — Dossier (RLS). Mouvement de trésorerie : trace opérationnelle d'une écriture validée.

| Colonne | Type | Nul | Référence |
|---|---|:-:|---|
| `id` | UUID | non |  |
| `tenant_id` | UUID | non | `accounts.tenant_id`, `companies.id`, `financial_accounts.tenant_id`, `financial_movements.tenant_id`, `journal_entries.tenant_id` |
| `financial_account_id` | UUID | non | `financial_accounts.id` |
| `kind` | VARCHAR(16) | non |  |
| `direction` | VARCHAR(6) | non |  |
| `amount` | BIGINT | non |  |
| `movement_date` | DATE | non |  |
| `label` | VARCHAR(200) | non |  |
| `counterpart_account_id` | UUID | oui | `accounts.id` |
| `opposite_movement_id` | UUID | oui | `financial_movements.id` |
| `entry_id` | UUID | non | `journal_entries.id` |
| `created_by_user_id` | UUID | non | `users.id` |
| `created_at` | TIMESTAMP WITH TIME ZONE | non |  |
