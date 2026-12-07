"""Registre versionné des règles fiscales et sociales guinéennes (C07-A).

Chaque règle porte sa source (document, URL, article, page), sa période d'effet et
un statut de vérification. Seules les valeurs relevées le 2026-12-07 dans les
documents cités figurent ici : aucune valeur n'est déduite ni complétée.

Période d'effet : la date d'effet légale de ces dispositions n'a pas été établie ;
les règles ne sont donc déclarées applicables qu'à partir du 2026-01-01 (exercice
vérifié), sans date de fin. Une date antérieure est refusée.
"""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

BASIS_POINTS = 10_000  # 100 % = 10 000 points de base


class RuleStatus(StrEnum):
    SOURCED_OFFICIAL = "sourced_official"  # document d'une administration guinéenne
    SOURCED_SECONDARY = "sourced_secondary"  # source officielle citée mais non consultée
    UNVERIFIED = "unverified"  # incohérence ou absence de source exploitable


class NoRuleError(LookupError):
    """Aucune règle en vigueur pour ce code à cette date."""


class RuleNotUsableError(ValueError):
    """Règle non utilisable en calcul réel (statut insuffisant, non validée)."""


@dataclass(frozen=True)
class Source:
    title: str
    url: str
    article: str
    page: str


@dataclass(frozen=True)
class Bracket:
    """Tranche d'un barème progressif : jusqu'à `upper` inclus (None = sans limite)."""

    upper: int | None
    rate_bp: int


@dataclass(frozen=True)
class FiscalRule:
    code: str
    label: str
    sources: tuple[Source, ...]
    effective_from: date
    status: RuleStatus
    notes: str
    effective_to: date | None = None
    validated_by: str | None = None
    rate_bp: int | None = None
    brackets: tuple[Bracket, ...] = ()
    amounts: tuple[tuple[str, int], ...] = field(default=())

    def applies_on(self, on: date) -> bool:
        return self.effective_from <= on and (self.effective_to is None or on <= self.effective_to)

    def amount(self, key: str) -> int:
        for name, value in self.amounts:
            if name == key:
                return value
        raise KeyError(f"{self.code} : montant « {key} » absent.")


VERIFIED_FROM = date(2026, 1, 1)

CGI = "PROJET DE CODE GÉNÉRAL DES IMPÔTS DE LA RÉPUBLIQUE DE GUINÉE"
CGI_URL = "https://mbudget.gov.gn/wp-content/uploads/Code-General-des-Impots.pdf"
CGI_NOTE = (
    "Document intitulé « PROJET » ; vérifier la version promulguée et la loi de finances "
    "en vigueur."
)
DGI_SALAIRES = Source(
    "DGI — TAXES SUR LES SALAIRES (CGI édition 2015)",
    "https://dgi.gov.gn/wp-content/uploads/2021/03/TAXES-SUR-LES-SALAIRES.pdf",
    "Versements forfaitaires sur les salaires (LF 1994, art. 21)",
    "p.2",
)
CNSS = Source(
    "CNSS Guinée — Paiement des cotisations",
    "https://cnssguinee.com/payement-des-cotisations/",
    "—",
    "—",
)
CNSS_NOTE = (
    "Page de la CNSS citée par un moteur de recherche ; accès automatisé refusé "
    "(HTTP 403) le 2026-12-07. À confirmer auprès de la CNSS."
)


def _cgi(article: str, page: str) -> Source:
    return Source(CGI, CGI_URL, article, page)


