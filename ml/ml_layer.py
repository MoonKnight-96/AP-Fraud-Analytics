"""
Machine-learning layer on top of the SQL rule tests.

  1. Unsupervised: Isolation Forest scores every payment for "unusualness"
     using behavioral features (no labels used).
  2. Supervised: a gradient-boosting classifier trained on the planted labels,
     validated on vendors it never saw during training.
  3. Case notes: a short, template-written investigation note for each of the
     top-ranked items (runs offline; see prompts/ for the LLM version).

Needs: numpy, pandas, scikit-learn (see requirements.txt).
Run from the project folder after scripts/run_tests.py:   python3 ml/ml_layer.py
"""
import csv
import os
import sqlite3

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.inspection import permutation_importance
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "ap_fraud.db")
KEY = os.path.join(ROOT, "answer_key", "answer_key.csv")
RES = os.path.join(ROOT, "results")
OUT = os.path.join(ROOT, "results", "ml")
os.makedirs(OUT, exist_ok=True)
SEED = 7

# ------------------------------------------------------------------ data
con = sqlite3.connect(DB)
df = pd.read_sql_query("""
    SELECT i.invoice_id, i.vendor_id, v.vendor_name, i.invoice_number, i.invoice_date, i.amount,
           i.approver_id, e.approval_limit, p.payment_id, p.payment_date, p.posted_by,
           v.created_date AS vendor_created, v.bank_account AS vendor_bank,
           v.address_line1 AS vendor_addr, v.zip AS vendor_zip
    FROM invoices i
    JOIN payments  p ON p.invoice_id = i.invoice_id
    JOIN vendors   v ON v.vendor_id  = i.vendor_id
    JOIN employees e ON e.employee_id = i.approver_id
""", con, parse_dates=["invoice_date", "payment_date", "vendor_created"])
holidays = set(pd.read_sql_query("SELECT holiday_date FROM holidays", con)["holiday_date"])
df = df.sort_values("invoice_id").reset_index(drop=True)

# ------------------------------------------------------------ features
f = pd.DataFrame(index=df.index)
f["log_amount"] = np.log10(df["amount"])
vend_med = df.groupby("vendor_id")["amount"].transform("median")
f["amount_vs_vendor_median"] = np.log10(df["amount"] / vend_med)
f["cents_zero"] = (df["amount"] == df["amount"].round(0)).astype(int)
f["round_1000"] = ((df["amount"] % 1000 == 0) & (df["amount"] >= 1000)).astype(int)
f["first_digit"] = df["amount"].astype(int).astype(str).str[0].astype(int)
f["offday_payment"] = ((df["payment_date"].dt.weekday >= 5) |
                       df["payment_date"].dt.strftime("%Y-%m-%d").isin(holidays)).astype(int)
f["days_to_pay"] = (df["payment_date"] - df["invoice_date"]).dt.days
f["vendor_age_days_at_payment"] = (df["payment_date"] - df["vendor_created"]).dt.days
f["near_limit_ratio"] = df["amount"] / df["approval_limit"]
# How many invoices the same approver approved for the same vendor within +/- 7 days
key = df[["vendor_id", "approver_id", "invoice_date"]].copy()
cnt = np.zeros(len(df), dtype=int)
for _, g in key.groupby(["vendor_id", "approver_id"]):
    d = g["invoice_date"].values.astype("datetime64[D]").astype(int)
    for idx, di in zip(g.index, d):
        cnt[idx] = int(np.sum(np.abs(d - di) <= 7)) - 1
f["same_approver_vendor_7d"] = cnt
f["vendor_invoice_count"] = np.log10(df.groupby("vendor_id")["invoice_id"].transform("count"))
# Vendor-level Benford distance: mean absolute deviation of the vendor's first digits
benford = np.log10(1 + 1 / np.arange(1, 10))
mad = {}
for vid, g in f.groupby(df["vendor_id"]):
    share = np.bincount(g["first_digit"], minlength=10)[1:] / len(g)
    mad[vid] = float(np.mean(np.abs(share - benford))) if len(g) >= 30 else 0.0
