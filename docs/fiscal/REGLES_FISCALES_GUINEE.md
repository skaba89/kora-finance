# Règles fiscales et sociales guinéennes — registre versionné (C07-A / C08-A)

Valeurs relevées le **7 décembre 2026** dans les documents cités ci-dessous, sans
ajout ni déduction. Code : `apps/api/src/kora/fiscal/` (`rules.py`, `payroll.py`,
`taxes.py`) ; tests : `apps/api/tests/test_c08_payroll_engine.py`.

**Ce registre n'est pas une certification de conformité.** La validation d'un
expert-comptable inscrit est recommandée avant tout usage pour des déclarations
réelles. L'écran dossier `simulation-fiscale` et les routes de simulation
exposent une **simulation** (P09-C). P09-D ajoute le calendrier préparatoire
(`/fiscal/calendar`), les dossiers (`/fiscal/preparations`) et le statut de
revue humaine (`/fiscal/rule-reviews`) : aucune écriture comptable, aucun dépôt,
aucune certification, aucun taux inventé. Seules les échéances explicitement
relevées (ex. RTS art. 72) portent une date. La persistance de `validated_by`
n'est pas livrée dans ce lot.


## Conventions de calcul

- Montants en francs guinéens entiers ; taux en points de base (1 % = 100 pb).
- Arrondi au franc inférieur, faute de règle d'arrondi explicite dans les sources ;
  barème RTS : arrondi unique sur le total.
- Période d'effet : date d'effet légale non établie ; règles déclarées applicables à
  partir du **1er janvier 2026** (exercice vérifié). Une date antérieure est refusée.
- Statuts : `sourced_official` (document d'une administration guinéenne consulté),
  `sourced_secondary` (source officielle citée mais non consultée directement),
  `unverified` (incohérence). Calcul réel : statut officiel ou validation explicite
  (`validated_by`) ; source secondaire : simulation seulement (`simulation=True`) ;
  non vérifiée : jamais. Aucune validation n'est pré-remplie.

## Sources

- **CGI** : « PROJET DE CODE GÉNÉRAL DES IMPÔTS DE LA RÉPUBLIQUE DE GUINÉE »,
  Ministère du Budget — https://mbudget.gov.gn/wp-content/uploads/Code-General-des-Impots.pdf
- **DGI** : « TAXES SUR LES SALAIRES » (CGI édition 2015) —
  https://dgi.gov.gn/wp-content/uploads/2021/03/TAXES-SUR-LES-SALAIRES.pdf
- **CNSS** : https://cnssguinee.com/payement-des-cotisations/ (cité par un moteur de
  recherche ; accès automatisé refusé, HTTP 403).

## Règles

| Code | Valeur | Source | Article / page | Statut |
|---|---|---|---|---|
| `RTS_BAREME` | Mensuel, par tranches : 0 → 1 000 000 : 0 % ; → 3 000 000 : 5 % ; → 5 000 000 : 8 % ; → 10 000 000 : 10 % ; → 20 000 000 : 15 % ; au-delà : 20 %. Base : brut − cotisations sociales salariales (art. 58) ; art. 59 abrogé ; retenue libératoire (art. 64) ; versement sous 15 jours (art. 72). | CGI | art. 63, p. 23 | officiel |
| `VF_TAUX` | 6 % des traitements, salaires, indemnités et avantages, à la charge de l'employeur | CGI ; DGI | art. 201, p. 67 ; LF 1994 art. 21 | officiel |
| `TVA_TAUX_NORMAL` | 18 % | CGI | art. 373-I, p. 126 | officiel |
| `TVA_TAUX_ZERO` | 0 % : exportations directes, transport international de biens et voyageurs | CGI | art. 373-II, p. 126 | officiel |
| `IS_TAUX_TELECOM_BANQUE_ASSURANCE_PETROLE` | 35 % | CGI | art. 229-II-1, p. 74 | officiel |
| `IS_TAUX_MINIER` | 30 % | CGI | art. 229-II-2, p. 74 | officiel |
| `IS_TAUX_AUTRES` | 25 % ; fraction de bénéfice < 1 000 GNF négligée (art. 229-I) | CGI | art. 229-II-3, p. 74 | officiel |
| `IMF` | 0,5 % du CA N-1 ; min 10 000 000 (ME) / 40 000 000 (GE) ; max 100 000 000 (ME) / 500 000 000 (GE) | CGI | art. 244, p. 83 | officiel |
| `CNSS_SALARIE` | 5 % | CNSS | — | secondaire |
| `CNSS_EMPLOYEUR` | 18 % (taux global publié : 23 %) | CNSS | — | secondaire |
| `CNSS_PLAFOND` | 2 500 000 GNF / mois | CNSS | — | secondaire |
| `CNSS_PLANCHER` | 550 000 GNF / mois | CNSS | — | secondaire |
| `CNSS_BRANCHES` | PF 6 %, AT/MP 4 %, maladie 6,5 %, retraite 6,5 % | CNSS | — | **non vérifiée** |

## Points ouverts (à trancher par un expert-comptable ou l'administration)

1. **Statut du CGI consulté** : le document est intitulé « PROJET ». Vérifier la
   version promulguée et les lois de finances en vigueur (dont 2026) avant tout
   usage réel.
2. **Assiette du VF** : la loi prévoit une base « après déduction, le cas échéant, des
   cotisations pour les prestations familiales ». Le moteur applique 6 % au brut, sans
   cette déduction.
3. **Répartition CNSS par branche** : les branches relevées totalisent 23 %, et non
   les 18 % de la part patronale. Elles sont enregistrées mais jamais utilisées.
4. **Plancher CNSS** : sa portée n'est pas établie (assiette minimale de cotisation ?).
   Il n'est appliqué que sur option explicite (`apply_cnss_floor=True`).
5. **Lecture du barème RTS** : application par tranches (« pour la tranche de revenu
   allant de… »).
6. **Non trouvés, donc non implémentés** : taxe d'apprentissage / ONFPP, régimes
   des petites entreprises pour l'IMF, autres retenues.
7. **Taux de la CNSS** : à confirmer directement auprès de la CNSS (site inaccessible
   à l'extraction automatisée).
