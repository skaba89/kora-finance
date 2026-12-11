# WCAG — parcours critiques (P14)

Objectif : **WCAG 2.2 AA** sur les parcours authentifiés / publics critiques,
sans redesign marketing. Cette note ne certifie pas la conformité : elle
fixe les écarts traités dans la tranche P14 et ceux qui restent.

Référence style : `docs/STYLE_UI.md` (lots 11A/11B, connexion KFG V2).
Recettes automatisées existantes : `e2e/accessibilite-premium.spec.ts`,
`e2e/qualite-premium.spec.ts` (axe informatif), `e2e/wcag-parcours-critiques.spec.ts`.

## Tranche livrée (2026-12-11)

| Zone | Correctifs |
|---|---|
| Auth (connexion, 2FA, formulaires partagés) | `Field` / `PasswordField` : `error` → `aria-invalid` + `aria-describedby` ; toggle mot de passe `aria-pressed` + focus visible ; `ActionForm` : alerte `role="alert"` focusable, liée au formulaire ; liens connexion avec focus visible |
| MFA | Région nommée (`aria-labelledby` sur le titre) |
| Cockpit / tableau de bord | Bandeau profil en `region` nommée ; panneau Pilotage en région ; focus visible sur KPI cliquables, priorités, raccourcis, actions rapides, modules |

Preuves de non-régression : Vitest (`a11y`, `field`, `password-field`, `flash`/`ActionForm`, `cockpit-banner`) + E2E desktop Chromium (landmark `main`, labels connexion, région KPI).

## Écarts restants (non bloquants pour cette tranche)

- **Certification AA** : audit axe + contraste + lecteur d’écran manuel encore ouverts (STYLE_UI §11A/11B) ; les rapports axe restent informatifs hors règles déjà bloquantes.
- **Erreurs serveur → champ** : les erreurs API restent au niveau formulaire (`ActionForm`) ; le mapping champ-par-champ n’est pas généralisé (les props `error` des champs sont prêtes pour les écrans qui les passent).
- **Contraste `muted-foreground`** : à revérifier sur thème clair/sombre pour le texte d’aide secondaire.
- **Landing / conversion / SEO** : hors périmètre P14 de cette PR (pas de refonte landing).
- **Pages métier denses** (écritures, balance, imports) : landmarks et cibles tactiles partiels ; hors tranche.

Aucun score WCAG inventé. Aucune affirmation « conforme AA » sans audit externe.
