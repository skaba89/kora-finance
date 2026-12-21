"""Recette API D06/D07/D08/D09 + MFA admin (D10) sur la pile DEMO locale.

Prérequis : seed démo (Djouma) + seed_platform_recette (admin fictif) ; API
démarrée avec KORA_PLATFORM_ADMIN_REQUIRE_MFA=true.
Usage : KORA_RECETTE_ADMIN_PASSWORD=… python scripts/recette-demo-plateforme.py http://127.0.0.1:8100 <fichier_secret_totp>
Le fichier du secret TOTP (créé au premier passage) reste hors du dépôt. Pile locale jetable uniquement.
N'affiche aucun jeton ni secret. Données fictives uniquement.
"""

import base64
import hashlib
import hmac
import json
import os
import pathlib
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta

BASE = sys.argv[1].rstrip("/")
SECRET_FILE = pathlib.Path(sys.argv[2])
DEMO_PASSWORD = "KoraDemo2026!"  # fictif, docs/DEMO.md
# Administrateur fictif créé par `python -m kora.scripts.seed_platform_recette` (mot de passe
# de recette défini dans ce module) ; transmis par l'environnement, jamais affiché.
ADMIN = ("admin@recette.kora.gn", os.environ["KORA_RECETTE_ADMIN_PASSWORD"])
results: list[tuple[str, str, str]] = []


def call(method, path, token=None, body=None, query="", raw=None, ctype="application/json"):
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    headers = {"Content-Type": ctype}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{BASE}{path}{query}", method=method, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            content = r.read()
            return r.status, (json.loads(content) if content[:1] in (b"{", b"[") else content)
    except urllib.error.HTTPError as e:
        content = e.read()
        try:
            return e.code, json.loads(content)
        except ValueError:
            return e.code, content


def check(pid, label, ok, detail=""):
    results.append((pid, "PASS" if ok else "FAIL", f"{label} {detail}".strip()))


