"""Configuration de l'application, lue exclusivement depuis l'environnement.

Aucune valeur secrète n'a de défaut : si une variable manque, le démarrage échoue.
"""

import os
from enum import StrEnum
from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KORA_", extra="ignore")

    env: Environment = Environment.LOCAL
    log_level: str = "INFO"

    # Rôle applicatif (NOBYPASSRLS, DML uniquement) : utilisé par l'API et le worker.
    database_url: PostgresDsn
    redis_url: RedisDsn

    # Plafonds de session (N-B6) : toute requête SQL du runtime est bornée et toute
    # attente de verrou est plafonnée — une lecture longue (export, rapport) ne peut
    # pas retenir des verrous indéfiniment. Les migrations (rôle propriétaire, DDL)
    # ne sont pas concernées. 0 désactive le plafond (à éviter en production).
    statement_timeout_ms: int = Field(default=60_000, ge=0)
    lock_timeout_ms: int = Field(default=5_000, ge=0)

    cors_origins: list[str] = Field(default_factory=list)

    # --- Authentification
    # Clé HMAC des JWT : au moins 256 bits d'entropie (64 caractères hexadécimaux).
    jwt_secret: SecretStr = Field(min_length=64)
    jwt_issuer: str = "kora-finance"
    jwt_audience: str = "kora-finance-api"
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    refresh_token_ttl_days: int = Field(default=30, ge=1, le=90)
    # Délai pendant lequel un refresh token déjà consommé est encore accepté : des
    # requêtes parallèles d'un même navigateur (préchargements, onglets) présentent le
    # même jeton. Au-delà, la réutilisation est traitée comme un vol (famille révoquée).
    refresh_reuse_grace_seconds: int = Field(default=20, ge=0, le=60)
    mfa_challenge_ttl_seconds: int = Field(default=300, ge=60, le=900)
    # Verrouillage du compte après N échecs consécutifs.
    login_max_failures: int = Field(default=5, ge=3, le=20)
    login_lockout_seconds: int = Field(default=900, ge=60)
    # Limitation de débit des routes d'authentification, par adresse IP.
    auth_rate_limit_per_minute: int = Field(default=20, ge=1)
    # Administration plateforme (licences, modules) réservée aux comptes ayant activé
    # la double authentification. Désactivée par défaut pour ne verrouiller aucun
    # administrateur existant : vérifier leur 2FA, puis activer en production.
    platform_admin_require_mfa: bool = False
    # Seuil (ms) au-delà duquel une requête HTTP est journalisée comme lente
    # (diagnostic de performance, gabarit de route uniquement).
    slow_request_ms: int = Field(default=1000, ge=0)
    # Pool PostgreSQL par processus. Mesuré sous charge (docs/TESTS_CHARGE.md) :
    # 5 + 10 connexions saturaient sous rafale (attentes de plusieurs secondes),
    # FastAPI servant jusqu'à 40 requêtes simultanées. Budget : API + worker +
    # planificateur doivent rester sous max_connections (100 par défaut).
    db_pool_size: int = Field(default=10, ge=1, le=50)
    db_max_overflow: int = Field(default=20, ge=0, le=50)
    # Nombre de proxys de confiance devant l'API (pour lire l'IP client réelle).
    trusted_proxy_count: int = Field(default=0, ge=0, le=5)

    # Clé de chiffrement des données sensibles au repos (secrets TOTP…) : clé Fernet
    # (32 octets en base64 url-safe). Plusieurs clés séparées par des virgules :
    # la première chiffre, toutes déchiffrent (rotation).
    encryption_keys: SecretStr

    # --- Emails transactionnels (SMTP générique : tout fournisseur compatible)
    # « memory » : boîte d'envoi en mémoire, réservée aux tests automatisés.
    # « disabled » : aucun envoi (fournisseur pas encore choisi) ; chaque email non envoyé
    # est journalisé et l'interface signale que l'envoi d'emails est inactif.
    email_backend: Literal["smtp", "memory", "disabled"] = "smtp"
    email_from: str = "Kora Finance <no-reply@kora.local>"
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=587, ge=1, le=65535)
    # starttls (port 587) ou tls implicite (port 465) ; « none » interdit en production.
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_timeout_seconds: int = Field(default=15, ge=1, le=120)
    # Destinataire des alertes d'exploitation (KF-12 : échec de sauvegarde, sonde
    # externe) — distinct des emails transactionnels des utilisateurs. Utilisé par
    # `python -m kora.scripts.notify` ; sans lui, les alertes restent journalisées.
    alert_email: str | None = None
    # L15b : destinataire des demandes de démonstration (équipe commerciale DSIG).
    # Sans lui, les demandes sont enregistrées et consultables dans l'administration,
    # sans notification.
    sales_email: str | None = None
    # C02-A : émetteur des factures d'abonnement Kora (DSIG). Identifiants légaux
    # (RCCM, NIF) à renseigner par DSIG : rien n'est inventé, le PDF le signale.
    billing_issuer_name: str = "DSIG Consulting — Kora Finance"
    billing_issuer_identifiers: str | None = None
    # C01-B : contrôle des quotas commerciaux de collaborateurs. « observe » (défaut)
    # n'empêche rien et trace les dépassements ; « enforce » refuse, sur décision DSIG.
    commercial_quota_mode: Literal["off", "observe", "enforce"] = "observe"
    # URL publique du frontend, pour les liens des emails (sans barre finale).
    web_public_url: str = "http://localhost:3100"

    # Durées de validité des liens envoyés par email.
    password_reset_ttl_minutes: int = Field(default=60, ge=10, le=24 * 60)
    email_verification_ttl_hours: int = Field(default=48, ge=1, le=24 * 14)
    invitation_ttl_days: int = Field(default=7, ge=1, le=30)
    # Anti-abus : emails de réinitialisation et de vérification par compte et par heure,
    # invitations par dossier sur 24 heures, exports (PDF/Excel) par utilisateur et par
    # dossier par heure (KF-13 : chaque export est synchrone et coûteux).
    account_emails_per_hour: int = Field(default=3, ge=1)
    invitations_per_company_per_day: int = Field(default=20, ge=1)
    exports_per_user_per_hour: int = Field(default=30, ge=1)
    exports_per_company_per_hour: int = Field(default=120, ge=1)
    # L15b : demandes de démonstration par IP et par minute (formulaire public), et
    # accusés de réception par adresse sur 24 h (pas d'usage de Kora pour inonder
    # une boîte : au-delà, la demande est enregistrée sans nouvel accusé).
    demo_requests_per_minute: int = Field(default=5, ge=1)
    demo_acknowledgements_per_email_per_day: int = Field(default=2, ge=1)

    # --- Relances automatiques (Phase B, lot 2) : le planificateur
    # (`python -m kora.worker.scheduler`) enfile un balayage toutes les N
    # secondes. Le balayage et l'exécution sont idempotents (unicité quotidienne
    # en base) : un tick doublé ou manqué est sans effet.
    reminder_scan_interval_seconds: int = Field(default=3600, ge=60)

    # --- Contrôle d'intégrité planifié (P2-08b) : chaque lundi, un passage par exercice
    # ouvert de chaque dossier actif, conservé dans l'historique (lecture seule des
    # écritures, aucune correction). Désactivé par défaut.
    integrity_schedule_enabled: bool = False

    # --- Stockage des pièces justificatives (S3 compatible : Garage en local, fournisseur
    # S3 en production). Les objets sont chiffrés par l'application avant l'envoi.
    s3_endpoint_url: str
    s3_region: str = "garage"
    s3_bucket: str
    s3_access_key_id: str
    s3_secret_access_key: SecretStr
    s3_timeout_seconds: int = Field(default=20, ge=1, le=300)
    # Taille maximale d'une pièce (les photos sont réduites dans le navigateur avant envoi).
    attachment_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    attachments_per_entry: int = Field(default=20, ge=1, le=100)
    # Relevés bancaires importés (3B) : un relevé texte (OFX/CSV) est bien plus léger
    # qu'une photo ; 5 Mo couvre largement un relevé annuel. Le plafond de lignes
    # protège la transaction d'import (insertion en masse) et la page de consultation.
    statement_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=20 * 1024 * 1024)
    statement_max_lines: int = Field(default=5000, ge=10, le=50000)

    # --- Assistant IA, lot 7A : lecture assistée des pièces par la passerelle IA DSIG
    # (inférence locale, aucun fournisseur externe). Désactivée par défaut : aucun appel
    # réseau tant que KORA_AI_READING_ENABLED n'est pas vrai. La lecture ne produit
    # qu'une SUGGESTION ; aucune écriture n'est créée ni modifiée sans action humaine.
    ai_reading_enabled: bool = False
    ai_gateway_url: str = ""
    ai_gateway_key: SecretStr | None = None
    ai_gateway_timeout_seconds: int = Field(default=120, ge=5, le=600)
    # Autorité interne (PEM) du lien privé chiffré vers la passerelle, à la place des
    # autorités du système (`ai/tls.py`). Vide = autorités du système.
    ai_gateway_ca_file: str = ""
    # Texte reconnu conservé au plus (caractères) : une pièce n'est pas un livre.
    ai_reading_max_chars: int = Field(default=20_000, ge=1000, le=200_000)

    # --- Assistant IA, lot 7B : IA générative (API Claude d'Anthropic). Désactivée par
    # défaut : aucun appel tant que KORA_AI_CLAUDE_ENABLED n'est pas vrai ET que le
    # module « ai » n'est pas activé pour le dossier. Seul le texte déjà reconnu d'une
    # pièce est envoyé (jamais l'image) ; Anthropic agit en sous-traitant. Le résultat
    # n'est qu'une PROPOSITION : aucune écriture n'est créée ni modifiée sans clic humain.
    ai_claude_enabled: bool = False
    anthropic_api_key: SecretStr | None = None
    ai_claude_model: str = "claude-opus-5-5"
    ai_claude_effort: Literal["low", "medium", "high"] = "medium"
    ai_claude_timeout_seconds: int = Field(default=120, ge=10, le=600)
    # Plafonds de coût (compteurs Redis, refus 429 au-delà ; panne Redis = refus) :
    # appels par dossier et par jour, par utilisateur et par heure.
    ai_claude_requests_per_company_day: int = Field(default=100, ge=1, le=10_000)
    ai_claude_requests_per_user_hour: int = Field(default=30, ge=1, le=1_000)

    # --- Assistant IA, A02 : moteur des sorties structurées (lots 7B à 7F).
    # « claude » : comportement historique, soumis à KORA_AI_CLAUDE_ENABLED.
    # « dsig » : modèle local via la passerelle DSIG (POST /v1/structured), aucun appel
    # externe ; clé dédiée au scope `structured`, distincte de la clé de lecture.
    # « disabled » : coupe-circuit global, aucune génération quel que soit le dossier.
    ai_structured_provider: Literal["disabled", "claude", "dsig"] = "claude"
    ai_dsig_structured_key: SecretStr | None = None
    ai_dsig_structured_max_tokens: int = Field(default=1024, ge=64, le=2048)
    ai_dsig_structured_timeout_seconds: int = Field(default=120, ge=5, le=600)

    # --- Assistant IA, A12 : supervision du moteur IA par Kora. Le planificateur sonde
    # `GET {KORA_AI_GATEWAY_URL}/readyz` toutes les N secondes (aucune clé envoyée),
    # garde 30 jours d'historique et écrit aux administrateurs plateforme quand le moteur
    # tombe (K échecs consécutifs) puis revient. Sans passerelle configurée, rien n'est
    # sondé (voir `ai_monitor_active`) ; KORA_AI_MONITOR_ENABLED=false coupe tout.
    ai_monitor_enabled: bool = True
    ai_monitor_interval_seconds: int = Field(default=300, ge=60, le=3_600)
    ai_monitor_failure_threshold: int = Field(default=3, ge=1, le=20)

    # --- Assistant IA, A03 : orchestrateur durable des agents (exécutions en base, bail
    # du worker, réessais bornés). Coupe-circuit global : tant que
    # KORA_AI_AGENTS_ENABLED n'est pas vrai, aucune exécution n'est créée ni lancée,
    # quel que soit le dossier (le module « ai » du dossier reste exigé en plus).
    ai_agents_enabled: bool = False
    ai_agents_lease_seconds: int = Field(default=120, ge=15, le=1_800)
    ai_agents_backoff_base_seconds: int = Field(default=30, ge=1, le=3_600)
    ai_agents_backoff_max_seconds: int = Field(default=900, ge=1, le=86_400)
    ai_agents_deadline_seconds: int = Field(default=3_600, ge=60, le=86_400)
    # A03c : plafond d'exécutions créées par dossier et par jour (UTC), et plage horaire
    # (heures UTC = heure de Conakry) où les exécutions sont lancées : hors pointe par
    # défaut, de 19 h à 7 h. Début > fin = plage qui passe minuit ; 0 et 24 = toujours.
    ai_agents_daily_runs_per_dossier: int = Field(default=50, ge=1, le=1_000)
    ai_agents_window_start_hour: int = Field(default=19, ge=0, le=23)
    ai_agents_window_end_hour: int = Field(default=7, ge=1, le=24)

    @model_validator(mode="after")
    def _check_settings(self) -> Self:
        self.web_public_url = self.web_public_url.rstrip("/")
        self.ai_gateway_url = self.ai_gateway_url.rstrip("/")
        if self.email_backend == "memory" and self.env != Environment.TEST:
            raise ValueError("KORA_EMAIL_BACKEND=memory est réservé aux tests.")
        if self.ai_reading_enabled:
            if not self.ai_gateway_url.startswith(("https://", "http://")):
                raise ValueError(
                    "KORA_AI_READING_ENABLED exige KORA_AI_GATEWAY_URL (http:// ou https://)."
                )
            key = self.ai_gateway_key.get_secret_value() if self.ai_gateway_key else ""
            if len(key) < 32:
                raise ValueError(
                    "KORA_AI_READING_ENABLED exige KORA_AI_GATEWAY_KEY (32 caractères minimum)."
                )
            if self.is_production and not self.ai_gateway_url.startswith("https://"):
                raise ValueError("KORA_AI_GATEWAY_URL doit être en https:// en production.")
        if self.ai_claude_enabled:
            key = self.anthropic_api_key.get_secret_value() if self.anthropic_api_key else ""
            if len(key) < 20:
                raise ValueError("KORA_AI_CLAUDE_ENABLED exige KORA_ANTHROPIC_API_KEY.")
            if not self.ai_claude_model.strip():
                raise ValueError("KORA_AI_CLAUDE_MODEL ne peut pas être vide.")
        self._check_dsig_structured()
        self._check_gateway_ca()
        if self.is_production:
            if self.email_backend == "smtp" and self.smtp_security == "none":
                raise ValueError("KORA_SMTP_SECURITY=none est interdit en production.")
            if not self.web_public_url.startswith("https://"):
                raise ValueError("KORA_WEB_PUBLIC_URL doit être en https:// en production.")
            if not self.s3_endpoint_url.startswith("https://"):
                raise ValueError("KORA_S3_ENDPOINT_URL doit être en https:// en production.")
        return self

    def _check_gateway_ca(self) -> None:
        """Autorité interne de la passerelle : https obligatoire, fichier présent."""
        if not self.ai_gateway_ca_file:
            return
        if not self.ai_gateway_url.startswith("https://"):
            raise ValueError("KORA_AI_GATEWAY_CA_FILE n'a de sens qu'avec une URL https://.")
        if not os.path.isfile(self.ai_gateway_ca_file):
            raise ValueError("KORA_AI_GATEWAY_CA_FILE : fichier introuvable.")

    def _check_dsig_structured(self) -> None:
        """Mode dsig des sorties structurées : URL et clé dédiée exigées."""
        if self.ai_structured_provider != "dsig":
            return
        if not self.ai_gateway_url.startswith(("https://", "http://")):
            raise ValueError(
                "KORA_AI_STRUCTURED_PROVIDER=dsig exige KORA_AI_GATEWAY_URL (http:// ou https://)."
            )
        key = self.ai_dsig_structured_key.get_secret_value() if self.ai_dsig_structured_key else ""
        if len(key) < 32:
            raise ValueError(
                "KORA_AI_STRUCTURED_PROVIDER=dsig exige KORA_AI_DSIG_STRUCTURED_KEY "
                "(32 caractères minimum)."
            )
        if self.is_production and not self.ai_gateway_url.startswith("https://"):
            raise ValueError("KORA_AI_GATEWAY_URL doit être en https:// en production.")

    @property
    def ai_monitor_active(self) -> bool:
        """Supervision effective (A12) : jamais sans passerelle à sonder."""
        return self.ai_monitor_enabled and bool(self.ai_gateway_url)

    @property
    def is_production(self) -> bool:
        return self.env in (Environment.STAGING, Environment.PRODUCTION)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # valeurs fournies par l'environnement


