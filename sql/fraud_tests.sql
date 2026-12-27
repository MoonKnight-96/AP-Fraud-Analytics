-- =====================================================================
-- Accounts-payable fraud analytics: test library
-- Database: data/ap_fraud.db (SQLite 3.25+; standard SQL, easy to port)
--
-- Each test starts with a line "-- @test: <name>" so scripts/run_tests.py
-- can run them one by one. You can also paste any single test into
-- sqlite3, DB Browser for SQLite, or any SQL client.
--
-- Tables: vendors, employees, invoices, payments, approval_limits, holidays
-- =====================================================================


-- @test: T1_duplicate_invoices
-- Same vendor, same amount, invoice numbers that are identical once you
-- strip formatting (dashes, spaces, leading zeros, letter O typed for
-- zero) or that differ only by a 1-2 character suffix such as "-1" or "A".
-- Both invoices dated within 60 days of each other.
-- Why it matters: duplicate payments are the most common AP loss, and a
-- resubmitted invoice with a tweaked number slips past an exact-match check.
WITH norm AS (
    SELECT i.invoice_id, i.vendor_id, i.invoice_number, i.invoice_date, i.amount,
           LTRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
               UPPER(i.invoice_number), '-', ''), ' ', ''), '/', ''), '.', ''), 'O', '0'), '0') AS inv_norm
    FROM invoices i
)
SELECT a.vendor_id,
       a.invoice_id      AS original_invoice_id,
       a.invoice_number  AS original_number,
       b.invoice_id      AS suspect_invoice_id,
       b.invoice_number  AS suspect_number,
       b.amount,
       a.invoice_date    AS original_date,
       b.invoice_date    AS suspect_date
FROM norm a
JOIN norm b
  ON  a.vendor_id = b.vendor_id
  AND a.amount    = b.amount
  AND a.invoice_id <> b.invoice_id
  AND (b.inv_norm = a.inv_norm
       OR b.inv_norm LIKE a.inv_norm || '_'
       OR b.inv_norm LIKE a.inv_norm || '__')
  AND ABS(JULIANDAY(b.invoice_date) - JULIANDAY(a.invoice_date)) <= 60
  -- list each pair once: the suffixed number is the suspect; for an exact
  -- normalized match, the later invoice (then higher id) is the suspect
  AND (LENGTH(b.inv_norm) > LENGTH(a.inv_norm)
       OR (b.inv_norm = a.inv_norm
           AND (b.invoice_date > a.invoice_date
                OR (b.invoice_date = a.invoice_date AND b.invoice_id > a.invoice_id))))
ORDER BY b.amount DESC;


-- @test: T2_round_dollar_payments
-- Payments in exact multiples of $1,000. Real invoices for goods carry tax,
-- freight and odd unit prices; made-up invoices tend to be round.
-- This is a weak signal on its own: fixed-fee contracts (rent, retainers)
-- are round too. T2b shows how to remove that noise.
SELECT p.payment_id, p.invoice_id, p.vendor_id, v.vendor_name,
       p.payment_date, p.amount, i.description
FROM payments p
JOIN vendors  v ON v.vendor_id = p.vendor_id
JOIN invoices i ON i.invoice_id = p.invoice_id
WHERE p.amount >= 1000
  AND p.amount = CAST(p.amount AS INTEGER)
  AND CAST(p.amount AS INTEGER) % 1000 = 0
ORDER BY p.amount DESC;


-- @test: T2b_round_dollar_excl_recurring
-- Same test, but drops vendors billed the same round amount in 6 or more
-- different months (a fixed-fee contract an investigator would confirm once
-- and then exclude).
WITH round_pay AS (
    SELECT p.*, STRFTIME('%Y-%m', p.payment_date) AS ym
    FROM payments p
    WHERE p.amount >= 1000
      AND p.amount = CAST(p.amount AS INTEGER)
      AND CAST(p.amount AS INTEGER) % 1000 = 0
),
recurring AS (
    SELECT vendor_id, amount
    FROM round_pay
    GROUP BY vendor_id, amount
    HAVING COUNT(DISTINCT ym) >= 6
)
SELECT r.payment_id, r.invoice_id, r.vendor_id, v.vendor_name, r.payment_date, r.amount
FROM round_pay r
JOIN vendors v ON v.vendor_id = r.vendor_id
LEFT JOIN recurring c ON c.vendor_id = r.vendor_id AND c.amount = r.amount
WHERE c.vendor_id IS NULL
ORDER BY r.amount DESC;


