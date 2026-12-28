"""
Build docs/data.json and docs/sample_invoices.csv for the web dashboard.

The dashboard (docs/index.html) is a static page, so it can't run SQL or
Python. This script packs the results it shows into one JSON file: the test
summary, flag counts, Benford tables, every invoice's amount and anomaly
score, and a review queue with a drafted case note for each item.

Standard library only. Run from the project folder after scripts/run_tests.py
and ml/ml_layer.py:   python3 scripts/build_dashboard_data.py
"""
import csv
import importlib.util
import json
import math
import os
import sqlite3
from collections import Counter, defaultdict
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
ML = os.path.join(RES, "ml")
DOCS = os.path.join(ROOT, "docs")
DB = os.path.join(ROOT, "data", "ap_fraud.db")
KEY = os.path.join(ROOT, "answer_key", "answer_key.csv")

spec = importlib.util.spec_from_file_location("run_tests", os.path.join(ROOT, "scripts", "run_tests.py"))
run_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_tests)


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return x
    return int(v) if v.is_integer() and "." not in str(x) else v


def cap(t):
    return t[:1].upper() + t[1:]


con = sqlite3.connect(DB)
planted = run_tests.any_fraud_invoices(con, KEY)
pattern_of = defaultdict(set)  # invoice -> planted pattern names
for r in read(KEY):
    if r["entity_type"] == "invoice":
        ids = [r["entity_id"]]
    elif r["entity_type"] == "payment":
        ids = [str(x[0]) for x in con.execute("SELECT invoice_id FROM payments WHERE payment_id=?", (r["entity_id"],))]
    else:
        ids = [str(x[0]) for x in con.execute("SELECT invoice_id FROM invoices WHERE vendor_id=?", (r["entity_id"],))]
    for i in ids:
        pattern_of[i].add(r["pattern"])

holidays = {r[0]: r[1] for r in con.execute("SELECT holiday_date, holiday_name FROM holidays")}
scored = read(os.path.join(ML, "scored_invoices.csv"))
feats = {r["invoice_id"]: r for r in read(os.path.join(ML, "features.csv"))}

# vendor + amount -> number of different payment months (for fixed-fee contracts)
months = defaultdict(set)
for r in scored:
    months[(r["vendor_id"], r["amount"])].add(r["payment_date"][:7])


def note(r):
    """Same template as ml/ml_layer.py, written out per invoice."""
    x = {k: float(v) for k, v in feats[r["invoice_id"]].items() if k != "invoice_id"}
    hits = r["rule_hits"]
    why, steps = [], []
    if x["vendor_matches_employee"]:
        why.append("the vendor's bank account or street address matches an employee record")
    if x["vendor_age_days_at_payment"] < 0:
        why.append("the payment went out %d days before the vendor was set up" % -x["vendor_age_days_at_payment"])
    if x["offday_payment"]:
        d = r["payment_date"]
        day = "holiday" if d in holidays else date.fromisoformat(d).strftime("%A")
        why.append("it was posted on a %s, outside the Tuesday/Thursday check run" % day)
    if x["round_1000"]:
        why.append("the amount is an exact multiple of $1,000")
        n = len(months[(r["vendor_id"], r["amount"])])
        if n >= 6:
            why.append("but this vendor is paid the same amount in %d different months, which points to a "
                       "fixed-fee contract; confirm the contract and clear it" % n)
    if 0.9 <= x["near_limit_ratio"] < 1 and x["same_approver_vendor_7d"] >= 1:
        why.append("it is %.0f%% of the approver's limit, with %d other invoice(s) from this vendor approved by "
                   "the same person within a week" % (100 * x["near_limit_ratio"], x["same_approver_vendor_7d"]))
    if x["vendor_benford_mad"] > 0.05:
        why.append("this vendor's amounts do not follow the usual first-digit pattern (Benford MAD %.3f)"
                   % x["vendor_benford_mad"])
    if "Duplicate" in hits:
        why.append("an invoice with the same amount and a near-identical number was already paid")
    if abs(x["amount_vs_vendor_median"]) > 0.7:
        why.append("the amount is %.1fx this vendor's usual invoice" % (10 ** x["amount_vs_vendor_median"]))
    if not why:
        why.append("its combination of amount, timing and approval pattern is unusual for this vendor")
    if x["vendor_matches_employee"] or x["vendor_age_days_at_payment"] < 0:
        steps.append("pull the vendor setup form and who approved it; confirm the vendor exists (registration, phone, site)")
    if "Duplicate" in hits:
        steps.append("compare both invoices to the PO and receiving record and ask the vendor for a statement")
    if x["offday_payment"]:
        steps.append("check the system log for who released the payment and from where")
    if 0.9 <= x["near_limit_ratio"] < 1:
        steps.append("add up the related invoices and check whether they belong to one purchase")
    steps.append("trace the payment to the bank statement and confirm goods or services were received")
    return cap("; ".join(why)) + ".", cap("; ".join(steps)) + ".", x


