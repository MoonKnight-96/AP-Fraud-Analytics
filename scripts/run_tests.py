"""
Run every test in sql/fraud_tests.sql against data/ap_fraud.db, save each
result to results/, and score the flags against the hidden answer key.

Standard library only.   Run from the project folder:  python3 scripts/run_tests.py
"""
import csv
import os
import re
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "ap_fraud.db")
SQL = os.path.join(ROOT, "sql", "fraud_tests.sql")
KEY = os.path.join(ROOT, "answer_key", "answer_key.csv")
OUT = os.path.join(ROOT, "results")
os.makedirs(OUT, exist_ok=True)

# test name -> (pattern in answer key, column holding the flagged entity, label)
SCORING = {
    "T1_duplicate_invoices": ("duplicate_invoice", None, "Duplicate invoices"),
    "T2_round_dollar_payments": ("round_dollar", "payment_id", "Round-dollar payments"),
    "T2b_round_dollar_excl_recurring": ("round_dollar", "payment_id", "Round-dollar, recurring contracts removed"),
    "T3_weekend_holiday_postings": ("weekend_holiday", "payment_id", "Weekend / holiday postings"),
    "T4_split_under_approval_limit": ("split_under_limit", "invoice_id", "Split invoices under approval limit"),
    "T5_vendor_employee_match": ("vendor_employee_match", "vendor_id", "Vendor matches employee bank/address"),
    "T6_paid_before_vendor_created": ("paid_before_vendor_created", "payment_id", "Paid before vendor was created"),
    "T7b_benford_by_vendor": ("benford_vendor", "vendor_id", "Benford first-digit test by vendor"),
}