-- @test: T3_weekend_holiday_postings
-- Payments posted on a Saturday, Sunday or company holiday. The check run is
-- Tuesday/Thursday, so off-day postings bypass normal review.
SELECT p.payment_id, p.invoice_id, p.vendor_id, p.payment_date,
       CASE STRFTIME('%w', p.payment_date) WHEN '0' THEN 'Sunday'
                                           WHEN '6' THEN 'Saturday'
                                           ELSE 'Holiday' END AS day_type,
       h.holiday_name, p.amount, p.method, p.posted_by, e.full_name AS posted_by_name
FROM payments p
LEFT JOIN holidays  h ON h.holiday_date = p.payment_date
LEFT JOIN employees e ON e.employee_id = p.posted_by
WHERE STRFTIME('%w', p.payment_date) IN ('0', '6')
   OR h.holiday_date IS NOT NULL
ORDER BY p.payment_date;


-- @test: T3b_offday_postings_by_user
-- Who posts the off-day payments? A concentration on one user is the lead.
SELECT p.posted_by, e.full_name, COUNT(*) AS offday_payments, ROUND(SUM(p.amount), 2) AS offday_amount
FROM payments p
LEFT JOIN holidays  h ON h.holiday_date = p.payment_date
LEFT JOIN employees e ON e.employee_id = p.posted_by
WHERE STRFTIME('%w', p.payment_date) IN ('0', '6') OR h.holiday_date IS NOT NULL
GROUP BY p.posted_by, e.full_name
ORDER BY offday_payments DESC;


-- @test: T4_split_under_approval_limit
-- Two or more invoices from the same vendor, approved by the same person
-- within 7 days, each between 90% and 100% of that approver's limit, that
-- together exceed the limit. Classic way to avoid sending a purchase to the
-- next approval level.
WITH band AS (
    SELECT i.invoice_id, i.vendor_id, i.approver_id, i.invoice_date, i.amount, e.approval_limit
    FROM invoices i
    JOIN employees e ON e.employee_id = i.approver_id
    WHERE i.amount >= 0.90 * e.approval_limit
      AND i.amount <  e.approval_limit
),
clusters AS (
    SELECT a.invoice_id,
           COUNT(*)      AS invoices_in_window,
           SUM(b.amount) AS window_total
    FROM band a
    JOIN band b
      ON  a.vendor_id   = b.vendor_id
      AND a.approver_id = b.approver_id
      AND ABS(JULIANDAY(a.invoice_date) - JULIANDAY(b.invoice_date)) <= 7
    GROUP BY a.invoice_id
)
SELECT b.invoice_id, b.vendor_id, b.approver_id, b.invoice_date, b.amount,
       b.approval_limit, c.invoices_in_window, ROUND(c.window_total, 2) AS window_total
FROM band b
JOIN clusters c ON c.invoice_id = b.invoice_id
WHERE c.invoices_in_window >= 2
  AND c.window_total > b.approval_limit
ORDER BY b.approver_id, b.vendor_id, b.invoice_date;


-- @test: T5_vendor_employee_match
-- Vendors whose bank account, or street address (after standardizing case,
-- punctuation and street suffixes), matches an employee's. Suite and
-- apartment numbers are ignored on purpose, so a shared building also shows
-- up and has to be cleared by hand.
WITH addr AS (
    SELECT 'V' AS kind, vendor_id AS id, bank_account, zip,
           TRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
               UPPER(address_line1), '.', ''), ',', ''),
               ' DRIVE', ' DR'), ' STREET', ' ST'), ' AVENUE', ' AVE'),
               ' LANE', ' LN'), ' ROAD', ' RD'), ' BOULEVARD', ' BLVD')) AS street
    FROM vendors
    UNION ALL
    SELECT 'E', employee_id, bank_account, zip,
           TRIM(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
               UPPER(address_line1), '.', ''), ',', ''),
               ' DRIVE', ' DR'), ' STREET', ' ST'), ' AVENUE', ' AVE'),
               ' LANE', ' LN'), ' ROAD', ' RD'), ' BOULEVARD', ' BLVD'))
    FROM employees
)
SELECT v.id AS vendor_id, vn.vendor_name, e.id AS employee_id, em.full_name, em.job_title,
       CASE WHEN v.bank_account = e.bank_account AND v.street = e.street AND v.zip = e.zip THEN 'bank + address'
            WHEN v.bank_account = e.bank_account THEN 'bank account'
            ELSE 'address' END AS match_type,
       (SELECT COUNT(*) FROM payments p WHERE p.vendor_id = v.id)                  AS payment_count,
       (SELECT ROUND(SUM(amount), 2) FROM payments p WHERE p.vendor_id = v.id)     AS total_paid
FROM addr v
JOIN addr e
  ON v.kind = 'V' AND e.kind = 'E'
 AND (v.bank_account = e.bank_account OR (v.street = e.street AND v.zip = e.zip))
