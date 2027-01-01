"""Gabarits des emails transactionnels, en français et en anglais.

Les valeurs insérées dans la version HTML sont échappées : un nom de dossier ou de
personne ne peut pas injecter de balisage.
"""

from dataclasses import dataclass
from html import escape

from kora.email.sender import OutgoingEmail

Locale = str


@dataclass(frozen=True)
class _Template:
    subject: str
    intro: str
    action: str | None
    outro: str


_TEMPLATES: dict[str, dict[Locale, _Template]] = {
    # D2-a : alerte d'expiration de licence. Aucun prix ni montant ; la situation
    # (essai ou abonnement, date de fin, jours restants) est rédigée par le service.
    "license_expiry_owner": {
        "fr": _Template(
            subject="Kora Finance — licence du dossier {company}",
            intro="Bonjour,\n\n{situation}\n\nDossier : {company}",
            action="Ouvrir Kora Finance",
            outro=(
                "Pour poursuivre sans interruption, contactez DSIG Consulting, qui gère votre "
                "licence. Vos données restent accessibles : rien n'est supprimé à l'échéance."
            ),
        ),
        "en": _Template(
            subject="Kora Finance — licence for {company}",
            intro="Hello,\n\n{situation}\n\nCompany: {company}",
            action="Open Kora Finance",
            outro=(
                "To continue without interruption, contact DSIG Consulting, who manages your "
                "licence. Your data stays available: nothing is deleted when it ends."
            ),
        ),
    },
    "fiscal_year_renewal": {
        "fr": _Template(
            subject="Kora Finance — exercice à créer pour {company}",
            intro="Bonjour,\n\n{situation}\n\nDossier : {company}",
            action="Créer l'exercice suivant",
            outro=(
                "Créer l'exercice suivant ne clôture pas l'exercice en cours : vous pourrez "
                "encore y enregistrer les opérations de fin d'année avant la clôture."
            ),
        ),
        "en": _Template(
            subject="Kora Finance — financial year to create for {company}",
            intro="Hello,\n\n{situation}\n\nCompany: {company}",
            action="Create the next financial year",
            outro=(
                "Creating the next year does not close the current one: you can still record "
                "year-end operations in it before closing."
            ),
        ),
    },
    "license_expiry_internal": {
        "fr": _Template(
            subject="Échéance de licence — {company}",
            intro=(
                "{situation}\n\nDossier : {company} ({company_id})\nOffre : {offer}\n"
                "Dirigeants prévenus : {recipients}"
            ),
            action="Ouvrir les licences",
            outro="Message automatique du balayage quotidien des licences (D2).",
        ),
    },
    # L15b : accusé de réception volontairement sans aucune donnée saisie par le
    # demandeur (ni nom, ni besoin) — le formulaire public ne peut pas servir à faire
    # envoyer par Kora un texte choisi par un tiers à une adresse quelconque.
    "demo_acknowledgement": {
        "fr": _Template(
            subject="Votre demande de démonstration Kora Finance",
            intro=(
                "Bonjour,\n\nNous avons bien reçu une demande de démonstration de Kora "
                "Finance associée à cette adresse. L'équipe DSIG Consulting vous recontactera."
            ),
            action=None,
            outro=(
                "Si vous n'êtes pas à l'origine de cette demande, ignorez cet email : aucune "
                "autre action ne sera entreprise."
            ),
        ),
        "en": _Template(
            subject="Your Kora Finance demo request",
            intro=(
                "Hello,\n\nWe have received a Kora Finance demo request associated with this "
                "address. The DSIG Consulting team will get back to you."
            ),
            action=None,
            outro=(
                "If you did not make this request, ignore this email: no further action "
                "will be taken."
            ),
        ),
    },
    # Notification interne : contient les coordonnées saisies (échappées en HTML).
    "demo_request_internal": {
        "fr": _Template(
            subject="Nouvelle demande de démonstration — {company}",
            intro=(
                "Nouvelle demande de démonstration.\n\nNom : {full_name}\nEntreprise : "
                "{company}\nFonction : {job_title}\nEmail : {email}\nTéléphone : {phone}\n"
                "Secteur : {sector}\nTaille : {company_size}\nLangue : {locale}\n\n"
                "Besoin :\n{need}"
            ),
            action="Ouvrir le suivi des prospects",
            outro="Données personnelles : à traiter selon la politique de confidentialité.",
        ),
    },
    # Supervision du moteur IA (A12) : administrateurs plateforme seulement, sans URL de
    # passerelle ni détail technique (état générique et heure UTC).
    "ai_engine_down": {
        "fr": _Template(
            subject="Kora : moteur IA indisponible",
            intro=(
                "Bonjour {name},\n\nLe moteur IA ne répond plus depuis {at} "
                "({threshold} sondes consécutives en échec, dernier état : {status}). "
                "Les propositions de l'assistant IA et les agents sont en attente ; "
                "aucune donnée n'est perdue."
            ),
            action="Voir la disponibilité du moteur IA",
            outro="Un second message vous sera envoyé au retour du moteur.",
        ),
        "en": _Template(
            subject="Kora: AI engine unavailable",
            intro=(
                "Hello {name},\n\nThe AI engine has not been responding since {at} "
                "({threshold} consecutive failed probes, last state: {status}). "
                "AI assistant proposals and agents are on hold; no data is lost."
            ),
            action="View AI engine availability",
            outro="You will receive another message when the engine is back.",
        ),
    },
    "ai_engine_up": {
        "fr": _Template(
            subject="Kora : moteur IA rétabli",
            intro=(
                "Bonjour {name},\n\nLe moteur IA répond de nouveau depuis {at}. "
                "Les demandes en attente peuvent être relancées."
            ),
            action="Voir la disponibilité du moteur IA",
            outro="Aucune action n'est nécessaire.",
        ),
        "en": _Template(
            subject="Kora: AI engine back",
            intro=(
                "Hello {name},\n\nThe AI engine has been responding again since {at}. "
                "Pending requests can be retried."
            ),
            action="View AI engine availability",
            outro="No action is needed.",
        ),
    },
    "password_reset": {
        "fr": _Template(
            subject="Réinitialisation de votre mot de passe Kora Finance",
            intro=(
                "Bonjour {name},\n\nUne demande de réinitialisation du mot de passe de votre "
                "compte Kora Finance a été reçue. Ce lien est valable {ttl} minutes et ne "
                "peut servir qu'une fois."
            ),
            action="Choisir un nouveau mot de passe",
            outro=(
                "Si vous n'êtes pas à l'origine de cette demande, ignorez cet email : votre "
                "mot de passe actuel reste valable."
            ),
        ),
        "en": _Template(
            subject="Reset your Kora Finance password",
            intro=(
                "Hello {name},\n\nWe received a request to reset the password of your Kora "
                "Finance account. This link is valid for {ttl} minutes and can be used once."
            ),
            action="Choose a new password",
            outro=(
                "If you did not make this request, ignore this email: your current password "
                "remains valid."
            ),
        ),
    },
    "password_changed": {
        "fr": _Template(
            subject="Votre mot de passe Kora Finance a été modifié",
            intro=(
                "Bonjour {name},\n\nLe mot de passe de votre compte Kora Finance vient d'être "
                "modifié. Toutes vos autres sessions ont été fermées."
            ),
            action=None,
            outro=(
                "Si vous n'êtes pas à l'origine de ce changement, utilisez immédiatement "
                "« Mot de passe oublié » sur la page de connexion et prévenez le support."
            ),
        ),
        "en": _Template(
            subject="Your Kora Finance password was changed",
            intro=(
                "Hello {name},\n\nThe password of your Kora Finance account has just been "
                "changed. All your other sessions have been signed out."
            ),
            action=None,
            outro=(
                "If you did not make this change, immediately use “Forgot password” on the "
                "sign-in page and contact support."
            ),
        ),
    },
    "email_verification": {
        "fr": _Template(
            subject="Confirmez votre adresse email Kora Finance",
            intro=(
                "Bonjour {name},\n\nConfirmez que cette adresse vous appartient pour "
                "sécuriser votre compte Kora Finance. Ce lien est valable {ttl} heures."
            ),
            action="Confirmer mon adresse",
            outro="Si vous n'avez pas créé de compte Kora Finance, ignorez cet email.",
        ),
        "en": _Template(
            subject="Confirm your Kora Finance email address",
            intro=(
                "Hello {name},\n\nConfirm that this address belongs to you to secure your "
                "Kora Finance account. This link is valid for {ttl} hours."
            ),
            action="Confirm my address",
            outro="If you did not create a Kora Finance account, ignore this email.",
        ),
    },
    "invitation": {
        "fr": _Template(
            subject="{inviter} vous invite sur le dossier {company} — Kora Finance",
            intro=(
                "Bonjour,\n\n{inviter} vous invite à rejoindre le dossier « {company} » sur "
                "Kora Finance, avec le rôle {role}. Cette invitation est valable {ttl} jours."
            ),
            action="Accepter l'invitation",
            outro="Si vous ne connaissez pas cette personne, ignorez cet email.",
        ),
        "en": _Template(
            subject="{inviter} invited you to {company} — Kora Finance",
            intro=(
                "Hello,\n\n{inviter} invited you to join “{company}” on Kora Finance, with "
                "the role {role}. This invitation is valid for {ttl} days."
            ),
            action="Accept the invitation",
            outro="If you do not know this person, ignore this email.",
        ),
    },
    # Relance de facture échue (4D) : email adressé AU CLIENT du dossier, pas à
    # un utilisateur Kora. Langue commerciale des clients visés : le français —
    # un gabarit par locale du tier est une évolution future.
    "invoice_reminder": {
        "fr": _Template(
            subject="Relance n°{level} — facture {number} échue ({company})",
            intro=(
                "Bonjour {partner_name},\n\nSauf erreur de notre part, la facture {number}, "
                "émise par « {company} », était payable le {due_on} et reste échue depuis "
                "{days} jour(s). Le solde restant à régler s'élève à {amount} {currency}."
                "{note_extra}\n\nNous vous remercions de procéder au règlement de cette "
                "facture dans les meilleurs délais."
            ),
            action=None,
            outro=(
                "Si un règlement a déjà été effectué ou si vous constatez une erreur, merci "
                "de nous en informer. Ce rappel vous a été adressé par « {company} » via "
                "Kora Finance."
            ),
        ),
        "en": _Template(
            subject="Reminder no. {level} — overdue invoice {number} ({company})",
            intro=(
                "Hello {partner_name},\n\nUnless we are mistaken, invoice {number}, issued by "
                "“{company}”, was due on {due_on} and has now been overdue for {days} "
                "day(s). The remaining balance to settle is {amount} {currency}."
                "{note_extra}\n\nWe kindly ask you to settle this invoice at your earliest "
                "convenience."
            ),
            action=None,
            outro=(
                "If a payment has already been made or if you believe this to be an error, "
                "please let us know. This reminder was sent to you by “{company}” via "
                "Kora Finance."
            ),
        ),
    },
    # Envoi d'un document de vente avec son PDF (4D-bis) : email adressé AU
    # CLIENT du dossier, comme la relance. Langue commerciale des clients visés :
    # le français — un gabarit par locale du tier est une évolution future.
    "sales_document": {
        "fr": _Template(
            subject="Votre {kind} {number} — {company}",
            intro=(
                "Bonjour {partner_name},\n\nVeuillez trouver en pièce jointe votre "
                "{kind} {number}, émis le {issued_on} par « {company} », d'un montant "
                "de {amount} {currency}.{note_extra}\n\nCe document fait foi : les "
                "mentions légales y sont figées et le PDF joint est celui conservé "
                "dans notre comptabilité."
            ),
            action=None,
            outro=(
                "Pour toute question sur ce document, contactez « {company} ». Cet "
                "email vous a été adressé via Kora Finance."
            ),
        ),
        "en": _Template(
            subject="Your {kind} {number} — {company}",
            intro=(
                "Hello {partner_name},\n\nPlease find attached your {kind} {number}, "
                "issued on {issued_on} by “{company}”, for the amount of {amount} "
                "{currency}.{note_extra}\n\nThis document is authoritative: its legal "
                "mentions are frozen and the attached PDF is the one kept in our "
                "accounting."
            ),
            action=None,
            outro=(
                "For any question about this document, please contact “{company}”. "
                "This email was sent to you via Kora Finance."
            ),
        ),
    },
}

