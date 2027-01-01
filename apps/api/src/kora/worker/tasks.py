"""Acteurs Dramatiq. Lancement : `dramatiq kora.worker.tasks`."""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast

import dramatiq
from sqlalchemy.orm import Session

from kora.auth import recovery
from kora.core.config import get_settings
from kora.core.logging import configure_logging
from kora.db.session import get_sessionmaker
from kora.db.tenant import bind_tenant
from kora.email import outbox, sender
from kora.email.sender import OutgoingEmail, SerializedEmail
from kora.organization import invitations
from kora.storage import objects
from kora.tenancy.archive import bind_active_dossier
from kora.worker import broker as _broker  # noqa: F401  (enregistre le broker)

configure_logging(get_settings().log_level)
logger = logging.getLogger(__name__)

# Réessais espacés (de 10 s à 30 min) : une panne du fournisseur d'email n'est pas fatale.
_RETRIES = 8
_MIN_BACKOFF_MS = 10_000
_MAX_BACKOFF_MS = 30 * 60_000


def _skip_archived(task: str, tenant_id: str) -> None:
    """Dossier archivé entre la mise en file et l'exécution : rien n'est modifié."""
    logger.info("dossier archivé, tâche ignorée", extra={"tache": task, "dossier": tenant_id})


@dramatiq.actor(max_retries=0)
def ping(token: str) -> str:
    """Tâche de diagnostic : prouve que la chaîne API → Redis → worker fonctionne."""
    logger.info("ping reçu", extra={"token": token})
    return token


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def deliver_email(message: SerializedEmail) -> None:
    email = OutgoingEmail.from_dict(message)
    sender.send(email)
    # Confirmation de l'outbox (HYG-1) : la ligne durable passe `dispatched`,
    # le balayage ne re-enfilera plus ce message. Idempotent : un doublon de
    # file ne réécrit pas l'historique.
    outbox_id = message.get("outbox_id")
    if outbox_id:
        with get_sessionmaker()() as session:
            outbox.mark_dispatched(session, uuid.UUID(outbox_id))
            session.commit()
    # Jamais le contenu : il contient des liens à usage unique ou des données client.
    logger.info("email envoyé", extra={"sujet": email.subject})


def _enqueue_with_outbox(message: SerializedEmail) -> None:
    """Enfile le message déjà doublé dans l'outbox (HYG-1).

    La file est un appel réseau comme un autre : si elle est injoignable,
    l'échec est avalé — la ligne d'outbox (persistée par l'appelant, souvent
    dans la même transaction que l'acte métier) attend le balayage du
    planificateur, qui ré-enfilera au prochain tick."""
    try:
        deliver_email.send(message)
    except Exception:
        logger.exception("enfilage impossible ; reprise par le balayage de l'outbox")


def _prepare_and_deliver(prepare: Callable[[Session], OutgoingEmail | None]) -> None:
    """Prépare l'email (jeton en base) puis le confie à `deliver_email`, qui réessaie.

    HYG-1 étape 2 : la ligne d'outbox est écrite dans la MÊME transaction que
    le jeton — un crash du worker entre « jeton committé » et « notification
    durable » ne peut plus exister. Si Redis est indisponible à l'enfilage,
    la ligne reste `pending` et le balayage périodique `sweep_email_outbox` la
    ré-enfile : aucune notification n'est perdue à la frontière base/file.
    Les `prepare_*` ne commettent plus le chemin de succès : le commit unique
    ci-dessous porte jeton, audit et outbox (les refus comme le bridage gardent
    leur commit propre, sans aucun email)."""
    with get_sessionmaker()() as session:
        email = prepare(session)
        if email is None:
            return
        row = outbox.record_pending(session, email.to_dict())
        session.commit()
    _enqueue_with_outbox(cast(SerializedEmail, {**email.to_dict(), "outbox_id": str(row.id)}))


