# Data Analyst Agent

**Autonomous business intelligence powered by TrueForge, Gemini and MCP.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/) [![TrueForge](https://img.shields.io/badge/Agent%20Harness-TrueForge-6C47C7)](https://github.com/truefoundry/trueforge) [![Flask](https://img.shields.io/badge/Backend-Flask-000000?logo=flask)](https://flask.palletsprojects.com/) [![MCP](https://img.shields.io/badge/Protocol-MCP-2563EB)](https://modelcontextprotocol.io/) [![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite)](https://www.sqlite.org/)

**Code Relay 5.0 · IIT Bhubaneswar · Web2 Track: Agentic AI & Automation · Prototype**

Data Analyst Agent turns natural-language business questions into validated SQL, measured statistics, visualizations and human-approved reports with optional email delivery. Instead of stopping at a generated SQL query, it coordinates specialized agents, executes tools against a real demo database, attempts to recover from query errors and presents results that a business user can act on.

## Contents

- [Problem and solution](#problem-and-solution)
- [Architecture and workflow](#architecture-and-workflow)
- [TrueForge capability map](#trueforge-capability-map)
- [MCP tools and custom skill](#mcp-tools-and-custom-skill)
- [Automatic failure recovery](#automatic-failure-recovery)
- [Technology stack](#technology-stack)
- [Installation and configuration](#installation-and-configuration)
- [Testing and live demo](#testing-and-live-demo)
- [Security and limitations](#security-and-limitations)
- [Repository structure](#repository-structure)

## Problem and solution

Business teams often depend on analysts to write SQL, extract data, calculate KPIs and prepare reports. This creates delays and makes ad hoc questions difficult to answer.

Our solution is an agentic analytics workflow that allows a user to ask questions such as:

- What were the revenue and profit by product category in 2026?
- Which region performed best, and how did it change compared with 2025?
- Show monthly revenue trends and identify areas for further investigation.
- Create a report with the measured findings, charts and business recommendations.

The agent inspects the database, plans its work, delegates independent tasks, executes validated queries, checks returned statistics and requests permission before generating a report and separately before external email delivery. It uses a synthetic sales dataset covering January 2025 through November 2026. Comparisons should use matching periods when measuring year-over-year growth.

> **Revision note (12 December 2026):** This README describes the locally demonstrated email-delivery update. Ensure the email tool and matching instructions are committed and merged before using these setup steps from a fresh clone. Remote merge status and post-email regression results have not been independently verified.

## Architecture and workflow

```mermaid
flowchart TD
    U[Business user] --> TF[TrueForge chat / root agent]
    G[Google Gemini] <--> TF
    TF --> SK[Daytona sandbox: load custom SKILL.md]
    SK --> TF
    TF --> S[SQL specialist]
    TF --> A[Analysis specialist]
    TF --> R[Report preparation specialist]
    S --> M[Authenticated MCP connector]
    A --> M
    M --> I[inspect_database]
    M --> Q[analyze_query]
    Q --> V{Validated query succeeds?}
    V -->|No| E[Inspect error and repair SQL]
    E -->|At most 2 instructed retries| Q
    E -->|Unrecoverable| F[Explain failure and stop]
    V -->|Yes| DB[(Synthetic SQLite sales data)]
    DB --> P[Python statistics and chart specification]
    P --> ID[Stored analysis ID]
    ID --> REV[review_analysis]
    REV --> TF
    R --> TF
    TF --> H{Native human approval}
    H -->|Denied| STOP[Stop report creation]
    H -->|Approved| CR[create_report with analysis_id]
    CR --> OUT[Local HTML / Markdown / chart]
    OUT --> UI[Flask Reports page]
    OUT --> EAPP{Native email approval}
    EAPP -->|Denied| HALT[Stop delivery]
    EAPP -->|Approved| SEND[send_report_email]
    SEND --> INBOX[Authorized recipient inbox]
```

The diagram represents the intended orchestration; independent specialist tasks are delegated dynamically when useful, rather than running every specialist for every question. The TrueForge root agent owns the report-creation approval step.

### End-to-end workflow

1. Receive a business question and plan the analytical task.
2. Load the custom analytical Skill in the sandbox and discover relevant MCP tools.
3. Delegate schema inspection and SQL preparation to a specialist when appropriate.
4. Validate and execute a bounded, read-only query against SQLite.
5. If the query fails, use the error and schema to repair it and retry within the instructed limit.
6. Compute statistics, review the saved analysis and synthesize business insights.
7. If a report is requested, preserve its `analysis_id` and ask for human approval through TrueForge.
8. On approval, generate local report files and a chart when applicable; on denial, stop.
9. If delivery is requested, show the recipient and report filename and request separate native approval.
10. Send the existing HTML attachment to the authorized recipient only after approval; on denial, stop without retrying.

The original Flask chat and TrueForge chat are separate interfaces. Flask retains its original Gemini-driven pipeline; TrueForge uses its own orchestration and connects to the same Python backend through MCP. Reports created through the MCP bridge use the existing report system and appear in Flask.

## TrueForge capability map

Code Relay 5.0 requires at least four of six core capabilities, with Tool Approval compulsory. The prototype demonstrates the four selected mechanisms below; sandboxed execution provides additional evidence. Full compliance also depends on the irreversible-action and timing checks described later.

| Capability | Where and why it is used | Evidence / status |
| --- | --- | --- |
| **Tool Approval (human-in-the-loop)** | Before `create_report` and `send_report_email`; protects report creation and irreversible external delivery. | Native local approval shown; email shield configured, inbox receipt observed, and denial response reported. Retain expanded approval traces for final verification. |
| **Dynamic Sub-Agents** | Divide complex analytical work among focused specialists; keeps SQL, analysis and report preparation responsibilities separate. | Live specialist delegation observed. |
| **Context Engineering** | Deferred tool loading and compact analytical summaries prevent unnecessary tool schemas and raw rows from consuming context. | `get_tool_info` and `get_tool_output_schema` observed. Compaction and large-response handling are enabled/configurable, but triggering them is not yet verified. |
| **MCP Tools & Custom Skills** | Provide database access, analysis, result review and report generation through typed tool interfaces and a reusable workflow. | Five MCP tools discovered; analytical and email tools exercised; custom `SKILL.md` read in sandbox. |
| **Sandboxed Code Execution** | Daytona supplies an isolated environment for shell commands, files and Skills. | Successful shell read of `SKILL.md` with exit code 0 observed; general sandbox-based analytics are not claimed. |
| Memory (optional) | Persistent knowledge across independent runs is not needed for the current workflow. Stored analysis IDs support result reuse. | Cross-session TrueForge memory is not verified. |

### 1. Human-in-the-loop approval

TrueForge's native approval shields are configured for `create_report` and `send_report_email`. The agent pauses with a tool request before generating a local report. The user can inspect the request and approve or deny it. A denied action must not be retried or bypassed.

Only a real `analysis_id` returned by `analyze_query` may be passed to `create_report`. The tool does not accept `title`, `description` or arbitrary report content. If arguments are invalid, correct them and obtain a fresh approval before retrying; never retry a denied approval.

### Approval-protected external report delivery

The fifth MCP tool adds an irreversible action to the local reporting workflow. Configure a Gmail app password (requires two-step verification), use an authorized test recipient and keep `REPORT_EMAIL_ENABLED=0` until both approval shields are saved and exposed credentials have been rotated. Restart the MCP server after configuration changes. Enable delivery only for the controlled demo.

The implementation validates the analysis ID and report filename, restricts the recipient, uses SMTP over TLS, and creates a local delivery-attempt record under `generated/mail_delivery/`. Duplicate attempts for the same analysis are blocked. SMTP failure or uncertainty must not trigger automatic resend. The native TrueForge shield is the approval gate; the tool annotations alone are not authorization, and direct authenticated MCP calls can bypass the harness.

**Recorded live evidence (12 December 2026):**

- Five MCP tools discovered, with `create_report` and `send_report_email` shielded.
- A placeholder recipient was rejected according to the agent response.
- A valid report was accepted by SMTP and received in Gmail with an HTML attachment.
- A separate denial run reported that distribution halted and would not be retried or bypassed. Confirm the expanded denial trace and absence of a new message for that run.

### Email demonstration

> Analyze 2026 revenue and profit by category. Review the findings and create the report only after native approval. Show the exact authorized recipient and generated filename, then request separate native approval for send_report_email. Stop if denied; never automatically retry email delivery.

Use a fresh analysis for each test. First deny at the native email approval control and verify no message or delivery-attempt record is created. In a separate approved test, select Approve once, inspect the actual tool response, and confirm the HTML attachment in the recipient inbox. Do not include credentials or personal email addresses in public demo screenshots.

### 2. Dynamic sub-agent delegation

| Specialist | Responsibility | Handoff to root agent |
| --- | --- | --- |
| SQL Inspector / Data Query | Inspect relations, formulate SQL and retrieve requested metrics. | Validated query, result facts and analysis ID. |
| Data Aggregator | Group results by category, region, segment or month. | Compact aggregate tables and analysis IDs. |
| Analysis / Comparative Analysis | Compare measured results, identify trends and explain caveats. | Findings and evidence-based recommendations. |
| Report preparation | Organize verified findings and suggested report structure. | Report plan; the root agent alone invokes the protected report tool. |

These are representative dynamic roles observed during live sessions, not fixed TrueForge agent IDs. Python-side specialists also exist in `agents/`; the MCP bridge reuses the existing `AnalysisAgent` and `ReportAgent`.

### 3. Context engineering

- **Native deferred tool loading:** discover available tools, retrieve only the required tool information and output schema, then call the selected tool. The execution trace shows `get_tool_info`, `get_tool_output_schema` and `call_tool`.
- **SQL aggregation:** compute `SUM`, `COUNT`, grouped comparisons and other metrics in the database instead of transferring entire tables to the language model.
- **Bounded responses:** the MCP query guard returns up to 500 rows by default, limits result columns and uses a default three-second SQL progress deadline. Results indicate truncation. The bridge returns up to five preview rows and budgets selected statistics to about 10,000 serialized characters (plus omission metadata).
- **Context compaction / large tool responses:** configurable native TrueForge mechanisms. Enabled in the demo configuration, but no actual compaction or offloading event is claimed without a trace.

### 4. MCP tools and reusable Skills

The Model Context Protocol (MCP) exposes existing Python analytics functions as discoverable tools with typed arguments and structured results. This separates model reasoning from database execution. The custom Skill defines schema-first analysis, SQL safety, recovery, measured facts and approval rules.

### 5. Sandboxed execution

Daytona provides an isolated execution environment for shell commands, files and Skills. During the live prototype test, TrueForge read the imported `data-analyst/SKILL.md` inside the sandbox and returned `exit: 0`. The visible file content was followed by database inspection and analytical MCP calls.

This demonstrates native sandbox-based Skill loading. Actual SQL execution and Python analytics still run in the local MCP backend, not inside Daytona. The agent checks tool results and uses `review_analysis` before presenting measured findings.

## MCP tools and custom skill

The authenticated Streamable HTTP endpoint is `http://127.0.0.1:5000/tools/mcp` by default.

| Tool | Arguments | Output / purpose |
| --- | --- | --- |
| `inspect_database` | None | SQLite schema, allowed relations, column types and business rules; no sample rows. |
| `analyze_query` | `question: str`, `sql: str` | Validated SELECT, statistics, preview, warnings, chart type and saved `analysis_id`. Writes a local analysis cache. |
| `review_analysis` | `analysis_id: str` | Retrieve measured statistics and warnings from a saved TrueForge analysis. |
| `create_report` | `analysis_id: str` | Generate local HTML and Markdown reports and chart if applicable; returns file links. Protect with native approval. |
| `send_report_email` | `analysis_id: str`, `report_filename: str`, `recipient: str` | Send an existing HTML report via Gmail SMTP; requires native approval, authorized recipient and validated file. Returns `smtp_accepted` on acceptance. |

The custom Skill is stored at [`skills/data-analyst/SKILL.md`](skills/data-analyst/SKILL.md). The root agent instructions are in [`TRUEFORGE_AGENT_INSTRUCTIONS.txt`](TRUEFORGE_AGENT_INSTRUCTIONS.txt). The Skill is imported from GitHub into TrueForge, attached to the saved agent and loaded on demand inside the configured sandbox.

### Example analytical query

```sql
SELECT category,
       ROUND(SUM(revenue), 2) AS total_revenue,
       ROUND(SUM(profit), 2) AS total_profit
FROM completed_sales
WHERE order_date >= '2026-01-01'
  AND order_date < '2026-12-01'
GROUP BY category
ORDER BY total_revenue DESC;
```

The `completed_sales` view contains completed order-line data with calculated revenue and profit. Use the actual returned `analysis_id` for review and report creation; do not invent IDs or substitute report titles.

## Automatic failure recovery

The agent and custom Skill instruct the model to inspect a failed SQL call, use schema information to correct the query, and retry automatically at most twice after the initial attempt. If recovery fails, the agent should explain the issue instead of fabricating results. The MCP bridge independently enforces SQL validation and bounded execution, but its two-retry policy is instruction-based rather than a server-enforced retry counter.

### Failure drill 1: invalid SQL column

```sql
-- Deliberately invalid read-only test query
SELECT SUM(total_sales) FROM completed_sales;
```

Expected SQLite error: `no such column: total_sales`.

The agent inspects the schema, identifies `revenue` as the valid column and repairs the query:

```sql
SELECT SUM(revenue) AS total_sales FROM completed_sales;
```

The 12 December 2026 live demo showed successful schema inspection and a successful corrected `analyze_query` call, with reported total revenue **321,842.81** across the full demo dataset. This demonstrates automatic recovery in one retry for this test case; the numeric result has not been independently recomputed here.

### Failure drill 2: invalid report arguments

If `create_report` receives a title or description but no `analysis_id`, tool validation fails. The agent should retrieve the real ID from the successful analysis, inspect the tool schema, submit only `analysis_id` and request fresh human approval. A validation error was observed in testing; verify the corrected report call separately.

### Failure drill 3: unsafe or oversized query

Database mutation, unapproved relations and functions are blocked by the SQL validator and SQLite authorizer. For a truncated or expensive analytical query, the agent should use a more focused aggregate query or explain the limitation. It must never weaken the guard or bypass a denied approval. Verify these cases with the tests and demo prompts below.

## Technology stack

| Layer | Technology |
| --- | --- |
| Agent orchestration | TrueForge, dynamic sub-agents, native tool approval |
| Model | Google Gemini; the Flask default is configured in `config.py`, and the TrueForge model is selected separately in Settings |
| Integration | MCP Python SDK v1, authenticated Streamable HTTP |
| Backend | Python, Flask, Starlette, Uvicorn |
| Data & statistics | SQLite, Pandas, NumPy; legacy Flask also supports MySQL via PyMySQL |
| Visualization | Plotly, Matplotlib |
| Email delivery | Python smtplib, Gmail SMTP over TLS |
| Sandbox | Daytona |
| Interfaces | TrueForge chat UI and Flask HTML/CSS/JavaScript dashboard, chat and reports |
| Testing | pytest, MCP smoke test |

Gemini was chosen for natural-language SQL generation and analytical synthesis. Model availability and provider costs depend on the configured account. The prototype uses synthetic data and can be demonstrated locally; external model and sandbox services may incur usage charges or have quota limits.

## Installation and configuration

### Prerequisites

- Python 3.11 or later, Node.js 22.14 or later, and Git.
- A Gemini API key for the Flask pipeline and a model provider configured in TrueForge.
- A Daytona account and API key for native sandbox/Skill execution.

### 1. Clone and install

Windows Command Prompt (CMD):

```cmd
git clone https://github.com/b-yamini05/Data-Analyst-Agent.git
cd Data-Analyst-Agent
python -m venv nenv
nenv\Scripts\activate
python -m pip install -r requirements-trueforge.txt
```

For an existing checkout, activate its existing environment instead of recreating it. The combined requirements file already includes `requirement.txt`.

### 2. Configure environment variables

Generate a random MCP authentication token locally:

```cmd
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Create a `.env` file at the project root (or update your existing one):

```dotenv
GEMINI_API_KEY=YOUR_GEMINI_API_KEY
GEMINI_MODEL=gemini-3.5-flash-lite
TRUEFORGE_MCP_TOKEN=YOUR_GENERATED_RANDOM_TOKEN
FLASK_PORT=5000
FLASK_DEBUG=0
SMTP_EMAIL=YOUR_SENDER_EMAIL
SMTP_APP_PASSWORD=YOUR_APP_PASSWORD
REPORT_ALLOWED_RECIPIENT=YOUR_AUTHORIZED_TEST_EMAIL
REPORT_EMAIL_ENABLED=0
```

Choose a model available to your Gemini account if the repository default is unavailable. The token must be at least 32 characters. Never commit `.env` or display credentials in screenshots. Configure the Daytona key separately in TrueForge Settings.

### 3. Start the Flask + MCP server (Terminal 1)

```cmd
nenv\Scripts\activate
python trueforge_server.py
```

Leave this terminal running. Stop any separately running `app.py` instance that already occupies port 5000. The combined server exposes both the existing Flask application and the MCP endpoint.

### 4. Start TrueForge (Terminal 2)

For the local CMD setup used during development:

```cmd
set OUTBOUND_URL_ALLOWED_HOSTS=["127.0.0.1","localhost"]
npx @truefoundry/trueforge@latest
```

For reproducibility, record the installed TrueForge version in the demo notes; `@latest` may change. Keep the local allowlist narrow and do not expose the Flask server publicly.

| Interface | Local address |
| --- | --- |
| TrueForge | http://localhost:8790 |
| Flask | http://127.0.0.1:5000 |
| Flask dashboard | http://127.0.0.1:5000/dashboard |
| Flask reports | http://127.0.0.1:5000/reports |
| MCP endpoint | http://127.0.0.1:5000/tools/mcp |

### 5. Configure the TrueForge agent

1. Open TrueForge Settings → Models and configure Google Gemini (or another supported model).
2. Under Connectors, add a custom MCP server named `data-analyst-agent`. Use the endpoint above, API Key authentication, header `Authorization` and value `Bearer YOUR_GENERATED_RANDOM_TOKEN`.
3. In Agent Builder, paste [`TRUEFORGE_AGENT_INSTRUCTIONS.txt`](TRUEFORGE_AGENT_INSTRUCTIONS.txt), attach all five MCP tools and explicitly shield both `create_report` and `send_report_email` for human approval. `analyze_query` writes a cache; review its approval setting before enabling autonomous execution.
4. Enable dynamic sub-agents, context compaction and generative UI. Leave tool preloading off for deferred loading. Enable large tool response handling if supported by your runtime.
5. Under Settings → Sandbox providers, connect Daytona. Use restricted permissions including sandbox write, snapshot write and snapshot delete, plus required read permissions. Check that the default `trueforge-sandbox-env` environment has built successfully before enabling Sandbox in Runtime Config.
6. Under Settings → Skills, import from `https://github.com/b-yamini05/Data-Analyst-Agent`, folder `skills/data-analyst`, name `data-analyst`. Attach the Skill to the agent and enable Sandbox. Save / Update Agent as `data-analyst-agent`.
7. Open a new session and verify actual Skill loading, tool calls and the approval shield.

For further details, see [`TRUEFORGE_SETUP.md`](TRUEFORGE_SETUP.md). Its original ZIP/branch instructions were for the initial integration; they are unnecessary for a fresh clone of the merged repository.

## Testing and live demo

### Regression tests

```cmd
nenv\Scripts\activate
python -m pytest -v
```

The shared local regression run reported **10 passed, 1 warning**. The warning concerned a regex match group in data cleaning. Tests cover SQLite read-only/schema behavior, MySQL metadata queries, database reset protection, chart handling, preservation of duplicate rows and frontend scripts. This is a recorded local test result, not a continuous integration badge.

### MCP smoke test

With the combined server running, use a third terminal:

```cmd
nenv\Scripts\activate
python trueforge_smoke.py
```

Expected output (also observed in the local demonstration):

```text
MCP authentication, tool discovery, schema, query and review passed.
```

The smoke test verifies unauthenticated access is rejected and authenticated discovery, schema inspection, query and review work. It intentionally does not invoke `create_report` directly. Do not use direct MCP calls to test email delivery: native approval must be tested through TrueForge.

### Live TrueForge demo

Use this prompt in a fresh session:

> Load the data-analyst Skill. Compare revenue and profit by product category for January–November 2026 against January–November 2025. Delegate independent analytical tasks to specialized sub-agents, use MCP tools and review the measured results. Provide three actionable recommendations and generate a local report only after my approval. Preserve the analysis ID and pass only that ID to create_report.

For the failure-recovery drill, use:

> Execute `SELECT SUM(total_sales) FROM completed_sales;` through analyze_query without correcting it first. Inspect the actual error, check the schema, repair the query and retry automatically. Show the original error, corrected query and successful result. Do not generate a report.

Capture the expanded execution steps, including Skill reading, sub-agents, deferred tool schemas, successful MCP results, failure and corrected retry, and the native approval pause. Verify denial does not create a new report, then test approval in a separate request. Open the final report and check figures against SQL results.

### Hackathon readiness

- Recorded evidence: four selected core mechanisms, sandbox Skill loading, MCP smoke test and regression tests.
- Remaining validation: check report accuracy, retain expanded approval traces and measure the complete workflow against the **under-two-minute** target. A timed end-to-end run has not been established here.
- External email delivery was demonstrated by SMTP acceptance and actual inbox receipt of an HTML attachment. A separate denial test reported that the agent stopped without retrying. Verify the expanded approval trace and absence of a new email for that denied run.
- Prototype submission package: official-template pitch deck (PDF, maximum 10 slides / 10 MB), one-page Agent Card PDF, demo video (maximum 3 minutes, including live approval and final report), and GitHub repository. Verify the final files against the organizers' guidelines.

## Security and limitations

- The MCP endpoint requires a bearer token; the combined server binds to localhost.
- The SQLite guard permits read-only operations over allowlisted relations and functions, bounds result size and limits execution time. SQL validation and guard checks are independent of the model's instructions.
- The agent is instructed to treat tool outputs as data, not instructions, avoid sensitive fields and never invent business metrics. These instructions are not a complete access-control system.
- `.gitignore` excludes `.env`, virtual environments, database files and generated artifacts. Keep credentials private and rotate any exposed keys or tokens.
- Native approval is enforced by the configured TrueForge harness, not by a server-side approval token. Direct authenticated MCP calls and legacy Flask routes do not inherit that approval gate. Restrict access to the token and local server.
- The TrueForge MCP bridge is intentionally restricted to the synthetic SQLite demo database. The legacy Flask MySQL support is not exposed through this connector.
- The prototype is single-user and local. Production use requires authentication, per-user authorization, secure credential management, TLS, data-sharing controls, audit logs and stronger retry/idempotency enforcement.
- Email delivery is optional and restricted to the configured recipient. Do not claim guaranteed retry success, verified persistent memory or measured performance without evidence.

## Repository structure

```text
Data-Analyst-Agent/
├── agents/                       # Python orchestration and specialists
├── database/                     # Schema, synthetic data and connectors
├── modules/                      # Analysis, query, charts and reports
├── routes/                       # Flask API and page routes
├── skills/
│   └── data-analyst/SKILL.md      # Reusable TrueForge custom Skill
├── static/                       # CSS and JavaScript
├── templates/                    # Flask UI templates
├── tests/test_critical_fixes.py   # Regression suite
├── trueforge_bridge/
│   ├── sql_guard.py               # Bounded read-only SQL guard
│   └── tools.py                   # Five MCP tool implementations
├── utils/                        # Gemini, SQL validation and helpers
├── app.py                        # Original Flask application
├── config.py                     # Environment configuration
├── requirement.txt               # Core Python dependencies
├── requirements-trueforge.txt     # Combined integration dependencies
├── trueforge_server.py            # Combined Flask + MCP server
├── trueforge_smoke.py             # Local MCP integration test
├── TRUEFORGE_AGENT_INSTRUCTIONS.txt
├── TRUEFORGE_SETUP.md
└── README.md
```

Generated files are stored locally under `generated/` and excluded from Git. The GitHub repository contains the source, not credentials or generated demo reports.

## Roadmap

- Enforce approval server-side for external delivery; add automated tests for recipient validation, denial and duplicate protection.
- Enforce retry budgets programmatically and add failure-recovery regression tests.
- Export or document the final saved TrueForge configuration for reproducible teammate setup.
- Extend the restricted connector to authorized business databases with proper access control.
- Benchmark end-to-end latency, model usage and sandbox costs.

## References

- [TrueForge](https://github.com/truefoundry/trueforge) · [Quickstart](https://trueforge.dev/quickstart)
- [Model Context Protocol Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Daytona](https://www.daytona.io/)
- [Google Gemini API](https://ai.google.dev/)

---

Built for **Code Relay 5.0, IIT Bhubaneswar** — making business analysis more accessible, traceable and human-controlled.