ROLE_LABELS: dict[Locale, dict[str, str]] = {
    "fr": {
        "PME_DIRIGEANT": "Dirigeant",
        "PME_COMPTABLE": "Comptable",
        "PME_LECTEUR": "Lecture seule",
        "PME_COMMERCIAL": "Commercial",
        "PME_ACHETEUR": "Acheteur",
        "PME_APPROBATEUR": "Approbateur des achats",
        "PME_CAISSIER": "Caissier / trésorerie",
        "PME_RH": "Gestionnaire paie (RH)",
    },
    "en": {
        "PME_DIRIGEANT": "Director",
        "PME_COMPTABLE": "Accountant",
        "PME_LECTEUR": "Read only",
        "PME_COMMERCIAL": "Sales",
        "PME_ACHETEUR": "Buyer",
        "PME_APPROBATEUR": "Purchase approver",
        "PME_CAISSIER": "Cashier / treasury",
        "PME_RH": "Payroll manager (HR)",
    },
}

_LINK_FALLBACK = {
    "fr": "Si le bouton ne fonctionne pas, copiez ce lien dans votre navigateur :",
    "en": "If the button does not work, copy this link into your browser:",
}


def _paragraphs_html(text: str) -> str:
    return "".join(
        f'<p style="margin:0 0 16px">{escape(p).replace(chr(10), "<br>")}</p>'
        for p in text.split("\n\n")
    )


