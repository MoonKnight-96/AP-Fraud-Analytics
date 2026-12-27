"""
Data quality checks on data/ap_fraud.db, run before the fraud tests.

If the input is broken (missing keys, orphan records, bad dates), the fraud
tests can miss things or flag noise, so I check the data first. Each check
counts the rows that fail it. A FAIL means the data needs fixing before the
results can be trusted; a WARN is worth a look but does not block the run.

Standard library only.   Run from the project folder:  python3 scripts/data_quality_checks.py
Exits with code 1 if any FAIL check finds rows.
"""
import csv
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "ap_fraud.db")
OUT = os.path.join(ROOT, "results")

# (check name, severity, SQL that returns the failing rows)
CHECKS = [
    # Completeness: key fields must be filled in
    ("vendors: missing id, name or bank account", "FAIL",
     "SELECT vendor_id FROM vendors WHERE vendor_id IS NULL OR TRIM(vendor_id) = '' "
     "OR vendor_name IS NULL OR TRIM(vendor_name) = '' OR bank_account IS NULL OR TRIM(bank_account) = ''"),
    ("employees: missing id or name", "FAIL",
     "SELECT employee_id FROM employees WHERE employee_id IS NULL OR TRIM(employee_id) = '' "
     "OR full_name IS NULL OR TRIM(full_name) = ''"),
    # Most staff have no approval authority (blank tier). Anyone who approved an invoice must have one.
    ("invoices: approved by someone with no approval tier", "FAIL",
     "SELECT i.invoice_id FROM invoices i JOIN employees e ON e.employee_id = i.approver_id "
     "WHERE e.approval_tier IS NULL OR TRIM(e.approval_tier) = ''"),
    ("invoices: missing vendor, number, date, amount or approver", "FAIL",
     "SELECT invoice_id FROM invoices WHERE vendor_id IS NULL OR invoice_number IS NULL "
     "OR TRIM(invoice_number) = '' OR invoice_date IS NULL OR amount IS NULL OR approver_id IS NULL"),
    ("payments: missing invoice, date, amount or poster", "FAIL",
     "SELECT payment_id FROM payments WHERE invoice_id IS NULL OR payment_date IS NULL "
     "OR amount IS NULL OR posted_by IS NULL"),

    # Uniqueness: one row per primary key
    ("vendors: duplicate vendor_id", "FAIL",
     "SELECT vendor_id FROM vendors GROUP BY vendor_id HAVING COUNT(*) > 1"),
    ("employees: duplicate employee_id", "FAIL",
     "SELECT employee_id FROM employees GROUP BY employee_id HAVING COUNT(*) > 1"),
    ("invoices: duplicate invoice_id", "FAIL",
     "SELECT invoice_id FROM invoices GROUP BY invoice_id HAVING COUNT(*) > 1"),
    ("payments: duplicate payment_id", "FAIL",
     "SELECT payment_id FROM payments GROUP BY payment_id HAVING COUNT(*) > 1"),
    ("payments: more than one payment per invoice", "WARN",
     "SELECT invoice_id FROM payments GROUP BY invoice_id HAVING COUNT(*) > 1"),

    # Referential integrity: every foreign key points to a real record
    ("invoices: vendor not in vendor master", "FAIL",
     "SELECT i.invoice_id FROM invoices i LEFT JOIN vendors v USING (vendor_id) WHERE v.vendor_id IS NULL"),
    ("invoices: approver not in employee master", "FAIL",
     "SELECT i.invoice_id FROM invoices i LEFT JOIN employees e ON e.employee_id = i.approver_id "
     "WHERE e.employee_id IS NULL"),
    ("payments: invoice not found", "FAIL",
     "SELECT p.payment_id FROM payments p LEFT JOIN invoices i USING (invoice_id) WHERE i.invoice_id IS NULL"),
    ("payments: vendor differs from the invoice's vendor", "FAIL",
     "SELECT p.payment_id FROM payments p JOIN invoices i USING (invoice_id) WHERE p.vendor_id <> i.vendor_id"),
    ("employees: approval tier not in approval_limits", "FAIL",
     "SELECT e.employee_id FROM employees e LEFT JOIN approval_limits a USING (approval_tier) "
     "WHERE TRIM(COALESCE(e.approval_tier, '')) <> '' AND a.approval_tier IS NULL"),
    ("employees: approval limit differs from the approval matrix", "FAIL",
     "SELECT e.employee_id FROM employees e JOIN approval_limits a USING (approval_tier) "
     "WHERE ABS(e.approval_limit - a.limit_amount) > 0.005"),

    # Validity: dates parse, amounts make sense
    ("invoices: date not a valid YYYY-MM-DD", "FAIL",
     "SELECT invoice_id FROM invoices WHERE date(invoice_date) IS NULL OR date(invoice_date) <> invoice_date"),
    ("payments: date not a valid YYYY-MM-DD", "FAIL",
     "SELECT payment_id FROM payments WHERE date(payment_date) IS NULL OR date(payment_date) <> payment_date"),
    ("vendors: created date not a valid YYYY-MM-DD", "FAIL",
     "SELECT vendor_id FROM vendors WHERE date(created_date) IS NULL OR date(created_date) <> created_date"),
    ("invoices: amount zero or negative", "FAIL",
     "SELECT invoice_id FROM invoices WHERE amount <= 0"),
    ("payments: amount zero or negative", "FAIL",
     "SELECT payment_id FROM payments WHERE amount <= 0"),
    ("payments: amount differs from the invoice amount", "WARN",
     "SELECT p.payment_id FROM payments p JOIN invoices i USING (invoice_id) WHERE ABS(p.amount - i.amount) > 0.005"),
    ("payments: paid before the invoice date", "WARN",
     "SELECT p.payment_id FROM payments p JOIN invoices i USING (invoice_id) WHERE p.payment_date < i.invoice_date"),
    ("invoices: dated outside FY2025", "WARN",
     "SELECT invoice_id FROM invoices WHERE invoice_date < '2025-01-01' OR invoice_date > '2025-12-31'"),
]


def run_checks(db_path=DB):
    """Return a list of (check, severity, rows failing) for every check."""
    con = sqlite3.connect(db_path)
    out = []
    for name, severity, sql in CHECKS:
        out.append((name, severity, len(con.execute(sql).fetchall())))
    con.close()
    return out


def main():
    results = run_checks()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "data_quality_report.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["check", "severity", "rows_failing", "status"])
        for name, severity, n in results:
            w.writerow([name, severity, n, "PASS" if n == 0 else severity])
    failed = 0
    for name, severity, n in results:
        status = "PASS" if n == 0 else severity
        failed += status == "FAIL"
        print("%-4s  %-58s %5d rows" % (status, name, n))
    print("\n%d checks, %d failed. Report saved to results/data_quality_report.csv" % (len(results), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