@dramatiq.actor(max_retries=0)
def sweep_email_outbox() -> None:
    """Balayage de l'outbox (HYG-1) : lettres mortes puis ré-enfilage des
    messages durables jamais confirmés (Redis indisponible au premier envoi,
    worker mort entre commit et enfilage…). Idempotent de bout en bout : une
    ligne confirmée `dispatched` n'est plus touchée — un message survécu à une
    coupure est livré une seule fois ; deux balayages simultanés se partagent
    les lots (SKIP LOCKED). Un échec de file au balayage attend le tick suivant."""
    with get_sessionmaker()() as session:
        rows = outbox.sweep_pending(session, now=datetime.now(UTC))
        # Le balayage persiste ses marqueurs (attempts, lettres mortes) : sans
        # commit, un rollback implicite à la fermeture perdrait le compteur et
        # re-enfilerait indéfiniment les mêmes messages.
        session.commit()
    for row in rows:
        message = cast(SerializedEmail, {**row.payload, "outbox_id": str(row.id)})
        try:
            deliver_email.send(message)
        except Exception:
            # La ligne reste `pending` (compteur déjà incrémenté) : le tick
            # suivant la re-enfile, jusqu'à la lettre morte.
            logger.exception("ré-enfilage de l'outbox impossible ; réessai au prochain tick")
    if rows:
        logger.info("balayage de l'outbox", extra={"reenfiles": len(rows)})


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def delete_stored_object(object_key: str) -> None:
    """Suppression différée d'un objet dont la référence a déjà quitté la base."""
    objects.delete(object_key)
    logger.info("objet supprimé du stockage", extra={"objet": object_key})


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def request_password_reset(email: str) -> None:
    _prepare_and_deliver(lambda s: recovery.prepare_password_reset(s, email))


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def send_email_verification(user_id: str) -> None:
    _prepare_and_deliver(lambda s: recovery.prepare_email_verification(s, uuid.UUID(user_id)))


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def notify_password_changed(user_id: str) -> None:
    _prepare_and_deliver(lambda s: recovery.prepare_password_changed_notice(s, uuid.UUID(user_id)))


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def acknowledge_demo_request(request_id: str) -> None:
    from kora import prospects  # noqa: PLC0415 — import local, comme les autres services

    _prepare_and_deliver(lambda s: prospects.prepare_acknowledgement(s, uuid.UUID(request_id)))


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def notify_demo_request(request_id: str) -> None:
    from kora import prospects  # noqa: PLC0415

    _prepare_and_deliver(lambda s: prospects.prepare_internal_notice(s, uuid.UUID(request_id)))


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def send_invitation(invitation_id: str) -> None:
    _prepare_and_deliver(lambda s: invitations.prepare_email(s, uuid.UUID(invitation_id)))


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def send_sales_reminder(tenant_id: str, reminder_id: str) -> None:
    """Relance de facture échue (4D) : l'email est composé depuis l'état
    persisté puis confié à `deliver_email`. Le tenant est lié explicitement à
    la session : les tables de vente sont sous RLS forcée et une session sans
    tenant n'y voit aucune ligne (échec fermé)."""
    # Import local obligatoire : importer `kora.sales` au niveau du module créerait
    # un cycle (accounting.entries → attachments.service → worker.tasks → sales).
    from kora.sales import reminders  # noqa: PLC0415

    try:
        with get_sessionmaker()() as session:
            if not bind_active_dossier(session, uuid.UUID(tenant_id)):
                _skip_archived("send_sales_reminder", tenant_id)
                return
            email = reminders.prepare_email(session, uuid.UUID(reminder_id))
    except LookupError:
        # La relance a disparu (dossier supprimé) : aucun envoi, aucun réessai.
        logger.info("relance disparue, envoi abandonné", extra={"relance": reminder_id})
        return
    # HYG-1 étape 2 : l'email est doublé dans l'outbox avant l'enfilage — une
    # file injoignable ici ne perd plus la notification (avant ce lot, un
    # Redis indisponible au tick d'envoi perdait la relance sans trace).
    # Fenêtre résiduelle documentée : un crash entre la création de la relance
    # et ce point reste possible — la relance reste renvoyable depuis
    # l'historique, mécanisme existant.
    _enqueue_with_outbox(_doubler_outbox(email))