f["vendor_benford_mad"] = df["vendor_id"].map(mad)
# Vendor shares a bank account or street with an employee (from the master files)
emp = pd.read_sql_query("SELECT bank_account, UPPER(address_line1) a, zip FROM employees", con)
def norm(s):
    s = s.upper().replace(".", "").replace(",", "")
    for a, b in [(" DRIVE", " DR"), (" STREET", " ST"), (" AVENUE", " AVE"), (" LANE", " LN"),
                 (" ROAD", " RD"), (" BOULEVARD", " BLVD")]:
        s = s.replace(a, b)
    return s.strip()
emp_banks = set(emp["bank_account"])
emp_addrs = {(norm(a), z) for a, z in zip(emp["a"], emp["zip"])}
f["vendor_matches_employee"] = [int(b in emp_banks or (norm(a), z) in emp_addrs)
                                for b, a, z in zip(df["vendor_bank"], df["vendor_addr"], df["vendor_zip"])]

FEATURES = list(f.columns)
f.drop(columns=["first_digit"]).assign(invoice_id=df["invoice_id"]).to_csv(os.path.join(OUT, "features.csv"), index=False)

# ------------------------------------------------------------- labels
ak = pd.read_csv(KEY, dtype=str)
label = pd.Series("", index=df.index)
def mark(mask, pattern):
    label[mask] = label[mask].where(label[mask] == "", label[mask] + ";") + pattern
for _, r in ak.iterrows():
    if r.entity_type == "invoice":
        mark(df["invoice_id"].astype(str) == r.entity_id, r.pattern)
    elif r.entity_type == "payment":
        mark(df["payment_id"] == r.entity_id, r.pattern)
    else:
        mark(df["vendor_id"] == r.entity_id, r.pattern)
y = (label != "").astype(int).values
n_pos = int(y.sum())

# Invoices flagged by any SQL rule (from run_tests.py)
rules = pd.read_csv(os.path.join(RES, "all_flags.csv"))
rule_tests = rules.groupby("invoice_id")["test"].apply(lambda s: "; ".join(sorted(set(s))))
df["rule_hits"] = df["invoice_id"].map(rule_tests).fillna("")

# ---------------------------------------------- 1) Isolation Forest
X_unsup = f[["log_amount", "amount_vs_vendor_median", "cents_zero", "round_1000", "offday_payment",
             "days_to_pay", "vendor_age_days_at_payment", "near_limit_ratio",
             "same_approver_vendor_7d", "vendor_invoice_count", "vendor_benford_mad"]].copy()
X_unsup["vendor_age_days_at_payment"] = np.sign(X_unsup["vendor_age_days_at_payment"]) * \
    np.log1p(np.abs(X_unsup["vendor_age_days_at_payment"]))
iso = IsolationForest(n_estimators=400, contamination="auto", random_state=SEED)
iso.fit(X_unsup)
df["anomaly_score"] = -iso.score_samples(X_unsup)  # higher = more unusual
df["anomaly_rank"] = df["anomaly_score"].rank(ascending=False, method="first").astype(int)

def prec_at(scores, k):
    top = np.argsort(-scores)[:k]
    return float(y[top].mean())

iso_auc = roc_auc_score(y, df["anomaly_score"])
iso_ap = average_precision_score(y, df["anomaly_score"])

# Recall by pattern inside the Isolation Forest's top 300
top300 = df["anomaly_rank"] <= 300
pattern_rows = []
for pat in sorted(ak["pattern"].unique()):
    m = label.str.contains(pat)
    rule_m = df["rule_hits"] != ""
    pattern_rows.append({"pattern": pat, "planted_invoices": int(m.sum()),
                         "caught_in_iforest_top300": int((m & top300).sum()),
                         "iforest_recall_top300": round((m & top300).sum() / m.sum(), 3),
                         "caught_by_sql_rules": int((m & rule_m).sum())})
pd.DataFrame(pattern_rows).to_csv(os.path.join(OUT, "iforest_vs_rules_by_pattern.csv"), index=False)

