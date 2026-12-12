"""Assistant de migration comptable : lecture d'un export quelconque, correspondances,
simulation, puis dépôt dans le circuit d'import existant (`imports.py`)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from kora.accounting import import_assistant as assistant
from kora.accounting import import_profiles as profiles
from kora.accounting.entries import Actor
from kora.accounting.import_mapping import MappingConfig, ValueMatch
from kora.accounting.import_source import (
    MAX_SHEETS,
    DateFormat,
    DecimalSeparator,
    Delimiter,
    Encoding,
    Inspection,
    Kind,
    ThousandsSeparator,
)
from kora.accounting.import_source import Field as SourceField
from kora.accounting.import_validation import ImportIssue
from kora.api.v1.common import Money, RequestBody, SignedMoney
from kora.api.v1.imports import (
    _ERRORS,
    MAX_REPORT_ISSUES,
    ImportBatchOut,
    ImportIssueOut,
    _read_body,
)
from kora.auth.deps import Ctx, DbSession
from kora.core.errors import ErrorResponse
from kora.models.imports import ImportMappingRun, ImportProfile
from kora.tenancy.deps import EntriesWrite

router = APIRouter(
    prefix="/companies/{company_id}/accounting-import-assistant", tags=["import-assistant"]
)


class InspectionRequest(RequestBody):
    """Tout champ omis est détecté ; tout champ fourni est respecté."""

    kind: Kind
    encoding: Encoding | None = None
    delimiter: Delimiter | None = None
    sheet: Annotated[int, Field(ge=0, lt=MAX_SHEETS)] = 0
    header_row: Annotated[int, Field(ge=1, le=200_000)] | None = None


class AmountFormatOut(BaseModel):
    decimal_separator: DecimalSeparator
    thousands_separator: ThousandsSeparator


class SourceColumnOut(BaseModel):
    index: int
    header: str
    samples: list[str]
    # Formats qui lisent tout l'échantillon : plusieurs ⇒ ambigu, à choisir.
    date_formats: list[DateFormat]
    amount_formats: list[AmountFormatOut]


class InspectionOut(BaseModel):
    encoding: Encoding | None
    encoding_certain: bool
    delimiter: Delimiter | None
    delimiter_certain: bool
    sheet: int
    sheets: list[str]
    header_row: int
    rows: int
    columns: list[SourceColumnOut]
    proposed_columns: dict[SourceField, int]

    @classmethod
    def of(cls, found: Inspection) -> "InspectionOut":
        return cls(
            encoding=found.options.encoding,
            encoding_certain=found.encoding_certain,
            delimiter=found.options.delimiter,
            delimiter_certain=found.delimiter_certain,
            sheet=found.options.sheet,
            sheets=found.sheets,
            header_row=found.options.header_row,
            rows=found.rows,
            columns=[
                SourceColumnOut(
                    index=column.index,
                    header=column.header,
                    samples=column.samples,
                    date_formats=column.date_formats,
                    amount_formats=[
                        AmountFormatOut(decimal_separator=decimal, thousands_separator=thousands)
                        for decimal, thousands in column.amount_formats
                    ],
                )
                for column in found.columns
            ],
            proposed_columns=found.proposed,
        )


class OpeningRequest(RequestBody):
    fiscal_year_id: uuid.UUID
    journal: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,8}$")]
    label: Annotated[str, Field(min_length=1, max_length=200)]

    def choice(self) -> assistant.OpeningChoice:
        return assistant.OpeningChoice(self.fiscal_year_id, self.journal, self.label)


class SimulationRequest(RequestBody):
    config: MappingConfig
    opening: OpeningRequest | None = None


class MappingRequest(SimulationRequest):
    profile_id: uuid.UUID | None = None
    acknowledge_warnings: bool = False


class ValueMatchOut(BaseModel):
    source: str
    rows: int
    target: str | None
    status: Literal["exact", "mapped", "unresolved"]
    suggestion: str | None

    @classmethod
    def of(cls, match: ValueMatch) -> "ValueMatchOut":
        return cls(
            source=match.source,
            rows=match.rows,
            target=match.target,
            status=match.status,
            suggestion=match.suggestion,
        )


class EntryDifferenceOut(BaseModel):
    row: int
    difference: SignedMoney


class PreviousImportOut(BaseModel):
    created_at: datetime
    confirmed_at: datetime
    entries: int


class SimulationOut(BaseModel):
    """Aucun contenu du fichier, hormis les codes de comptes et de journaux à associer."""

    ready: bool
    source_rows: int
    blank_rows: int
    ignored_rows: int
    rejected_rows: int
    unreadable_amounts: int
    entries: int
    source_debit: Money
    source_credit: Money
    ignored_debit: Money
    ignored_credit: Money
    target_debit: Money
    target_credit: Money
    gap_debit: SignedMoney
    gap_credit: SignedMoney
    imbalance: SignedMoney
    unresolved: int
    accounts: list[ValueMatchOut]
    journals: list[ValueMatchOut]
    issue_count: int
    issues: list[ImportIssueOut]
    warning_count: int
    warnings: list[ImportIssueOut]
    unbalanced_entries: list[EntryDifferenceOut]
    previous_imports: list[PreviousImportOut]

    @classmethod
    def of(cls, result: assistant.Simulation) -> "SimulationOut":
        outcome = result.outcome
        return cls(
            ready=result.ready,
            source_rows=outcome.source_rows,
            blank_rows=outcome.blank_rows,
            ignored_rows=outcome.ignored_rows,
            rejected_rows=outcome.rejected_rows,
            unreadable_amounts=outcome.unreadable_amounts,
            entries=result.report.entries,
            source_debit=outcome.source_debit,
            source_credit=outcome.source_credit,
            ignored_debit=outcome.ignored_debit,
            ignored_credit=outcome.ignored_credit,
            target_debit=result.report.debit,
            target_credit=result.report.credit,
            gap_debit=result.gap_debit,
            gap_credit=result.gap_credit,
            imbalance=result.imbalance,
            unresolved=result.unresolved,
            accounts=[ValueMatchOut.of(match) for match in outcome.accounts],
            journals=[ValueMatchOut.of(match) for match in outcome.journals],
            issue_count=len(result.issues),
            issues=_issues(result.issues),
            warning_count=result.warning_count,
            warnings=_issues(result.warnings),
            unbalanced_entries=[
                EntryDifferenceOut(row=row, difference=difference)
                for row, difference in result.differences[: assistant.MAX_LISTED_DIFFERENCES]
            ],
            previous_imports=[
                PreviousImportOut(
                    created_at=previous.created_at,
                    confirmed_at=previous.confirmed_at,
                    entries=previous.entries,
                )
                for previous in result.previous_imports
            ],
        )


def _issues(issues: list[ImportIssue]) -> list[ImportIssueOut]:
    return [ImportIssueOut(row=i.row, code=i.code) for i in issues[:MAX_REPORT_ISSUES]]


class ProfileCreate(RequestBody):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    config: MappingConfig


class ProfileUpdate(ProfileCreate):
    expected_version: Annotated[int, Field(ge=1)]


class ProfileOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: Kind
    version: int
    updated_at: datetime
    # Null : réglages enregistrés sous un ancien schéma, à recréer.
    config: MappingConfig | None

    @classmethod
    def of(cls, profile: ImportProfile) -> "ProfileOut":
        return cls.model_validate(
            {
                "id": profile.id,
                "name": profile.name,
                "kind": profile.kind,
                "version": profile.version,
                "updated_at": profile.updated_at,
                "config": profiles.readable_config(profile),
            }
        )


class MappingRunOut(BaseModel):
    """Trace d'une migration : l'empreinte désigne le fichier d'origine, octet pour octet."""

    id: uuid.UUID
    kind: Kind
    source_sha256: str
    source_rows: int
    ignored_rows: int
    entries: int
    debit: Money
    credit: Money
    warnings: int
    created_at: datetime
    confirmed_at: datetime | None
    cancelled_at: datetime | None

    @classmethod
    def of(cls, run: ImportMappingRun) -> "MappingRunOut":
        return cls.model_validate(run, from_attributes=True)


