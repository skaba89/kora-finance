"""Recette API D01/D03/D04/D05/D10 sur la pile DEMO locale (données fictives Djouma).

Usage : python recette_api.py http://127.0.0.1:8100
N'affiche aucun jeton ni secret. Toute mutation porte sur le dossier fictif.
"""

import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date

BASE = sys.argv[1].rstrip("/")
PASSWORD = "KoraDemo2026!"  # mot de passe fictif publié dans docs/DEMO.md
USERS = {
    "dirigeant": "directeur@demo.kora.gn",
    "comptable": "comptable@demo.kora.gn",
    "lecteur": "lecteur@demo.kora.gn",
}
results: list[tuple[str, str, str]] = []


def call(method, path, token=None, body=None, query=""):
    req = urllib.request.Request(
        f"{BASE}{path}{query}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw


def check(pid, label, ok, detail=""):
    results.append((pid, "PASS" if ok else "FAIL", f"{label} {detail}".strip()))


# D01 — connexion des trois rôles
tokens = {}
for role, email in USERS.items():
    st, body = call("POST", "/api/v1/auth/login", body={"email": email, "password": PASSWORD})
    ok = st == 200 and isinstance(body, dict) and "access_token" in body
    check("D01", f"connexion {role}", ok, f"HTTP {st}" + ("" if ok else f" {str(body)[:120]}"))
    if ok:
        tokens[role] = body["access_token"]
if len(tokens) < 3:
    print(json.dumps(results, ensure_ascii=False, indent=1))
    sys.exit(1)

st, companies = call("GET", "/api/v1/companies", tokens["dirigeant"])
items = companies["items"] if isinstance(companies, dict) and "items" in companies else companies
djouma = next(c for c in items if "Djouma" in json.dumps(c, ensure_ascii=False))
cid = djouma.get("id") or djouma.get("company", {}).get("id")
check("D01", "dossier Djouma visible du dirigeant", bool(cid), f"HTTP {st}")

# Données de référence
st, journals = call("GET", f"/api/v1/companies/{cid}/journals", tokens["comptable"])
journals = journals["items"] if isinstance(journals, dict) else journals
od = next(j for j in journals if j.get("code") == "OD")
st, fys = call("GET", f"/api/v1/companies/{cid}/fiscal-years", tokens["comptable"])
fys = fys["items"] if isinstance(fys, dict) else fys
open_fy = next(f for f in fys if f.get("status") == "OPEN")
accounts = []
for klass in ("5", "6"):
    st, page = call("GET", f"/api/v1/companies/{cid}/accounts", tokens["comptable"], query=f"?class={klass}&limit=200&active_only=true")
    accounts += page["items"]
numbers = {a["number"] for a in accounts}
by_num = {a["number"]: a for a in accounts}


def leaf(prefix):
    cands = sorted(n for n in numbers if n.startswith(prefix)
                   and not any(o != n and o.startswith(n) for o in numbers))
    return by_num[cands[0]]["id"] if cands else None


debit_acc, credit_acc = leaf("6058") or leaf("605") or leaf("6"), leaf("5711") or leaf("571") or leaf("52")
today = date.today()
entry_date = today.isoformat() if open_fy["start_date"] <= today.isoformat() <= open_fy["end_date"] else open_fy["end_date"]

st, before = call("GET", f"/api/v1/companies/{cid}/entries", tokens["comptable"], query="?limit=1")
total_before = before.get("total") if isinstance(before, dict) else None

# D04 — le lecteur ne peut pas écrire, et rien ne change
entry = {
    "id": str(uuid.uuid4()),
    "journal_id": od["id"],
    "entry_date": entry_date,
    "label": "Recette D03 — fournitures de bureau (fictif)",
    "reference": "RECETTE-D03",
    "lines": [
        {"account_id": debit_acc, "debit": "150000", "credit": "0"},
        {"account_id": credit_acc, "debit": "0", "credit": "150000"},
    ],
}
st, body = call("POST", f"/api/v1/companies/{cid}/entries", tokens["lecteur"], body=entry)
check("D04", "écriture refusée au lecteur", st == 403, f"HTTP {st}")
st, after_reader = call("GET", f"/api/v1/companies/{cid}/entries", tokens["comptable"], query="?limit=1")
check("D04", "aucune mutation après le refus", after_reader.get("total") == total_before,
      f"total {total_before} → {after_reader.get('total')}")

# D03 — saisie équilibrée par le comptable puis validation
st, created = call("POST", f"/api/v1/companies/{cid}/entries", tokens["comptable"], body=entry)
check("D03", "brouillon équilibré créé (comptable)", st == 201, f"HTTP {st} {'' if st == 201 else str(created)[:160]}")
unbalanced = {**entry, "id": str(uuid.uuid4()), "lines": [
    {"account_id": debit_acc, "debit": "150000", "credit": "0"},
    {"account_id": credit_acc, "debit": "0", "credit": "149999"}]}
st_u, body_u = call("POST", f"/api/v1/companies/{cid}/entries", tokens["comptable"], body=unbalanced)
if st_u == 201:  # brouillon libre : le refus doit intervenir à la validation
    st_p, _ = call("POST", f"/api/v1/companies/{cid}/entries/{body_u['id']}/post", tokens["comptable"])
    check("D03", "écriture déséquilibrée non validable", st_p in (409, 422), f"validation HTTP {st_p}")
    call("DELETE", f"/api/v1/companies/{cid}/entries/{body_u['id']}", tokens["comptable"])
else:
    check("D03", "écriture déséquilibrée refusée", st_u in (409, 422), f"HTTP {st_u}")
if st == 201:
    st, posted = call("POST", f"/api/v1/companies/{cid}/entries/{created['id']}/post", tokens["comptable"])
    check("D03", "écriture validée et numérotée", st == 200 and posted.get("status") == "POSTED" and posted.get("number"),
          f"HTTP {st} statut={posted.get('status') if isinstance(posted, dict) else posted} n°={posted.get('number') if isinstance(posted, dict) else ''}")
    st, again = call("POST", f"/api/v1/companies/{cid}/entries", tokens["comptable"], body=entry)
    check("D03", "rejeu idempotent (même identifiant)", st in (200, 201, 409) and (not isinstance(again, dict) or again.get("id") in (None, created["id"])),
          f"HTTP {st}")
    st, put = call("PUT", f"/api/v1/companies/{cid}/entries/{created['id']}", tokens["comptable"], body=entry)
    check("D03", "écriture validée immuable", st in (409, 422), f"modification HTTP {st}")

# D05 — balance équilibrée et cohérente avec le bilan
st, tb = call("GET", f"/api/v1/companies/{cid}/trial-balance", tokens["lecteur"], query=f"?fiscal_year_id={open_fy['id']}")
if st == 200:
    tot = tb.get("totals") or {}
    pairs = [(k, k.replace("debit", "credit")) for k in sorted(tot) if "debit" in k and k.replace("debit", "credit") in tot]
    ok = tb.get("balanced") is True and all(int(tot[d]) == int(tot[c]) for d, c in pairs)
    check("D05", "balance équilibrée (balanced + totaux)", ok, f"balanced={tb.get('balanced')} " + "; ".join(f"{d}={tot[d]}/{tot[c]}" for d, c in pairs))
else:
    check("D05", "balance consultable par le lecteur", False, f"HTTP {st} {str(tb)[:160]}")
st, fs = call("GET", f"/api/v1/companies/{cid}/financial-statements", tokens["lecteur"], query=f"?fiscal_year_id={open_fy['id']}")
check("D05", "états financiers consultables (lecteur)", st == 200, f"HTTP {st}")
if st == 200:
    blob = json.dumps(fs)
    check("D05", "aucun compte non affecté signalé", '"unassigned": []' in blob or "unassigned" not in blob,
          "comptes non affectés présents" if '"unassigned": [' in blob and '"unassigned": []' not in blob else "")
for kind in ("trial-balance", "ledger", "financial-statements"):
    st, raw = call("GET", f"/api/v1/companies/{cid}/exports/{kind}", tokens["lecteur"], query=f"?fiscal_year_id={open_fy['id']}&format=xlsx")
    check("D05", f"export Excel {kind}", st == 200 and isinstance(raw, bytes) and raw[:2] == b"PK", f"HTTP {st} {len(raw) if isinstance(raw, bytes) else ''} octets")

# D10 — isolation : un utilisateur extérieur ne voit pas le dossier (404, jamais 403)
outsider = f"recette-{uuid.uuid4().hex[:8]}@exemple.gn"
st, _ = call("POST", "/api/v1/auth/register", body={"email": outsider, "password": "Recette-Isolation-2026!", "full_name": "Recette Isolation"})
if st in (200, 201, 202):
    st, b = call("POST", "/api/v1/auth/login", body={"email": outsider, "password": "Recette-Isolation-2026!"})
    if st == 200:
        tok = b["access_token"]
        for path in ("", "/entries", "/trial-balance", "/journals"):
            st2, _ = call("GET", f"/api/v1/companies/{cid}{path}", tok)
            check("D10", f"inter-dossiers GET {path or '/'}", st2 == 404, f"HTTP {st2}")
        st2, _ = call("POST", f"/api/v1/companies/{cid}/entries", tok, body={**entry, "id": str(uuid.uuid4())})
        check("D10", "inter-dossiers POST écriture", st2 == 404, f"HTTP {st2}")
    else:
        check("D10", "connexion compte extérieur", False, f"HTTP {st}")
else:
    check("D10", "création compte extérieur", False, f"HTTP {st} {str(_)[:200]}")
st, _ = call("GET", f"/api/v1/companies/{cid}/entries")
check("D10", "sans jeton : 401", st == 401, f"HTTP {st}")

for pid, verdict, text in results:
    print(f"{pid}\t{verdict}\t{text}")
print("RESUME", sum(r[1] == "PASS" for r in results), "PASS /", len(results))