@dramatiq.actor(max_retries=_RETRIES, min_backoff=_MIN_BACKOFF_MS, max_backoff=_MAX_BACKOFF_MS)
def send_sales_document_email(tenant_id: str, document_email_id: str) -> None:
    """Envoi d'un document de vente par email avec son PDF en pièce jointe
    (4D-bis). Même discipline que la relance : l'email est composé depuis l'état
    persisté (tenant lié explicitement pour la RLS), le PDF est rendu depuis les
    instantanés figés à l'émission — jamais depuis les fiches vivantes."""
    # Import local obligatoire (même cycle que ci-dessus).
    from kora.sales import document_emails  # noqa: PLC0415

    try:
        with get_sessionmaker()() as session:
            if not bind_active_dossier(session, uuid.UUID(tenant_id)):
                _skip_archived("send_sales_document_email", tenant_id)
                return
            email = document_emails.prepare_email(session, uuid.UUID(document_email_id))
    except LookupError:
        # L'envoi a disparu (dossier supprimé) : aucun envoi, aucun réessai.
        logger.info("envoi disparu, abandon", extra={"envoi": document_email_id})
        return
    except ValueError as exc:
        # État devenu non envoyable entre la mise en file et le traitement
        # (facture annulée…) : abandon sans réessai — renvoyer serait trompeur.
        logger.info("envoi abandonné : %s", exc, extra={"envoi": document_email_id})
        return
    # HYG-1 étape 2 : même discipline que la relance — l'email est doublé dans
    # l'outbox avant l'enfilage, le balayage rattrape une file injoignable.
    _enqueue_with_outbox(_doubler_outbox(email))


def _doubler_outbox(email: OutgoingEmail) -> SerializedEmail:
    """Doublé durable du message (HYG-1) : ligne `pending` committée avant l'enfilage."""
    message = email.to_dict()
    with get_sessionmaker()() as session:
        row = outbox.record_pending(session, message)
        session.commit()
    return cast(SerializedEmail, {**message, "outbox_id": str(row.id)})


# --- Relances automatiques (Phase B, lot 2) ------------------------------------
# Le balayage et l'exécution sont idempotents (unicité quotidienne en base,
# même contrat que la relance 4D) : max_retries=0 — un échec transitoire attend
# le balayage suivant au lieu de multiplier les réessais.


