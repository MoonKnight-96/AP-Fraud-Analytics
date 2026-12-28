# Accounts-Payable Fraud Analytics (SQL + Machine Learning)

A forensic review of one year of vendor payments at a fictional manufacturer, **Bluebonnet Fabrication Co.** (FY2025). Seven SQL tests look for the classic AP fraud schemes, a machine-learning layer scores every payment for unusual behavior, and a small script drafts an investigation note for each lead.

My background is in internal controls and SOX testing, where most of the work is sampling. I built this project to see what changes when you test every transaction instead, and how much a simple anomaly model adds on top of rule-based tests.

**Live dashboard:** [moonknight-96.github.io/AP-Fraud-Analytics](https://moonknight-96.github.io/AP-Fraud-Analytics/). It shows how each test performed, plots every invoice by amount and anomaly score, lets you click through the review queue to read the case note for each lead, and runs the tests in your browser on any invoice CSV you choose (the file never leaves your computer).

> **All data is synthetic.** The company, people, vendors, addresses and bank accounts are made up by `scripts/generate_data.py`. Bank accounts use an obviously fake `FAKEBK-` format.

## How to run it

1. **Check the data first:** `python3 scripts/data_quality_checks.py` runs 24 checks (missing keys, duplicate IDs, orphan vendors and invoices, bad dates, zero or negative amounts, approval tiers that do not match the approval matrix) and saves `results/data_quality_report.csv`. It exits with an error if any blocking check fails.
2. **SQL only, no installs:** `python3 scripts/run_tests.py` (Python 3.8+ standard library). Or open `data/ap_fraud.db` in `sqlite3` or DB Browser for SQLite and run any test from `sql/fraud_tests.sql`.
3. **Rebuild the data (optional):** `python3 scripts/generate_data.py` recreates the same dataset (fixed random seed).
4. **ML layer:** `python3 -m pip install -r requirements.txt`, then `python3 ml/ml_layer.py`. Results land in `results/ml/`.
5. **Dashboard:** `python3 scripts/build_dashboard_data.py` packs the results into `docs/data.json`. To open the page locally, run `python3 -m http.server -d docs 8000` and go to `http://localhost:8000` (opening the file directly will not load the data). The browser version of the tests is in `docs/tests.js`; it matches the SQL counts on the sample file, except the weekend test, which skips the holiday list (27 weekend payments against 31 weekend and holiday payments in SQL).

## Tests

`tests/test_fraud_tests.py` (pytest) confirms the data passes the quality checks, that the checks catch an orphan invoice and a negative payment I add to a copy of the database, and that every fraud test still finds all of its planted items with the flag counts shown below. A GitHub Actions workflow runs the quality checks, the fraud tests and pytest on every push.

```
python3 -m pip install pytest
python3 -m pytest -q
```

## The problem

AP is where most occupational fraud and payment error shows up: fake vendors, duplicate billing, and purchases split to dodge approval limits. Auditors usually sample. This project tests **100% of the population** instead and then ranks what it finds so an investigator knows where to start.

## The data

| Table | Rows | What it holds |
|---|---|---|
| `vendors` | 115 | vendor master: address, bank account, setup date, who set it up |
| `employees` | 60 | staff master: title, approval tier and limit, home address, bank account |
| `invoices` | 5,781 | invoice number, date, amount, GL account, approver |
| `payments` | 5,781 | payment date, amount, method, who posted it |
| `approval_limits` | 4 | Manager $2,500, Senior Manager $10,000, Director $50,000, VP Finance $250,000 |
| `holidays` | 12 | company holidays |

Total spend is $17.2M. Normal invoice amounts follow Benford's law (overall first-digit MAD 0.0036, "close conformity"). I then had the generator plant **126 known problems touching 254 invoices worth $1.34M (4.4% of invoices)** and write them to `answer_key/answer_key.csv`, which the tests never read. It also plants realistic noise the tests have to cope with: a monthly lease and a legal retainer paid in round amounts, three approved emergency weekend wires, and a vendor in the same mixed-use building as an employee.

## The SQL tests (`sql/fraud_tests.sql`)

| Test | What it looks for |
|---|---|
| T1 Duplicate invoices | same vendor and amount, invoice numbers equal after stripping dashes, spaces, leading zeros and a letter O typed for zero, or differing only by a short suffix ("-1", "A") |
| T2 Round-dollar payments | exact $1,000 multiples; T2b removes vendors paid the same round amount in 6+ months (fixed-fee contracts) |
| T3 Weekend / holiday postings | payments posted outside business days; T3b groups them by the user who posted them |
| T4 Split purchases | 2+ invoices, same vendor and approver, within 7 days, each 90-100% of the approver's limit, together over it |
| T5 Vendor = employee | vendor bank account or standardized street address matches an employee |
| T6 Paid before vendor setup | payment dated before the vendor master record was created |
| T7 Benford's law | first-digit test on all invoices (T7) and per vendor with 50+ invoices using chi-square (T7b) |

## Findings

| Test | Flagged | True hits | Precision | Recall |
|---|---|---|---|---|
| T1 Duplicate invoices | 20 pairs | 20 | 100% | 100% |
| T2 Round-dollar payments | 59 payments | 35 | 59% | 100% |
| T2b Round-dollar, contracts removed | 35 payments | 35 | 100% | 100% |
| T3 Weekend / holiday postings | 31 payments | 28 | 90% | 100% |
| T4 Split under approval limit | 42 invoices | 32 | 76% | 100% |
| T5 Vendor = employee | 4 vendors | 3 | 75% | 100% |
| T6 Paid before vendor setup | 7 payments | 7 | 100% | 100% |
| T7b Benford by vendor | 1 of 28 vendors tested | 1 | 100% | 100% |

What the numbers say:

- **Round-dollar alone is a weak signal.** 24 of its 59 hits were a lease and a retainer. One rule that recognizes recurring contracts took precision from 59% to 100%.
- **Weekend postings point at one person.** All 28 planted off-day payments were posted by the same AP specialist. The other 3 hits were approved emergency wires.
- **Split-purchase "false positives" were mostly other fraud.** 8 of the 10 extra invoices belong to the vendor that failed Benford's test, so the tests corroborate each other.
- **One vendor failed Benford badly** (chi-square 208 against a 20.1 cut-off; 59% of its amounts start with 7, 8 or 9, where Benford expects 15%). Every one of its 95 invoices is fabricated.
- **The one vendor-employee false positive is a shared office building** (an employee's apartment and a supplier's suite at the same street address), which an investigator clears in minutes.
- Taken together, the rules flagged 283 invoices and 254 were planted problems (90% precision).

A caution: recall is 100% because each test was written for a pattern I planted. Real data will not be this tidy, which is the reason for the ML layer.

## The AI and ML layer (`ml/ml_layer.py`)

**1. Unsupervised anomaly detection (Isolation Forest, no labels).** It scores every payment on 11 behavioral features: amount, amount vs. the vendor's usual invoice, round amounts, off-day posting, days to pay, vendor age at payment, share of the approver's limit, how many invoices the same approver approved for the same vendor that week, vendor activity and the vendor's Benford distance.

- ROC AUC 0.94. 72% of its top 50 items are planted fraud, against a 4.4% base rate (about 16 times better than random).
- It catches what shows up in the numbers: round amounts (100%), payments before vendor setup (100%), off-day postings (93%), split purchases (91%) and the Benford vendor (81%) within its top 300.
- It misses what needs a lookup or comparison: duplicate invoices (0%) and shell vendors matching employees (14%). Those look like normal payments on their own.
- **Rules and ML work best together.** Sorting the 283 rule flags by anomaly score put 97% true fraud in the first 100, so an investigator reviews the strongest cases first.

**2. Supervised model (gradient boosting on the planted labels).** Validated with vendor-grouped cross-validation, so the model is always scored on vendors it never saw. ROC AUC 0.92, 96% precision in its top 50. Its most important features were the vendor's Benford distance, round amounts and days to pay.

Honest limits: the labels come from my own generator, so the model learns my planting rules and these scores say nothing about real-world performance. Real fraud labels are rare, late and biased toward schemes that were already caught. In practice I would use it only to re-rank alerts after investigators have closed enough real cases.

**3. Drafted investigation notes (`results/ml/investigation_notes.md`).** For a sample of the review queue (two items per rule plus the three most unusual items no rule caught), a template turns each item's features into a short note: why it stands out and what to check next. It runs offline. One of the "no rule caught it" items is the legal retainer, and the note itself says it looks like a fixed-fee contract to clear, which shows why a person still makes the call. `prompts/llm_case_note_prompt.md` shows how a large language model could write the same notes from the same facts.

## What an investigator would do next

1. **Shell vendors (T5):** pull the setup forms for the three matching vendors, confirm they exist (state registration, phone, website), and interview the AP specialist, buyer and coordinator whose bank account or address matches.
2. **Benford vendor (T7b):** request supporting documents (PO, receiving report, delivery proof) for a sample of its 95 invoices and check who approved them.
3. **Split purchases (T4):** add up each cluster, confirm whether it was one purchase, and review the two approvers' other activity.
4. **Weekend postings (T3):** check system access logs for the AP specialist who posted the 28 off-day payments.
5. **Duplicates (T1) and paid-before-setup (T6):** ask vendors for statements and recover duplicate payments; find who released payments before vendor setup.
6. **Controls to recommend:** block payment to vendors without an approved master record, run duplicate checks with fuzzy invoice numbers, compare vendor and employee master data monthly, and route cumulative same-vendor spend through the approval matrix.

## Build a Power BI page

Load `results/ml/scored_invoices.csv` (one row per invoice with rule hits, anomaly score and rank), `results/all_flags.csv` (one row per rule hit) and `results/test_summary.csv`.

1. **Cards:** total spend, invoices flagged, dollars flagged, overall rule precision.
2. **Bar chart:** flags by test from `all_flags.csv`; a second bar chart of precision by test from `test_summary.csv`.
3. **Scatter plot:** amount (x) against anomaly score (y), colored by whether any rule hit, so the high-score items no rule caught stand out.
4. **Table:** the review queue, sorted by anomaly rank, with vendor, amount, rule hits and posted-by. Add slicers for vendor, approver and test.
5. **Benford chart:** clustered columns of actual vs. expected share by first digit from `results/T7_benford_first_digit_overall.csv`.

## Folder map

```
data/          CSV tables and ap_fraud.db (SQLite)
sql/           fraud_tests.sql, one commented test per pattern
scripts/       generate_data.py, data_quality_checks.py, run_tests.py, build_dashboard_data.py (standard library only)
docs/          the dashboard: index.html, app.js, tests.js, data.json, sample_invoices.csv
tests/         pytest checks on data quality and every fraud test
ml/            ml_layer.py (Isolation Forest, gradient boosting, case notes)
results/       every test's output, all_flags.csv, test_summary.csv, data_quality_report.csv
results/ml/    scores, model metrics, feature importance, investigation notes
prompts/       how an LLM could draft the case notes
requirements.txt  packages for the ML layer only
answer_key/    the planted items, used only for scoring
```
