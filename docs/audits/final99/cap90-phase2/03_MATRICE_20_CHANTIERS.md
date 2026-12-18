# 03 — Matrice des 20 chantiers

- **Date** : 18 décembre 2026 — **Référence** : `main` `1d140d3`
- Statuts : TERMINÉ, EN COURS, PARTIEL, BLOQUÉ (décision ou ressource externe), NON DÉMARRÉ.

| Lot | Objet | Statut au départ | Responsable | Blocage externe |
|---|---|---|---|---|
| P2-01 | #519 et stabilisation des PR | EN COURS | Agent F05 (autre poste) ; suivi en lecture ici | — |
| P2-02 | PRA réel OVH | BLOQUÉ | — | Autorisation et pile de restauration isolée |
| P2-03 | Intégrité SYSCOHADA | PARTIEL (contrôles en CI) | Claude VPS (audit) | Expert-comptable |
| P2-04 | Immobilisations et cessions | PARTIEL (prévisualisation) | — | Expert-comptable (note `NOTE_EXPERT_CESSIONS_IMMOBILISATIONS.md`) |
| P2-05 | Précision monétaire (R-13-4) | PARTIEL | À attribuer après #519 (touche les contrats du cockpit) | — |
| P2-06 | Cockpit DAF | EN COURS (DSO, DPO faits) | Agent F05 | Regroupements marge/BFR à valider |
| P2-07 | Data warehouse financier | NON DÉMARRÉ | Claude VPS (conception) | — |
| P2-08 | Data quality et lignage | NON DÉMARRÉ | **Claude VPS** | — |
| P2-09 | Import 100k | BLOQUÉ | — | Environnement de mesure hors VPS partagé |
| P2-10 | Passerelle DSIG | PARTIEL (lecture des pièces) | — | Spécification de génération DSIG |
| P2-11 | Assistant agentique et RAG | PARTIEL (7B–7F) | — | Dépend de P2-10/P2-12 |
| P2-12 | Évaluation IA réelle | BLOQUÉ | — | Clé et budget Claude ; modèle local qualifié |
| P2-13 | UI/UX premium | PARTIEL | — | Recette visuelle |
| P2-14 | Responsive, accessibilité, hors connexion | PARTIEL | — | Téléphone réel |
| P2-15 | Sécurité Enterprise | PARTIEL | **Claude VPS** (CSP sans `unsafe-inline` pour les scripts) | Pentest (dépense) |
| P2-16 | Qualité et CI | PARTIEL | **Claude VPS** (temps de CI API, skips) | — |
| P2-17 | Fiscalité et paie | PARTIEL (moteur pur, simulation) | — | Barèmes officiels validés |
| P2-18 | Abonnements et paiements SaaS | PARTIEL (facturation manuelle) | — | Choix PSP, autorisation |
| P2-19 | Commercialisation | PARTIEL | — | Tarifs, CGV, décisions DSIG |
| P2-20 | Audit final et MakitiPlus | NON DÉMARRÉ | Claude VPS, en fin de campagne | — |