@dramatiq.actor(max_retries=0)
def scan_automatic_reminders() -> None:
    """Balayage périodique : enfile une exécution de politique par dossier. La
    sélection des dossiers passe par `companies` (racine du tenant, hors RLS) ;
    chaque exécution lie explicitement son tenant — les tables de vente sont
    sous RLS forcée et une session sans tenant n'y voit aucune ligne (échec
    fermé). Un dossier sans politique active termine immédiatement."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.models.identity import Company  # noqa: PLC0415

    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id).where(Company.archived_at.is_(None))))
    for company_id in ids:
        run_reminder_policy.send(str(company_id))
    logger.info("balayage des relances automatiques enfilé", extra={"dossiers": len(ids)})


@dramatiq.actor(max_retries=0)
def run_reminder_policy(tenant_id: str, as_of_iso: str | None = None) -> None:
    """Exécute la politique de relance automatique d'un dossier (lot 2) :
    crée les relances dues (règles 4D : facture émise, échue, non soldée ;
    une par facture et par jour) puis enfile l'envoi email de chacune. Un
    échec de file laisse la relance enregistrée (renvoi depuis l'historique)."""
    # Import local obligatoire (même cycle que send_sales_reminder).
    from datetime import date  # noqa: PLC0415

    from kora.models.common import utcnow  # noqa: PLC0415
    from kora.sales import auto_reminders  # noqa: PLC0415

    as_of = date.fromisoformat(as_of_iso) if as_of_iso else utcnow().date()
    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("run_reminder_policy", tenant_id)
            return
        run = auto_reminders.run_policy(session, uuid.UUID(tenant_id), as_of)
    if not run.enabled:
        logger.info("politique de relance inactive", extra={"dossier": tenant_id})
        return
    for reminder_id in run.created:
        try:
            send_sales_reminder.send(tenant_id, str(reminder_id))
            run.emails_queued += 1
        except Exception:
            logger.exception("mise en file de l'email de relance impossible")
    logger.info(
        "politique de relance exécutée",
        extra={
            "dossier": tenant_id,
            "jour": as_of.isoformat(),
            "relances": len(run.created),
            "emails_en_file": run.emails_queued,
            "a_jour": run.a_jour,
            "sans_email": run.sans_email,
            "doublons": run.doublons,
            "messages_ia": run.messages_ia,
        },
    )


@dramatiq.actor(max_retries=0)
def scan_license_expiry(as_of_iso: str | None = None) -> None:
    """Balayage quotidien des échéances de licence (D2-a) : une vérification par dossier
    actif. La sélection passe par `companies` (hors RLS) ; chaque vérification lie son
    tenant, la table des licences étant sous RLS forcée."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.models.identity import Company  # noqa: PLC0415

    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id).where(Company.archived_at.is_(None))))
    for company_id in ids:
        try:
            check_license_expiry.send(str(company_id), as_of_iso)
        except Exception:
            logger.exception("mise en file de la vérification de licence impossible")
    logger.info("balayage des échéances de licence enfilé", extra={"dossiers": len(ids)})


@dramatiq.actor(max_retries=0)
def check_license_expiry(tenant_id: str, as_of_iso: str | None = None) -> None:
    """Enregistre l'alerte d'échéance due (une seule par palier) et enfile ses emails
    via l'outbox, dans la même transaction. Un échec attend le balayage du lendemain."""
    from datetime import date  # noqa: PLC0415

    from kora.models.common import utcnow  # noqa: PLC0415
    from kora.tenancy import license_expiry  # noqa: PLC0415

    today = date.fromisoformat(as_of_iso) if as_of_iso else utcnow().date()
    company_id = uuid.UUID(tenant_id)
    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, company_id):
            _skip_archived("check_license_expiry", tenant_id)
            return
        emails = license_expiry.notify(session, company_id=company_id, today=today)
        rows = [outbox.record_pending(session, email.to_dict()) for email in emails]
        session.commit()
    for email, row in zip(emails, rows, strict=True):
        _enqueue_with_outbox(cast(SerializedEmail, {**email.to_dict(), "outbox_id": str(row.id)}))
    if emails:
        logger.info(
            "alerte d'échéance de licence", extra={"dossier": tenant_id, "emails": len(emails)}
        )


@dramatiq.actor(max_retries=0)
def scan_fiscal_year_renewal(as_of_iso: str | None = None) -> None:
    """Balayage quotidien des fins d'exercice : une vérification par dossier actif
    (sélection hors RLS par `companies`, chaque vérification lie son tenant)."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.models.identity import Company  # noqa: PLC0415

    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id).where(Company.archived_at.is_(None))))
    for company_id in ids:
        try:
            check_fiscal_year_renewal.send(str(company_id), as_of_iso)
        except Exception:
            logger.exception("mise en file du rappel de fin d'exercice impossible")
    logger.info("balayage des fins d'exercice enfilé", extra={"dossiers": len(ids)})


@dramatiq.actor(max_retries=0)
def check_fiscal_year_renewal(tenant_id: str, as_of_iso: str | None = None) -> None:
    """Enregistre le rappel de fin d'exercice dû (une fois par exercice) et enfile ses
    e-mails via l'outbox, dans la même transaction. Un échec attend le lendemain."""
    from datetime import date  # noqa: PLC0415

    from kora.models.common import utcnow  # noqa: PLC0415
    from kora.organization import fiscal_reminders  # noqa: PLC0415

    today = date.fromisoformat(as_of_iso) if as_of_iso else utcnow().date()
    company_id = uuid.UUID(tenant_id)
    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, company_id):
            _skip_archived("check_fiscal_year_renewal", tenant_id)
            return
        emails = fiscal_reminders.notify(session, company_id=company_id, today=today)
        rows = [outbox.record_pending(session, email.to_dict()) for email in emails]
        session.commit()
    for email, row in zip(emails, rows, strict=True):
        _enqueue_with_outbox(cast(SerializedEmail, {**email.to_dict(), "outbox_id": str(row.id)}))
    if emails:
        logger.info("rappel de fin d'exercice", extra={"dossier": tenant_id, "emails": len(emails)})


