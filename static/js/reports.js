(() => {
  "use strict";
  const root = document.querySelector("#report-list");
  function el(tag, text, cls) { const n = document.createElement(tag); if (text != null) n.textContent = String(text); if (cls) n.className = cls; return n; }
  async function load() {
    try {
      const response = await fetch("/api/reports"), data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      root.replaceChildren();
      for (const report of data.reports || []) {
        const row = el("article", null, "panel report-row"), info = el("div"), links = el("div", null, "row-actions");
        info.append(el("strong", report.title), el("p", report.modified, "hint"));
        for (const [label, file] of [["HTML", report.html], ["Markdown", report.markdown], ["Chart", report.chart]]) {
          if (!file) continue;
          const a = el("a", label, "button button-quiet"); a.href = `/api/reports/file/${encodeURIComponent(file)}`; links.append(a);
        }
        row.append(info, links); root.append(row);
      }
      if (!root.children.length) root.append(el("p", "No reports yet. Generate one from the chat.", "hint"));
    } catch (err) { root.replaceChildren(el("p", err.message, "error-text")); }
  }
  load();
})();
