"""Assistant de migration : fichier aux colonnes quelconques → circuit d'import existant.

Enchaînement, chaque étape réautorisée et sans écriture comptable :
1. `stage_source` : le fichier d'origine est chiffré dans le staging existant, sous un
   format interne que ni le précontrôle ni la confirmation n'acceptent ;
2. `inspect` : lecture bornée et propositions, jamais appliquées d'office ;
3. `simulate` : correspondance, contrôles existants, doublons, rapprochement des totaux ;
4. `stage_mapping` : la simulation est **refaite** côté serveur ; si elle est sans
   anomalie, sa sortie remplace le fichier source dans le staging. La suite (précontrôle,
   confirmation en brouillons, annulation) est celle de tout import.

La trace (`ImportMappingRun`) garde l'empreinte du fichier d'origine après la purge.
"""

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from kora.accounting.entries import Actor
from kora.accounting.import_business import ImportCatalog, validate_import
from kora.accounting.import_mapping import (
    MappingConfig,
    MappingOutcome,
    OpeningSpec,
    Targets,
    apply_mapping,
)
from kora.accounting.import_service import _catalog
from kora.accounting.import_source import (
    Delimiter,
    Encoding,
    Inspection,
    Kind,
    SourceError,
    inspect_source,
    read_table,
)
from kora.accounting.import_storage import (
    SourceContent,
    SourceFormat,
    StagedImport,
    _authorize,
    load_source_content,
    stage_import,
)
from kora.accounting.import_validation import ImportIssue, ImportReport
from kora.accounting.limits import MAX_LINES_PER_ENTRY
from kora.attachments import service as attachments
from kora.audit.service import record_event
from kora.core.errors import BusinessRuleError, ConflictError, NotFoundError
from kora.db.session import get_sessionmaker
from kora.db.snapshot import lecture_instantanee
from kora.models.accounting import Account
from kora.models.common import utcnow
from kora.models.identity import User
from kora.models.imports import ImportBatch, ImportMappingRun, ImportProfile
from kora.models.ledger import Journal, JournalEntry, JournalKind, JournalLine
from kora.models.organization import FiscalYear

MAX_LISTED_DIFFERENCES = 50
MAX_LISTED_RUNS = 50

_SOURCE_MESSAGES = {
    "file_size_limit": "Le fichier dépasse la taille maximale autorisée.",
    "invalid_encoding": "L'encodage choisi ne permet pas de lire le fichier.",
    "invalid_csv": "Le fichier CSV est mal formé (guillemet non refermé ?).",
    "invalid_header": "La ligne d'en-tête indiquée est introuvable ou vide.",
    "empty_import": "Le fichier ne contient aucune ligne de données.",
    "row_limit": "Le fichier dépasse 100 000 lignes : découpez-le par période.",
    "too_many_columns": "Le fichier dépasse 60 colonnes.",
    "column_count": "Le classeur dépasse 60 colonnes ou sa structure est invalide.",
    "header_mismatch": "Les colonnes du fichier ne correspondent plus aux réglages : "
    "désignez-les à nouveau.",
    "too_many_values": "Trop de comptes ou de journaux différents dans ce fichier.",
    "sheet_count": "Le classeur contient trop de feuilles ou aucune feuille lisible.",
    "unknown_sheet": "La feuille choisie n'existe pas dans ce classeur.",
    "formula_not_allowed": "Le classeur contient des formules : enregistrez une copie en "
    "valeurs, puis déposez-la.",
    "merged_cells": "Le classeur contient des cellules fusionnées : défusionnez-les.",
    "invalid_format_options": "Précisez l'encodage et le séparateur du fichier CSV.",
}


def _unreadable(exc: SourceError) -> BusinessRuleError:
    message = _SOURCE_MESSAGES.get(
        exc.code, "Le fichier est illisible ou contient un élément interdit."
    )
    return BusinessRuleError(message, errors=[f"ligne {exc.row} : {exc.code}"])


def stage_source(
    user: User, company_id: uuid.UUID, content: bytes, *, file_format: SourceFormat
) -> StagedImport:
    return stage_import(user, company_id, content, file_format=file_format, source_currency="GNF")


def inspect(
    user: User,
    company_id: uuid.UUID,
    source_id: uuid.UUID,
    kind: Kind,
    *,
    encoding: Encoding | None,
    delimiter: Delimiter | None,
    sheet: int,
    header_row: int | None,
) -> Inspection:
    source = load_source_content(user, company_id, source_id)
    try:
        return inspect_source(
            source.content,
            source.file_format,
            kind,
            encoding=encoding,
            delimiter=delimiter,
            sheet=sheet,
            header_row=header_row,
        )
    except SourceError as exc:
        raise _unreadable(exc) from exc


