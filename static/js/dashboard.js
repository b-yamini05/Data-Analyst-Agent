(() => {
  "use strict";
  const $ = s => document.querySelector(s);
  function el(tag, value, cls) { const node = document.createElement(tag); if (value != null) node.textContent = String(value); if (cls) node.className = cls; return node; }
  function format(k) {
    if (k.value == null) return "—";
    if (typeof k.value !== "number") return String(k.value);
    const n = new Intl.NumberFormat(undefined, {maximumFractionDigits: 2}).format(k.value);
    return k.format === "money" ? "$" + n : k.format === "percent" ? n + "%" : n;
  }
  async function chart(id, rows, key, type) {
    const node = $(id);
    if (!rows.length || !window.Plotly) { node.textContent = rows.length ? "Chart library unavailable." : "No data."; return; }
    try {
      await window.Plotly.newPlot(node, [{x: rows.map(r => r[key]), y: rows.map(r => r.revenue), type, ...(type === "scatter" ? {mode: "lines+markers"} : {})}], {paper_bgcolor: "transparent", plot_bgcolor: "transparent", font: {color: "#e8eef6"}, margin: {t: 15, l: 65, r: 15, b: 70}}, {responsive: true});
    } catch (_) { node.textContent = "Chart unavailable."; }
  }
  async function load() {
    try {
      const response = await fetch("/api/dashboard"), data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      $("#dashboard-note").textContent = data.dialect;
      $("#kpi-grid").replaceChildren(...(data.kpis || []).map(k => { const a = el("article", null, "panel kpi"); a.append(el("p", k.label), el("strong", format(k)), el("p", k.detail, "hint")); return a; }));
      const generic = data.mode === "generic";
      $(".chart-grid").hidden = generic; $(".chart-grid").style.display = generic ? "none" : "";
      $("#segment-panel").hidden = generic; $("#relation-panel").hidden = !generic;
      if (generic) { $("#relation-list").replaceChildren(...(data.relations || []).map(r => el("p", `${r.name} · ${r.type} · ${r.row_count} rows`))); return; }
      $("#segment-list").replaceChildren(...(data.segments || []).map(r => el("p", `${r.segment}: ${format({value: r.revenue, format: "money"})}`)));
      await Promise.all([chart("#monthly-chart", data.monthly || [], "month", "scatter"), chart("#category-chart", data.categories || [], "category", "bar")]);
    } catch (err) { $("#dashboard-note").textContent = err.message; }
  }
  load();
})();