@dramatiq.actor(max_retries=0)
def scan_import_maintenance() -> None:
    """Enfile la maintenance par dossier, sans accès aux imports hors RLS.

    Dossiers archivés compris : la purge de rétention des fichiers source temporaires
    n'est pas une écriture métier."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.models.identity import Company  # noqa: PLC0415

    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id)))
    for company_id in ids:
        try:
            maintain_imports.send(str(company_id))
        except Exception:
            logger.exception("mise en file de la maintenance des imports impossible")


@dramatiq.actor(max_retries=0)
def maintain_imports(tenant_id: str) -> None:
    """Un lot borné de références expirées et le début du balayage S3."""
    from kora.accounting.import_purge import purge_expired_imports  # noqa: PLC0415

    removed = purge_expired_imports(uuid.UUID(tenant_id))
    logger.info("imports expirés purgés", extra={"dossier": tenant_id, "nombre": removed})
    reconcile_import_objects.send(tenant_id)


@dramatiq.actor(max_retries=0)
def reconcile_import_objects(tenant_id: str, cursor: str | None = None) -> None:
    """Une page S3 par message ; un échec sera repris au prochain balayage."""
    from kora.accounting.import_purge import purge_orphan_page  # noqa: PLC0415

    removed, next_cursor = purge_orphan_page(uuid.UUID(tenant_id), cursor=cursor)
    logger.info("imports orphelins purgés", extra={"dossier": tenant_id, "nombre": removed})
    if next_cursor is not None and next_cursor != cursor:
        reconcile_import_objects.send(tenant_id, next_cursor)


@dramatiq.actor(max_retries=0, time_limit=15 * 60_000)
def read_attachment(tenant_id: str, reading_id: str) -> None:
    """Lecture assistée d'une pièce (7A) par la passerelle IA DSIG. Aucun réessai
    automatique : un échec est enregistré avec son code et l'utilisateur relance.
    Le tenant est lié explicitement (tables sous RLS forcée)."""
    from kora.ai import automation, reading  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            # La lecture reste « en attente » : elle pourra être redemandée après réactivation.
            _skip_archived("read_attachment", tenant_id)
            return
        reading.perform(session, uuid.UUID(reading_id))
        # 7F : proposition d'écriture enchaînée si le dossier l'a voulu.
        automation.after_reading_succeeded(session, uuid.UUID(reading_id))


@dramatiq.actor(max_retries=0, time_limit=15 * 60_000)
def propose_from_attachment(tenant_id: str, proposal_id: str) -> None:
    """Proposition d'écriture par l'IA (7B) à partir du texte reconnu d'une pièce.
    Aucun réessai automatique (coût) : un échec est enregistré avec son code. Les
    natures de dépense de la saisie guidée sont fournies ici, le paquet `kora.ai`
    n'important rien de la comptabilité."""
    from kora.accounting import guided  # noqa: PLC0415  (même cycle d'import que les ventes)
    from kora.ai import drafting, proposals  # noqa: PLC0415

    natures = [
        drafting.NatureOption(n.code, n.label, n.vat_possible)
        for n in guided.natures()
        if n.sense == guided.Sense.CHARGE
    ]
    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("propose_from_attachment", tenant_id)
            return
        proposals.perform(session, uuid.UUID(proposal_id), natures)


@dramatiq.actor(max_retries=0, time_limit=20 * 60_000)
def categorize_statement(tenant_id: str, categorization_id: str) -> None:
    """Catégorisation en lot d'un relevé par l'IA (7C). Aucun réessai automatique
    (coût) : un échec est enregistré avec son code et la personne relance."""
    from kora.ai import statement_categories  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("categorize_statement", tenant_id)
            return
        statement_categories.perform(session, uuid.UUID(categorization_id))