# Using the anomaly score to rank the SQL rule hits for review
ruled = df[df["rule_hits"] != ""].sort_values("anomaly_score", ascending=False)
ruled_y = y[ruled.index]
rule_rank = {"rule_flagged_invoices": len(ruled), "true_among_rule_flags": int(ruled_y.sum()),
             "precision_all_rule_flags": round(float(ruled_y.mean()), 3),
             "precision_top50_rule_flags_by_score": round(float(ruled_y[:50].mean()), 3),
             "precision_top100_rule_flags_by_score": round(float(ruled_y[:100].mean()), 3)}

# ------------------------------------- 2) supervised gradient boosting
X_sup = f[FEATURES].values
groups = df["vendor_id"].values
oof = np.zeros(len(df))
gkf = GroupKFold(n_splits=5)
for tr, te in gkf.split(X_sup, y, groups):
    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=SEED)
    clf.fit(X_sup[tr], y[tr])
    oof[te] = clf.predict_proba(X_sup[te])[:, 1]
df["supervised_prob"] = oof
sup_auc = roc_auc_score(y, oof)
sup_ap = average_precision_score(y, oof)
final = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=SEED).fit(X_sup, y)
imp = permutation_importance(final, X_sup, y, n_repeats=5, random_state=SEED, scoring="average_precision")
importance = pd.DataFrame({"feature": FEATURES, "importance": imp.importances_mean}) \
    .sort_values("importance", ascending=False)
importance.to_csv(os.path.join(OUT, "supervised_feature_importance.csv"), index=False)

metrics = [
    {"model": "Isolation Forest (no labels)", "roc_auc": round(iso_auc, 3), "average_precision": round(iso_ap, 3),
     "precision_top50": round(prec_at(df["anomaly_score"].values, 50), 3),
     "precision_top100": round(prec_at(df["anomaly_score"].values, 100), 3),
     "precision_top300": round(prec_at(df["anomaly_score"].values, 300), 3)},
    {"model": "Gradient boosting (planted labels, held-out vendors)", "roc_auc": round(sup_auc, 3),
     "average_precision": round(sup_ap, 3),
     "precision_top50": round(prec_at(oof, 50), 3), "precision_top100": round(prec_at(oof, 100), 3),
     "precision_top300": round(prec_at(oof, 300), 3)},
]
pd.DataFrame(metrics).to_csv(os.path.join(OUT, "model_metrics.csv"), index=False)

# ---------------------------------------- scored file for Power BI
out = df[["invoice_id", "vendor_id", "vendor_name", "invoice_number", "invoice_date", "amount", "approver_id",
          "payment_id", "payment_date", "posted_by", "rule_hits", "anomaly_score", "anomaly_rank",
          "supervised_prob"]].copy()
out["rule_hit_count"] = out["rule_hits"].apply(lambda s: 0 if s == "" else s.count(";") + 1)
out["anomaly_score"] = out["anomaly_score"].round(4)
out["supervised_prob"] = out["supervised_prob"].round(4)
out.to_csv(os.path.join(OUT, "scored_invoices.csv"), index=False)

# ------------------------------------------ 3) template case notes
def cap(t):
    return t[:1].upper() + t[1:]


recurring = df.assign(ym=df["payment_date"].dt.strftime("%Y-%m")).groupby(["vendor_id", "amount"])["ym"].nunique()


