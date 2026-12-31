# Matrice des permissions

> Fichier généré depuis `apps/api/src/kora/tenancy/permissions.py` (`make permissions-doc`). Ne pas modifier à la main.

| Permission | Description | SUPER_ADMIN | CABINET_ADMIN | CABINET_COLLABORATEUR | PME_DIRIGEANT | PME_COMPTABLE | PME_LECTEUR | PME_COMMERCIAL | PME_ACHETEUR | PME_APPROBATEUR | PME_CAISSIER | PME_RH | PARTENAIRE_FINANCIER |
|---|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| `company:read` | Consulter la fiche de l'entreprise | — | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| `company:update` | Modifier la fiche de l'entreprise (raison sociale, RCCM, NIF…) | — | ✅ | — | ✅ | — | — | — | — | — | — | — | — |
| `members:read` | Voir les utilisateurs ayant accès au dossier | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `members:manage` | Ajouter, modifier ou retirer des utilisateurs du dossier | — | ✅ | — | ✅ | — | — | — | — | — | — | — | — |
| `fiscal_years:read` | Consulter les exercices comptables | — | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | — | — | — |
| `fiscal_years:manage` | Créer des exercices et verrouiller des périodes | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `fiscal_years:close` | Clôturer, rouvrir un exercice et déverrouiller une période | — | ✅ | — | ✅ | — | — | — | — | — | — | — | — |
| `accounts:read` | Consulter le plan comptable | — | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | — | — |
| `accounts:manage` | Personnaliser le plan comptable | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `taxes:read` | Consulter les taux de taxes | — | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | — | — | — |
| `taxes:manage` | Paramétrer les taux de taxes | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `audit:read` | Consulter et vérifier le journal d'audit | — | ✅ | — | ✅ | ✅ | — | — | — | — | — | — | — |
| `journals:manage` | Créer et paramétrer les journaux comptables | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `entries:read` | Consulter les journaux et les écritures | — | ✅ | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — |
| `entries:write` | Saisir et modifier des écritures en brouillon | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `entries:post` | Valider des écritures (numérotation définitive) et les contre-passer | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `lettering:manage` | Lettrer et délettrer les comptes de tiers | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | — | — |
| `treasury:read` | Consulter les comptes de trésorerie (banques, caisses, Mobile Money) et leurs mouvements | — | ✅ | ✅ | ✅ | ✅ | ✅ | — | — | — | ✅ | — | — |
| `treasury:manage` | Créer des comptes de trésorerie et enregistrer dépôts, retraits, frais et virements internes | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | ✅ | — | — |
| `partners:read` | Consulter le référentiel des tiers (clients, fournisseurs) | — | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | — | — |
| `partners:manage` | Créer, modifier et désactiver des tiers | — | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | — | — | — | — |
| `sales:read` | Consulter les devis, factures et avoirs | — | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | — | — | ✅ | — | — |
| `sales:manage` | Créer, émettre (numérotation définitive), convertir et annuler devis, factures et avoirs | — | ✅ | ✅ | ✅ | ✅ | — | ✅ | — | — | — | — | — |
| `sales:collect` | Enregistrer et supprimer les encaissements clients (règlements, acomptes), les affecter aux factures et rembourser un trop-perçu | — | ✅ | ✅ | ✅ | ✅ | — | ✅ | — | — | ✅ | — | — |
| `purchases:read` | Consulter les factures et avoirs fournisseurs | — | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | ✅ | — | — |
| `purchases:manage` | Créer, émettre (numérotation définitive), annuler et payer factures et avoirs fournisseurs | — | ✅ | ✅ | ✅ | ✅ | — | — | ✅ | — | — | — | — |
| `purchases:approve` | Approuver ou refuser les bons de commande fournisseurs soumis (circuit de validation) | — | ✅ | — | ✅ | — | — | — | — | ✅ | — | — | — |
| `payroll:read` | Consulter le registre des salariés et la paie en simulation (données sensibles) | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | ✅ | — |
| `payroll:manage` | Gérer salariés et contrats, préparer, arrêter et annuler les lots de paie simulés | — | ✅ | ✅ | ✅ | ✅ | — | — | — | — | — | ✅ | — |
| `funding:share` | Générer un dossier de financement et partager, avec un tiers, des liens de consultation expirables et révocables | — | ✅ | — | ✅ | — | — | — | — | — | — | — | — |

SUPER_ADMIN : aucune permission sur les dossiers (administration de la plateforme uniquement). PARTENAIRE_FINANCIER : accès limité aux dossiers de financement partagés (phase 6).

Rôles métier : PME_COMMERCIAL (clients, devis, factures, encaissements), PME_ACHETEUR (fournisseurs, commandes, factures et paiements fournisseurs), PME_APPROBATEUR (validation des bons de commande, sans création ni paiement), PME_CAISSIER (caisses, banques, Mobile Money, encaissements de factures ; les mouvements créent leur écriture de trésorerie), PME_RH (salariés et paie simulée).