# --- Simulation


@dataclass(frozen=True)
class OpeningChoice:
    """Exercice, journal d'à-nouveaux et libellé de la balance d'ouverture."""

    fiscal_year_id: uuid.UUID
    journal: str
    label: str


@dataclass(frozen=True)
class PreviousImport:
    created_at: datetime
    confirmed_at: datetime
    entries: int


@dataclass(frozen=True)
class Simulation:
    outcome: MappingOutcome
    report: ImportReport
    issues: list[ImportIssue]
    warnings: list[ImportIssue]
    differences: list[tuple[int, int]]
    previous_imports: list[PreviousImport] = field(default_factory=list)

    @property
    def gap_debit(self) -> int:
        """Débit source non expliqué : ni importé, ni ignoré à la demande."""
        return self.outcome.source_debit - self.outcome.ignored_debit - self.report.debit

    @property
    def gap_credit(self) -> int:
        return self.outcome.source_credit - self.outcome.ignored_credit - self.report.credit

    @property
    def imbalance(self) -> int:
        return self.report.debit - self.report.credit

    @property
    def unresolved(self) -> int:
        return sum(
            match.status == "unresolved"
            for match in (*self.outcome.accounts, *self.outcome.journals)
        )

    @property
    def ready(self) -> bool:
        """Importable : aucune anomalie et totaux source et cible rapprochés au franc."""
        return (
            not self.issues
            and self.report.valid
            and self.outcome.unreadable_amounts == 0
            and (self.gap_debit, self.gap_credit) == (0, 0)
        )

    @property
    def warning_count(self) -> int:
        return len(self.warnings) + len(self.previous_imports)


@dataclass(frozen=True)
class _Reference:
    catalog: ImportCatalog
    targets: Targets
    opening: OpeningSpec | None


def _targets(session: Session, company_id: uuid.UUID) -> Targets:
    journals = session.execute(
        select(Journal.code, Journal.kind).where(
            Journal.tenant_id == company_id, Journal.is_active.is_(True)
        )
    ).all()
    accounts = session.execute(
        select(Account.number, Account.is_active).where(Account.tenant_id == company_id)
    ).all()
    # Même règle que la validation : un compte qui a des sous-comptes ne s'impute pas.
    numbers = {number for number, _ in accounts}
    parents = {number[:length] for number in numbers for length in range(1, len(number))}
    return Targets(
        journals={code: kind for code, kind in journals},
        accounts=frozenset(
            number for number, active in accounts if active and number not in parents
        ),
    )


def _opening(
    session: Session, company_id: uuid.UUID, targets: Targets, choice: OpeningChoice
) -> OpeningSpec:
    start = session.scalar(
        select(FiscalYear.start_date).where(
            FiscalYear.tenant_id == company_id, FiscalYear.id == choice.fiscal_year_id
        )
    )
    if start is None:
        raise NotFoundError("Exercice introuvable.")
    if targets.journals.get(choice.journal) != JournalKind.A_NOUVEAUX:
        raise BusinessRuleError(
            "Une balance d'ouverture s'importe dans un journal actif de type À-nouveaux."
        )
    label = choice.label.strip()
    if not label or len(label) > 200 or not label.isprintable():
        raise BusinessRuleError("Le libellé de l'écriture d'ouverture est invalide.")
    return OpeningSpec(choice.journal, start, label)


def _reference(
    user: User, company_id: uuid.UUID, config: MappingConfig, choice: OpeningChoice | None
) -> _Reference:
    if (config.kind == "opening_balance") != (choice is not None):
        raise BusinessRuleError("Choisissez l'exercice et le journal de la balance d'ouverture.")
    with lecture_instantanee(company_id) as session:
        _authorize(session, user, company_id, lock=False)
        targets = _targets(session, company_id)
        return _Reference(
            _catalog(session, company_id),
            targets,
            _opening(session, company_id, targets, choice) if choice else None,
        )