def totp(secret: str, offset: int = 0) -> str:
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    counter = int(time.time() // 30) + offset
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    pos = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[pos:pos + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def login(email, password, secret=None):
    st, body = call("POST", "/api/v1/auth/login", body={"email": email, "password": password})
    if st == 200 and isinstance(body, dict) and body.get("status") == "mfa_required":
        if not secret:
            return None, "mfa_required"
        st, body = call("POST", "/api/v1/auth/mfa/verify", body={"mfa_token": body["mfa_token"], "code": totp(secret)})
    if st == 200 and isinstance(body, dict) and "access_token" in body:
        return body["access_token"], "ok"
    return None, f"HTTP {st}"


# ---------- D10 — MFA exigée pour l'administration plateforme
secret = SECRET_FILE.read_text().strip() if SECRET_FILE.exists() else None
admin_tok, how = login(*ADMIN, secret)
if admin_tok and not secret:
    st, _ = call("GET", "/api/v1/platform/module-clients", admin_tok)
    check("D10", "admin sans 2FA refusé sur la plateforme (flag actif)", st == 403, f"HTTP {st}")
    st, setup = call("POST", "/api/v1/auth/mfa/setup", admin_tok, body={"password": ADMIN[1]})
    check("D10", "enrôlement TOTP : setup avec réauthentification", st == 200 and "secret" in setup, f"HTTP {st}")
    secret = setup["secret"]
    SECRET_FILE.write_text(secret)
    st, _ = call("POST", "/api/v1/auth/mfa/setup", admin_tok, body={"password": "mauvais-mot-de-passe"})
    check("D10", "setup refusé sans bon mot de passe", st in (400, 401, 403, 422), f"HTTP {st}")
    st, _ = call("POST", "/api/v1/auth/mfa/enable", admin_tok, body={"password": ADMIN[1], "code": totp(secret)})
    check("D10", "TOTP activé", st in (200, 204), f"HTTP {st}")
    # Le code ayant servi à l'activation est consommé (anti-rejeu) : attendre le pas suivant.
    time.sleep(30 - time.time() % 30 + 0.5)
    admin_tok, how = login(*ADMIN, secret)
_, without = login(*ADMIN, None)
check("D10", "connexion admin exige le second facteur", without == "mfa_required", without)
st, b = call("POST", "/api/v1/auth/login", body={"email": ADMIN[0], "password": ADMIN[1]})
if st == 200 and b.get("status") == "mfa_required":
    st2, _ = call("POST", "/api/v1/auth/mfa/verify", body={"mfa_token": b["mfa_token"], "code": "000000" if totp(secret) != "000000" else "111111"})
    check("D10", "code TOTP faux refusé", st2 in (400, 401), f"HTTP {st2}")
check("D10", "connexion admin avec TOTP", admin_tok is not None, how)

# ---------- Contexte dossier
tok = {r: login(e, DEMO_PASSWORD)[0] for r, e in
       (("dirigeant", "directeur@demo.kora.gn"), ("comptable", "comptable@demo.kora.gn"), ("lecteur", "lecteur@demo.kora.gn"))}
st, companies = call("GET", "/api/v1/companies", tok["dirigeant"])
items = companies["items"] if isinstance(companies, dict) else companies
djouma = next(c for c in items if "Djouma" in json.dumps(c, ensure_ascii=False))
cid = djouma.get("id") or djouma["company"]["id"]

# ---------- D09 — configuration des modules (admin plateforme)
if admin_tok:
    clients, offset = [], 0
    while True:
        st, page = call("GET", "/api/v1/platform/module-clients", admin_tok, query=f"?limit=200&offset={offset}")
        if st != 200:
            break
        clients += page["items"]
        offset += len(page["items"])
        if not page["items"] or offset >= page["total"]:
            break
    check("D09", "liste des dossiers clients (admin MFA)", st == 200 and any(c["id"] == cid for c in clients), f"HTTP {st}, {len(clients)} dossiers")
    st, b = call("GET", "/api/v1/platform/module-clients", tok["dirigeant"])
    check("D09", "liste plateforme refusée au dirigeant", st in (403, 404), f"HTTP {st}")

    def modules():
        st, rows = call("GET", f"/api/v1/platform/module-clients/{cid}/modules", admin_tok)
        return {r["module"]: r for r in rows} if st == 200 else {}

    mods = modules()
    check("D09", "configuration lisible", bool(mods), f"{len(mods)} modules")
    tre = mods["treasury"]
    st, fc = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tok["comptable"], query="?horizon=30")
    check("D09", "prévision accessible avant changement", st == 200, f"HTTP {st}")
    st, b = call("PUT", f"/api/v1/platform/module-clients/{cid}/modules/treasury", tok["dirigeant"],
                 body={"enabled": False, "expected_revision": tre["revision"]})
    check("D09", "dirigeant ne peut pas configurer les modules", st in (403, 404), f"HTTP {st}")
    st, b = call("PUT", f"/api/v1/platform/module-clients/{cid}/modules/treasury", admin_tok,
                 body={"enabled": False, "expected_revision": tre["revision"]})
    check("D09", "trésorerie désactivée (admin)", st == 200, f"HTTP {st} {str(b)[:120] if st != 200 else ''}")
    mods = modules()
    check("D09", "dépendance : prévision passe en dependency_disabled",
          mods["forecast"]["configured_status"] == "dependency_disabled", mods["forecast"]["configured_status"])
    st, _ = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tok["comptable"], query="?horizon=30")
    check("D09", "prévision refusée quand la dépendance est coupée", st == 403, f"HTTP {st}")
    st, b = call("PUT", f"/api/v1/platform/module-clients/{cid}/modules/treasury", admin_tok,
                 body={"enabled": True, "expected_revision": tre["revision"]})
    check("D09", "révision obsolète refusée (409)", st == 409, f"HTTP {st}")
    st, b = call("PUT", f"/api/v1/platform/module-clients/{cid}/modules/treasury", admin_tok,
                 body={"enabled": True, "expected_revision": mods["treasury"]["revision"]})
    check("D09", "trésorerie réactivée", st == 200, f"HTTP {st}")
    mods = modules()
    check("D09", "prévision de nouveau active", mods["forecast"]["configured_status"] == "enabled", mods["forecast"]["configured_status"])
    st, after = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tok["comptable"], query="?horizon=30")
    check("D09", "historique préservé : prévision identique après réactivation",
          st == 200 and after.get("opening_total") == fc.get("opening_total"), f"HTTP {st} ouverture {fc.get('opening_total')} → {after.get('opening_total')}")
    st, audit = call("GET", f"/api/v1/companies/{cid}/audit-events", tok["dirigeant"], query="?limit=50")
    blob = json.dumps(audit, ensure_ascii=False)
    check("D09", "changements tracés dans l'audit du dossier", st == 200 and "module.configuration_changed" in blob, f"HTTP {st}")

