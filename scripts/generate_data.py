"""
I wrote this to generate a synthetic accounts-payable dataset for a fictional company
("Bluebonnet Fabrication Co.", fiscal year 2025) with planted fraud and
error patterns at known rates. Knowing exactly what was planted is what
lets me score the tests (precision and recall) instead of guessing.

Everything here is made up: company, people, vendors, addresses and bank
account numbers. Standard library only (Python 3.8+).

Outputs (relative to the project folder):
  data/*.csv               one CSV per table
  data/ap_fraud.db         SQLite database with the same tables
  answer_key/answer_key.csv  the planted items (kept out of the database)

Run from the project folder:  python3 scripts/generate_data.py
"""
import csv
import datetime as dt
import math
import os
import random
import sqlite3

SEED = 2025
rng = random.Random(SEED)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
KEY = os.path.join(ROOT, "answer_key")
os.makedirs(DATA, exist_ok=True)
os.makedirs(KEY, exist_ok=True)

FY_START = dt.date(2025, 1, 1)
FY_END = dt.date(2025, 12, 31)

HOLIDAYS = [
    ("2025-01-01", "New Year's Day"), ("2025-01-20", "Martin Luther King Jr. Day"),
    ("2025-02-17", "Presidents' Day"), ("2025-05-26", "Memorial Day"),
    ("2025-06-19", "Juneteenth"), ("2025-07-04", "Independence Day"),
    ("2025-09-01", "Labor Day"), ("2025-10-13", "Columbus Day"),
    ("2025-11-11", "Veterans Day"), ("2025-11-27", "Thanksgiving Day"),
    ("2025-12-25", "Christmas Day"),
    ("2026-01-01", "New Year's Day"),  # early-January payment runs
]
HOLIDAY_SET = {dt.date.fromisoformat(d) for d, _ in HOLIDAYS}

APPROVAL_TIERS = [  # tier, limit
    ("Manager", 2500.00),
    ("Senior Manager", 10000.00),
    ("Director", 50000.00),
    ("VP Finance", 250000.00),
]
LIMIT = dict(APPROVAL_TIERS)

FIRST = ["Avery", "Jordan", "Riley", "Casey", "Morgan", "Quinn", "Rowan", "Skyler",
         "Harper", "Emerson", "Parker", "Reese", "Dakota", "Finley", "Sawyer",
         "Marlowe", "Kendall", "Ellis", "Hayden", "Blake", "Shiloh", "Arden",
         "Lennox", "Tatum", "Remy", "Sage", "Jules", "Peyton", "Linden", "Wren"]
LAST = ["Halvorsen", "Okafor", "Brightwater", "Castellano", "Delacroix", "Fenwick",
        "Gallardo", "Hargrove", "Ishikawa", "Jessup", "Kowalczyk", "Lindqvist",
        "Mbeki", "Northcott", "Oyelaran", "Pemberton", "Quintero", "Rasmussen",
        "Sandoval", "Thackeray", "Underhill", "Valdivia", "Whitcombe", "Yarbrough",
        "Zelinski", "Ashdown", "Birchfield", "Crowhurst", "Dunmore", "Ellwood"]
STREETS = ["Pecan Hollow", "Bluebonnet Ridge", "Cedar Draw", "Mesquite Bend",
           "Live Oak Crossing", "Prairie Lark", "Red Mesa", "Caliche", "Agarita",
           "Sotol Springs", "Juniper Bluff", "Horned Lark", "Limestone Gap",
           "Sweetgum Trace", "Bois d'Arc", "Coyote Run", "Mustang Creek",
           "Indigo Flats", "Sycamore Fork", "Wichita Plain"]
SUFFIX = [("Drive", "Dr"), ("Street", "St"), ("Avenue", "Ave"), ("Lane", "Ln"),
          ("Road", "Rd"), ("Boulevard", "Blvd")]
