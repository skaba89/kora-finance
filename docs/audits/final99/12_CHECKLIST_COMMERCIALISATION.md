# 12 — Checklist de commercialisation

| # | Élément | Statut | Preuve ou manque |
|---|---|---|---|
| 1 | Démonstration isolée, reproductible, données fictives | ✅ | `demo.kora-finance.com`, GO consigné (#488), modules L7 (#489) |
| 2 | Démo du 21 déc. protégée | ✅ | Aucune modification depuis la qualification ; aucune dans cette session |
| 3 | Documentation utilisateur | ⚠️ Partielle | `docs/DEMO.md`, aide en ligne ; guide complet à rédiger |
| 4 | Onboarding | ⚠️ Partiel | Création de dossier et paramétrage initial ; parcours guidé à faire |
| 5 | Procédure de support | ❌ | À rédiger : canaux, délais, accès support (SUPER_ADMIN n'a pas accès aux données) |
| 6 | Plans SaaS et tarifs | ⚠️ | Offres versionnées en base ; **tarifs non validés, non activés** (D10) |
| 7 | Paiement en ligne | ❌ | Pas de PSP ; facturation manuelle (C02) ; aucun paiement réel ne doit être déclenché |
| 8 | Quotas | ⚠️ | En observation ; mode bloquant **interdit** sans GO DSIG |
| 9 | Guide administrateur | ⚠️ | `docs/DEPLOIEMENT.md` (exploitation) ; guide d'administration fonctionnelle à rédiger |
| 10 | Validation par l'expert-comptable | ❌ | `DOSSIER_EXPERT_COMPTABLE.md` prêt, revue non commencée |
| 11 | Mentions légales et CGV/CGU, RGPD ou loi guinéenne sur les données | ❌ | À fournir par DSIG ou un juriste |
| 12 | PRA prouvé | ❌ | Voir `11_RAPPORT_BACKUP_RESTORE.md` |
| 13 | SLA | ❌ | À définir après mesure de disponibilité |
| 14 | Indépendance vis-à-vis de MakitiPlus | ⚠️ | Aucun code d'intégration (ni appel réseau, ni connecteur). Mais un identifiant de module `makitiplus` figure au catalogue (`tenancy/modules.py`, désactivé par défaut, dépend de `sales`), dans l'écran d'administration et dans le profil « commerce » (`lib/module-profiles.ts`). Retirer cette entrée changerait le contrat d'API : décision du responsable requise. Aucune suppression n'est faite d'office. |