@router.post(
    "/sources",
    responses={**_ERRORS, 413: {"model": ErrorResponse}},
    openapi_extra={
        "requestBody": {
            "required": True,
            "description": "Export CSV ou XLSX d'un autre logiciel (10 Mio maximum)",
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
async def upload_import_source(
    tenant: EntriesWrite, request: Request, file_format: Literal["csv", "xlsx"]
) -> ImportBatchOut:
    """Dépose le fichier d'origine, chiffré, pour 24 heures. Aucune écriture n'est créée."""
    content = await _read_body(request)
    result = await run_in_threadpool(
        assistant.stage_source,
        tenant.user,
        tenant.company_id,
        content,
        file_format="raw-csv" if file_format == "csv" else "raw-xlsx",
    )
    return ImportBatchOut(id=result.id, expires_at=result.expires_at)


@router.post("/sources/{source_id}/inspection", responses=_ERRORS)
def inspect_import_source(
    tenant: EntriesWrite, source_id: uuid.UUID, body: InspectionRequest
) -> InspectionOut:
    """Propose une lecture du fichier, à confirmer ou à corriger par l'utilisateur."""
    return InspectionOut.of(
        assistant.inspect(
            tenant.user,
            tenant.company_id,
            source_id,
            body.kind,
            encoding=body.encoding,
            delimiter=body.delimiter,
            sheet=body.sheet,
            header_row=body.header_row,
        )
    )


@router.post("/sources/{source_id}/simulation", responses=_ERRORS)
def simulate_import_source(
    tenant: EntriesWrite, source_id: uuid.UUID, body: SimulationRequest
) -> SimulationOut:
    """Anomalies, doublons et rapprochement des totaux, sans rien enregistrer."""
    return SimulationOut.of(
        assistant.simulate(
            tenant.user,
            tenant.company_id,
            source_id,
            body.config,
            opening=body.opening.choice() if body.opening else None,
        )
    )


@router.post("/sources/{source_id}/mapping", responses=_ERRORS)
def stage_import_mapping(
    tenant: EntriesWrite, source_id: uuid.UUID, body: MappingRequest, ctx: Ctx
) -> ImportBatchOut:
    """Refait la simulation et, si elle est sans anomalie, dépose sa sortie. Le batch rendu
    se précontrôle, se confirme en brouillons et s'annule comme tout import."""
    result = assistant.stage_mapping(
        tenant.user,
        tenant.company_id,
        source_id,
        body.config,
        opening=body.opening.choice() if body.opening else None,
        profile_id=body.profile_id,
        acknowledge_warnings=body.acknowledge_warnings,
        actor=Actor(tenant.company_id, tenant.user.id, ctx),
    )
    return ImportBatchOut(id=result.id, expires_at=result.expires_at)


@router.get("/runs", responses=_ERRORS)
def list_import_mapping_runs(tenant: EntriesWrite) -> list[MappingRunOut]:
    """Migrations récentes du dossier, conservées après la purge des fichiers."""
    return [MappingRunOut.of(run) for run in assistant.list_runs(tenant.user, tenant.company_id)]


@router.get("/profiles", responses=_ERRORS)
def list_import_profiles(tenant: EntriesWrite, db: DbSession) -> list[ProfileOut]:
    return [ProfileOut.of(p) for p in profiles.list_profiles(db, tenant.company_id)]


@router.post("/profiles", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_import_profile(
    tenant: EntriesWrite, body: ProfileCreate, db: DbSession, ctx: Ctx
) -> ProfileOut:
    actor = Actor(tenant.company_id, tenant.user.id, ctx)
    return ProfileOut.of(profiles.create_profile(db, actor, name=body.name, config=body.config))


@router.put("/profiles/{profile_id}", responses=_ERRORS)
def update_import_profile(
    tenant: EntriesWrite, profile_id: uuid.UUID, body: ProfileUpdate, db: DbSession, ctx: Ctx
) -> ProfileOut:
    return ProfileOut.of(
        profiles.update_profile(
            db,
            Actor(tenant.company_id, tenant.user.id, ctx),
            profile_id,
            name=body.name,
            config=body.config,
            expected_version=body.expected_version,
        )
    )


@router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_ERRORS)
def delete_import_profile(
    tenant: EntriesWrite, profile_id: uuid.UUID, db: DbSession, ctx: Ctx
) -> None:
    profiles.delete_profile(db, Actor(tenant.company_id, tenant.user.id, ctx), profile_id)