class BackupSettings(BaseSettings):
    """Stockage des sauvegardes : endpoint, bucket et identifiants S3 **dédiés**
    (KF-09), distincts de ceux des pièces justificatives. Lus uniquement par les
    outils de sauvegarde (`kora.scripts.backup`) ; l'API et le worker n'y ont
    jamais accès (le Compose ne leur transmet pas ces variables). La clé de
    sauvegarde ne doit porter aucun droit de suppression : la rétention est
    administrée côté fournisseur (cycle de vie / Object Lock)."""

    model_config = SettingsConfigDict(env_prefix="KORA_BACKUP_S3_", extra="ignore")

    endpoint_url: str
    region: str = "garage"
    bucket: str
    access_key_id: str
    secret_access_key: SecretStr
    timeout_seconds: int = Field(default=60, ge=1, le=300)
    # Plafond mémoire d'une sauvegarde (KF-23) : contrôlé par stat() AVANT lecture du
    # fichier. Défaut aligné sur le budget du conteneur « backup » (512 Mo, KF-13) ;
    # à augmenter seulement si le budget du conteneur suit.
    max_bytes: int = Field(default=400 * 1024**2, ge=1024 * 1024)

    @model_validator(mode="after")
    def _check_backup_settings(self) -> Self:
        if os.environ.get("KORA_ENV") in (
            "staging",
            "production",
        ) and not self.endpoint_url.startswith("https://"):
            raise ValueError("KORA_BACKUP_S3_ENDPOINT_URL doit être en https:// en production.")
        return self


@lru_cache
def get_backup_settings() -> BackupSettings:
    return BackupSettings()


class BackupAdminSettings(BaseSettings):
    """Clé d'administration de la rétention des sauvegardes : **distincte** de la clé
    de sauvegarde et jamais déployée sur le VPS. Seule la purge manuelle
    (`kora.scripts.backup prune`) l'utilise, depuis un poste d'administration."""

    model_config = SettingsConfigDict(env_prefix="KORA_BACKUP_ADMIN_S3_", extra="ignore")

    access_key_id: str
    secret_access_key: SecretStr


def get_backup_admin_settings() -> BackupAdminSettings | None:
    """Renvoie None si la clé d'administration n'est pas fournie : l'absence de cette
    clé sur un serveur est un état normal (et souhaité) — la purge est alors refusée."""
    try:
        return BackupAdminSettings()
    except ValidationError:
        return None


class MigrationSettings(BaseSettings):
    """Configuration réservée au processus Alembic, sans secrets du runtime."""

    model_config = SettingsConfigDict(env_prefix="KORA_", extra="ignore")

    database_migration_url: PostgresDsn


@lru_cache
def get_migration_settings() -> MigrationSettings:
    return MigrationSettings()