def render(
    template_name: str, locale: Locale, /, *, to: str, url: str | None = None, **values: str | int
) -> OutgoingEmail:
    template = _TEMPLATES[template_name].get(locale) or _TEMPLATES[template_name]["fr"]
    lang = locale if locale in _LINK_FALLBACK else "fr"
    # Un en-tête ne doit contenir aucun saut de ligne (injection d'en-têtes).
    subject = " ".join(template.subject.format(**values).split())
    intro = template.intro.format(**values)
    outro = template.outro.format(**values)

    text_parts = [intro]
    html_parts = [_paragraphs_html(intro)]
    if template.action is not None:
        if url is None:
            raise ValueError(f"Le gabarit {template_name} exige un lien.")
        text_parts.append(f"{template.action} :\n{url}")
        html_parts.append(
            f'<p style="margin:24px 0"><a href="{escape(url)}" style="background:#0f766e;'
            "color:#ffffff;padding:12px 20px;border-radius:6px;text-decoration:none;"
            f'display:inline-block">{escape(template.action)}</a></p>'
            f'<p style="margin:0 0 16px;font-size:13px;color:#555">{_LINK_FALLBACK[lang]}<br>'
            f'<span style="word-break:break-all">{escape(url)}</span></p>'
        )
    text_parts.append(outro)
    html_parts.append(_paragraphs_html(outro))
    text_parts.append("— Kora Finance")

    html = (
        f'<!doctype html><html lang="{lang}"><body style="margin:0;padding:24px;'
        "background:#f4f4f5;font-family:Arial,Helvetica,sans-serif;font-size:15px;"
        'line-height:1.5;color:#18181b"><div style="max-width:560px;margin:0 auto;'
        'background:#ffffff;border-radius:8px;padding:32px">'
        '<p style="margin:0 0 24px;font-weight:bold;font-size:18px">Kora Finance</p>'
        + "".join(html_parts)
        + "</div></body></html>"
    )
    return OutgoingEmail(to=to, subject=subject, text="\n\n".join(text_parts), html=html)