@dramatiq.actor(max_retries=0, time_limit=5 * 60_000)
def answer_question(tenant_id: str, question_id: str) -> None:
    """Question en langage naturel (7D) : plan par l'IA, chiffres calculés par Kora.
    Aucun réessai automatique (coût) : un échec est enregistré, la personne repose
    la question."""
    from kora.accounting import ai_questions  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("answer_question", tenant_id)
            return
        ai_questions.perform(session, uuid.UUID(question_id))


@dramatiq.actor(max_retries=0, time_limit=5 * 60_000)
def draft_guided_entry(tenant_id: str, draft_id: str) -> None:
    """Saisie en langage naturel (7G) : paramètres de la saisie guidée proposés par
    l'IA, contrôlés par Kora ; aucune écriture créée. Aucun réessai automatique (coût) :
    un échec est enregistré, la personne renvoie sa phrase."""
    from kora.accounting import ai_guided  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("draft_guided_entry", tenant_id)
            return
        ai_guided.perform(session, uuid.UUID(draft_id))


@dramatiq.actor(max_retries=0, time_limit=5 * 60_000)
def draft_partner(tenant_id: str, draft_id: str) -> None:
    """Fiche tiers depuis un texte collé (7I) : coordonnées recopiées par l'IA,
    contrôlées par Kora ; aucune fiche créée. Aucun réessai automatique (coût) : un échec
    est enregistré, la personne renvoie son texte."""
    from kora.partners import ai_drafts  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("draft_partner", tenant_id)
            return
        ai_drafts.perform(session, uuid.UUID(draft_id))


@dramatiq.actor(max_retries=0, time_limit=5 * 60_000)
def answer_doc_question(tenant_id: str, question_id: str) -> None:
    """Question sur les pièces (A09) : recherche plein texte par Kora, réponse citée par
    l'IA, contrôlée par Kora ; rien n'est modifié. Aucun réessai automatique (coût)."""
    from kora.attachments import ai_questions  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("answer_doc_question", tenant_id)
            return
        ai_questions.perform(session, uuid.UUID(question_id))


@dramatiq.actor(max_retries=0, time_limit=5 * 60_000)
def draft_sales_document(tenant_id: str, draft_id: str) -> None:
    """Facture ou devis depuis une phrase (7H) : brouillon de vente proposé par l'IA,
    contrôlé par Kora ; aucun document créé ici. Aucun réessai automatique (coût) :
    un échec est enregistré, la personne renvoie sa phrase."""
    from kora.sales import ai_drafts  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("draft_sales_document", tenant_id)
            return
        ai_drafts.perform(session, uuid.UUID(draft_id))


@dramatiq.actor(max_retries=0, time_limit=20 * 60_000)
def run_import_job(tenant_id: str, job_id: str) -> None:
    """Précontrôle, confirmation ou validation en masse d'un import (lot L2).

    Aucun réessai automatique : la tâche consigne son résultat ou son motif d'échec,
    l'utilisateur relance. Limite de durée = `import_jobs.JOB_TIME_LIMIT_MS` ; une tâche
    interrompue est déclarée perdue à la demande suivante (`STALE_AFTER`)."""
    from kora.accounting import import_jobs  # noqa: PLC0415  (même cycle d'import que les ventes)

    import_jobs.run_job(uuid.UUID(tenant_id), uuid.UUID(job_id))


@dramatiq.actor(max_retries=0, time_limit=15 * 60_000)
def run_export_job(tenant_id: str, job_id: str) -> None:
    """Export comptable préparé en tâche de fond (L16a). Aucun réessai automatique :
    la tâche consigne son fichier ou son motif d'échec, la personne relance. Limite de
    durée = `exports.jobs.JOB_TIME_LIMIT_MS`."""
    from kora.exports import jobs  # noqa: PLC0415  (même cycle d'import que les imports)

    jobs.run_job(uuid.UUID(tenant_id), uuid.UUID(job_id))


