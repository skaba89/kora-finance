"""Assistant IA, lot 7A : lecture assistée des pièces justificatives (table tenant, RLS).

Une lecture = le texte reconnu d'une pièce par la passerelle IA DSIG (OCR local) et
des **suggestions** (dates, montants entiers, préfixes de comptes) extraites de ce
texte. Elle n'est jamais appliquée automatiquement : aucune écriture n'est créée
ni modifiée par ce module.
Une seule lecture par pièce ; une lecture échouée peut être redemandée.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kora.db.base import Base
from kora.models.common import created_at_column, updated_at_column, uuid_pk


class ReadingStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AttachmentReading(Base):
    """Lecture assistée d'une pièce par la passerelle IA : texte reconnu, confiance et
    suggestions jamais appliquées seules."""

    __tablename__ = "attachment_readings"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    attachment_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16))
    # Texte reconnu, borné par KORA_AI_READING_MAX_CHARS (text_truncated l'indique).
    text: Mapped[str | None] = mapped_column(Text)
    text_truncated: Mapped[bool] = mapped_column(default=False)
    pages: Mapped[int | None] = mapped_column(Integer)
    # Confiance moyenne de l'OCR en pourcentage entier (absente pour un PDF texte).
    confidence_pct: Mapped[int | None] = mapped_column(Integer)
    # {"dates": […], "amounts": […], "accounts": ["41", …]} : chaînes, jamais de flottant.
    suggestions: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # Une lecture par pièce (réessai = remise à « pending » de la même ligne).
        UniqueConstraint("tenant_id", "attachment_id"),
        # La pièce appartient au même dossier : pas de lecture croisée possible.
        ForeignKeyConstraint(
            ["tenant_id", "attachment_id"],
            ["attachments.tenant_id", "attachments.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint(
            "confidence_pct IS NULL OR confidence_pct BETWEEN 0 AND 100",
            name="confidence_range",
        ),
        CheckConstraint("pages IS NULL OR pages >= 0", name="pages_positive"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
    )


class ProposalStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AiProposal(Base):
    """Lot 7B : proposition d'écriture rédigée par l'IA à partir de la lecture d'une
    pièce. Jamais appliquée seule : la personne la corrige puis la confirme, ce qui
    remplace le brouillon de l'écriture de la pièce (`applied_at`)."""

    __tablename__ = "ai_proposals"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    attachment_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16))
    # Champs contrôlés (montants en chaînes de chiffres) et liste des contrôles.
    proposal: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("tenant_id", "attachment_id"),
        ForeignKeyConstraint(
            ["tenant_id", "attachment_id"],
            ["attachments.tenant_id", "attachments.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0)",
            name="tokens_positive",
        ),
        CheckConstraint(
            "(applied_at IS NULL) = (applied_by_user_id IS NULL)", name="applied_consistent"
        ),
        CheckConstraint("applied_at IS NULL OR status = 'succeeded'", name="applied_if_succeeded"),
    )


class AiStatementCategorization(Base):
    """Lot 7C : contreparties proposées par l'IA pour les lignes en attente d'un relevé.
    Jamais appliquées seules : chaque ligne attend le clic d'une personne, qui crée
    alors le mouvement (écriture validée) et le rapproche ; `proposals[ligne]
    ["applied_movement_id"]` le trace et empêche une seconde application."""

    __tablename__ = "ai_statement_categorizations"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    statement_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(String(16))
    # {identifiant de ligne: {compte proposé, confiance, motif, contrôles, …}}.
    proposals: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    lines_sent: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("tenant_id", "statement_id"),
        ForeignKeyConstraint(
            ["tenant_id", "statement_id"],
            ["bank_statements.tenant_id", "bank_statements.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0) "
            "AND (lines_sent IS NULL OR lines_sent >= 0)",
            name="counts_positive",
        ),
    )