def _control(
    outcome: MappingOutcome, catalog: ImportCatalog
) -> tuple[ImportReport, list[ImportIssue]]:
    """Contrôles du circuit existant sur la sortie exacte qui sera déposée."""
    report = validate_import(outcome.content, file_format="mapped", catalog=catalog)
    keys = outcome.first_rows()
    issues = list(outcome.issues)
    for issue in report.issues:
        consequence = issue.code == "unbalanced_entry" and (
            keys.get(issue.row) in outcome.incomplete_entries
        )
        if consequence or (issue.code == "empty_import" and outcome.rejected_rows):
            continue
        issues.append(issue)
    return report, sorted(issues, key=lambda issue: issue.row)


def _existing_duplicates(
    session: Session, company_id: uuid.UUID, outcome: MappingOutcome
) -> list[ImportIssue]:
    """Écritures déjà présentes (brouillons compris) : même journal, même date et même
    total. Même pièce : doublon probable ; pièce différente : doublon possible."""
    entries: dict[tuple[str, str], tuple[int, date, int]] = {}
    for line in outcome.lines:
        key = (line.journal, line.entry)
        row, day, total = entries.get(key, (line.row, line.day, 0))
        entries[key] = (row, day, total + line.debit)
    if not entries:
        return []
    days = [day for _, day, _ in entries.values()]
    totals = func.sum(JournalLine.debit)
    rows = session.execute(
        select(Journal.code, JournalEntry.entry_date, JournalEntry.reference, totals)
        .join(Journal, Journal.id == JournalEntry.journal_id)
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .where(
            JournalEntry.tenant_id == company_id,
            JournalEntry.entry_date.between(min(days), max(days)),
        )
        .group_by(Journal.code, JournalEntry.entry_date, JournalEntry.reference, JournalEntry.id)
    ).all()
    same_total = {(code, day, int(total)) for code, day, _, total in rows}
    same_piece = {(code, day, reference, int(total)) for code, day, reference, total in rows}
    found = []
    for (journal, entry), (row, day, total) in entries.items():
        if (journal, day, entry, total) in same_piece:
            found.append(ImportIssue(row, "probable_existing_entry"))
        elif (journal, day, total) in same_total:
            found.append(ImportIssue(row, "possible_existing_entry"))
    return found


def _opening_exists(session: Session, company_id: uuid.UUID, opening: OpeningSpec) -> bool:
    """À-nouveaux déjà saisis ou générés par la clôture précédente, et non contre-passés."""
    reversal = aliased(JournalEntry)
    reversed_already = (
        select(reversal.id)
        .where(reversal.tenant_id == company_id, reversal.reversal_of_id == JournalEntry.id)
        .exists()
    )
    return (
        session.scalar(
            select(JournalEntry.id)
            .join(Journal, Journal.id == JournalEntry.journal_id)
            .where(
                JournalEntry.tenant_id == company_id,
                Journal.kind == JournalKind.A_NOUVEAUX,
                JournalEntry.entry_date == opening.day,
                JournalEntry.reversal_of_id.is_(None),
                ~reversed_already,
            )
            .limit(1)
        )
        is not None
    )


def _misdated_opening(
    session: Session, company_id: uuid.UUID, outcome: MappingOutcome, targets: Targets
) -> list[ImportIssue]:
    """Journal d'à-nouveaux hors premier jour d'exercice : le brouillon se créerait, mais
    sa validation serait refusée. Mieux vaut le dire avant l'import."""
    starts = set(
        session.scalars(select(FiscalYear.start_date).where(FiscalYear.tenant_id == company_id))
    )
    seen: dict[tuple[str, str], ImportIssue] = {}
    for line in outcome.lines:
        if targets.journals[line.journal] == JournalKind.A_NOUVEAUX and line.day not in starts:
            seen.setdefault(
                (line.journal, line.entry), ImportIssue(line.row, "opening_journal_date")
            )
    return list(seen.values())


