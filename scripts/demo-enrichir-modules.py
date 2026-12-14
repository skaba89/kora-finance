"""Complète le dossier fictif Djouma d'une pile DEMO pour les modules analytique, immobilisations et
paie (simulation), par l'API du produit, comme le ferait le comptable à l'écran. Idempotent.

Aucune écriture comptable n'est créée ni modifiée : ventilations analytiques stockées à part,
immobilisations et salariés en gestion, bulletins de paie en SIMULATION non finalisés.
Données entièrement fictives ; montants en GNF, chaînes d'entiers.

Usage : DEMO_PW=… python scripts/demo-enrichir-modules.py <url_api>
"""

import json
import os
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")

SITES = (("KAL", "Siège Kaloum"), ("MAT", "Dépôt Matoto"), ("KIN", "Agence Kindia"))
IMMOBILISATIONS = (  # code, libellé, coût, acquisition, périodes, valeur résiduelle
    ("VEH-001", "Camionnette de livraison (fictive)", "280000000", "2026-02-15", 5, "0"),
    ("INF-001", "Parc informatique du siège (fictif)", "24000000", "2026-03-01", 3, "0"),
    ("MOB-001", "Rayonnages du dépôt de Matoto (fictifs)", "45000000", "2026-01-10", 10, "0"),
)
SALARIES = (  # matricule, nom, poste, service, embauche, salaire de base
    ("DJ-001", "Mariama Camara", "Responsable administrative et financière", "Direction", "2024-03-01", "6500000"),
    ("DJ-002", "Ibrahima Touré", "Chef de dépôt", "Logistique", "2024-09-15", "4200000"),
    ("DJ-003", "Kadiatou Bah", "Commerciale", "Ventes", "2025-06-01", "3100000"),
    ("DJ-004", "Ousmane Keïta", "Chauffeur-livreur", "Logistique", "2026-01-05", "2200000"),
)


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


def items(body):
    return body["items"] if isinstance(body, dict) and "items" in body else body


def ok(st, b, what):
    if st not in (200, 201):
        sys.exit(f"ÉCHEC {what} : HTTP {st} {str(b)[:300]}")


st, b = call("POST", "/api/v1/auth/login", body={"email": "comptable@demo.kora.gn", "password": os.environ["DEMO_PW"]})
ok(st, b, "connexion comptable")
tok = b["access_token"]
st, comps = call("GET", "/api/v1/companies", tok)
cid = next((c.get("id") or c["company"]["id"]) for c in items(comps) if "Djouma" in json.dumps(c, ensure_ascii=False))
base = f"/api/v1/companies/{cid}"
st, fys = call("GET", f"{base}/fiscal-years", tok)
fy = next(f for f in items(fys) if f.get("status") == "OPEN")

# --- Analytique : axe SITE, trois valeurs, ventilation des lignes en attente
st, axes = call("GET", f"{base}/analytics/axes", tok)
ok(st, axes, "liste des axes")
axis = next((a for a in items(axes) if a["code"] == "SITE"), None)
if axis is None:
    st, axis = call("POST", f"{base}/analytics/axes", tok, body={"code": "SITE", "label": "Site"})
    ok(st, axis, "création de l'axe SITE")
st, values = call("GET", f"{base}/analytics/axes/{axis['id']}/values", tok)
known = {v["code"]: v for v in items(values)}
for code, label in SITES:
    if code not in known:
        st, v = call("POST", f"{base}/analytics/axes/{axis['id']}/values", tok, body={"code": code, "label": label})
        ok(st, v, f"valeur {code}")
        known[code] = v
st, lines = call("GET", f"{base}/analytics/lines", tok,
                 query=f"?fiscal_year_id={fy['id']}&axis_id={axis['id']}&pending_only=true&limit=200")