def load_tests(path):
    text = open(path, encoding="utf-8").read()
    parts = re.split(r"^-- @test: (\S+)\s*$", text, flags=re.M)
    return [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def load_key(path):
    key = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            key.setdefault(r["pattern"], set()).add(str(r["entity_id"]))
    return key


def any_fraud_invoices(con, path):
    """Every invoice touched by any planted pattern (to see if a 'false positive' is other fraud)."""
    out = set()
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["entity_type"] == "invoice":
                out.add(str(r["entity_id"]))
            elif r["entity_type"] == "payment":
                out |= {str(x[0]) for x in con.execute("SELECT invoice_id FROM payments WHERE payment_id=?", (r["entity_id"],))}
            else:
                out |= {str(x[0]) for x in con.execute("SELECT invoice_id FROM invoices WHERE vendor_id=?", (r["entity_id"],))}
    return out


def main():
    con = sqlite3.connect(DB)
    key = load_key(KEY)
    any_fraud = any_fraud_invoices(con, KEY)
    pay_to_inv = {p: str(i) for p, i in con.execute("SELECT payment_id, invoice_id FROM payments")}
    summary = []
    for name, sql in load_tests(SQL):
        cur = con.execute(sql)
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        with open(os.path.join(OUT, name + ".csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        if name not in SCORING:
            print("%-34s %5d rows (informational)" % (name, len(rows)))
            continue
        pattern, col, label = SCORING[name]
        truth = key.get(pattern, set())
        recs = [dict(zip(cols, r)) for r in rows]
        if name == "T1_duplicate_invoices":
            # one row per pair; a pair is a hit if either invoice is a planted copy
            flagged = len(recs)
            hits = sum(1 for r in recs if str(r["suspect_invoice_id"]) in truth
                       or str(r["original_invoice_id"]) in truth)
            found = {str(r[c]) for r in recs for c in ("suspect_invoice_id", "original_invoice_id")} & truth
            fp_other = sum(1 for r in recs if not (str(r["suspect_invoice_id"]) in truth or str(r["original_invoice_id"]) in truth)
                           and str(r["suspect_invoice_id"]) in any_fraud)
            unit = "invoice pairs"
        else:
            if name == "T7b_benford_by_vendor":
                recs = [r for r in recs if r["result"] == "FLAG"]
            ids = {str(r[col]) for r in recs}
            flagged, hits, found = len(ids), len(ids & truth), ids & truth
            unit = {"payment_id": "payments", "invoice_id": "invoices", "vendor_id": "vendors"}[col]
            fps = ids - truth
            if col == "payment_id":
                fp_other = sum(1 for x in fps if pay_to_inv[x] in any_fraud)
            elif col == "invoice_id":
                fp_other = sum(1 for x in fps if x in any_fraud)
            else:
                fp_other = 0
        precision = hits / flagged if flagged else 0.0
        recall = len(found) / len(truth) if truth else 0.0
        summary.append({"test": name, "description": label, "unit": unit, "flagged": flagged,
                        "true_hits": hits, "false_positives": flagged - hits,
                        "fp_that_are_other_planted_fraud": fp_other, "planted": len(truth),
                        "precision": round(precision, 3), "recall": round(recall, 3)})
        print("%-34s flagged %4d %-13s hits %4d  precision %5.1f%%  recall %5.1f%%"
              % (name, flagged, unit, hits, 100 * precision, 100 * recall))

    with open(os.path.join(OUT, "test_summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)

    # One long table of every flagged invoice, handy for Power BI
    flags = []
    def add(test, invoice_ids, reason):
        for iid in invoice_ids:
            flags.append((test, iid, reason))
    q = lambda s: [r[0] for r in con.execute(s)]
    with open(os.path.join(OUT, "T1_duplicate_invoices.csv"), newline="") as f:
        add("Duplicate invoice", [r["suspect_invoice_id"] for r in csv.DictReader(f)], "same vendor, amount and near-identical number")
    for test, fname, reason in [("Round dollar", "T2b_round_dollar_excl_recurring", "exact $1,000 multiple, not a recurring contract"),
                                ("Weekend/holiday", "T3_weekend_holiday_postings", "posted on a non-business day"),
                                ("Paid before setup", "T6_paid_before_vendor_created", "payment dated before vendor creation")]:
        with open(os.path.join(OUT, fname + ".csv"), newline="") as f:
            add(test, [r["invoice_id"] for r in csv.DictReader(f)], reason)
    with open(os.path.join(OUT, "T4_split_under_approval_limit.csv"), newline="") as f:
        add("Split under limit", [r["invoice_id"] for r in csv.DictReader(f)], "clustered just under approver limit")
    for test, fname, reason in [("Vendor = employee", "T5_vendor_employee_match", "vendor shares bank or address with an employee")]:
        with open(os.path.join(OUT, fname + ".csv"), newline="") as f:
            vids = [r["vendor_id"] for r in csv.DictReader(f)]
        add(test, q("SELECT invoice_id FROM invoices WHERE vendor_id IN (%s)" % ",".join("'%s'" % v for v in vids)), reason)
    with open(os.path.join(OUT, "T7b_benford_by_vendor.csv"), newline="") as f:
        vids = [r["vendor_id"] for r in csv.DictReader(f) if r["result"] == "FLAG"]
    if vids:
        add("Benford vendor", q("SELECT invoice_id FROM invoices WHERE vendor_id IN (%s)" % ",".join("'%s'" % v for v in vids)),
            "vendor's amounts fail Benford first-digit test")

    detail = {r[0]: r[1:] for r in con.execute(
        "SELECT i.invoice_id, i.vendor_id, v.vendor_name, i.invoice_date, i.amount, i.approver_id, "
        "p.payment_id, p.payment_date, p.posted_by FROM invoices i JOIN vendors v USING (vendor_id) "
        "JOIN payments p ON p.invoice_id = i.invoice_id")}
    with open(os.path.join(OUT, "all_flags.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["test", "reason", "invoice_id", "vendor_id", "vendor_name", "invoice_date", "amount",
                    "approver_id", "payment_id", "payment_date", "posted_by"])
        for test, iid, reason in flags:
            w.writerow([test, reason, iid] + list(detail[int(iid)]))
    print("all_flags.csv: %d flag rows on %d distinct invoices" % (len(flags), len({str(f[1]) for f in flags})))


if __name__ == "__main__":
    main()