def _simulate(
    user: User,
    company_id: uuid.UUID,
    source: SourceContent,
    config: MappingConfig,
    choice: OpeningChoice | None,
) -> Simulation:
    reference = _reference(user, company_id, config, choice)
    try:
        table = read_table(source.content, source.file_format, config.read.options())
        outcome = apply_mapping(table, config, reference.targets, opening=reference.opening)
    except SourceError as exc:
        raise _unreadable(exc) from exc
    report, issues = _control(outcome, reference.catalog)
    warnings = list(outcome.warnings)
    with lecture_instantanee(company_id) as session:
        warnings.extend(_existing_duplicates(session, company_id, outcome))
        if reference.opening is None:
            warnings.extend(_misdated_opening(session, company_id, outcome, reference.targets))
        elif _opening_exists(session, company_id, reference.opening):
            warnings.append(ImportIssue(config.read.header_row, "opening_entry_exists"))
        previous = session.execute(
            select(
                ImportMappingRun.created_at, ImportMappingRun.confirmed_at, ImportMappingRun.entries
            )
            .where(
                ImportMappingRun.tenant_id == company_id,
                ImportMappingRun.source_sha256 == source.sha256,
                ImportMappingRun.confirmed_at.is_not(None),
                ImportMappingRun.cancelled_at.is_(None),
            )
            .order_by(ImportMappingRun.created_at.desc())
            .limit(10)
        ).all()
    return Simulation(
        outcome=outcome,
        report=report,
        issues=issues,
        warnings=sorted(warnings, key=lambda issue: issue.row),
        differences=outcome.differences(),
        previous_imports=[
            PreviousImport(created, confirmed, entries)
            for created, confirmed, entries in previous
            if confirmed is not None
        ],
    )


def simulate(
    user: User,
    company_id: uuid.UUID,
    source_id: uuid.UUID,
    config: MappingConfig,
    *,
    opening: OpeningChoice | None,
) -> Simulation:
    return _simulate(
        user, company_id, load_source_content(user, company_id, source_id), config, opening
    )


# --- Dépôt de la sortie


def _config_document(
    config: MappingConfig, opening: OpeningChoice | None
) -> tuple[dict[str, object], str]:
    document: dict[str, object] = {"mapping": config.model_dump(mode="json")}
    if opening is not None:
        document["opening"] = {
            "fiscal_year_id": str(opening.fiscal_year_id),
            "journal": opening.journal,
            "label": opening.label,
        }
    canonical = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return document, hashlib.sha256(canonical.encode()).hexdigest()


def _replayed(
    user: User, company_id: uuid.UUID, source_id: uuid.UUID, digest: str
) -> StagedImport | None:
    """Rejeu d'un dépôt déjà abouti (réponse perdue en route) : même batch."""
    with get_sessionmaker()() as session, session.begin():
        _authorize(session, user, company_id, lock=False)
        run = session.scalar(
            select(ImportMappingRun).where(
                ImportMappingRun.tenant_id == company_id,
                ImportMappingRun.source_batch_id == source_id,
            )
        )
        if run is None:
            return None
        if run.config_sha256 != digest:
            raise ConflictError(
                "Ce fichier a déjà été préparé avec d'autres correspondances : annulez ce "
                "dépôt, puis déposez à nouveau le fichier."
            )
        batch = session.scalar(
            select(ImportBatch).where(
                ImportBatch.tenant_id == company_id, ImportBatch.id == run.batch_id
            )
        )
        if batch is None or batch.expires_at <= utcnow():
            raise NotFoundError("Import introuvable ou expiré.")
        return StagedImport(batch.id, batch.expires_at)


def _refuse(simulation: Simulation, config: MappingConfig) -> None:
    samples = [f"ligne {issue.row} : {issue.code}" for issue in simulation.issues[:10]]
    only_unbalanced = {issue.code for issue in simulation.issues} == {"unbalanced_entry"}
    if config.kind == "opening_balance" and only_unbalanced:
        gap = simulation.imbalance
        raise BusinessRuleError(
            f"Balance déséquilibrée : débit {simulation.report.debit}, crédit "
            f"{simulation.report.credit}, écart {gap} GNF. Corrigez le fichier source.",
            errors=samples,
        )
    if any(issue.code == "entry_line_limit" for issue in simulation.issues):
        raise BusinessRuleError(
            f"Une écriture est limitée à {MAX_LINES_PER_ENTRY} lignes : regroupez la balance "
            "par compte ou découpez l'écriture dans le fichier source.",
            errors=samples,
        )
    raise BusinessRuleError(
        "La simulation contient des anomalies : corrigez-les avant l'import.", errors=samples
    )


