"""Recette D01, D04, D05, D06 (refus), D07, D10 (sans jeton) sur la démo réelle, SANS mutation.

Exécuté dans le conteneur API de la démo : python - http://localhost:8000
Mot de passe fictif lu dans DEMO_PW (jamais affiché). Aucune écriture, aucun compte, aucun import
n'est créé : seuls des refus attendus (403/401) et des lectures. Les exports Excel sont tracés dans
le journal d'audit de la démo (comportement normal du produit).
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = sys.argv[1].rstrip("/")
PW = os.environ["DEMO_PW"]
results = []


def call(method, path, token=None, body=None, query="", raw=None, ctype="application/json"):
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    headers = {"Content-Type": ctype, **({"Authorization": f"Bearer {token}"} if token else {})}
    req = urllib.request.Request(f"{BASE}{path}{query}", method=method, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
            return r.status, (json.loads(b) if b[:1] in (b"{", b"[") else b)
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b)
        except ValueError:
            return e.code, b


def check(pid, label, ok, detail=""):
    results.append((pid, "PASS" if ok else "FAIL", f"{label} {detail}".strip()))


tokens = {}
for role in ("directeur", "comptable", "lecteur"):
    st, b = call("POST", "/api/v1/auth/login", body={"email": f"{role}@demo.kora.gn", "password": PW})
    ok = st == 200 and isinstance(b, dict) and "access_token" in b
    check("D01", f"connexion {role}", ok, f"HTTP {st}")
    if ok:
        tokens[role] = b["access_token"]
if len(tokens) < 3:
    for r in results:
        print("\t".join(r))
    sys.exit(1)

st, comps = call("GET", "/api/v1/companies", tokens["directeur"])
items = comps["items"] if isinstance(comps, dict) and "items" in comps else comps
dj = next(c for c in items if "Djouma" in json.dumps(c, ensure_ascii=False))
cid = dj.get("id") or dj.get("company", {}).get("id")
check("D01", "dossier Djouma visible du dirigeant", bool(cid), f"HTTP {st}")
for role in ("comptable", "lecteur"):
    st, _ = call("GET", f"/api/v1/companies/{cid}", tokens[role])
    check("D01", f"dossier visible du {role}", st == 200, f"HTTP {st}")

st, journals = call("GET", f"/api/v1/companies/{cid}/journals", tokens["comptable"])
journals = journals["items"] if isinstance(journals, dict) else journals
od = next(j for j in journals if j.get("code") == "OD")
st, fys = call("GET", f"/api/v1/companies/{cid}/fiscal-years", tokens["comptable"])
fys = fys["items"] if isinstance(fys, dict) else fys
fy = next(f for f in fys if f.get("status") == "OPEN")
st, page = call("GET", f"/api/v1/companies/{cid}/accounts", tokens["comptable"], query="?class=6&limit=5&active_only=true")
acc = page["items"][0]["id"]

# D04 — refus d'écriture au lecteur, sans mutation
st, before = call("GET", f"/api/v1/companies/{cid}/entries", tokens["comptable"], query="?limit=1")
entry = {"id": str(uuid.uuid4()), "journal_id": od["id"], "entry_date": fy["start_date"], "label": "Refus attendu",
         "lines": [{"account_id": acc, "debit": "1", "credit": "0"}, {"account_id": acc, "debit": "0", "credit": "1"}]}
st, _ = call("POST", f"/api/v1/companies/{cid}/entries", tokens["lecteur"], body=entry)
check("D04", "écriture refusée au lecteur", st == 403, f"HTTP {st}")
st, after = call("GET", f"/api/v1/companies/{cid}/entries", tokens["comptable"], query="?limit=1")
check("D04", "aucune mutation", after.get("total") == before.get("total"), f"total {before.get('total')} → {after.get('total')}")

# D05 — balance, états, exports
st, tb = call("GET", f"/api/v1/companies/{cid}/trial-balance", tokens["lecteur"], query=f"?fiscal_year_id={fy['id']}")
tot = tb.get("totals") or {} if isinstance(tb, dict) else {}
pairs = [(k, k.replace("debit", "credit")) for k in sorted(tot) if "debit" in k and k.replace("debit", "credit") in tot]
check("D05", "balance équilibrée", st == 200 and tb.get("balanced") is True and all(int(tot[d]) == int(tot[c]) for d, c in pairs),
      "; ".join(f"{d}={tot[d]}/{tot[c]}" for d, c in pairs))
st, fs = call("GET", f"/api/v1/companies/{cid}/financial-statements", tokens["lecteur"], query=f"?fiscal_year_id={fy['id']}")
blob = json.dumps(fs) if st == 200 else ""
check("D05", "états financiers (lecteur)", st == 200, f"HTTP {st}")
check("D05", "aucun compte non affecté", '"unassigned": [' not in blob or '"unassigned": []' in blob)
for kind in ("trial-balance", "ledger", "financial-statements"):
    st, raw = call("GET", f"/api/v1/companies/{cid}/exports/{kind}", tokens["lecteur"], query=f"?fiscal_year_id={fy['id']}&format=xlsx")
    check("D05", f"export Excel {kind}", st == 200 and isinstance(raw, bytes) and raw[:2] == b"PK", f"HTTP {st}")

# D06 — import refusé au lecteur (aucun fichier accepté)
st, accs = call("GET", f"/api/v1/companies/{cid}/treasury/accounts", tokens["lecteur"])
fa = (accs["items"] if isinstance(accs, dict) else accs) if st == 200 else []
if fa:
    st, _ = call("POST", f"/api/v1/companies/{cid}/treasury/accounts/{fa[0]['id']}/statements", tokens["lecteur"],
                 raw=b"date;libelle;montant\n", ctype="text/csv")
    check("D06", "import de relevé refusé au lecteur", st in (403, 404), f"HTTP {st}")
else:
    check("D06", "comptes financiers lisibles", False, f"HTTP {st}")

# D07 — prévision 30/60/90, scénarios, refus 120
for h in (30, 60, 90):
    st, fc = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tokens["lecteur"], query=f"?horizon={h}")
    check("D07", f"prévision {h} j", st == 200 and isinstance(fc, dict) and len(fc.get("days", [])) == h,
          f"HTTP {st} statut={fc.get('status') if isinstance(fc, dict) else ''}")
for sc in ("PRUDENT", "OPTIMISTE"):
    st, _ = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tokens["lecteur"], query=f"?horizon=30&scenario={sc}")
    check("D07", f"scénario {sc}", st == 200, f"HTTP {st}")
st, _ = call("GET", f"/api/v1/companies/{cid}/cashflow/forecast", tokens["lecteur"], query="?horizon=120")
check("D07", "horizon 120 refusé", st == 422, f"HTTP {st}")

# D09 — administration plateforme refusée au dirigeant
st, _ = call("GET", "/api/v1/platform/module-clients", tokens["directeur"])
check("D09", "administration plateforme refusée au dirigeant", st in (403, 404), f"HTTP {st}")

# D10 — sans jeton, jeton invalide, dossier inexistant
st, _ = call("GET", f"/api/v1/companies/{cid}/entries")
check("D10", "sans jeton : 401", st == 401, f"HTTP {st}")
st, _ = call("GET", f"/api/v1/companies/{cid}/entries", "jeton-invalide")
check("D10", "jeton invalide : 401", st == 401, f"HTTP {st}")
st, _ = call("GET", f"/api/v1/companies/{uuid.uuid4()}", tokens["directeur"])
check("D10", "dossier inconnu : 404", st == 404, f"HTTP {st}")

for r in results:
    print("\t".join(r))
print("RESUME", sum(r[1] == "PASS" for r in results), "PASS /", len(results))