class AiQuestion(Base):
    """Lot 7D : question en langage naturel sur les chiffres du dossier. L'IA ne produit
    qu'un plan (indicateur du catalogue, période, préfixe de compte) ; `answer` contient
    les chiffres **calculés par Kora** sur les écritures validées au moment de la
    réponse. Historique propre à chaque personne ; jamais supprimé par l'application."""

    __tablename__ = "ai_questions"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "ix_ai_questions_tenant_user_created", "tenant_id", "requested_by_user_id", "created_at"
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(status = 'succeeded') = (answer IS NOT NULL)", name="answer_iff_succeeded"
        ),
        CheckConstraint("char_length(question) BETWEEN 1 AND 500", name="question_length"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0)",
            name="tokens_positive",
        ),
    )


class AiGuidedDraft(Base):
    """Lot 7G : phrase décrivant une opération courante. L'IA n'en tire que les
    paramètres de la saisie guidée (opération, éléments de listes fermées, montant et
    date recopiés de la phrase) ; `result` contient ces paramètres **contrôlés par
    Kora**, qui pré-remplissent le formulaire. Aucune écriture n'est créée ici.
    Historique propre à chaque personne ; jamais supprimé par l'application."""

    __tablename__ = "ai_guided_drafts"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "ix_ai_guided_drafts_tenant_user_created",
            "tenant_id",
            "requested_by_user_id",
            "created_at",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(status = 'succeeded') = (result IS NOT NULL)", name="result_iff_succeeded"
        ),
        CheckConstraint("char_length(text) BETWEEN 1 AND 500", name="text_length"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0)",
            name="tokens_positive",
        ),
    )


class AiSalesDraft(Base):
    """Lot 7H : phrase décrivant une facture ou un devis. L'IA n'en tire que le type,
    un client et des taux de listes fermées, et les désignations, quantités et prix
    recopiés de la phrase ; `result` contient ces valeurs **contrôlées par Kora**. Le
    brouillon de vente n'est créé que sur un clic de la personne (`applied_at`, une
    seule fois ; `document_id` = brouillon créé, simple référence : un brouillon peut
    être supprimé ensuite). Historique propre à chaque personne ; jamais supprimé par
    l'application."""

    __tablename__ = "ai_sales_drafts"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    document_id: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "ix_ai_sales_drafts_tenant_user_created",
            "tenant_id",
            "requested_by_user_id",
            "created_at",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(status = 'succeeded') = (result IS NOT NULL)", name="result_iff_succeeded"
        ),
        CheckConstraint("char_length(text) BETWEEN 1 AND 500", name="text_length"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0)",
            name="tokens_positive",
        ),
        CheckConstraint(
            "(applied_at IS NULL) = (applied_by_user_id IS NULL)", name="applied_consistent"
        ),
        CheckConstraint("applied_at IS NULL OR status = 'succeeded'", name="applied_if_succeeded"),
        CheckConstraint(
            "document_id IS NULL OR applied_at IS NOT NULL", name="document_if_applied"
        ),
    )


class AiPartnerDraft(Base):
    """Lot 7I : texte collé (signature d'e-mail, en-tête de facture, carte de visite)
    dont l'IA ne tire que des valeurs recopiées ; `result` contient ces valeurs
    **contrôlées par Kora** et les doublons possibles. La fiche tiers n'est créée que par
    le formulaire habituel, sur un clic de la personne. Historique propre à chaque
    personne ; jamais supprimé par l'application."""

    __tablename__ = "ai_partner_drafts"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "ix_ai_partner_drafts_tenant_user_created",
            "tenant_id",
            "requested_by_user_id",
            "created_at",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(status = 'succeeded') = (result IS NOT NULL)", name="result_iff_succeeded"
        ),
        CheckConstraint("char_length(text) BETWEEN 1 AND 1000", name="text_length"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0)",
            name="tokens_positive",
        ),
    )


