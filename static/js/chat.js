(() => {
  "use strict";
  const $ = s => document.querySelector(s);
  const form = $("#db-form"), composer = $("#composer"), question = $("#question");
  const transcript = $("#transcript"), schemaList = $("#schema-list"), message = $("#db-message");
  const history = [];
  let busy = false;
  function element(tag, text, cls) {
    const n = document.createElement(tag);
    if (text != null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  }
  async function api(url, data) {
    const response = await fetch(url, data === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
    let result;
    try { result = await response.json(); } catch (_) { throw new Error(`HTTP ${response.status}: invalid response`); }
    if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
    return result;
  }
  function table(columns, rows) {
    const t = element("table", null, "data-table"), thead = t.createTHead(), hr = thead.insertRow();
    columns.forEach(c => hr.append(element("th", c)));
    const body = t.createTBody();
    rows.forEach(row => { const r = body.insertRow(); columns.forEach(c => r.append(element("td", row[c] == null ? "" : row[c]))); });
    const wrapper = element("div"); wrapper.style.overflowX = "auto"; wrapper.append(t); return wrapper;
  }
  function mode() { document.body.classList.toggle("db-mysql", form.elements.db_type.value === "mysql"); }
  function displaySchema(data) {
    const status = data.status || {};
    $("[data-db-pill]").textContent = status.online ? (status.db_type || data.dialect) : "offline";
    if (status.db_type) { form.elements.db_type.value = status.db_type; mode(); }
    if (status.db_type === "sqlite" && status.label) form.elements.sqlite_path.value = status.label;
    if (status.db_type === "mysql" && status.mysql) {
      for (const key of ["host", "port", "user", "database"]) form.elements[key].value = status.mysql[key] ?? "";
    }
    $("#reset-sample").disabled = !status.can_reset_demo || !data.is_demo;
    schemaList.replaceChildren();
    for (const rel of data.relations || []) {
      const d = element("details"); d.append(element("summary", `${rel.name} (${rel.row_count} rows)`));
      d.append(table(["name", "type"], rel.columns || [])); schemaList.append(d);
    }
    if (!schemaList.children.length) schemaList.append(element("p", "No relations found."));
  }
  async function refreshSchema() {
    try { displaySchema(await api("/api/schema")); }
    catch (err) { schemaList.textContent = err.message; $("[data-db-pill]").textContent = "unavailable"; $("#reset-sample").disabled = true; }
  }
  function setBusy(value) {
    busy = value;
    composer.querySelector("button").disabled = value;
    form.querySelector('[type="submit"]').disabled = value;
  }
  function addMessage(role, text) {
    const article = element("article", null, `message ${role}`);
    article.append(element("p", role === "user" ? "You" : "Analyst", "who"), element("p", text));
    transcript.append(article); article.scrollIntoView({block: "end"}); return article;
  }
  form.addEventListener("change", mode);
  form.addEventListener("submit", async e => {
    e.preventDefault(); if (busy) return; setBusy(true); message.textContent = "Connecting…";
    try {
      const data = Object.fromEntries(new FormData(form));
      displaySchema(await api("/api/database", data)); history.length = 0; message.textContent = "Connected.";
      form.elements.password.value = "";
    } catch (err) { message.textContent = err.message; }
    finally { setBusy(false); }
  });
  $("#reset-sample").addEventListener("click", async () => {
    if (busy || !window.confirm("Reset the designated demo database? Existing demo data will be backed up.")) return;
    setBusy(true);
    try { await api("/api/database/reset", {confirm: true}); history.length = 0; await refreshSchema(); message.textContent = "Demo reloaded."; }
    catch (err) { message.textContent = err.message; }
    finally { setBusy(false); }
  });
  document.querySelectorAll("[data-sample]").forEach(b => b.addEventListener("click", () => { question.value = b.textContent.trim(); question.focus(); }));
  composer.addEventListener("submit", async e => {
    e.preventDefault(); const text = question.value.trim(); if (!text || busy) return;
    setBusy(true); addMessage("user", text); question.value = "";
    const pending = addMessage("assistant", "Analyzing…");
    try {
      const data = await api("/api/chat", {question: text, history: history.slice(-6)});
      pending.replaceChildren(element("p", "Analyst", "who"), element("p", data.answer));
      history.push({role: "user", content: text}, {role: "assistant", content: data.answer || ""});
      if (history.length > 6) history.splice(0, history.length - 6);
      if (!data.refused) {
        const card = element("div", null, "answer-card");
        for (const [title, items] of [["Insights", data.insights], ["Recommendations", data.recommendations]]) {
          if (!items?.length) continue;
          const ul = element("ul"); items.forEach(x => ul.append(element("li", x))); card.append(element("h3", title), ul);
        }
        for (const warning of data.warnings || []) card.append(element("p", warning, "warning"));
        if (data.sql) { const d = element("details", null, "sql-block"); d.append(element("summary", "View SQL"), element("pre", data.sql)); card.append(d); }
        if (data.preview?.length) card.append(element("h3", "Result preview"), table(data.columns || [], data.preview));
        if (data.chart) {
          const plot = element("div", null, "chart-slot"); card.append(plot); pending.append(card);
          try { if (window.Plotly) await window.Plotly.newPlot(plot, data.chart.data, data.chart.layout, {responsive: true}); else plot.textContent = "Chart library unavailable."; }
          catch (_) { plot.textContent = "Chart unavailable."; }
        }
        const report = element("button", "Generate report", "button button-quiet"); report.type = "button";
        report.addEventListener("click", async () => {
          report.disabled = true;
          try {
            const result = await api("/api/reports", {analysis_id: data.id});
            const links = element("div", null, "row-actions");
            for (const [label, filename] of [["HTML", result.html], ["Markdown", result.markdown], ["Chart", result.chart]]) {
              if (!filename) continue;
              const link = element("a", label); link.href = `/api/reports/file/${encodeURIComponent(filename)}`; links.append(link);
            }
            report.replaceWith(links);
          } catch (err) { report.disabled = false; card.append(element("p", err.message, "error-text")); }
        });
        card.append(report); if (!card.parentNode) pending.append(card);
      }
    } catch (err) { pending.replaceChildren(element("p", err.message, "error-text")); question.value = text; }
    finally { setBusy(false); pending.scrollIntoView({block: "end"}); }
  });
  $("#reset-sample").disabled = true; mode(); refreshSchema();
})();