def note(i):
    r, x = df.loc[i], f.loc[i]
    why = []
    if x["vendor_matches_employee"]:
        why.append("the vendor's bank account or street address matches an employee record")
    if x["vendor_age_days_at_payment"] < 0:
        why.append("the payment went out %d days before the vendor was set up" % -x["vendor_age_days_at_payment"])
    if x["offday_payment"]:
        why.append("it was posted on a %s, outside the Tuesday/Thursday check run" %
                   ("holiday" if r["payment_date"].strftime("%Y-%m-%d") in holidays else r["payment_date"].strftime("%A")))
    if x["round_1000"]:
        why.append("the amount is an exact multiple of $1,000")
        if recurring.get((r["vendor_id"], r["amount"]), 0) >= 6:
            why.append("but this vendor is paid the same amount in %d different months, which points to a "
                       "fixed-fee contract; confirm the contract and clear it" % recurring[(r["vendor_id"], r["amount"])])
    if 0.9 <= x["near_limit_ratio"] < 1 and x["same_approver_vendor_7d"] >= 1:
        why.append("it is %.0f%% of the approver's limit, with %d other invoice(s) from this vendor approved by the same person within a week"
                   % (100 * x["near_limit_ratio"], x["same_approver_vendor_7d"]))
    if x["vendor_benford_mad"] > 0.05:
        why.append("this vendor's amounts do not follow the usual first-digit pattern (Benford MAD %.3f)" % x["vendor_benford_mad"])
    if "Duplicate" in r["rule_hits"]:
        why.append("an invoice with the same amount and a near-identical number was already paid")
    if abs(x["amount_vs_vendor_median"]) > 0.7:
        why.append("the amount is %.1fx this vendor's usual invoice" % (10 ** x["amount_vs_vendor_median"]))
    if not why:
        why.append("its combination of amount, timing and approval pattern is unusual for this vendor")
    steps = []
    if x["vendor_matches_employee"] or x["vendor_age_days_at_payment"] < 0:
        steps.append("pull the vendor setup form and who approved it; confirm the vendor exists (registration, phone, site)")
    if "Duplicate" in r["rule_hits"]:
        steps.append("compare both invoices to the PO and receiving record and ask the vendor for a statement")
    if x["offday_payment"]:
        steps.append("check the system log for who released the payment and from where")
    if 0.9 <= x["near_limit_ratio"] < 1:
        steps.append("add up the related invoices and check whether they belong to one purchase")
    steps.append("trace the payment to the bank statement and confirm goods or services were received")
    return ("### Invoice %d - %s\n- **Amount:** $%s, invoice %s dated %s, paid %s (payment %s)\n"
            "- **Scores:** anomaly rank %d of %d; supervised probability %.2f; SQL rules hit: %s\n"
            "- **Why it stands out:** %s.\n- **Suggested next steps:** %s.\n"
            % (r["invoice_id"], r["vendor_name"], format(r["amount"], ",.2f"), r["invoice_number"],
               r["invoice_date"].date(), r["payment_date"].date(), r["payment_id"], r["anomaly_rank"], len(df),
               r["supervised_prob"], r["rule_hits"] or "none", cap("; ".join(why)), cap("; ".join(steps))))

# Review queue: rule hits first, ordered by combined score; then strong model-only items
df["review_priority"] = (df["rule_hits"] != "").astype(int) * 1.0 + df["anomaly_score"] + df["supervised_prob"]
# Take the top 2 items from each rule, plus the 3 most unusual items no rule caught
ranked = df.sort_values("review_priority", ascending=False)
picked = []
for test in sorted(rules["test"].unique()):
    picked += list(ranked[ranked["rule_hits"].str.contains(test, regex=False)].index[:2])
picked += list(ranked[ranked["rule_hits"] == ""].index[:3])
queue = df.loc[list(dict.fromkeys(picked))]
with open(os.path.join(OUT, "investigation_notes.md"), "w") as fh:
    fh.write("# Draft investigation notes - sample of the review queue\n\n"
             "Two items per SQL rule, plus the three most unusual items that no rule flagged. "
             "Written automatically from each item's features (template, no AI service needed). "
             "Every note is a lead to check, not a finding. All data is synthetic.\n\n")
    for i in queue.index:
        fh.write(note(i) + "\n")

# ------------------------------------------------------------ print
print("payments scored: %d, planted fraud invoices: %d (%.1f%%)" % (len(df), n_pos, 100 * n_pos / len(df)))
for m in metrics:
    print(m)
print(pd.DataFrame(pattern_rows).to_string(index=False))
print(rule_rank)
print(importance.head(6).to_string(index=False))
pd.DataFrame([rule_rank]).to_csv(os.path.join(OUT, "rule_flags_ranked_by_anomaly.csv"), index=False)
