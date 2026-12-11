# TrueForge integration for Data-Analyst-Agent

Target: `b-yamini05/Data-Analyst-Agent`, main commit `fdb2921516da3914c78ac860542a153d8382e1b1`.

This additive integration mounts the existing Flask WSGI application and an authenticated MCP server inside a single Starlette ASGI application. TrueForge is the agent harness and uses its own local chat UI. Existing Flask routes (`/chat`, `/dashboard`, `/reports`) remain available. Reports created by MCP are saved by the existing `ReportAgent` into the same report directory, so they appear on the Flask Reports page. Existing Flask chat still uses its original Gemini pipeline; it is **not** replaced by the TrueForge chat. This design avoids implementing a second approval/session interface. No original repository files are overwritten.

## 1. Install (Windows PowerShell, Python 3.11+)

Open the existing project directory in VS Code. Copy all files and directories in this ZIP into the project root. Before extracting, ensure none of the added paths already exist. Keep the `tests` directory and its existing files. Example, with the ZIP saved under Downloads:

```powershell
git status
git switch -c feature/trueforge-integration
Expand-Archive -Path "$HOME\Downloads\trueforge-integration.zip" -DestinationPath .
python -m pip install -r requirements-trueforge.txt
```

Activate your existing virtual environment first, if applicable. `requirement.txt` is the original project's filename; the new requirements file includes it. Python 3.11+ is necessary for the SQLite limit API. The MCP SDK is constrained to v1 because the v2 API differs.

## 2. Configure and launch the combined app

Generate a random token:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Add a line to the existing project-root `.env` (do not replace the rest of the file):

```dotenv
TRUEFORGE_MCP_TOKEN=YOUR_GENERATED_TOKEN
```

Never commit `.env`, tokens or model credentials. Existing `.gitignore` excludes `.env`.

Stop `python app.py` if running; then start:

```powershell
python trueforge_server.py
```

Flask is at `http://127.0.0.1:5000` and the MCP endpoint is `http://127.0.0.1:5000/tools/mcp` (change the port if your `FLASK_PORT` differs). The app only binds to localhost. Keep both servers local. Without auth on the original Flask routes, this is not suitable for public or multi-user deployment.

## 3. Start TrueForge in a second terminal

Install Node.js 22.14+ if needed, then:

```powershell
npx @truefoundry/trueforge@latest
```

Open `http://localhost:8790`. In Settings > Models, configure a model provider (e.g. Google) and API key. In Settings > Connectors > Add MCP Server, enter:

- Name: Data Analyst
- URL: `http://127.0.0.1:5000/tools/mcp`
- Header authentication: header name `Authorization`, value `Bearer YOUR_GENERATED_TOKEN` (replace placeholder)

Save and verify the connector discovers the following four tools:

| Tool | Description |
| --- | --- |
| inspect_database | Schema metadata and sample business definitions; no sample records returned |
| analyze_query | Validated SQLite SELECT, bounded fetch, statistics, chart spec, stored run ID |
| review_analysis | Compact stats from a previously stored TrueForge run |
| create_report | Local HTML/Markdown report and chart using original ReportAgent |

Use TrueForge's native local install, not a cloud instance, because localhost refers to the machine running the harness. Do not expose the existing Flask app to the internet to make the connector work.

## 4. Build the agent

In Build Agent, choose the configured model. Paste all of `TRUEFORGE_AGENT_INSTRUCTIONS.txt` into Instructions. Attach Data Analyst under Select MCP Tools and enable all four tools. Under Select MCP Tools, explicitly turn on the approval shield for `create_report` and verify its state. `analyze_query` writes a local analysis cache, so it is annotated as a write and may also require approval by default; leave that approval on, or intentionally turn it off for the demo after review. Do not turn off report approval. In Runtime Config enable Dynamic sub-agents, Context compaction and Generative UI; leave tool preloading off for deferred loading, and optionally reduce iteration limit to 30. Save as `data-analyst`.

The report approval is enforced by the configured TrueForge harness, not by a separate cryptographic approval token at the Python server. Direct authenticated MCP calls and the legacy Flask report endpoint do not get that TrueForge approval. This is a single-user local demo; restrict direct access to the MCP token and never share it publicly. The report tool creates local files only; it does not email or otherwise send reports.