CITIES = [("Dallas", "TX", "752"), ("Plano", "TX", "750"), ("Irving", "TX", "750"),
          ("Garland", "TX", "750"), ("Arlington", "TX", "760"),
          ("Fort Worth", "TX", "761"), ("Richardson", "TX", "750"),
          ("Denton", "TX", "762")]
VENDOR_WORDS_A = ["Caddo Creek", "Trinity Bend", "Red Oak", "Brazos", "Cross Timbers",
                  "Llano", "Pedernales", "Caprock", "Big Thicket", "Palo Duro",
                  "Sabine", "Guadalupe", "Blackland", "Post Oak", "Hill Country",
                  "Gulf Coast", "Piney Woods", "Concho", "Nueces", "Pecos",
                  "Lampasas", "Bosque", "Navasota", "Medina", "Frio", "Leon",
                  "San Saba", "Wichita", "Neches", "Angelina"]
VENDOR_WORDS_B = ["Industrial Supply", "Steel & Alloy", "Fastener Co", "Logistics",
                  "Electrical Services", "Safety Products", "Machine Works",
                  "Packaging", "Hydraulics", "Welding Supply", "Facility Services",
                  "IT Solutions", "Freight", "Coatings", "Tool & Die",
                  "Office Supply", "Janitorial", "Pneumatics", "Abrasives",
                  "Bearings"]
ENTITY = ["LLC", "Inc", "Co", "LP", "Corp"]
DEPTS = ["Operations", "Production", "Procurement", "Maintenance", "Finance",
         "Sales", "IT", "Quality", "Logistics", "HR"]


def money(x):
    return round(x + 1e-9, 2)


def is_off_day(d):
    return d.weekday() >= 5 or d in HOLIDAY_SET


def next_payment_run(d):
    """Legit payments go out in the Tuesday/Thursday check run on a business day."""
    while d.weekday() not in (1, 3) or d in HOLIDAY_SET:
        d += dt.timedelta(days=1)
    return d


def rand_date(start=FY_START, end=FY_END):
    return start + dt.timedelta(days=rng.randint(0, (end - start).days))


def rand_business_date(start=FY_START, end=FY_END):
    while True:
        d = rand_date(start, end)
        if not is_off_day(d):
            return d


def bank_account():
    # Obviously fake format: FAKE-routing-account
    return "FAKEBK-%04d-%08d" % (rng.randint(1000, 9999), rng.randint(10**7, 10**8 - 1))


used_addr = set()


def address():
    while True:
        num = rng.randint(100, 9899)
        street = rng.choice(STREETS)
        long_sfx, short_sfx = rng.choice(SUFFIX)
        city, st, zp = rng.choice(CITIES)
        key = (num, street)
        if key not in used_addr:
            used_addr.add(key)
            return {"num": num, "street": street, "long": long_sfx, "short": short_sfx,
                    "city": city, "state": st, "zip": zp + "%02d" % rng.randint(1, 99)}


def fmt_addr(a, style="short"):
    sfx = a["short"] if style == "short" else a["long"]
    return "%d %s %s" % (a["num"], a["street"], sfx)


def log_uniform(lo_exp, span=2):
    """Log-uniform over an integer number of decades -> leading digits follow Benford."""
    return 10 ** rng.uniform(lo_exp, lo_exp + span)


answer_key = []  # dicts: pattern, entity_type, entity_id, detail


def plant(pattern, etype, eid, detail):
    answer_key.append({"pattern": pattern, "entity_type": etype,
                       "entity_id": eid, "detail": detail})


# ---------------------------------------------------------------- employees
employees = []
names_used = set()


def new_name():
    while True:
        n = "%s %s" % (rng.choice(FIRST), rng.choice(LAST))
        if n not in names_used:
            names_used.add(n)
            return n


