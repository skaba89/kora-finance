#!/usr/bin/env bash
# Audit P0 non destructif du VPS Kora : aucun déploiement, migration ou lecture
# des valeurs secrètes. Codes de sortie : 0 = contrôles OK, 1 = prérequis à corriger.
set -euo pipefail
cd "$(dirname "$0")"

failures=0
ok() { printf 'OK : %s\n' "$1"; }
warn() { printf 'ECHEC : %s\n' "$1" >&2; failures=$((failures + 1)); }

if [[ ! -f .env ]]; then
  warn "deploy/vps/.env est absent"
else
  if grep -qE '^KORA_PLATFORM_ADMIN_REQUIRE_MFA=true$' .env; then
    ok "MFA plateforme exigée dans la configuration"
  else
    warn "MFA plateforme non exigée (valeur non affichée)"
  fi
  if grep -qE '=__A_REMPLIR__$|=__GENERATE' .env; then
    warn "Configuration avec placeholders non remplacés"
  else
    ok "Aucun placeholder connu dans .env"
  fi
fi

if [[ -s .release ]]; then
  release=$(cat .release)
  if [[ "$release" =~ ^[[:xdigit:]]{12}$ ]]; then
    ok "Marqueur de version présent et conforme"
    if [[ -f releases.log ]] && grep -qF "$release" releases.log; then
      ok "Version enregistrée dans releases.log"
    else
      warn "Version absente de releases.log"
    fi
  else
    warn "Marqueur de version invalide"
  fi
else
  warn "Aucun marqueur .release : installation non attestée"
fi

if command -v docker >/dev/null 2>&1; then
  if docker info >/dev/null 2>&1; then
    ok "Daemon Docker joignable"
    if [[ -f .env ]] && docker compose config --quiet >/dev/null 2>&1; then
      ok "Configuration Compose valide"
    else
      warn "Configuration Compose invalide ou incomplète"
    fi
    for service in postgres redis api worker web; do
      container=$(docker compose ps -q "$service" 2>/dev/null || true)
      if [[ -n "$container" ]] && [[ "$(docker inspect -f '{{.State.Running}}' "$container" 2>/dev/null || true)" == "true" ]]; then
        ok "Service $service en cours d'exécution"
      else
        warn "Service $service non exécuté"
      fi
    done
  else
    warn "Daemon Docker inaccessible"
  fi
else
  warn "Docker absent"
fi

if command -v systemctl >/dev/null 2>&1; then
  for timer in kora-backup.timer kora-freshness.timer kora-probe.timer; do
    if systemctl is-enabled --quiet "$timer" && systemctl is-active --quiet "$timer"; then
      ok "Timer $timer actif et activé"
    else
      warn "Timer $timer non actif ou non activé"
    fi
  done
else
  warn "systemctl absent"
fi

if [[ -f .env ]]; then
  domain=$(grep -E '^KORA_DOMAIN=' .env | tail -1 | cut -d= -f2- || true)
  if [[ -n "$domain" && "$domain" != "__A_REMPLIR__" ]]; then
    if curl --silent --show-error --fail --max-time 12 "https://${domain}/health/ready" 2>/dev/null | grep -q '"status":"ok"'; then
      ok "Sonde HTTPS de disponibilité réussie"
    else
      warn "Sonde HTTPS de disponibilité en échec"
    fi
  else
    warn "Domaine public non configuré"
  fi
fi

# La fraîcheur distante des sauvegardes et la restauration réelle ne sont
# pas déduites de la seule présence des timers ; réaliser les contrôles dédiés.
printf 'Bilan : %s anomalie(s) détectée(s).\n' "$failures"
(( failures == 0 ))
