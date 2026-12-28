"""
Tests for the project. They check two things:

  1. The input data passes the data quality checks, and the checks really do
     catch bad data when I break a copy of the database on purpose.
  2. Each fraud test in sql/fraud_tests.sql still finds every planted item in
     the answer key, with the same number of flags as in the README. If I change
     a query and a number moves, a test fails and I know to look.

Run from the project folder:  python3 -m pytest -q
"""
import csv
import importlib.util
import os
import shutil
import sqlite3

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "ap_fraud.db")


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "scripts", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


run_tests = load_script("run_tests")
dq = load_script("data_quality_checks")

TESTS = dict(run_tests.load_tests(run_tests.SQL))
KEY = run_tests.load_key(run_tests.KEY)

# test -> (flags expected, true hits expected); these are the numbers in the README
EXPECTED = {
    "T2_round_dollar_payments": (59, 35),
    "T2b_round_dollar_excl_recurring": (35, 35),
    "T3_weekend_holiday_postings": (31, 28),
    "T4_split_under_approval_limit": (42, 32),
    "T5_vendor_employee_match": (4, 3),
    "T6_paid_before_vendor_created": (7, 7),
    "T7b_benford_by_vendor": (1, 1),
}


@pytest.fixture(scope="module")
def con():
    c = sqlite3.connect(DB)
    yield c
    c.close()


def query(con, name):
    cur = con.execute(TESTS[name])
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


# ---------------------------------------------------------- data quality
def test_data_quality_checks_pass():
    failed = [(name, n) for name, sev, n in dq.run_checks(DB) if sev == "FAIL" and n > 0]
    assert failed == []


def test_data_quality_checks_catch_bad_data(tmp_path):
    bad = tmp_path / "bad.db"
    shutil.copy(DB, bad)
    c = sqlite3.connect(bad)
    # an invoice for a vendor that does not exist, and a negative payment
    c.execute("INSERT INTO invoices (invoice_id, vendor_id, invoice_number, invoice_date, amount, approver_id) "
              "SELECT MAX(invoice_id) + 1, 'V-NOPE', 'X-1', '2025-06-30', 100.0, approver_id FROM invoices")
    c.execute("UPDATE payments SET amount = -amount WHERE payment_id = (SELECT MIN(payment_id) FROM payments)")
    c.commit()
    c.close()
    failing = {name for name, sev, n in dq.run_checks(str(bad)) if sev == "FAIL" and n > 0}
    assert "invoices: vendor not in vendor master" in failing
    assert "payments: amount zero or negative" in failing


# ----------------------------------------------------------- fraud tests
def test_every_test_in_sql_file_runs(con):
    assert len(TESTS) == 10
    for name in TESTS:
        con.execute(TESTS[name]).fetchall()


def test_duplicate_invoices(con):
    rows = query(con, "T1_duplicate_invoices")
    truth = KEY["duplicate_invoice"]
    found = {str(r["suspect_invoice_id"]) for r in rows} | {str(r["original_invoice_id"]) for r in rows}
    assert len(rows) == 20
    assert truth <= found


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_flags_and_recall(con, name):
    pattern, col, _ = run_tests.SCORING[name]
    rows = query(con, name)
    if name == "T7b_benford_by_vendor":
        rows = [r for r in rows if r["result"] == "FLAG"]
    ids = {str(r[col]) for r in rows}
    truth = KEY[pattern]
    flagged, hits = EXPECTED[name]
    assert len(ids) == flagged
    assert len(ids & truth) == hits
    assert truth <= ids, "missed planted items: %s" % sorted(truth - ids)


def test_offday_postings_point_to_one_user(con):
    rows = query(con, "T3_weekend_holiday_postings")
    planted = [r for r in rows if str(r["payment_id"]) in KEY["weekend_holiday"]]
    assert len({r["posted_by"] for r in planted}) == 1


def test_normal_amounts_follow_benford(con):
    rows = query(con, "T7_benford_first_digit_overall")
    assert len(rows) == 9
    mad = sum(abs(float(r["actual_share"]) - float(r["expected_share"])) for r in rows) / 9
    assert mad < 0.006  # Nigrini "close conformity"


# ------------------------------------------------------------- dashboard
def test_dashboard_data_matches_results():
    import json
    with open(os.path.join(ROOT, "docs", "data.json"), encoding="utf-8") as f:
        d = json.load(f)
    s = d["summary"]
    assert (s["invoices"], s["flagged_invoices"], s["flagged_true"], s["planted_invoices"]) == (5781, 283, 254, 254)
    assert len(d["points"]) == 5781
    assert sum(1 for q in d["queue"] if q["rule_hits"]) == 283
    assert all(q["why"] and q["next_steps"] for q in d["queue"])