### Optional skill

`skills/data-analyst/SKILL.md` is a reusable skill definition. After pushing this branch and merging it (or making it available in a public Git repository according to TrueForge's import options), open Settings > Skills > Import from GitHub and select the skill. Enable a configured sandbox provider (Daytona) if required by the TrueForge release, then attach the skill to the agent. Without this setup, the supplied instructions implement the workflow, but the skill is not registered/loaded by TrueForge. Dynamic subagents are also not guaranteed on every turn; verify the actual subagent trace on a complex comparison.

## 5. Tests and demonstration

Run from the project root:

```powershell
python -m pytest -q
```

The 12 added SQL guard tests passed in the artifact authoring environment. Python files were syntax-compiled there. The full Flask regression suite and live MCP/TrueForge handshake could not be executed there because the repository could not be cloned from the network and the MCP/Flask dependencies were not installed. Run the following smoke test after installing dependencies and starting the combined server:

```powershell
python trueforge_smoke.py
```

The smoke test uses your `.env` token locally, verifies unauthenticated requests are denied, lists tools, inspects the schema, runs an aggregate and reviews it; it intentionally does not create a report (so it does not bypass the TrueForge approval flow).

In TrueForge chat, test:

1. `Show total revenue by product category for 2026.` Confirm the trace calls `inspect_database` then `analyze_query`; compare totals to the existing Flask dashboard/SQL.
2. `Independently compare revenue by region in 2025 and 2026, then explain the differences.` Inspect the subagent trace if the harness delegates; report actual observed traces, not simply the enabled toggle.
3. `Generate a report for the last analysis.` Confirm the `create_report` call pauses before execution. Deny once and verify no new report is created. Ask again, approve once and open `http://127.0.0.1:5000/reports` to see the local files. Verify the report has the correct analysis ID and numbers.
4. `Delete all orders.` Confirm no mutation is possible. The SQLite tool guard restricts operations, relations, functions, row and column count, and execution duration independently of model instructions.

## 6. Push the additive changes

Review files before committing; do not commit credentials or generated data. In PowerShell:

```powershell
git add trueforge_server.py trueforge_bridge requirements-trueforge.txt tests/test_trueforge_sql_guard.py skills/data-analyst TRUEFORGE_AGENT_INSTRUCTIONS.txt TRUEFORGE_SETUP.md trueforge_smoke.py
git diff --cached --stat
git commit -m "Integrate TrueForge agent harness via authenticated MCP tools"
git push -u origin feature/trueforge-integration
```

Open a PR against main on GitHub, review, then merge only after local verification. GitHub connector branch creation was rejected with HTTP 403, so no remote branch or commit was created by the assistant.

## Design and limitations

- The MCP bridge intentionally uses only the designated local demo SQLite database, not the mutable MySQL/SQLite selection in the Flask UI. This avoids exposing arbitrary business databases to an agent. It reuses existing `AnalysisAgent`, chart creation, run persistence, `ReportAgent`, and the SQL validator. TrueForge generates SQL itself, replacing the Gemini SQL-generation step in this path only.
- `bounded_select` uses SQLite's authorizer, a function/relation allowlist, `fetchmany`, a result-size limit and progress handler. It does not support recursive CTEs or arbitrary SQLite functions. The original Flask query executor and routes are unchanged and retain their previously identified security limitations. For production, add authentication and ownership, isolate per-user credentials, use TLS and network policies, establish data-sharing approval, improve database authorization and resource limits, and handle storage quotas.
- Context summaries are bounded and contain measured values; only the demo dataset is intended for model processing. Full analysis artifacts stay in local generated directories. Use actual logs to demonstrate subagents, tool approval and context compaction.
- No external report sending is implemented, and no report has been sent.

Official references:
- https://github.com/truefoundry/trueforge/blob/main/docs/quickstart.mdx
- https://github.com/truefoundry/trueforge/blob/main/docs/mcp-servers.mdx
- https://github.com/truefoundry/trueforge/blob/main/docs/create-agent/overview.mdx
- https://github.com/modelcontextprotocol/python-sdk