RULES: tuple[FiscalRule, ...] = (
    FiscalRule(
        code="RTS_BAREME",
        label="Retenue sur traitements et salaires — barème mensuel progressif",
        sources=(
            _cgi("art. 63 (base : art. 57-58 ; art. 59 abrogé ; libératoire : art. 64)", "p.23"),
        ),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=(
            f"{CGI_NOTE} Base : revenu mensuel imposable = brut moins cotisations "
            "sociales salariales obligatoires (art. 58). Barème appliqué par tranches "
            "(lecture de « pour la tranche de revenu allant de… »). Versement dans les "
            "15 jours du mois suivant (art. 72)."
        ),
        brackets=(
            Bracket(1_000_000, 0),
            Bracket(3_000_000, 500),
            Bracket(5_000_000, 800),
            Bracket(10_000_000, 1_000),
            Bracket(20_000_000, 1_500),
            Bracket(None, 2_000),
        ),
    ),
    FiscalRule(
        code="VF_TAUX",
        label="Versement forfaitaire sur les salaires (employeur)",
        sources=(_cgi("art. 201", "p.67"), DGI_SALAIRES),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=(
            f"{CGI_NOTE} Base légale : traitements, salaires, indemnités et avantages "
            "« après déduction, le cas échéant, des cotisations pour les prestations "
            "familiales » — déduction non appliquée par le moteur (point ouvert)."
        ),
        rate_bp=600,
    ),
    FiscalRule(
        code="TVA_TAUX_NORMAL",
        label="TVA — taux de droit commun",
        sources=(_cgi("art. 373-I", "p.126"),),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=CGI_NOTE,
        rate_bp=1_800,
    ),
    FiscalRule(
        code="TVA_TAUX_ZERO",
        label="TVA — taux zéro (exportations directes, transport international)",
        sources=(_cgi("art. 373-II", "p.126"),),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=CGI_NOTE,
        rate_bp=0,
    ),
    FiscalRule(
        code="IS_TAUX_TELECOM_BANQUE_ASSURANCE_PETROLE",
        label=(
            "IS — téléphonie, banques et assurances, importation/entreposage/stockage/"
            "distribution de produits pétroliers"
        ),
        sources=(_cgi("art. 229-II-1", "p.74"),),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=f"{CGI_NOTE} Fraction de bénéfice inférieure à 1 000 GNF négligée (art. 229-I).",
        rate_bp=3_500,
    ),
    FiscalRule(
        code="IS_TAUX_MINIER",
        label="IS — titulaires d'un permis de recherche ou d'un titre d'exploitation minière",
        sources=(_cgi("art. 229-II-2", "p.74"),),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=f"{CGI_NOTE} Fraction de bénéfice inférieure à 1 000 GNF négligée (art. 229-I).",
        rate_bp=3_000,
    ),
    FiscalRule(
        code="IS_TAUX_AUTRES",
        label="IS — autres personnes morales",
        sources=(_cgi("art. 229-II-3", "p.74"),),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=f"{CGI_NOTE} Fraction de bénéfice inférieure à 1 000 GNF négligée (art. 229-I).",
        rate_bp=2_500,
    ),
    FiscalRule(
        code="IMF",
        label="Impôt minimum forfaitaire (régime déclaratif)",
        sources=(_cgi("art. 244", "p.83"),),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_OFFICIAL,
        notes=(
            f"{CGI_NOTE} 0,5 % du chiffre d'affaires de l'année précédente. Minimum et "
            "maximum définis pour les Moyennes et Grandes Entreprises uniquement."
        ),
        rate_bp=50,
        amounts=(
            ("min_moyenne", 10_000_000),
            ("min_grande", 40_000_000),
            ("max_moyenne", 100_000_000),
            ("max_grande", 500_000_000),
        ),
    ),
    FiscalRule(
        code="CNSS_SALARIE",
        label="CNSS — cotisation salariale",
        sources=(CNSS,),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_SECONDARY,
        notes=f"{CNSS_NOTE} Taux global publié : 23 % (18 % employeur, 5 % salarié).",
        rate_bp=500,
    ),
    FiscalRule(
        code="CNSS_EMPLOYEUR",
        label="CNSS — cotisation patronale",
        sources=(CNSS,),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_SECONDARY,
        notes=f"{CNSS_NOTE} Taux global publié : 23 % (18 % employeur, 5 % salarié).",
        rate_bp=1_800,
    ),
    FiscalRule(
        code="CNSS_BRANCHES",
        label="CNSS — répartition de la part patronale par branche",
        sources=(CNSS,),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.UNVERIFIED,
        notes=(
            f"{CNSS_NOTE} Incohérence : les branches relevées (6 + 4 + 6,5 + 6,5) "
            "totalisent 23 %, et non les 18 % de la part patronale. Non utilisée."
        ),
        amounts=(
            ("prestations_familiales_bp", 600),
            ("accidents_travail_bp", 400),
            ("assurance_maladie_bp", 650),
            ("retraite_invalidite_deces_bp", 650),
        ),
    ),
    FiscalRule(
        code="CNSS_PLANCHER",
        label="CNSS — plancher mensuel du salaire soumis à cotisation",
        sources=(CNSS,),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_SECONDARY,
        notes=(
            f"{CNSS_NOTE} Portée du plancher non établie (assiette minimale de "
            "cotisation ?) : non appliqué par défaut."
        ),
        amounts=(("montant", 550_000),),
    ),
    FiscalRule(
        code="CNSS_PLAFOND",
        label="CNSS — plafond mensuel du salaire soumis à cotisation",
        sources=(CNSS,),
        effective_from=VERIFIED_FROM,
        status=RuleStatus.SOURCED_SECONDARY,
        notes=CNSS_NOTE,
        amounts=(("montant", 2_500_000),),
    ),
)


def rule_at(code: str, on: date, rules: tuple[FiscalRule, ...] = RULES) -> FiscalRule:
    """Règle `code` en vigueur à la date `on` ; NoRuleError sinon."""
    matches = [rule for rule in rules if rule.code == code and rule.applies_on(on)]
    if not matches:
        raise NoRuleError(f"Aucune règle « {code} » en vigueur au {on.isoformat()}.")
    if len(matches) > 1:
        raise NoRuleError(f"Plusieurs règles « {code} » en vigueur au {on.isoformat()}.")
    return matches[0]


def ensure_usable(rule: FiscalRule, *, allow_secondary: bool = False) -> bool:
    """Contrôle d'usage. Renvoie True si le résultat n'est qu'une simulation.

    Utilisable en calcul réel : source officielle, ou validation explicite
    (`validated_by`). Source secondaire : seulement en simulation demandée.
    Règle non vérifiée : jamais."""
    if rule.validated_by or rule.status is RuleStatus.SOURCED_OFFICIAL:
        return False
    if rule.status is RuleStatus.SOURCED_SECONDARY and allow_secondary:
        return True
    raise RuleNotUsableError(
        f"Règle « {rule.code} » ({rule.status.value}) non validée : calcul réel impossible."
    )


def apply_rate(amount: int, rate_bp: int) -> int:
    """Montant × taux, arrondi au franc inférieur (aucune règle d'arrondi sourcée)."""
    if type(amount) is not int or type(rate_bp) is not int or amount < 0 or rate_bp < 0:
        raise ValueError("Montant et taux entiers positifs requis.")
    return amount * rate_bp // BASIS_POINTS


def progressive(amount: int, brackets: tuple[Bracket, ...]) -> int:
    """Barème par tranches ; arrondi unique au franc inférieur sur le total."""
    if type(amount) is not int or amount < 0:
        raise ValueError("Montant entier positif requis.")
    total = 0
    lower = 0
    for bracket in brackets:
        upper = amount if bracket.upper is None else min(amount, bracket.upper)
        if upper > lower:
            total += (upper - lower) * bracket.rate_bp
        if bracket.upper is None or amount <= bracket.upper:
            break
        lower = bracket.upper
    return total // BASIS_POINTS
