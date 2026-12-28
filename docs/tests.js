// Browser versions of the SQL fraud tests, for the "test your own file" section.
// They follow sql/fraud_tests.sql as closely as a single invoice file allows:
// T5 (vendor = employee) and T6 (paid before vendor setup) need the vendor and
// employee master files, so they only run in the SQL version.
(function (root) {
  "use strict";

  var BENFORD = [0.30103, 0.17609, 0.12494, 0.09691, 0.07918, 0.06695, 0.05799, 0.05115, 0.04576];

  // Small CSV parser: handles quoted fields, commas and newlines inside quotes.
  function parseCSV(text) {
    var rows = [], row = [], field = "", i = 0, q = false, c;
    text = text.replace(/^\uFEFF/, "");
    while (i < text.length) {
      c = text[i];
      if (q) {
        if (c === '"' && text[i + 1] === '"') { field += '"'; i += 2; continue; }
        if (c === '"') { q = false; i++; continue; }
        field += c; i++; continue;
      }
      if (c === '"') { q = true; i++; continue; }
      if (c === ",") { row.push(field); field = ""; i++; continue; }
      if (c === "\r") { i++; continue; }
      if (c === "\n") { row.push(field); rows.push(row); row = []; field = ""; i++; continue; }
      field += c; i++;
    }
    if (field !== "" || row.length) { row.push(field); rows.push(row); }
    rows = rows.filter(function (r) { return r.some(function (x) { return x.trim() !== ""; }); });
    if (!rows.length) return { columns: [], records: [] };
    var cols = rows[0].map(function (h) { return h.trim().toLowerCase(); });
    var recs = rows.slice(1).map(function (r) {
      var o = {};
      cols.forEach(function (h, k) { o[h] = (r[k] || "").trim(); });
      return o;
    });
    return { columns: cols, records: recs };
  }

  function dayNum(s) {
    var t = Date.parse(s + "T00:00:00Z");
    return isNaN(t) ? NaN : t / 86400000;
  }

  function normNumber(s) {
    // same as the SQL: upper case, drop - space / . , letter O typed for zero, leading zeros
    return s.toUpperCase().replace(/[-\s\/.]/g, "").replace(/O/g, "0").replace(/^0+/, "");
  }

  function isRound(a) { return a >= 1000 && Math.round(a * 100) % 100000 === 0; }

  // Check the file has what the tests need and turn amounts and dates into numbers.
  function prepare(parsed) {
    var need = ["invoice_id", "vendor_id", "invoice_number", "invoice_date", "amount"];
    var missing = need.filter(function (c) { return parsed.columns.indexOf(c) < 0; });
    if (missing.length) return { error: "The file is missing these columns: " + missing.join(", ") + "." };
    var bad = 0;
    var recs = parsed.records.map(function (r) {
      var o = Object.assign({}, r);
      o.amount = parseFloat(String(r.amount).replace(/[$,]/g, ""));
      o.day = dayNum(r.invoice_date);
      o.pay_day = r.payment_date ? dayNum(r.payment_date) : NaN;
      o.limit = r.approval_limit ? parseFloat(String(r.approval_limit).replace(/[$,]/g, "")) : NaN;
      if (isNaN(o.amount) || isNaN(o.day)) bad++;
      return o;
    }).filter(function (o) { return !isNaN(o.amount) && !isNaN(o.day); });
    return {
      records: recs, skipped: bad,
      hasPayDate: parsed.columns.indexOf("payment_date") >= 0,
      hasLimits: parsed.columns.indexOf("approver_id") >= 0 && parsed.columns.indexOf("approval_limit") >= 0
    };
  }

  // T1: same vendor and amount, numbers equal after cleanup or differing by a 1-2 character suffix, within 60 days
  function duplicates(recs) {
    var groups = {}, out = [];
    recs.forEach(function (r) {
      r._norm = normNumber(r.invoice_number);
      var k = r.vendor_id + "|" + r.amount.toFixed(2);
      (groups[k] = groups[k] || []).push(r);
    });
    Object.keys(groups).forEach(function (k) {
      var g = groups[k];
      if (g.length < 2) return;
      g.forEach(function (a) {
        g.forEach(function (b) {
          if (a === b || Math.abs(a.day - b.day) > 60) return;
          var same = b._norm === a._norm;
          var suffix = b._norm.length > a._norm.length && b._norm.length - a._norm.length <= 2 &&
                       b._norm.slice(0, a._norm.length) === a._norm;
          if (!same && !suffix) return;
          var bIsSuspect = suffix || (same && (b.day > a.day || (b.day === a.day && String(b.invoice_id) > String(a.invoice_id))));
          if (bIsSuspect) out.push({ row: b, detail: "same amount as invoice " + a.invoice_number + " (" + a.invoice_id + ")" });
        });
      });
    });
    return out;
  }

  // T2 and T2b: exact $1,000 multiples, then without fixed-fee contracts (same vendor and amount in 6+ months)
  function roundDollar(recs, usePay) {
    var hits = recs.filter(function (r) { return isRound(r.amount); });
    var months = {};
    hits.forEach(function (r) {
      var d = usePay && r.payment_date ? r.payment_date : r.invoice_date;
      var k = r.vendor_id + "|" + r.amount;
      (months[k] = months[k] || {})[d.slice(0, 7)] = 1;
    });
    var all = hits.map(function (r) { return { row: r, detail: "exact multiple of $1,000" }; });
    var excl = hits.filter(function (r) { return Object.keys(months[r.vendor_id + "|" + r.amount]).length < 6; })
      .map(function (r) { return { row: r, detail: "round amount, not a recurring contract" }; });
    return { all: all, excl: excl };
  }

  // T3: posted on a Saturday or Sunday (the SQL version also checks the company holiday list)
  function weekend(recs, usePay) {
    var names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
    return recs.filter(function (r) {
      var d = usePay && !isNaN(r.pay_day) ? r.pay_day : r.day;
      var w = new Date(d * 86400000).getUTCDay();
      return w === 0 || w === 6;
    }).map(function (r) {
      var d = usePay && !isNaN(r.pay_day) ? r.pay_day : r.day;
      return { row: r, detail: (usePay ? "paid on a " : "dated on a ") + names[new Date(d * 86400000).getUTCDay()] };
    });
  }

  // T4: 2+ invoices, same vendor and approver, within 7 days, each 90-100% of the limit, together over it
  function splits(recs) {
    var band = recs.filter(function (r) { return !isNaN(r.limit) && r.amount >= 0.9 * r.limit && r.amount < r.limit; });
    return band.map(function (a) {
      var win = band.filter(function (b) {
        return b.vendor_id === a.vendor_id && b.approver_id === a.approver_id && Math.abs(a.day - b.day) <= 7;
      });
      var total = win.reduce(function (s, b) { return s + b.amount; }, 0);
      return win.length >= 2 && total > a.limit
        ? { row: a, detail: win.length + " invoices within 7 days total $" + total.toFixed(2) + " against a $" + a.limit + " limit" }
        : null;
    }).filter(Boolean);
  }

  function firstDigit(a) { var s = String(Math.floor(a)); return parseInt(s[0], 10); }

  // T7: first-digit test on all amounts of $10 or more; T7b: chi-square per vendor with 50+ invoices
  function benford(recs) {
    var counts = [0, 0, 0, 0, 0, 0, 0, 0, 0], byVendor = {}, n = 0;
    recs.forEach(function (r) {
      if (r.amount < 10) return;
      var d = firstDigit(r.amount);
      counts[d - 1]++; n++;
      var v = byVendor[r.vendor_id] = byVendor[r.vendor_id] || { name: r.vendor_name || r.vendor_id, c: [0, 0, 0, 0, 0, 0, 0, 0, 0], n: 0 };
      v.c[d - 1]++; v.n++;
    });
    var overall = counts.map(function (c, k) { return { digit: k + 1, actual: n ? c / n : 0, expected: BENFORD[k] }; });
    var mad = overall.reduce(function (s, d) { return s + Math.abs(d.actual - d.expected); }, 0) / 9;
    var vendors = Object.keys(byVendor).filter(function (k) { return byVendor[k].n >= 50; }).map(function (k) {
      var v = byVendor[k], chi = 0;
      v.c.forEach(function (o, j) { var e = v.n * BENFORD[j]; chi += (o - e) * (o - e) / e; });
      return { vendor_id: k, vendor_name: v.name, invoices: v.n, chi_square: chi, flag: chi > 20.09 };
    }).sort(function (a, b) { return b.chi_square - a.chi_square; });
    return { overall: overall, mad: mad, n: n, vendors: vendors };
  }

  function madLabel(m) {
    return m < 0.006 ? "close conformity" : m < 0.012 ? "acceptable" : m < 0.015 ? "marginal" : "nonconforming";
  }

  function runAll(parsed) {
    var p = prepare(parsed);
    if (p.error) return p;
    var recs = p.records;
    var rd = roundDollar(recs, p.hasPayDate);
    var bf = benford(recs);
    var flaggedVendors = bf.vendors.filter(function (v) { return v.flag; });
    var bfRows = [];
    flaggedVendors.forEach(function (v) {
      recs.forEach(function (r) {
        if (r.vendor_id === v.vendor_id) bfRows.push({ row: r, detail: "vendor fails Benford (chi-square " + v.chi_square.toFixed(1) + ")" });
      });
    });
    var tests = [
      { id: "T1", name: "Duplicate invoices", hits: duplicates(recs) },
      { id: "T2", name: "Round-dollar amounts", hits: rd.all },
      { id: "T2b", name: "Round-dollar, recurring contracts removed", hits: rd.excl },
      { id: "T3", name: p.hasPayDate ? "Weekend payments" : "Weekend invoice dates", hits: weekend(recs, p.hasPayDate) },
      { id: "T4", name: "Split under approval limit", hits: p.hasLimits ? splits(recs) : null,
        note: p.hasLimits ? "" : "Needs approver_id and approval_limit columns." },
      { id: "T7b", name: "Benford by vendor (50+ invoices)", hits: bfRows,
        note: bf.vendors.length ? flaggedVendors.length + " of " + bf.vendors.length + " vendors flagged" : "No vendor has 50 or more invoices." }
    ];
    return { invoices: recs.length, skipped: p.skipped, tests: tests, benford: bf, madLabel: madLabel(bf.mad) };
  }

  var api = { parseCSV: parseCSV, runAll: runAll, normNumber: normNumber, madLabel: madLabel, BENFORD: BENFORD };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.APTests = api;
})(this);