# Review queue: every rule hit, plus the 100 most unusual invoices no rule caught
flagged = [r for r in scored if r["rule_hits"]]
model_only = sorted((r for r in scored if not r["rule_hits"]), key=lambda r: int(r["anomaly_rank"]))[:100]
queue = []
for r in flagged + model_only:
    why, steps, x = note(r)
    queue.append({
        "invoice_id": int(r["invoice_id"]), "vendor_id": r["vendor_id"], "vendor_name": r["vendor_name"],
        "invoice_number": r["invoice_number"], "invoice_date": r["invoice_date"], "amount": float(r["amount"]),
        "approver_id": r["approver_id"], "payment_id": r["payment_id"], "payment_date": r["payment_date"],
        "posted_by": r["posted_by"], "rule_hits": [h.strip() for h in r["rule_hits"].split(";") if h.strip()],
        "anomaly_score": float(r["anomaly_score"]), "anomaly_rank": int(r["anomaly_rank"]),
        "supervised_prob": float(r["supervised_prob"]),
        "planted": r["invoice_id"] in planted, "planted_patterns": sorted(pattern_of.get(r["invoice_id"], [])),
        "days_to_pay": int(x["days_to_pay"]), "vendor_age_days": int(x["vendor_age_days_at_payment"]),
        "near_limit_ratio": round(x["near_limit_ratio"], 3),
        "why": why, "next_steps": steps,
    })

spend = sum(float(r["amount"]) for r in scored)
flag_ids = {r["invoice_id"] for r in flagged}
flag_counts = Counter(r["test"] for r in read(os.path.join(RES, "all_flags.csv")))

data = {
    "company": "Bluebonnet Fabrication Co. (fictional), FY2025",
    "summary": {
        "invoices": len(scored), "spend": round(spend, 2),
        "planted_invoices": len(planted),
        "planted_dollars": round(sum(float(r["amount"]) for r in scored if r["invoice_id"] in planted), 2),
        "flagged_invoices": len(flag_ids),
        "flagged_dollars": round(sum(float(r["amount"]) for r in flagged), 2),
        "flagged_true": len(flag_ids & planted),
    },
    "tests": [{k: num(v) for k, v in r.items()} for r in read(os.path.join(RES, "test_summary.csv"))],
    "flags_by_test": sorted(flag_counts.items(), key=lambda kv: -kv[1]),
    "benford": [{k: num(v) for k, v in r.items()} for r in read(os.path.join(RES, "T7_benford_first_digit_overall.csv"))],
    "benford_vendors": [{k: num(v) for k, v in r.items()} for r in read(os.path.join(RES, "T7b_benford_by_vendor.csv"))],
    "model_metrics": [{k: num(v) for k, v in r.items()} for r in read(os.path.join(ML, "model_metrics.csv"))],
    "iforest_by_pattern": [{k: num(v) for k, v in r.items()} for r in read(os.path.join(ML, "iforest_vs_rules_by_pattern.csv"))],
    # one row per invoice: [invoice_id, amount, anomaly_score, any rule hit, planted]
    "points": [[int(r["invoice_id"]), float(r["amount"]), float(r["anomaly_score"]),
                1 if r["rule_hits"] else 0, 1 if r["invoice_id"] in planted else 0] for r in scored],
    "queue": queue,
}

os.makedirs(DOCS, exist_ok=True)
with open(os.path.join(DOCS, "data.json"), "w", encoding="utf-8") as f:
    json.dump(data, f, separators=(",", ":"))

# A sample file for the "test your own file" section: one row per invoice with
# its payment date and the approver's limit, so every browser test can run.
rows = con.execute(
    "SELECT i.invoice_id, i.vendor_id, v.vendor_name, i.invoice_number, i.invoice_date, i.amount, "
    "i.approver_id, e.approval_limit, p.payment_date FROM invoices i "
    "JOIN vendors v USING (vendor_id) JOIN employees e ON e.employee_id = i.approver_id "
    "JOIN payments p ON p.invoice_id = i.invoice_id ORDER BY i.invoice_id").fetchall()
with open(os.path.join(DOCS, "sample_invoices.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["invoice_id", "vendor_id", "vendor_name", "invoice_number", "invoice_date", "amount",
                "approver_id", "approval_limit", "payment_date"])
    w.writerows(rows)

print("docs/data.json: %d review items, %d invoices; docs/sample_invoices.csv: %d rows"
      % (len(queue), len(scored), len(rows)))