def add_employee(dept, title, tier=None):
    eid = "E%03d" % (len(employees) + 1)
    a = address()
    emp = {"employee_id": eid, "full_name": new_name(), "department": dept,
           "job_title": title, "approval_tier": tier or "",
           "approval_limit": LIMIT[tier] if tier else 0.0,
           "address_line1": fmt_addr(a, rng.choice(["short", "long"])),
           "address_line2": "", "city": a["city"], "state": a["state"], "zip": a["zip"],
           "bank_account": bank_account(),
           "hire_date": (dt.date(2012, 1, 1) + dt.timedelta(days=rng.randint(0, 4500))).isoformat(),
           "_addr": a}
    employees.append(emp)
    return emp


vp = add_employee("Finance", "VP Finance", "VP Finance")
directors = [add_employee("Finance", "Controller", "Director"),
             add_employee("Operations", "Director of Operations", "Director")]
seniors = [add_employee(rng.choice(DEPTS), "Senior Manager", "Senior Manager") for _ in range(4)]
managers = [add_employee(rng.choice(DEPTS), "Manager", "Manager") for _ in range(8)]
ap_clerks = [add_employee("Finance", "AP Specialist") for _ in range(3)]
buyers = [add_employee("Procurement", "Buyer") for _ in range(3)]
others = [add_employee(rng.choice(DEPTS), rng.choice(["Analyst", "Technician", "Coordinator", "Engineer"]))
          for _ in range(39)]
APPROVERS = {"Manager": managers, "Senior Manager": seniors,
             "Director": directors, "VP Finance": [vp]}

# One employee lives in a mixed-use building (used for a legit false positive later)
mixed_use_emp = others[5]
mixed_use_emp["address_line1"] = "2200 Ross Ave"
mixed_use_emp["address_line2"] = "Apt 1104"
mixed_use_emp["city"], mixed_use_emp["zip"] = "Dallas", "75201"

# ------------------------------------------------------------------ vendors
vendors = []
vendor_names = set()


def vendor_name():
    while True:
        b = rng.choice(VENDOR_WORDS_B)
        ent = rng.choice([e for e in ENTITY if not b.endswith(" " + e)])
        n = "%s %s %s" % (rng.choice(VENDOR_WORDS_A), b, ent)
        if n not in vendor_names:
            vendor_names.add(n)
            return n


INV_FORMATS = ["INV-{n}", "{n}", "A-{n}", "BL{n}", "TX-{n}", "{n:06d}"]


def add_vendor(name=None, created=None, created_by=None, addr1=None, addr2="",
               city=None, state=None, zp=None, bank=None, profile=None):
    vid = "V%04d" % (len(vendors) + 1)
    a = address()
    v = {"vendor_id": vid, "vendor_name": name or vendor_name(),
         "address_line1": addr1 or fmt_addr(a, rng.choice(["short", "long"])),
         "address_line2": addr2 or (rng.choice(["Ste %d" % rng.randint(100, 900), "", "", "Bldg %s" % rng.choice("ABC")])),
         "city": city or a["city"], "state": state or a["state"], "zip": zp or a["zip"],
         "bank_account": bank or bank_account(),
         "payment_terms_days": rng.choice([30, 30, 30, 45, 15]),
         "created_date": (created or (dt.date(2015, 1, 1) + dt.timedelta(days=rng.randint(0, 3400)))).isoformat(),
         "created_by": created_by or rng.choice(ap_clerks)["employee_id"],
         "status": "Active",
         "_fmt": rng.choice(INV_FORMATS), "_next": rng.randint(1000, 60000),
         "_whole_dollars": rng.random() < 0.15,
         "_profile": profile or {"lo_exp": rng.uniform(1.3, 2.7)}}
    vendors.append(v)
    return v


legit_vendors = [add_vendor() for _ in range(110)]
# Give the vendor pool a realistic Pareto-ish activity weight
for v in legit_vendors:
    v["_weight"] = rng.paretovariate(1.2)

# A legit vendor in the same mixed-use building as an employee (false positive)
office_vendor = legit_vendors[17]
office_vendor["address_line1"] = "2200 Ross Avenue"
office_vendor["address_line2"] = "Ste 300"
office_vendor["city"], office_vendor["zip"] = "Dallas", "75201"