JOIN vendors   vn ON vn.vendor_id   = v.id
JOIN employees em ON em.employee_id = e.id
ORDER BY total_paid DESC;


-- @test: T6_paid_before_vendor_created
-- Payments dated before the vendor existed in the vendor master. Either the
-- vendor was set up after the money went out, or the record was backdated.
SELECT p.payment_id, p.invoice_id, p.vendor_id, v.vendor_name,
       p.payment_date, v.created_date, v.created_by,
       CAST(JULIANDAY(v.created_date) - JULIANDAY(p.payment_date) AS INTEGER) AS days_before_setup,
       p.amount
FROM payments p
JOIN vendors v ON v.vendor_id = p.vendor_id
WHERE p.payment_date < v.created_date
ORDER BY days_before_setup DESC;


-- @test: T7_benford_first_digit_overall
-- First-digit test on all invoice amounts of $10 or more. Benford's law says
-- about 30.1% of naturally occurring amounts start with 1 and only 4.6% with
-- 9. MAD = mean absolute deviation of actual vs expected share; Nigrini's
-- cut-offs: < 0.006 close, < 0.012 acceptable, < 0.015 marginal, else nonconforming.
WITH expected(digit, exp_pct) AS (
    VALUES (1, 0.30103), (2, 0.17609), (3, 0.12494), (4, 0.09691), (5, 0.07918),
           (6, 0.06695), (7, 0.05799), (8, 0.05115), (9, 0.04576)
),
digits AS (
    SELECT CAST(SUBSTR(CAST(CAST(amount AS INTEGER) AS TEXT), 1, 1) AS INTEGER) AS digit
    FROM invoices WHERE amount >= 10
),
actual AS (
    SELECT digit, COUNT(*) * 1.0 / (SELECT COUNT(*) FROM digits) AS act_pct, COUNT(*) AS n
    FROM digits GROUP BY digit
)
SELECT x.digit, COALESCE(a.n, 0) AS invoices, ROUND(COALESCE(a.act_pct, 0), 4) AS actual_share,
       ROUND(x.exp_pct, 4) AS expected_share,
       ROUND(COALESCE(a.act_pct, 0) - x.exp_pct, 4) AS difference,
       ROUND(AVG(ABS(COALESCE(a.act_pct, 0) - x.exp_pct)) OVER (), 4) AS mad_all_digits
FROM expected x LEFT JOIN actual a ON a.digit = x.digit
ORDER BY x.digit;


-- @test: T7b_benford_by_vendor
-- Same test per vendor (vendors with 50+ invoices). Flags a vendor when the
-- chi-square statistic exceeds 20.09 (8 degrees of freedom, 1% level).
WITH expected(digit, exp_pct) AS (
    VALUES (1, 0.30103), (2, 0.17609), (3, 0.12494), (4, 0.09691), (5, 0.07918),
           (6, 0.06695), (7, 0.05799), (8, 0.05115), (9, 0.04576)
),
digits AS (
    SELECT vendor_id, CAST(SUBSTR(CAST(CAST(amount AS INTEGER) AS TEXT), 1, 1) AS INTEGER) AS digit
    FROM invoices WHERE amount >= 10
),
vendor_n AS (
    SELECT vendor_id, COUNT(*) AS n FROM digits GROUP BY vendor_id HAVING COUNT(*) >= 50
),
grid AS (
    SELECT vn.vendor_id, vn.n, x.digit, x.exp_pct,
           (SELECT COUNT(*) FROM digits d WHERE d.vendor_id = vn.vendor_id AND d.digit = x.digit) AS obs
    FROM vendor_n vn CROSS JOIN expected x
),
stats AS (
    SELECT vendor_id, n,
           SUM((obs - n * exp_pct) * (obs - n * exp_pct) / (n * exp_pct)) AS chi_square,
           AVG(ABS(obs * 1.0 / n - exp_pct))                              AS mad,
           SUM(CASE WHEN digit >= 7 THEN obs ELSE 0 END) * 1.0 / n         AS share_7_to_9
    FROM grid GROUP BY vendor_id, n
)
SELECT s.vendor_id, v.vendor_name, s.n AS invoices, ROUND(s.chi_square, 1) AS chi_square,
       ROUND(s.mad, 4) AS mad, ROUND(s.share_7_to_9, 3) AS share_7_to_9,
       CASE WHEN s.chi_square > 20.09 THEN 'FLAG' ELSE 'ok' END AS result
FROM stats s JOIN vendors v ON v.vendor_id = s.vendor_id
ORDER BY s.chi_square DESC;