def _recorder(
    *,
    simulation: Simulation,
    source: SourceContent,
    source_id: uuid.UUID,
    config: MappingConfig,
    opening: OpeningChoice | None,
    profile_id: uuid.UUID | None,
    actor: Actor,
    released: list[str],
) -> Callable[[Session, ImportBatch], None]:
    """Trace, audit et retrait du fichier source, dans la transaction du dépôt."""
    document, digest = _config_document(config, opening)

    def record(session: Session, batch: ImportBatch) -> None:
        existing = session.scalar(
            select(ImportMappingRun).where(
                ImportMappingRun.tenant_id == actor.company_id,
                ImportMappingRun.source_batch_id == source_id,
            )
        )
        if existing is not None:
            # Deux envois simultanés : le verrou du dossier les a mis en file.
            if existing.config_sha256 != digest:
                raise ConflictError("Ce fichier vient d'être préparé avec d'autres réglages.")
            return
        if batch.confirmed_at is not None:
            raise ConflictError("Un import au contenu identique a déjà été confirmé.")
        staged = session.scalar(
            select(ImportBatch)
            .where(ImportBatch.tenant_id == actor.company_id, ImportBatch.id == source_id)
            .with_for_update()
        )
        if staged is None:
            raise NotFoundError("Fichier source introuvable ou expiré.")
        profile_version = None
        if profile_id is not None:
            profile_version = session.scalar(
                select(ImportProfile.version).where(
                    ImportProfile.tenant_id == actor.company_id, ImportProfile.id == profile_id
                )
            )
            if profile_version is None:
                raise NotFoundError("Profil de correspondance introuvable.")
        run = ImportMappingRun(
            id=uuid.uuid4(),
            tenant_id=actor.company_id,
            source_batch_id=source_id,
            batch_id=batch.id,
            kind=config.kind,
            source_format=source.file_format,
            source_sha256=source.sha256,
            mapped_sha256=batch.sha256,
            config=document,
            config_sha256=digest,
            profile_id=profile_id,
            profile_version=profile_version,
            source_rows=simulation.outcome.source_rows,
            ignored_rows=simulation.outcome.ignored_rows,
            entries=simulation.report.entries,
            debit=simulation.report.debit,
            credit=simulation.report.credit,
            warnings=simulation.warning_count,
            created_by_user_id=actor.user_id,
        )
        session.add(run)
        released.append(staged.storage_key)
        session.delete(staged)
        session.flush()
        record_event(
            session,
            action="import.mapped",
            entity_type="accounting_import_batch",
            entity_id=batch.id,
            payload={
                "type": config.kind,
                "fichier_source_sha256": source.sha256,
                "correspondance_sha256": digest,
                "profil": str(profile_id) if profile_id else None,
                "lignes": simulation.outcome.source_rows,
                "lignes_ignorees": simulation.outcome.ignored_rows,
                "ecritures": simulation.report.entries,
                "debit": simulation.report.debit,
                "credit": simulation.report.credit,
                "alertes": simulation.warning_count,
            },
            actor_user_id=actor.user_id,
            ip_address=actor.ctx.ip_address,
        )

    return record


def stage_mapping(
    user: User,
    company_id: uuid.UUID,
    source_id: uuid.UUID,
    config: MappingConfig,
    *,
    opening: OpeningChoice | None,
    profile_id: uuid.UUID | None,
    acknowledge_warnings: bool,
    actor: Actor,
) -> StagedImport:
    """Dépose la sortie de la correspondance dans le staging existant, tout ou rien."""
    replay = _replayed(user, company_id, source_id, _config_document(config, opening)[1])
    if replay is not None:
        return replay
    source = load_source_content(user, company_id, source_id)
    simulation = _simulate(user, company_id, source, config, opening)
    if not simulation.ready:
        _refuse(simulation, config)
    if simulation.warning_count and not acknowledge_warnings:
        raise ConflictError(
            "La simulation signale des points à vérifier (doublons possibles…) : "
            "confirmez les avoir examinés."
        )
    released: list[str] = []
    result = stage_import(
        user,
        company_id,
        simulation.outcome.content,
        file_format="mapped",
        source_currency="GNF",
        on_staged=_recorder(
            simulation=simulation,
            source=source,
            source_id=source_id,
            config=config,
            opening=opening,
            profile_id=profile_id,
            actor=actor,
            released=released,
        ),
        replaces=source_id,
    )
    # Après le commit : un échec ici laisse un objet orphelin, repris par la réconciliation.
    attachments.purge(released)
    return result


def list_runs(user: User, company_id: uuid.UUID) -> list[ImportMappingRun]:
    with get_sessionmaker()() as session, session.begin():
        _authorize(session, user, company_id, lock=False)
        runs = list(
            session.scalars(
                select(ImportMappingRun)
                .where(ImportMappingRun.tenant_id == company_id)
                .order_by(ImportMappingRun.created_at.desc(), ImportMappingRun.id)
                .limit(MAX_LISTED_RUNS)
            )
        )
        session.expunge_all()
        return runs