ok(st, lines, "lignes analytiques")
pending = items(lines)
# Répartition déterministe : une ligne sur trois partagée entre siège et dépôt, les autres par site.
order = [known["KAL"]["id"], known["MAT"]["id"], known["KIN"]["id"]]
done = 0
for i, line in enumerate(pending):
    if i % 3 == 0:
        weights = [{"value_id": order[0], "weight": 60}, {"value_id": order[1], "weight": 40}]
    else:
        weights = [{"value_id": order[i % 3], "weight": 100}]
    st, b = call("POST", f"{base}/analytics/axes/{axis['id']}/lines/{line['line_id']}/allocation", tok, body={"weights": weights})
    ok(st, b, f"ventilation de la ligne {i}")
    done += 1
print(f"analytique : axe SITE, {len(known)} sites, {done} ligne(s) ventilée(s) sur {len(pending)} en attente")

# --- Analytique par centre (vue par défaut de l'écran) : mêmes sites, même répartition
st, centers = call("GET", f"{base}/analytics/centers", tok)
ok(st, centers, "liste des centres")
by_code = {c["code"]: c for c in items(centers)}
for code, label in SITES:
    if f"SITE-{code}" not in by_code:
        st, c = call("POST", f"{base}/analytics/centers", tok, body={"code": f"SITE-{code}", "label": label})
        ok(st, c, f"centre SITE-{code}")
        by_code[f"SITE-{code}"] = c
st, lines = call("GET", f"{base}/analytics/lines", tok, query=f"?fiscal_year_id={fy['id']}&pending_only=true&limit=200")
ok(st, lines, "lignes à ventiler par centre")
pending = items(lines)
corder = [by_code[f"SITE-{c}"]["id"] for c, _ in SITES]
for i, line in enumerate(pending):
    if i % 3 == 0:
        weights = [{"center_id": corder[0], "weight": 60}, {"center_id": corder[1], "weight": 40}]
    else:
        weights = [{"center_id": corder[i % 3], "weight": 100}]
    st, b = call("POST", f"{base}/analytics/lines/{line['line_id']}/allocation", tok, body={"weights": weights})
    ok(st, b, f"ventilation par centre de la ligne {i}")
print(f"analytique : {len(SITES)} centres, {len(pending)} ligne(s) ventilée(s) par centre")

# --- Immobilisations
st, assets = call("GET", f"{base}/fixed-assets", tok)
ok(st, assets, "liste des immobilisations")
codes = {a["code"] for a in items(assets)}
for code, label, cost, acquired, periods, residual in IMMOBILISATIONS:
    if code in codes:
        continue
    st, a = call("POST", f"{base}/fixed-assets", tok, body={"code": code, "label": label, "cost": cost,
                                                            "acquired_on": acquired, "periods": periods, "residual": residual})
    ok(st, a, f"immobilisation {code}")
st, summary = call("GET", f"{base}/fixed-assets/summary", tok)
print("immobilisations :", len(IMMOBILISATIONS), "fiches ; synthèse", json.dumps(summary, ensure_ascii=False)[:200])

# --- Paie (simulation) : salariés, contrats CDI, campagne de novembre non finalisée
st, emps = call("GET", f"{base}/payroll/employees", tok)
ok(st, emps, "liste des salariés")
by_mat = {e["matricule"]: e for e in items(emps)}
for mat, name, job, dept, hired, salary in SALARIES:
    if mat in by_mat:
        continue
    st, e = call("POST", f"{base}/payroll/employees", tok, body={"matricule": mat, "full_name": name, "job_title": job,
                                                                 "department": dept, "hired_on": hired})
    ok(st, e, f"salarié {mat}")
    st, c = call("POST", f"{base}/payroll/employees/{e['id']}/contracts", tok,
                 body={"kind": "CDI", "base_salary": salary, "starts_on": hired})
    ok(st, c, f"contrat {mat}")
st, runs = call("GET", f"{base}/payroll/runs", tok)
ok(st, runs, "liste des campagnes")
run = next((r for r in items(runs) if r.get("period") == "2026-11-01" and r.get("status") != "CANCELLED"), None)
if run is None:
    st, run = call("POST", f"{base}/payroll/runs", tok, body={"year": 2026, "month": 11})
    ok(st, run, "campagne de paie 11/2026")
print("paie (simulation) :", len(SALARIES), "salariés ; campagne 11/2026 statut", run.get("status"))