# ---------- D07 — prévisions 30/60/90
for h in (30, 60, 90):
    st, fc = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tok["lecteur"], query=f"?horizon={h}")
    ok = st == 200 and fc["horizon_days"] == h and len(fc["days"]) >= h and fc.get("assumptions")
    check("D07", f"horizon {h} j (lecteur)", ok,
          f"HTTP {st} jours={len(fc.get('days', []))} statut={fc.get('status')} insuffisant={fc.get('insufficient_data')} brouillons_exclus={len(fc.get('excluded_drafts', []))}")
for sc in ("PRUDENT", "OPTIMISTE"):
    st, fc = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tok["lecteur"], query=f"?horizon=90&scenario={sc}")
    check("D07", f"scénario {sc}", st == 200 and fc["scenario"] == sc, f"HTTP {st} point_bas={fc.get('lowest_balance') if st == 200 else str(fc)[:100]}")
st, fc = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tok["lecteur"], query="?horizon=120")
check("D07", "horizon hors bornes refusé", st == 422, f"HTTP {st}")
st, fc = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tok["lecteur"], query="?horizon=90")
a = fc["assumptions"]
check("D07", "hypothèses exposées", all(k in a for k in ("estimation_method", "committed_rule", "estimated_rule", "treasury_scope")),
      f"méthode={a.get('estimation_method')} périmètre={a.get('treasury_scope')}")
check("D07", "montants en chaînes entières", all(str(d["balance"]).lstrip("-").isdigit() for d in fc["days"]), "")
st, raw = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast/export", tok["lecteur"], query="?horizon=90&format=xlsx")
check("D07", "export de la prévision", st == 200 and isinstance(raw, bytes) and raw[:2] == b"PK", f"HTTP {st}")

# ---------- D06 — import de relevé et rapprochement
st, accs = call("GET", f"/api/v1/companies/{cid}/treasury/accounts", tok["comptable"])
bank = next((a for a in accs["items"] if a["kind"] == "BANQUE" and a["is_active"]), None) or accs["items"][0]
st, mv = call("GET", f"/api/v1/companies/{cid}/treasury/accounts/{bank['id']}/movements", tok["comptable"], query="?limit=5")
movements = mv.get("items", []) if isinstance(mv, dict) else []
today = date.today()
tag = uuid.uuid4().hex[:6]
rows = ["date;libelle;montant;reference"]
if movements:
    m0 = movements[0]
    rows.append(f"{m0['movement_date']};Recette {tag} rapprochement;{int(m0['amount']) * (1 if m0['direction'] == 'DEBIT' else -1)};REC-{tag}-1")
