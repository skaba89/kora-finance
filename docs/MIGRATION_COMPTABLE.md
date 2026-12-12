# Migration comptable — reprendre un export CSV ou Excel

L'assistant (**Écritures → Importer des écritures → Export CSV/Excel d'un autre logiciel**)
lit un journal ou une balance aux colonnes quelconques, demande à quoi correspondent les
colonnes, les comptes et les journaux, simule l'import, puis passe par le circuit d'import
existant : précontrôle, confirmation **en brouillons**, annulation. Rien n'est validé ni
numéroté automatiquement, et aucun compte n'est créé.

## Ce qui est pris en charge

| Sujet | Pris en charge |
|---|---|
| Fichiers | CSV ou texte délimité (`;` `,` tabulation `|`), classeur `.xlsx` |
| Encodages | UTF-8 (avec ou sans BOM), Windows ANSI (cp1252), DOS (cp850), UTF-16 |
| Taille | 10 Mio, 100 000 lignes, 60 colonnes, 20 feuilles |
| En-tête | cherché dans les 30 premières lignes non vides ; modifiable |
| Dates | `JJ/MM/AAAA`, `MM/JJ/AAAA`, `AAAA-MM-JJ`, `JJ/MM/AA` (20xx), `AAAAMMJJ`, `JJMMAAAA` (séparateurs `/`, `-` ou `.`), vraies dates Excel |
| Montants | débit et crédit ; montant signé ; montant et sens |
| Séparateurs | décimales : aucun, virgule, point ; milliers : aucun, espace, point, virgule, apostrophe |
| Devise | GNF uniquement |

Une détection n'est qu'une proposition. Quand plusieurs lectures sont possibles
(`03/04/2026`, `1.500`), **rien n'est proposé** et l'utilisateur doit choisir.

## Ce qui est refusé, et pourquoi

- **Décimales non nulles** : le GNF n'en a pas, et aucun montant n'est arrondi.
- **Trois décimales nulles** (`1.000` avec le point comme décimale) : mille ou un ?
- **Montant négatif** dans une colonne débit ou crédit : le sens n'est pas retourné d'office.
- **Formules**, macros, cellules fusionnées, liens externes, erreurs et booléens Excel :
  enregistrer une copie « en valeurs ». Un classeur contenant des images ou des réglages
  d'imprimante peut aussi être refusé : le réenregistrer sans ces éléments, ou en CSV.
- **Textes interprétables comme des formules** (`=…`, `@…`) dans un CSV.
- **Fichier sans numéro de pièce ou d'écriture** : les lignes ne sont pas regroupées au jugé.
- **Écriture de plus de 500 lignes** (limite générale de Kora).

Une anomalie donne un numéro de ligne et un code, jamais le contenu de la ligne.

## Correspondances et profils

- Une valeur identique à un code du dossier est reconnue. Les autres sont listées « à
  associer » ; une suggestion (`57100000` → `571`, `411DIALLO` → `411`) demande un clic.
- Associer plusieurs comptes auxiliaires à un même compte **perd le détail par tiers** :
  créer d'abord les sous-comptes dans le plan comptable pour le garder.
- L'écriture prend le premier libellé de ses lignes ; chaque ligne garde le sien.
- Si les numéros de pièce recommencent chaque mois, choisir « le journal, le numéro et la
  date » : la date est alors ajoutée à la référence de l'écriture.
- Un profil enregistre ces réglages pour le dossier (50 au plus). Il retrouve les colonnes
  par leur en-tête exact et signale celles qui manquent. Chaque modification augmente sa
  version et est inscrite au journal d'audit.

## Simulation

- **Rapprochement** : total du fichier source = lignes ignorées à la demande + total à
  importer. Tout écart bloque l'import.
- **Anomalies** (bloquantes) : valeurs non associées, montants ou dates illisibles,
  écritures déséquilibrées, exercice absent, clôturé ou période verrouillée…
- **Points à vérifier** (accord explicite demandé) : lignes ou écritures répétées dans le
  fichier ; écriture de même journal, date et total déjà présente dans le dossier (même
  pièce : probable ; pièce différente : possible) ; fichier déjà importé.

Le serveur refait toute la simulation au moment de préparer l'import.

## Traçabilité

Le fichier d'origine est chiffré et conservé 24 heures au plus ; il est retiré dès que la
correspondance est appliquée. Sa trace reste : empreinte SHA-256, réglages exacts, profil de
départ, totaux, lignes ignorées, date de confirmation ou d'annulation. Pour prouver qu'un
fichier est bien celui qui a été repris, comparer `sha256sum fichier` à l'empreinte affichée
dans « Migrations récentes ». **Conserver le fichier d'origine** : Kora ne l'archive pas.

## Balance d'ouverture

La balance devient **une** écriture en brouillon, dans un journal de type « À-nouveaux »,
datée du premier jour de l'exercice (règle déjà imposée à la validation de ces journaux).

- Déséquilibrée, elle est refusée avec l'écart exact.
- Désigner les colonnes de **soldes**. Une ligne qui porte un débit et un crédit (colonnes
  de mouvements) est refusée, sans compensation.
- Au-delà de 500 lignes, cocher « Regrouper les lignes par compte » : débits et crédits d'un
  même compte restent séparés. Si cela ne suffit pas, une écriture unique est impossible.
- Signalés sans être bloqués : comptes des classes 6 à 9, compte répété, à-nouveaux déjà
  présents sur l'exercice.
- Si l'exercice précédent est clôturé **dans Kora**, les à-nouveaux sont générés par la
  clôture : ne pas importer de balance en plus.

**À valider par un expert-comptable guinéen** : comptes admis à l'ouverture, traitement du
résultat non affecté, et relecture de l'écriture avant validation.

## Logiciels : aucun n'est qualifié à ce jour

Kora ne lit **pas** les formats propres à Sage, Odoo, QuickBooks ou tout autre logiciel
(sauvegardes, fichiers natifs, connexions directes), et aucun fichier représentatif n'est
disponible dans le dépôt. Un export CSV ou Excel de ces logiciels peut convenir s'il
respecte les règles ci-dessus, mais cela n'a pas été vérifié : ne pas l'annoncer comme pris
en charge.

Pour qualifier un logiciel, fournir, **anonymisés** et pour une même société fictive :

1. l'export du journal général d'un mois complet (au moins ventes, achats, banque, caisse,
   opérations diverses), avec une écriture de plus de deux lignes et une contre-passation ;
2. le même export dans chaque format proposé (CSV, Excel) et chaque langue d'interface ;
3. l'export de la balance générale à l'ouverture et à la clôture, avec soldes ;
4. l'export du plan comptable et de la liste des journaux ;
5. un fichier volumineux (plus de 10 000 lignes) et un fichier contenant des accents ;
6. nom, édition et version du logiciel, menu exact de l'export, options choisies ;
7. les totaux débit et crédit affichés par le logiciel, pour le rapprochement.

Un logiciel est qualifié quand ces fichiers passent de bout en bout, totaux rapprochés, et
que des tests automatisés les rejouent.