@dramatiq.actor(max_retries=0)
def scan_export_purge() -> None:
    """Enfile la purge des exports expirés par dossier (archivés compris : supprimer
    un fichier temporaire n'est pas une écriture métier)."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.models.identity import Company  # noqa: PLC0415

    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id)))
    for company_id in ids:
        try:
            purge_exports.send(str(company_id))
        except Exception:
            logger.exception("mise en file de la purge des exports impossible")


@dramatiq.actor(max_retries=0)
def purge_exports(tenant_id: str) -> None:
    """Un lot borné de fichiers d'export expirés ; la suite au prochain balayage."""
    from kora.exports import jobs  # noqa: PLC0415

    removed = jobs.purge_expired(uuid.UUID(tenant_id))
    logger.info("exports expirés purgés", extra={"dossier": tenant_id, "nombre": removed})


@dramatiq.actor(max_retries=0, time_limit=5 * 60_000)
def comment_review(tenant_id: str, commentary_id: str) -> None:
    """Revue commentée (7E) : l'IA commente les constats figés de la revue automatique.
    Aucun réessai automatique (coût) : un échec est enregistré, la personne redemande."""
    from kora.accounting import ai_review  # noqa: PLC0415  (même cycle d'import)

    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("comment_review", tenant_id)
            return
        ai_review.perform(session, uuid.UUID(commentary_id))


@dramatiq.actor(max_retries=0)
def scan_ai_automations() -> None:
    """Balayage périodique des automatismes IA planifiés (7F2) : une exécution par
    dossier actif. Chaque exécution lie son tenant ; un dossier sans automatisme voulu
    termine immédiatement, et chaque automatisme tourne au plus une fois par jour."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.models.identity import Company  # noqa: PLC0415

    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id).where(Company.archived_at.is_(None))))
    for company_id in ids:
        run_ai_automations.send(str(company_id))


@dramatiq.actor(max_retries=0, time_limit=10 * 60_000)
def run_ai_automations(tenant_id: str) -> None:
    """Revue commentée du lundi et messages de relance rédigés par l'IA, si le dossier
    les a voulus. Aucun réessai automatique (coût)."""
    from kora.accounting import ai_review  # noqa: PLC0415  (même cycle d'import)
    from kora.ai.agents import collections, data_quality, finance_report  # noqa: PLC0415
    from kora.models.common import utcnow  # noqa: PLC0415
    from kora.sales import ai_reminders  # noqa: PLC0415

    today = utcnow().date()
    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("run_ai_automations", tenant_id)
            return
        ai_review.weekly(session, uuid.UUID(tenant_id), today)
        ai_reminders.prepare(session, uuid.UUID(tenant_id), today)
        if get_settings().ai_agents_enabled:
            # A06 : liste du jour des relances à faire (sans modèle, une par jour).
            collections.submit_daily(session, uuid.UUID(tenant_id), today)
            # A07 : rapport DAF du lundi (sans modèle, un par semaine).
            finance_report.submit_weekly(session, uuid.UUID(tenant_id), today)
            # A08 : contrôle qualité du lundi (sans modèle, un par semaine).
            data_quality.submit_weekly(session, uuid.UUID(tenant_id), today)


@dramatiq.actor(max_retries=0)
def scan_agent_runs() -> None:
    """Balayage de l'orchestrateur des agents (A03) : par dossier actif, enfile les
    exécutions dues (en file, ou en cours avec un bail expiré). Sans effet tant que
    KORA_AI_AGENTS_ENABLED n'est pas vrai. Un message perdu est retrouvé au tick
    suivant ; un message doublé est sans effet (prise exclusive en base)."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.ai.agents import executor, runs  # noqa: PLC0415
    from kora.models.common import utcnow  # noqa: PLC0415
    from kora.models.identity import Company  # noqa: PLC0415

    if not get_settings().ai_agents_enabled:
        return
    now = utcnow()
    if not executor.in_window(now):
        return  # hors de la plage horaire : rien n'est enfilé
    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id).where(Company.archived_at.is_(None))))
        due: list[tuple[uuid.UUID, uuid.UUID]] = []
        for company_id in ids:
            bind_tenant(session, company_id)
            due.extend((company_id, run_id) for run_id in runs.due(session, company_id, now))
            session.rollback()
    for company_id, run_id in due:
        run_agent.send(str(company_id), str(run_id))