# Recurring fixed-fee legit vendors (round-dollar false positives)
landlord = legit_vendors[3]
landlord["vendor_name"] = "Mustang Creek Properties LP"
law_firm = legit_vendors[8]
law_firm["vendor_name"] = "Marrow & Teague Legal LLP"

# ---------------------------------------------------------------- invoices
invoices = []
payments = []
emp_by_id = {e["employee_id"]: e for e in employees}


def tier_for(amount):
    for t, lim in APPROVAL_TIERS:
        if amount <= lim:
            return t
    return "VP Finance"


def next_invoice_number(v):
    v["_next"] += rng.randint(1, 40)
    return v["_fmt"].format(n=v["_next"])


GL = [("5100", "Raw Materials"), ("5200", "Maintenance & Repairs"), ("5300", "Freight"),
      ("6100", "Professional Fees"), ("6200", "Rent"), ("6300", "IT Services"),
      ("6400", "Office & Admin"), ("6500", "Utilities"), ("5150", "Consumables")]


_iid = 100000
_pid = 0


def add_invoice(v, inv_date, amount, approver=None, inv_number=None, gl=None,
                desc=None, pay_date=None, posted_by=None, entered_by=None):
    global _iid
    _iid += 1
    iid = _iid
    amount = money(amount)
    if approver is None:
        approver = rng.choice(APPROVERS[tier_for(amount)])
    gl = gl or rng.choice(GL)
    inv = {"invoice_id": iid, "vendor_id": v["vendor_id"],
           "invoice_number": inv_number or next_invoice_number(v),
           "invoice_date": inv_date.isoformat(), "amount": amount,
           "gl_account": gl[0], "description": desc or gl[1],
           "approver_id": approver["employee_id"],
           "entered_by": (entered_by or rng.choice(ap_clerks))["employee_id"],
           "received_date": (inv_date + dt.timedelta(days=rng.randint(1, 6))).isoformat()}
    invoices.append(inv)
    if pay_date is None:
        pay_date = next_payment_run(inv_date + dt.timedelta(days=v["payment_terms_days"]))
    global _pid
    _pid += 1
    pid = "P%06d" % _pid
    payments.append({"payment_id": pid, "invoice_id": iid, "vendor_id": v["vendor_id"],
                     "payment_date": pay_date.isoformat(), "amount": amount,
                     "method": rng.choice(["ACH", "ACH", "ACH", "Check", "Wire"]),
                     "posted_by": (posted_by or rng.choice(ap_clerks))["employee_id"]})
    return inv, payments[-1]


def legit_amount(v):
    amt = log_uniform(v["_profile"]["lo_exp"])
    if v["_whole_dollars"]:
        amt = float(round(amt))
        if amt % 1000 == 0:  # keep accidental round-thousands out of the normal population
            amt += 7
    return amt


# 1) normal activity
total_w = sum(v["_weight"] for v in legit_vendors)
N_NORMAL = 5600
special = {landlord["vendor_id"], law_firm["vendor_id"]}
normal_invs = []
for _ in range(N_NORMAL):
    r = rng.uniform(0, total_w)
    acc = 0
    for v in legit_vendors:
        acc += v["_weight"]
        if acc >= r:
            break
    if v["vendor_id"] in special:
        continue
    inv, _ = add_invoice(v, rand_business_date(FY_START, dt.date(2025, 11, 20)), legit_amount(v))
    normal_invs.append(inv)

# 2) recurring fixed-fee contracts (legit round-dollar payments)
for m in range(1, 13):
    d = dt.date(2025, m, 1)
    while is_off_day(d):
        d += dt.timedelta(days=1)
    add_invoice(landlord, d, 8000.00, gl=("6200", "Rent"), desc="Monthly lease - Plant 2")
    add_invoice(law_firm, d, 5000.00, gl=("6100", "Professional Fees"), desc="Monthly legal retainer")

