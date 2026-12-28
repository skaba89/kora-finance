"""État des agents pour un dossier (A10b) : de quoi savoir, avant de s'étonner qu'un
agent ne fasse rien, ce qui l'en empêche.

- orchestrateur : coupe-circuit global, module « Assistant IA » du dossier, plage horaire ;
- quota : exécutions créées depuis minuit UTC pour CE dossier, et le plafond ;
- erreurs : exécutions échouées du dossier sur 7 jours (agent, code d'erreur, date) ;
- moteur : mode des sorties structurées et, en mode `dsig`, disponibilité réelle de la
  passerelle (`GET /readyz`, 3 s au plus). Une passerelle injoignable ou pas prête est
  signalée telle quelle (`degraded`), jamais masquée.

Aucune donnée d'un autre dossier, aucun prompt, aucune clé, aucun nom de modèle : seuls
des états et des codes. Lecture seule.
"""

import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kora.ai import provider
from kora.ai.agents import executor
from kora.ai.tls import gateway_opener
from kora.core.config import get_settings
from kora.models.agents import AiAgentRun, RunStatus
from kora.tenancy.module_config import effective_modules
from kora.tenancy.modules import Module, ModuleStatus

PROBE_TIMEOUT_SECONDS = 3
ERROR_DAYS = 7
MAX_ERRORS = 10

Gateway = Literal["not_applicable", "ready", "not_ready", "unreachable"]


@dataclass(frozen=True, slots=True)
class Failure:
    agent: str
    code: str | None
    finished_at: datetime


@dataclass(frozen=True, slots=True)
class AgentsStatus:
    agents_enabled: bool
    module_enabled: bool
    window_start_hour: int
    window_end_hour: int
    window_open: bool
    runs_today: int
    daily_limit: int
    failures_7d: int
    recent_failures: list[Failure]
    engine: Literal["disabled", "claude", "dsig"]
    engine_ready: bool
    gateway: Gateway

    @property
    def degraded(self) -> bool:
        """Le moteur est choisi mais ne peut pas servir : à afficher explicitement."""
        return self.engine != "disabled" and (
            not self.engine_ready or self.gateway in {"not_ready", "unreachable"}
        )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def probe_gateway(base_url: str) -> Gateway:
    """`GET {passerelle}/readyz` : 200 = prête, autre réponse = pas prête, échec réseau
    ou délai = injoignable. Aucune clé envoyée, aucune redirection suivie."""
    if not base_url.startswith(("https://", "http://")):
        return "unreachable"
    opener = gateway_opener(_NoRedirect())
    request = urllib.request.Request(base_url + "/readyz", method="GET")  # noqa: S310
    try:
        with opener.open(request, timeout=PROBE_TIMEOUT_SECONDS) as response:
            return "ready" if response.status == 200 else "not_ready"
    except urllib.error.HTTPError as exc:
        exc.close()
        return "not_ready"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "unreachable"


def compute(session: Session, tenant_id: uuid.UUID, now: datetime) -> AgentsStatus:
    """État des agents pour le dossier lié à la session."""
    settings = get_settings()
    midnight = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    runs_today = session.scalar(
        select(func.count())
        .select_from(AiAgentRun)
        .where(AiAgentRun.tenant_id == tenant_id, AiAgentRun.created_at >= midnight)
    )
    failed = (
        AiAgentRun.tenant_id == tenant_id,
        AiAgentRun.status == RunStatus.FAILED,
        AiAgentRun.finished_at >= now - timedelta(days=ERROR_DAYS),
    )
    failures_7d = session.scalar(select(func.count()).select_from(AiAgentRun).where(*failed))
    recent = session.execute(
        select(AiAgentRun.agent, AiAgentRun.last_error_code, AiAgentRun.finished_at)
        .where(*failed)
        .order_by(AiAgentRun.finished_at.desc())
        .limit(MAX_ERRORS)
    ).all()
    engine = settings.ai_structured_provider
    gateway: Gateway = "not_applicable"
    if engine == "dsig":
        gateway = probe_gateway(settings.ai_gateway_url)
    return AgentsStatus(
        agents_enabled=settings.ai_agents_enabled,
        module_enabled=effective_modules(session, tenant_id)[Module.AI] == ModuleStatus.ENABLED,
        window_start_hour=settings.ai_agents_window_start_hour,
        window_end_hour=settings.ai_agents_window_end_hour,
        window_open=executor.in_window(now),
        runs_today=runs_today or 0,
        daily_limit=settings.ai_agents_daily_runs_per_dossier,
        failures_7d=failures_7d or 0,
        recent_failures=[
            Failure(agent=agent, code=code, finished_at=finished)
            for agent, code, finished in recent
            if finished is not None
        ],
        engine=engine,
        engine_ready=provider.ready(settings),
        gateway=gateway,
    )