class AiReviewCommentary(Base):
    """Lot 7E : commentaire de l'IA sur la revue automatique d'une période. `review`
    fige les constats commentés (codes de règle, gravité, nombre, période, seuils) au
    moment de la demande ; `commentary` contient la synthèse et un commentaire par
    constat, **sans aucun chiffre** (contrôlé). Partagé par les membres du dossier ;
    jamais supprimé par l'application."""

    __tablename__ = "ai_review_commentaries"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    fiscal_year_id: Mapped[uuid.UUID]
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16))
    review: Mapped[dict[str, Any]] = mapped_column(JSONB)
    commentary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "fiscal_year_id"],
            ["fiscal_years.tenant_id", "fiscal_years.id"],
            ondelete="CASCADE",
        ),
        Index(
            "ix_ai_review_commentaries_tenant_period",
            "tenant_id",
            "fiscal_year_id",
            "date_from",
            "date_to",
            "created_at",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(status = 'succeeded') = (commentary IS NOT NULL)", name="commentary_iff_succeeded"
        ),
        CheckConstraint("date_from <= date_to", name="period_valid"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0)",
            name="tokens_positive",
        ),
    )


class AiAutomationSettings(Base):
    """Lot 7F : déclenchements automatiques de l'assistant IA, par dossier. Tout est
    désactivé par défaut ; chaque changement est audité. Un déclenchement automatique
    ne fait que **demander** ce qu'une personne aurait demandé d'un clic (lecture,
    proposition, catégorisation) : rien n'est validé ni appliqué en comptabilité."""

    __tablename__ = "ai_automation_settings"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True
    )
    draft_from_attachment: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    categorize_statements: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    weekly_review: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    reminder_drafts: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # Dernières exécutions planifiées (7F2) : une par jour au plus, quel qu'en soit le
    # résultat, pour qu'un refus répété ne coûte pas un appel par heure.
    weekly_review_ran_on: Mapped[date | None] = mapped_column(Date)
    reminder_drafts_ran_on: Mapped[date | None] = mapped_column(Date)
    revision: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updated_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = updated_at_column()

    __table_args__ = (CheckConstraint("revision >= 0", name="revision_positive"),)


class AiReminderDraft(Base):
    """Lot 7F2 : message de relance rédigé par l'IA pour une facture échue et un niveau
    de relance. `message` est un modèle sans chiffre, dont les champs {client},
    {facture} et {echeance} sont remplis par Kora à l'affichage. Jamais envoyé par
    l'IA : une personne le relit et crée la relance."""

    __tablename__ = "ai_reminder_drafts"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    document_id: Mapped[uuid.UUID]
    level: Mapped[int] = mapped_column(Integer)
    message: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at_column()

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["sales_documents.tenant_id", "sales_documents.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "document_id", "level"),
        CheckConstraint("level >= 1", name="level_valid"),
        CheckConstraint("char_length(message) BETWEEN 1 AND 800", name="message_length"),
    )


class AiDocQuestion(Base):
    """Lot A09 : question en langage courant sur les pièces du dossier. Kora cherche
    lui-même les extraits pertinents (recherche plein texte PostgreSQL sur le texte déjà
    lu des pièces) ; l'IA ne voit que ces extraits bornés. `result` contient la réponse
    **contrôlée par Kora** et ses citations (pièce + extrait). Historique propre à chaque
    personne ; jamais supprimé par l'application."""

    __tablename__ = "ai_doc_questions"

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "ix_ai_doc_questions_tenant_user_created",
            "tenant_id",
            "requested_by_user_id",
            "created_at",
        ),
        CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name="status_valid"),
        CheckConstraint("(status = 'failed') = (error_code IS NOT NULL)", name="error_iff_failed"),
        CheckConstraint(
            "(status = 'succeeded') = (result IS NOT NULL)", name="result_iff_succeeded"
        ),
        CheckConstraint("char_length(question) BETWEEN 1 AND 500", name="question_length"),
        CheckConstraint(
            "(input_tokens IS NULL OR input_tokens >= 0) "
            "AND (output_tokens IS NULL OR output_tokens >= 0)",
            name="tokens_positive",
        ),
    )