# 3) legit emergency weekend wires (weekend false positives)
for d in [dt.date(2025, 3, 15), dt.date(2025, 8, 9), dt.date(2025, 12, 27)]:
    v = rng.choice(legit_vendors[20:60])
    add_invoice(v, d - dt.timedelta(days=1), legit_amount(v) + 1500, desc="Emergency repair - approved wire",
                pay_date=d, gl=("5200", "Maintenance & Repairs"))
    payments[-1]["method"] = "Wire"

# ------------------------------------------------------- planted patterns
# A) Duplicate invoices: same vendor, same amount, near-identical number
def near_identical(num):
    choices = []
    if "-" in num:
        choices.append(num.replace("-", ""))         # A-5520 -> A5520
        choices.append(num.replace("-", " "))
    choices.append(num + "-1")                         # resubmitted with suffix
    choices.append(num + "A")
    if num[0].isdigit():
        choices.append("0" + num)                      # leading zero added
    if "0" in num:
        i = num.index("0")
        choices.append(num[:i] + "O" + num[i + 1:])    # zero typed as letter O
    return rng.choice(choices)


dup_sources = rng.sample([i for i in normal_invs if i["amount"] >= 200
                             and i["vendor_id"] != legit_vendors[2]["vendor_id"]], 20)
vend_by_id = {v["vendor_id"]: v for v in vendors}
for src in dup_sources:
    v = vend_by_id[src["vendor_id"]]
    d0 = dt.date.fromisoformat(src["invoice_date"])
    d1 = d0 + dt.timedelta(days=rng.randint(0, 20))
    inv, pay = add_invoice(v, d1, src["amount"], inv_number=near_identical(src["invoice_number"]),
                           approver=emp_by_id[src["approver_id"]], gl=(src["gl_account"], src["description"]),
                           desc=src["description"])
    plant("duplicate_invoice", "invoice", inv["invoice_id"],
          "copy of invoice number %s, billed again as %s" % (src["invoice_number"], inv["invoice_number"]))

# B) Round-dollar payments on fictitious invoices at legit vendors
for _ in range(35):
    v = rng.choice(legit_vendors[20:110])
    amt = float(rng.choice([1, 2, 2, 3, 3, 4, 5, 5, 6, 7, 8, 9, 10, 12, 15]) * 1000)
    inv, pay = add_invoice(v, rand_business_date(FY_START, dt.date(2025, 11, 20)), amt,
                           desc="Services rendered")
    plant("round_dollar", "payment", pay["payment_id"], "fictitious round amount %.0f" % amt)

# C) Weekend / holiday postings by one AP specialist
weekend_clerk = ap_clerks[1]
off_days = [d for d in (FY_START + dt.timedelta(days=k) for k in range(365)) if is_off_day(d)]
for _ in range(28):
    v = rng.choice(legit_vendors[10:110])
    pd_ = rng.choice([d for d in off_days if d > dt.date(2025, 1, 20)])
    inv, pay = add_invoice(v, pd_ - dt.timedelta(days=rng.randint(2, 10)), legit_amount(v),
                           pay_date=pd_, posted_by=weekend_clerk, entered_by=weekend_clerk)
    plant("weekend_holiday", "payment", pay["payment_id"],
          "posted %s (%s) by %s" % (pd_.isoformat(), pd_.strftime("%a"), weekend_clerk["employee_id"]))

# D) Split purchases just under the approver's limit
split_senior = seniors[2]
split_manager = managers[4]
split_vendors = [legit_vendors[30], legit_vendors[41], legit_vendors[55]]
scheme_no = 0
for approver, tier, n_schemes in [(split_senior, "Senior Manager", 7), (split_manager, "Manager", 4)]:
    lim = LIMIT[tier]
    for _ in range(n_schemes):
        scheme_no += 1
        v = rng.choice(split_vendors)
        d0 = rand_business_date(FY_START, dt.date(2025, 11, 15))
        k = rng.choice([2, 3, 3, 4])
        for j in range(k):
            dj = d0 + dt.timedelta(days=rng.randint(0, 5))
            while is_off_day(dj):
                dj += dt.timedelta(days=1)
            amt = lim * rng.uniform(0.905, 0.998)
            inv, pay = add_invoice(v, dj, amt, approver=approver)
            plant("split_under_limit", "invoice", inv["invoice_id"],
                  "scheme %d: %d invoices by %s, limit %.0f" % (scheme_no, k, approver["employee_id"], lim))

