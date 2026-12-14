"""Active, sur le dossier fictif Djouma d'une pile DEMO, les modules livrés mais désactivés par
défaut : analytique, budgets, immobilisations, paie (simulation). Passe par l'API d'administration
plateforme (MFA, révision attendue, journal d'audit) ; idempotent.

Usage : KORA_ADMIN_EMAIL=… KORA_ADMIN_PASSWORD=… KORA_ADMIN_TOTP_SECRET=… \
        python scripts/demo-activer-modules.py <url_api>
Aucun secret ni jeton n'est affiché. Réservé aux piles de démonstration (données fictives).
"""

import base64
import hashlib
import hmac
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
MODULES = ("analytics", "budgets", "assets", "payroll")  # budgets dépend d'analytics : ordre voulu


def call(method, path, token=None, body=None, query=""):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    req = urllib.request.Request(f"{BASE}{path}{query}", method=method,
                                 data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw[:200]


def totp(secret: str) -> str:
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", int(time.time() // 30)), hashlib.sha1).digest()
    pos = digest[-1] & 0x0F
    return f"{(struct.unpack('>I', digest[pos:pos + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


st, b = call("POST", "/api/v1/auth/login",
             body={"email": os.environ["KORA_ADMIN_EMAIL"], "password": os.environ["KORA_ADMIN_PASSWORD"]})
if st == 200 and b.get("status") == "mfa_required":
    st, b = call("POST", "/api/v1/auth/mfa/verify",
                 body={"mfa_token": b["mfa_token"], "code": totp(os.environ["KORA_ADMIN_TOTP_SECRET"])})
if st != 200 or "access_token" not in b:
    sys.exit(f"connexion administrateur refusée : HTTP {st}")
admin = b["access_token"]

clients, offset = [], 0
while True:
    st, page = call("GET", "/api/v1/platform/module-clients", admin, query=f"?limit=200&offset={offset}")
    if st != 200:
        sys.exit(f"liste plateforme : HTTP {st}")
    clients += page["items"]
    offset += len(page["items"])
    if not page["items"] or offset >= page["total"]:
        break
djouma = [c for c in clients if "Djouma" in json.dumps(c, ensure_ascii=False)]
if len(djouma) != 1:
    sys.exit(f"dossier Djouma introuvable ou ambigu ({len(djouma)})")
cid = djouma[0]["id"]

for module in MODULES:
    st, rows = call("GET", f"/api/v1/platform/module-clients/{cid}/modules", admin)
    row = {r["module"]: r for r in rows}[module]
    if row["configured_status"] == "enabled":
        print(f"{module}\tdéjà actif")
        continue
    st, b = call("PUT", f"/api/v1/platform/module-clients/{cid}/modules/{module}", admin,
                 body={"enabled": True, "expected_revision": row["revision"]})
    print(f"{module}\tHTTP {st}\t{'' if st == 200 else str(b)[:160]}")
st, rows = call("GET", f"/api/v1/platform/module-clients/{cid}/modules", admin)
print("état :", ", ".join(f"{r['module']}={r['configured_status']}" for r in rows if r["module"] in MODULES))
