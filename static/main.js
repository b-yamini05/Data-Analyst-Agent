const health = document.querySelector("[data-health]");
const toggle = document.querySelector("[data-nav-toggle]");
if (toggle) {
    toggle.addEventListener("click", () => {
        document.body.classList.toggle("nav-open");
    });
}
async function refreshHealth() {
    if (!health) return;
    try {
        const response = await fetch("/api/health");
        const data = await response.json();
        const online = Boolean(data.database && data.database.online);
        const db = data.database ? data.database.db_type : "db";
        health.textContent = online
            ? (data.gemini_configured ? db : `${db} · no API key`)
            : "database offline";
        health.classList.toggle("is-offline", !online || !data.gemini_configured);
    } catch (error) {
        health.textContent = "offline";
        health.classList.add("is-offline");
    }
}
refreshHealth();