# E) Shell vendors that match an employee's bank account or address
bank_emp = ap_clerks[0]
addr_emp = others[12]
both_emp = buyers[1]
shell_specs = [
    ("Frio Valley Consulting LLC", bank_emp, "bank"),
    ("Pecos Ridge Supply Co", addr_emp, "address"),
    ("Concho Business Services Inc", both_emp, "both"),
]
shell_vendors = []
for name, emp, kind in shell_specs:
    ea = emp["_addr"]
    if kind in ("address", "both"):
        # same street address, written differently (long vs short suffix, caps, punctuation)
        alt = fmt_addr(ea, "long" if emp["address_line1"].endswith(ea["short"]) else "short")
        addr1 = alt.upper() + "." if kind == "address" else alt
        city, st, zp = emp["city"], emp["state"], emp["zip"]
    else:
        addr1, city, st, zp = None, None, None, None
    bank = emp["bank_account"] if kind in ("bank", "both") else None
    v = add_vendor(name=name, created=dt.date(2024, rng.randint(3, 11), rng.randint(1, 28)),
                   created_by=rng.choice(ap_clerks)["employee_id"], addr1=addr1, addr2="",
                   city=city, state=st, zp=zp, bank=bank, profile={"lo_exp": 2.6})
    v["_fmt"] = "INV-{n}"
    shell_vendors.append(v)
    plant("vendor_employee_match", "vendor", v["vendor_id"],
          "%s match with employee %s" % (kind, emp["employee_id"]))
    for _ in range(rng.randint(9, 16)):
        amt = rng.uniform(900, 2490)
        add_invoice(v, rand_business_date(FY_START, dt.date(2025, 11, 20)), amt,
                    desc="Consulting services", gl=("6100", "Professional Fees"))

# F) Vendors paid before they were created in the vendor master
late_setup = []
for _ in range(2):
    created = rand_business_date(dt.date(2025, 4, 1), dt.date(2025, 9, 30))
    v = add_vendor(created=created, profile={"lo_exp": 2.3})
    late_setup.append(v)
    n_before = rng.randint(3, 4)
    for j in range(n_before):
        pay_d = created - dt.timedelta(days=rng.randint(5, 60))
        while is_off_day(pay_d):
            pay_d -= dt.timedelta(days=1)
        inv, pay = add_invoice(v, pay_d - dt.timedelta(days=rng.randint(3, 15)), legit_amount(v), pay_date=pay_d)
        plant("paid_before_vendor_created", "payment", pay["payment_id"],
              "paid %s, vendor created %s" % (pay_d.isoformat(), created.isoformat()))
    for _ in range(rng.randint(6, 10)):  # normal activity after setup
        add_invoice(v, rand_business_date(created + dt.timedelta(days=1), dt.date(2025, 11, 20)), legit_amount(v))

# G) One vendor whose invoice amounts are fabricated (breaks Benford's law)
benford_vendor = legit_vendors[2]
# remove its normal history so every invoice for this vendor is fabricated
keep = [i for i in invoices if i["vendor_id"] != benford_vendor["vendor_id"]]
removed = {i["invoice_id"] for i in invoices if i["vendor_id"] == benford_vendor["vendor_id"]}
invoices[:] = keep
payments[:] = [p for p in payments if p["invoice_id"] not in removed]
plant("benford_vendor", "vendor", benford_vendor["vendor_id"], "fabricated amounts, first digits skewed to 4 and 7-9")
for _ in range(95):
    band = rng.choices([(4000, 4999), (7000, 9999), (1000, 3999), (5000, 6999)], weights=[35, 50, 10, 5])[0]
    amt = rng.uniform(*band)
    add_invoice(benford_vendor, rand_business_date(FY_START, dt.date(2025, 11, 20)), amt)