@dramatiq.actor(max_retries=0, time_limit=15 * 60_000)
def run_agent(tenant_id: str, run_id: str) -> None:
    """Une tentative d'exécution d'agent (A03). Les réessais sont gérés en base par
    l'orchestrateur (délai, plafond, échéance), jamais par Dramatiq."""
    from kora.ai.agents import executor  # noqa: PLC0415

    if not get_settings().ai_agents_enabled:
        return
    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, uuid.UUID(tenant_id)):
            _skip_archived("run_agent", tenant_id)
            return
        executor.execute(session, uuid.UUID(tenant_id), uuid.UUID(run_id), executor.worker_id())


@dramatiq.actor(max_retries=0)
def scan_integrity_checks() -> None:
    """Contrôle d'intégrité planifié (P2-08b) : le lundi, une exécution par dossier actif.
    Désactivé tant que KORA_INTEGRITY_SCHEDULE_ENABLED n'est pas vrai."""
    from sqlalchemy import select  # noqa: PLC0415

    from kora.accounting import integrity  # noqa: PLC0415
    from kora.models.common import utcnow  # noqa: PLC0415
    from kora.models.identity import Company  # noqa: PLC0415

    if not get_settings().integrity_schedule_enabled:
        return
    if utcnow().date().weekday() != integrity.SCHEDULED_WEEKDAY:
        return
    with get_sessionmaker()() as session:
        ids = list(session.scalars(select(Company.id).where(Company.archived_at.is_(None))))
    for company_id in ids:
        try:
            run_integrity_checks.send(str(company_id))
        except Exception:
            logger.exception("mise en file du contrôle d'intégrité impossible")


@dramatiq.actor(max_retries=0, time_limit=10 * 60_000)
def run_integrity_checks(tenant_id: str) -> None:
    """Un passage planifié par exercice ouvert du dossier, au plus un par jour (unicité
    en base). Lecture sous instantané, puis enregistrement du résultat."""
    from kora.accounting import integrity  # noqa: PLC0415
    from kora.db.snapshot import lecture_instantanee  # noqa: PLC0415
    from kora.models.common import utcnow  # noqa: PLC0415

    company_id = uuid.UUID(tenant_id)
    today = utcnow().date()
    with get_sessionmaker()() as session:
        if not bind_active_dossier(session, company_id):
            _skip_archived("run_integrity_checks", tenant_id)
            return
        recorded = 0
        for fiscal_year in integrity.scheduled_years(session, company_id, today):
            with lecture_instantanee(company_id) as snap:
                results = integrity.check_integrity(snap, company_id, fiscal_year)
            run = integrity.record_run(
                session, company_id, fiscal_year, results, run_date=today, requested_by=None
            )
            recorded += run is not None
        session.commit()
    logger.info("contrôle d'intégrité planifié", extra={"dossier": tenant_id, "passages": recorded})


@dramatiq.actor(max_retries=0, time_limit=60_000)
def probe_ai_engine() -> None:
    """Supervision du moteur IA (A12) : une sonde `/readyz`, historique, alerte des
    administrateurs plateforme à chaque bascule (tombé / rétabli). Sans passerelle
    configurée ou KORA_AI_MONITOR_ENABLED=false, ne fait rien."""
    from kora.ai import monitor  # noqa: PLC0415
    from kora.models.common import utcnow  # noqa: PLC0415

    if not get_settings().ai_monitor_active:
        return
    with get_sessionmaker()() as session:
        queued = monitor.run(session, utcnow())
        session.commit()
    for message in queued:
        _enqueue_with_outbox(message)
    if queued:
        logger.info("bascule du moteur IA notifiée", extra={"emails": len(queued)})
