// Dashboard for the AP fraud project. Reads data.json (built by
// scripts/build_dashboard_data.py) and draws everything with plain SVG.
(function () {
  "use strict";

  var NS = "http://www.w3.org/2000/svg";
  var DATA = null;
  var tip = document.getElementById("tooltip");

  // ------------------------------------------------------------ helpers
  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function money(v, dp) {
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: dp || 0, maximumFractionDigits: dp || 0 });
  }
  function short$(v) {
    if (v >= 1e6) return "$" + (v / 1e6).toFixed(v >= 1e7 ? 1 : 2) + "M";
    if (v >= 1e3) return "$" + (v / 1e3).toFixed(v >= 1e5 ? 0 : 1) + "K";
    return "$" + Math.round(v);
  }
  function pct(v) { return Math.round(v * 100) + "%"; }
  function el(tag, attrs, parent) {
    var n = document.createElementNS(NS, tag);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function text(parent, x, y, s, attrs) {
    var t = el("text", Object.assign({ x: x, y: y }, attrs || {}), parent);
    t.textContent = s;
    return t;
  }
  function svgBox(container, w, h) {
    container.innerHTML = "";
    return el("svg", { viewBox: "0 0 " + w + " " + h, role: "img" }, container);
  }
  function showTip(html, ev) {
    tip.innerHTML = html;
    tip.hidden = false;
    var x = ev.clientX + 14, y = ev.clientY + 14;
    var r = tip.getBoundingClientRect();
    if (x + r.width > window.innerWidth - 8) x = ev.clientX - r.width - 14;
    if (y + r.height > window.innerHeight - 8) y = ev.clientY - r.height - 14;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  function hideTip() { tip.hidden = true; }

  // Rounded end on the value side only, square at the baseline
  function hBarPath(x0, y, w, h) {
    var r = Math.min(4, w, h / 2);
    if (w <= 0) return "";
    return "M" + x0 + "," + y + "H" + (x0 + w - r) + "Q" + (x0 + w) + "," + y + " " + (x0 + w) + "," + (y + r) +
      "V" + (y + h - r) + "Q" + (x0 + w) + "," + (y + h) + " " + (x0 + w - r) + "," + (y + h) + "H" + x0 + "Z";
  }
  function vBarPath(x, y0, w, h) {
    var r = Math.min(4, h, w / 2);
    if (h <= 0) return "";
    return "M" + x + "," + y0 + "V" + (y0 - h + r) + "Q" + x + "," + (y0 - h) + " " + (x + r) + "," + (y0 - h) +
      "H" + (x + w - r) + "Q" + (x + w) + "," + (y0 - h) + " " + (x + w) + "," + (y0 - h + r) + "V" + y0 + "Z";
  }

  // Horizontal bar chart, one series
  function hBars(container, rows, opts) {
    var W = 560, rowH = 30, labelW = opts.labelW || 170, top = 6, H = top + rows.length * rowH + 4;
    var svg = svgBox(container, W, H);
    svg.setAttribute("aria-label", opts.aria);
    var max = opts.max || Math.max.apply(null, rows.map(function (r) { return r.value; }));
    var plotW = W - labelW - 60;
    rows.forEach(function (r, i) {
      var y = top + i * rowH;
      text(svg, labelW - 10, y + rowH / 2 + 4, r.label, { "text-anchor": "end" });
      var w = Math.max(r.value > 0 ? 2 : 0, plotW * r.value / max);
      el("rect", { x: labelW, y: y + 7, width: plotW, height: rowH - 14, fill: "var(--surface-2)", rx: 4 }, svg);
      var bar = el("path", { d: hBarPath(labelW, y + 7, w, rowH - 14), fill: "var(--series-1)" }, svg);
      text(svg, labelW + w + 6, y + rowH / 2 + 4, opts.fmt(r.value), { "class": "val" });
      var hit = el("rect", { x: 0, y: y, width: W, height: rowH, fill: "transparent" }, svg);
      hit.addEventListener("mousemove", function (ev) { bar.setAttribute("opacity", ".8"); showTip(r.tip, ev); });
      hit.addEventListener("mouseleave", function () { bar.removeAttribute("opacity"); hideTip(); });
    });
  }

  // ------------------------------------------------------------ overview
  function tiles() {
    var s = DATA.summary;
    var iso = DATA.model_metrics[0];
    var items = [
      { label: "Invoices tested", value: s.invoices.toLocaleString(), note: short$(s.spend) + " of spend, 100% of the year" },
      { label: "Flagged by the SQL tests", value: s.flagged_invoices.toLocaleString(), note: short$(s.flagged_dollars) + " across 7 tests" },
      { label: "Flags that were planted fraud", value: pct(s.flagged_true / s.flagged_invoices), note: s.flagged_true + " of " + s.flagged_invoices + "; all " + s.planted_invoices + " planted invoices found" },
      { label: "Fraud in the model's top 50", value: pct(iso.precision_top50), note: "against a " + (100 * s.planted_invoices / s.invoices).toFixed(1) + "% base rate, with no labels" }
    ];
    $("tiles").innerHTML = items.map(function (t) {
      return '<div class="tile"><div class="label">' + esc(t.label) + '</div><div class="value">' + esc(t.value) +
        '</div><div class="note">' + esc(t.note) + "</div></div>";
    }).join("");
  }

  function testsTable() {
    var rows = DATA.tests.map(function (t) {
      return "<tr><td>" + esc(t.description) + '</td><td class="num">' + t.flagged + " " + esc(t.unit) +
        '</td><td class="num">' + t.true_hits + '</td><td class="num"><div class="bar-cell">' + pct(t.precision) +
        '<div class="mini-bar"><span style="width:' + (100 * t.precision) + '%"></span></div></div></td><td class="num">' +
        pct(t.recall) + "</td></tr>";
    }).join("");
    $("tests-table").innerHTML = '<thead><tr><th>Test</th><th class="num">Flagged</th><th class="num">True hits</th>' +
      '<th class="num">Precision</th><th class="num">Recall</th></tr></thead><tbody>' + rows + "</tbody>";
  }

  function flagsChart() {
    hBars($("flags-chart"), DATA.flags_by_test.map(function (kv) {
      return { label: kv[0], value: kv[1], tip: "<b>" + esc(kv[0]) + "</b><br>" + kv[1] + " invoices flagged" };
    }), { aria: "Invoices flagged by each test", fmt: function (v) { return v; }, labelW: 150 });
  }

  function patternChart() {
    var names = {
      round_dollar: "Round-dollar", paid_before_vendor_created: "Paid before setup", weekend_holiday: "Weekend / holiday",
      split_under_limit: "Split purchases", benford_vendor: "Benford vendor", vendor_employee_match: "Vendor = employee",
      duplicate_invoice: "Duplicate invoices"
    };
    var rows = DATA.iforest_by_pattern.slice().sort(function (a, b) { return b.iforest_recall_top300 - a.iforest_recall_top300; });
    hBars($("pattern-chart"), rows.map(function (r) {
      return {
        label: names[r.pattern] || r.pattern, value: r.iforest_recall_top300,
        tip: "<b>" + esc(names[r.pattern] || r.pattern) + "</b><br>" + r.caught_in_iforest_top300 + " of " + r.planted_invoices +
          " planted invoices in the model's top 300<br>SQL tests caught " + r.caught_by_sql_rules
      };
    }), { aria: "Share of each planted scheme in the anomaly model's top 300", fmt: pct, max: 1, labelW: 150 });
  }

  function benfordChart() {
    var b = DATA.benford, W = 560, H = 260, L = 44, R = 10, T = 10, B = 30;
    $("benford-sub").textContent = "First digit of every invoice amount against the share Benford's law expects. Mean absolute deviation " +
      b[0].mad_all_digits + ", which Nigrini calls close conformity. One vendor fails on its own; see the vendor test.";
    $("benford-legend").innerHTML = '<span><i style="background:var(--series-1)"></i>Actual share</span>' +
      '<span><i class="line" style="background:var(--expected)"></i>Benford expected</span>';
    var svg = svgBox($("benford-chart"), W, H);
    svg.setAttribute("aria-label", "Benford first-digit test, actual against expected");
    var max = 0.35, pw = W - L - R, ph = H - T - B, bw = pw / 9;
    [0, 0.1, 0.2, 0.3].forEach(function (v) {
      var y = T + ph - ph * v / max;
      el("line", { x1: L, x2: W - R, y1: y, y2: y, "class": "gridline" }, svg);
      text(svg, L - 6, y + 4, pct(v), { "text-anchor": "end" });
    });
    var pts = [];
    b.forEach(function (d, i) {
      var x = L + i * bw, h = ph * d.actual_share / max;
      var bar = el("path", { d: vBarPath(x + 6, T + ph, bw - 12, h), fill: "var(--series-1)" }, svg);
      text(svg, x + bw / 2, H - 10, d.digit, { "text-anchor": "middle" });
      pts.push([x + bw / 2, T + ph - ph * d.expected_share / max]);
      var hit = el("rect", { x: x, y: T, width: bw, height: ph, fill: "transparent" }, svg);
      hit.addEventListener("mousemove", function (ev) {
        bar.setAttribute("opacity", ".8");
        showTip("<b>First digit " + d.digit + "</b><br>" + d.invoices + " invoices<br>Actual " + (100 * d.actual_share).toFixed(1) +
          "%, expected " + (100 * d.expected_share).toFixed(1) + "%", ev);
      });
      hit.addEventListener("mouseleave", function () { bar.removeAttribute("opacity"); hideTip(); });
    });
    el("polyline", { points: pts.map(function (p) { return p.join(","); }).join(" "), fill: "none", stroke: "var(--expected)", "stroke-width": 2, "pointer-events": "none" }, svg);
    pts.forEach(function (p) { el("circle", { cx: p[0], cy: p[1], r: 3.5, fill: "var(--expected)", stroke: "var(--surface-1)", "stroke-width": 2, "pointer-events": "none" }, svg); });
  }

  function scatter() {
    var pts = DATA.points, W = 1100, H = 420, L = 56, R = 16, T = 10, B = 40;
    $("scatter-legend").innerHTML = '<span><i style="background:var(--series-1)"></i>No rule hit</span>' +
      '<span><i style="background:var(--series-2)"></i>Flagged by at least one SQL test</span>';
    var svg = svgBox($("scatter"), W, H);
    svg.setAttribute("aria-label", "Scatter of invoice amount against anomaly score");
    var lx0 = 1, lx1 = Math.log10(Math.max.apply(null, pts.map(function (p) { return p[1]; })) * 1.2);
    var ys = pts.map(function (p) { return p[2]; });
    var y0 = Math.floor(Math.min.apply(null, ys) * 20) / 20, y1 = Math.ceil(Math.max.apply(null, ys) * 20) / 20;
    var pw = W - L - R, ph = H - T - B;
    function sx(a) { return L + pw * (Math.log10(Math.max(a, 10)) - lx0) / (lx1 - lx0); }
    function sy(v) { return T + ph - ph * (v - y0) / (y1 - y0); }
    for (var v = y0; v <= y1 + 1e-9; v += 0.05) {
      el("line", { x1: L, x2: W - R, y1: sy(v), y2: sy(v), "class": "gridline" }, svg);
      text(svg, L - 6, sy(v) + 4, v.toFixed(2), { "text-anchor": "end" });
    }
    [10, 100, 1000, 10000, 100000].forEach(function (a) {
      if (Math.log10(a) > lx1) return;
      el("line", { x1: sx(a), x2: sx(a), y1: T, y2: T + ph, "class": "gridline" }, svg);
      text(svg, sx(a), H - 20, short$(a), { "text-anchor": "middle" });
    });
    text(svg, L + pw / 2, H - 2, "Invoice amount (log scale)", { "text-anchor": "middle" });
    text(svg, 12, T + ph / 2, "Anomaly score", { "text-anchor": "middle", transform: "rotate(-90 12 " + (T + ph / 2) + ")" });
    var g0 = el("g", {}, svg), g1 = el("g", {}, svg);
    var screen = pts.map(function (p) {
      var c = { x: sx(p[1]), y: sy(p[2]), p: p };
      el("circle", {
        cx: c.x.toFixed(1), cy: c.y.toFixed(1), r: p[3] ? 3.5 : 2.5,
        fill: p[3] ? "var(--series-2)" : "var(--series-1)", "fill-opacity": p[3] ? 0.95 : 0.45,
        stroke: p[3] ? "var(--surface-1)" : "none", "stroke-width": p[3] ? 1 : 0
      }, p[3] ? g1 : g0);
      return c;
    });
    var ring = el("circle", { r: 7, fill: "none", stroke: "var(--text-primary)", "stroke-width": 2, visibility: "hidden", "pointer-events": "none" }, svg);
    var queueIds = {};
    DATA.queue.forEach(function (q) { queueIds[q.invoice_id] = q; });
    var near = null;
    function nearest(ev) {
      var r = svg.getBoundingClientRect(), k = W / r.width;
      var mx = (ev.clientX - r.left) * k, my = (ev.clientY - r.top) * k, best = null, bd = 144;
      screen.forEach(function (c) {
        var d = (c.x - mx) * (c.x - mx) + (c.y - my) * (c.y - my);
        if (d < bd || (best && d === bd && c.p[3])) { bd = d; best = c; }
      });
      return best;
    }
    svg.addEventListener("mousemove", function (ev) {
      near = nearest(ev);
      if (!near) { ring.setAttribute("visibility", "hidden"); hideTip(); svg.style.cursor = ""; return; }
      ring.setAttribute("cx", near.x); ring.setAttribute("cy", near.y); ring.setAttribute("visibility", "visible");
      var q = queueIds[near.p[0]];
      svg.style.cursor = q ? "pointer" : "";
      showTip("<b>Invoice " + near.p[0] + "</b>" + (q ? "<br>" + esc(q.vendor_name) : "") + "<br>" + money(near.p[1], 2) +
        "<br>Anomaly score " + near.p[2].toFixed(3) + (q ? "<br>Rules: " + esc(q.rule_hits.join(", ") || "none") + "<br>Click to open" : "<br>No rule hit"), ev);
    });
    svg.addEventListener("mouseleave", function () { ring.setAttribute("visibility", "hidden"); hideTip(); });
    svg.addEventListener("click", function () {
      if (near && queueIds[near.p[0]]) { hideTip(); openInQueue(near.p[0]); }
    });
  }

  // ------------------------------------------------------------ review queue
  var selected = null;
  function queueSetup() {
    var tests = {};
    DATA.queue.forEach(function (q) { q.rule_hits.forEach(function (h) { tests[h] = 1; }); });
    $("f-test").innerHTML += Object.keys(tests).sort().map(function (t) { return '<option value="' + esc(t) + '">' + esc(t) + "</option>"; }).join("");
    ["f-test", "f-source", "f-sort"].forEach(function (id) { $(id).addEventListener("change", drawQueue); });
    $("f-search").addEventListener("input", drawQueue);
    drawQueue();
  }

  function filtered() {
    var t = $("f-test").value, src = $("f-source").value, sort = $("f-sort").value, s = $("f-search").value.trim().toLowerCase();
    var rows = DATA.queue.filter(function (q) {
      if (t && q.rule_hits.indexOf(t) < 0) return false;
      if (src === "rules" && !q.rule_hits.length) return false;
      if (src === "model" && q.rule_hits.length) return false;
      if (s && (q.vendor_name + " " + q.invoice_number + " " + q.invoice_id + " " + q.vendor_id).toLowerCase().indexOf(s) < 0) return false;
      return true;
    });
    rows.sort(function (a, b) {
      if (sort === "amount") return b.amount - a.amount;
      if (sort === "date") return a.invoice_date < b.invoice_date ? -1 : a.invoice_date > b.invoice_date ? 1 : 0;
      return a.anomaly_rank - b.anomaly_rank;
    });
    return rows;
  }

  function drawQueue() {
    var rows = filtered();
    $("queue-count").textContent = rows.length + " invoices. Every rule hit is here, plus the 100 most unusual invoices that no rule caught.";
    $("queue-table").innerHTML = '<thead><tr><th class="num">Rank</th><th>Invoice</th><th>Vendor</th><th class="num">Amount</th><th>Rules hit</th></tr></thead><tbody>' +
      rows.map(function (q) {
        return '<tr data-id="' + q.invoice_id + '"' + (selected === q.invoice_id ? ' class="sel"' : "") + '><td class="num">' + q.anomaly_rank +
          "</td><td>" + q.invoice_id + "</td><td>" + esc(q.vendor_name) + '</td><td class="num">' + money(q.amount, 2) + "</td><td>" +
          (q.rule_hits.length ? esc(q.rule_hits.join(", ")) : '<span class="sub">model only</span>') + "</td></tr>";
      }).join("") + "</tbody>";
    Array.prototype.forEach.call($("queue-table").querySelectorAll("tbody tr"), function (tr) {
      tr.addEventListener("click", function () { showDetail(+tr.getAttribute("data-id")); });
    });
  }

  function showDetail(id) {
    var q = DATA.queue.filter(function (x) { return x.invoice_id === id; })[0];
    if (!q) return;
    selected = id;
    Array.prototype.forEach.call($("queue-table").querySelectorAll("tbody tr"), function (tr) {
      tr.classList.toggle("sel", +tr.getAttribute("data-id") === id);
    });
    var names = {
      round_dollar: "round-dollar", paid_before_vendor_created: "paid before vendor setup", weekend_holiday: "weekend or holiday posting",
      split_under_limit: "split purchase", benford_vendor: "fabricated amounts (Benford vendor)", vendor_employee_match: "vendor matches an employee",
      duplicate_invoice: "duplicate invoice"
    };
    $("detail").innerHTML =
      "<h3>Invoice " + q.invoice_id + "</h3><p class=\"sub\">" + esc(q.vendor_name) + " (" + esc(q.vendor_id) + ")</p>" +
      (q.rule_hits.length ? q.rule_hits.map(function (h) { return '<span class="chip rule">' + esc(h) + "</span>"; }).join("") : '<span class="chip">No rule hit, model lead</span>') +
      "<dl>" +
      "<dt>Amount</dt><dd>" + money(q.amount, 2) + "</dd>" +
      "<dt>Invoice</dt><dd>" + esc(q.invoice_number) + ", dated " + esc(q.invoice_date) + "</dd>" +
      "<dt>Payment</dt><dd>" + esc(q.payment_id) + " on " + esc(q.payment_date) + " (" + q.days_to_pay + " days), posted by " + esc(q.posted_by) + "</dd>" +
      "<dt>Approver</dt><dd>" + esc(q.approver_id) + ", invoice is " + Math.round(100 * q.near_limit_ratio) + "% of their limit</dd>" +
      "<dt>Vendor age</dt><dd>" + (q.vendor_age_days < 0 ? "paid " + (-q.vendor_age_days) + " days before setup" : q.vendor_age_days + " days at payment") + "</dd>" +
      "<dt>Anomaly rank</dt><dd>" + q.anomaly_rank + " of " + DATA.summary.invoices + " (score " + q.anomaly_score.toFixed(3) + ")</dd>" +
      "<dt>Supervised model</dt><dd>" + q.supervised_prob.toFixed(2) + " probability</dd>" +
      "</dl>" +
      '<div class="note-block"><p><b>Why it stands out:</b> ' + esc(q.why) + "</p><p><b>What I would check next:</b> " + esc(q.next_steps) + "</p></div>" +
      '<p class="check ' + (q.planted ? "yes" : "no") + '">Answer key: ' +
      (q.planted ? "planted fraud (" + esc(q.planted_patterns.map(function (p) { return names[p] || p; }).join(", ")) + ")" : "not planted, a false positive to clear") + "</p>";
  }

  function openInQueue(id) {
    switchTab("queue");
    $("f-test").value = ""; $("f-source").value = "all"; $("f-search").value = String(id);
    drawQueue();
    showDetail(id);
  }

  // ------------------------------------------------------------ upload
  function runUpload(textContent, label) {
    var out = $("upload-results");
    var res = window.APTests.runAll(window.APTests.parseCSV(textContent));
    if (res.error) { out.innerHTML = '<div class="card"><p class="error">' + esc(res.error) + "</p></div>"; return; }
    var rows = res.tests.map(function (t) {
      return "<tr><td>" + esc(t.id) + "</td><td>" + esc(t.name) + '</td><td class="num">' + (t.hits ? t.hits.length : "not run") +
        "</td><td>" + esc(t.note || "") + "</td></tr>";
    }).join("");
    var details = res.tests.filter(function (t) { return t.hits && t.hits.length; }).map(function (t) {
      var list = t.hits.slice(0, 200).map(function (h) {
        var r = h.row;
        return "<tr><td>" + esc(r.invoice_id) + "</td><td>" + esc(r.vendor_name || r.vendor_id) + "</td><td>" + esc(r.invoice_number) +
          "</td><td>" + esc(r.invoice_date) + '</td><td class="num">' + money(r.amount, 2) + "</td><td>" + esc(h.detail) + "</td></tr>";
      }).join("");
      return "<details><summary>" + esc(t.id + " " + t.name) + " (" + t.hits.length + ")" + "</summary>" +
        '<div class="table-wrap"><table><thead><tr><th>Invoice</th><th>Vendor</th><th>Number</th><th>Date</th><th class="num">Amount</th><th>Why</th></tr></thead><tbody>' +
        list + "</tbody></table></div>" + (t.hits.length > 200 ? '<p class="sub">Showing the first 200. The download has all of them.</p>' : "") + "</details>";
    }).join("");
    out.innerHTML = '<div class="card"><h2>Results for ' + esc(label) + "</h2>" +
      '<p class="sub">' + res.invoices.toLocaleString() + " invoices read" + (res.skipped ? ", " + res.skipped + " rows skipped for a bad amount or date" : "") +
      ". Overall first-digit MAD " + res.benford.mad.toFixed(4) + " (" + esc(res.madLabel) + ").</p>" +
      '<div class="table-wrap"><table><thead><tr><th>Test</th><th>What it looks for</th><th class="num">Flags</th><th>Note</th></tr></thead><tbody>' +
      rows + "</tbody></table></div>" +
      '<div class="upload-row"><button class="btn" id="dl-results">Download all flags as CSV</button></div>' + details + "</div>";
    $("dl-results").addEventListener("click", function () {
      var lines = [["test", "invoice_id", "vendor_id", "invoice_number", "invoice_date", "amount", "why"]];
      res.tests.forEach(function (t) {
        (t.hits || []).forEach(function (h) {
          var r = h.row;
          lines.push([t.id, r.invoice_id, r.vendor_id, r.invoice_number, r.invoice_date, r.amount, h.detail]);
        });
      });
      var csv = lines.map(function (l) { return l.map(function (v) { v = String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(","); }).join("\n");
      var a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      a.download = "fraud_test_flags.csv";
      a.click();
    });
  }

  function uploadSetup() {
    $("file").addEventListener("change", function () {
      var f = this.files[0];
      if (!f) return;
      var r = new FileReader();
      r.onload = function () { runUpload(r.result, f.name); };
      r.readAsText(f);
    });
    $("use-sample").addEventListener("click", function () {
      $("upload-results").innerHTML = '<div class="card"><p class="sub">Loading the sample file...</p></div>';
      fetch("sample_invoices.csv").then(function (r) { return r.text(); }).then(function (t) { runUpload(t, "the sample file (Bluebonnet FY2025)"); });
    });
  }

  // ------------------------------------------------------------ tabs
  function switchTab(name) {
    Array.prototype.forEach.call(document.querySelectorAll(".tabs button"), function (b) {
      b.setAttribute("aria-selected", b.getAttribute("data-tab") === name ? "true" : "false");
    });
    ["overview", "queue", "upload"].forEach(function (id) { $(id).hidden = id !== name; });
    if (history.replaceState) history.replaceState(null, "", "#" + name);
  }

  document.querySelectorAll(".tabs button").forEach(function (b) {
    b.addEventListener("click", function () { switchTab(b.getAttribute("data-tab")); });
  });

  fetch("data.json").then(function (r) { return r.json(); }).then(function (d) {
    DATA = d;
    tiles(); testsTable(); flagsChart(); scatter(); benfordChart(); patternChart(); queueSetup(); uploadSetup();
    var h = location.hash.replace("#", "");
    if (h === "queue" || h === "upload") switchTab(h);
    showDetail(filtered()[0] && filtered()[0].invoice_id);
  });
})();