# ------------------------------------------------------------------- write
# Re-number invoices in date order so IDs do not reveal which rows were planted
invoices.sort(key=lambda r: (r["invoice_date"], rng.random()))
inv_remap = {}
for k, inv in enumerate(invoices, 100001):
    inv_remap[inv["invoice_id"]] = k
    inv["invoice_id"] = k
for p in payments:
    p["invoice_id"] = inv_remap[p["invoice_id"]]
for a in answer_key:
    if a["entity_type"] == "invoice":
        a["entity_id"] = inv_remap[a["entity_id"]]
# Re-number payments in posting order so IDs do not reveal planted rows
payments.sort(key=lambda p: (p["payment_date"], p["invoice_id"]))
remap = {}
for k, p in enumerate(payments, 1):
    new = "P%06d" % k
    remap[p["payment_id"]] = new
    p["payment_id"] = new
for a in answer_key:
    if a["entity_type"] == "payment":
        a["entity_id"] = remap[a["entity_id"]]


def public(rows):
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]


tables = {
    "employees": public(employees),
    "vendors": public(vendors),
    "invoices": invoices,
    "payments": payments,
    "approval_limits": [{"approval_tier": t, "limit_amount": l} for t, l in APPROVAL_TIERS],
    "holidays": [{"holiday_date": d, "holiday_name": n} for d, n in HOLIDAYS],
}

for name, rows in tables.items():
    with open(os.path.join(DATA, name + ".csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

with open(os.path.join(KEY, "answer_key.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["pattern", "entity_type", "entity_id", "detail"])
    w.writeheader()
    w.writerows(answer_key)

db_path = os.path.join(DATA, "ap_fraud.db")
if os.path.exists(db_path):
    os.remove(db_path)
con = sqlite3.connect(db_path)
schema = {
    "employees": """employee_id TEXT PRIMARY KEY, full_name TEXT, department TEXT, job_title TEXT,
        approval_tier TEXT, approval_limit REAL, address_line1 TEXT, address_line2 TEXT, city TEXT,
        state TEXT, zip TEXT, bank_account TEXT, hire_date TEXT""",
    "vendors": """vendor_id TEXT PRIMARY KEY, vendor_name TEXT, address_line1 TEXT, address_line2 TEXT,
        city TEXT, state TEXT, zip TEXT, bank_account TEXT, payment_terms_days INTEGER,
        created_date TEXT, created_by TEXT REFERENCES employees(employee_id), status TEXT""",
    "invoices": """invoice_id INTEGER PRIMARY KEY, vendor_id TEXT REFERENCES vendors(vendor_id),
        invoice_number TEXT, invoice_date TEXT, amount REAL, gl_account TEXT, description TEXT,
        approver_id TEXT REFERENCES employees(employee_id), entered_by TEXT, received_date TEXT""",
    "payments": """payment_id TEXT PRIMARY KEY, invoice_id INTEGER REFERENCES invoices(invoice_id),
        vendor_id TEXT REFERENCES vendors(vendor_id), payment_date TEXT, amount REAL, method TEXT,
        posted_by TEXT REFERENCES employees(employee_id)""",
    "approval_limits": "approval_tier TEXT PRIMARY KEY, limit_amount REAL",
    "holidays": "holiday_date TEXT PRIMARY KEY, holiday_name TEXT",
}
for name, cols in schema.items():
    con.execute("CREATE TABLE %s (%s)" % (name, cols))
    rows = tables[name]
    keys = list(rows[0].keys())
    con.executemany("INSERT INTO %s (%s) VALUES (%s)" % (name, ",".join(keys), ",".join("?" * len(keys))),
                    [tuple(r[k] for k in keys) for r in rows])
con.commit()
con.close()

print("vendors=%d employees=%d invoices=%d payments=%d planted=%d"
      % (len(vendors), len(employees), len(invoices), len(payments), len(answer_key)))
print("total spend $%.2f" % sum(p["amount"] for p in payments))