rows.append(f"{(today - timedelta(days=1)).isoformat()};Recette {tag} frais;-2500;REC-{tag}-2")
csv_bytes = ("\n".join(rows) + "\n").encode()
path = f"/api/v1/companies/{cid}/treasury/accounts/{bank['id']}/statements"
st, stmt = call("POST", path, tok["lecteur"], raw=csv_bytes, ctype="application/octet-stream", query=f"?filename=recette-{tag}.csv")
check("D06", "import refusé au lecteur", st == 403, f"HTTP {st}")
st, stmt = call("POST", path, tok["comptable"], raw=csv_bytes, ctype="application/octet-stream", query=f"?filename=recette-{tag}.csv")
check("D06", "import CSV valide", st == 201 and stmt.get("line_count") == len(rows) - 1, f"HTTP {st} lignes={stmt.get('line_count') if isinstance(stmt, dict) else str(stmt)[:120]} compte={bank['kind']}")
st2, dup = call("POST", path, tok["comptable"], raw=csv_bytes, ctype="application/octet-stream", query=f"?filename=recette-{tag}-bis.csv")
check("D06", "même fichier réimporté refusé", st2 == 409, f"HTTP {st2} {str(dup)[:120] if st2 != 409 else ''}")
st3, bad = call("POST", path, tok["comptable"], raw=b"%PDF-1.4 pas un releve", ctype="application/octet-stream", query="?filename=faux.csv")
check("D06", "fichier non relevé refusé", st3 in (400, 415, 422), f"HTTP {st3}")
if st == 201:
    st, lines = call("GET", f"/api/v1/companies/{cid}/treasury/statements/{stmt['id']}/lines", tok["comptable"])
    lines = lines["items"]
    check("D06", "lignes en attente après import (aucun rapprochement automatique)",
          all(li["status"] == "PENDING" for li in lines), ",".join(li["status"] for li in lines))
    st, cand = call("GET", f"/api/v1/companies/{cid}/treasury/statements/{stmt['id']}/lines/{lines[0]['id']}/candidates", tok["comptable"])
    cands = cand.get("candidates", []) if st == 200 else []
    check("D06", "candidats proposés", st == 200, f"HTTP {st} {len(cands)} candidat(s) meilleur score={cands[0]['score'] if cands else '-'}")
    if cands:
        st, m = call("POST", f"/api/v1/companies/{cid}/treasury/statements/{stmt['id']}/lines/{lines[0]['id']}/match",
                     tok["comptable"], body={"movement_id": cands[0]["id"]})
        check("D06", "confirmation manuelle du rapprochement", st == 200, f"HTTP {st} {str(m)[:120] if st != 200 else ''}")
        st, m = call("POST", f"/api/v1/companies/{cid}/treasury/statements/{stmt['id']}/lines/{lines[0]['id']}/unmatch", tok["comptable"])
        check("D06", "annulation du rapprochement", st == 200, f"HTTP {st}")
    st, ig = call("POST", f"/api/v1/companies/{cid}/treasury/statements/{stmt['id']}/lines/{lines[-1]['id']}/ignore", tok["comptable"])
    check("D06", "ligne ignorée explicitement", st == 200, f"HTTP {st} {str(ig)[:120] if st != 200 else ''}")
    st, rec = call("GET", f"/api/v1/companies/{cid}/treasury/accounts/{bank['id']}/reconciliation", tok["lecteur"])
    check("D06", "état de rapprochement consultable (lecteur)", st == 200, f"HTTP {st}")

# ---------- D08 — synchronisation hors connexion : rejeu idempotent (côté API)
st, journals = call("GET", f"/api/v1/companies/{cid}/journals", tok["comptable"])
journals = journals["items"] if isinstance(journals, dict) else journals
od = next(j for j in journals if j["code"] == "OD")
gl = [a for a in accs["items"] if a.get("gl_account_id")]
st, before = call("GET", f"/api/v1/companies/{cid}/entries", tok["comptable"], query="?limit=1&status=DRAFT")
draft = {"id": str(uuid.uuid4()), "journal_id": od["id"], "entry_date": (today - timedelta(days=1)).isoformat(),
         "label": f"Recette D08 {tag} (fictif)", "reference": f"HC-{tag}",
         "lines": [{"account_id": gl[0]["gl_account_id"], "debit": "1000", "credit": "0"},
                   {"account_id": gl[-1]["gl_account_id"], "debit": "0", "credit": "1000"}]}
codes = [call("POST", f"/api/v1/companies/{cid}/entries", tok["comptable"], body=draft)[0] for _ in range(3)]
st, after = call("GET", f"/api/v1/companies/{cid}/entries", tok["comptable"], query="?limit=1&status=DRAFT")
check("D08", "trois envois du même brouillon = un seul brouillon", after.get("total") == (before.get("total") or 0) + 1,
      f"codes={codes} brouillons {before.get('total')} → {after.get('total')}")

for pid, verdict, text in results:
    print(f"{pid}\t{verdict}\t{text}")
print("RESUME", sum(r[1] == "PASS" for r in results), "PASS /", len(results))
