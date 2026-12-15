# Installation and operation

Run commands from the repository root unless stated otherwise. See the [project README](../README.md) for an overview.

## Docker Quick Start on Windows

Install [Git](https://git-scm.com/downloads/win), [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with Linux containers, and [Ollama](https://ollama.com/download/windows). Start Docker Desktop and Ollama, then use the PowerShell command in the README. The backend image includes Python and the frontend image builds with Node.js.

From the repository root, `./setup.ps1` checks prerequisites, retains an existing `.env`, requests consent before downloading missing models, builds containers, trains missing classifiers and starts the application. `./start.ps1` starts services and applies migrations; `./stop.ps1` stops services without deleting volumes. A clean local clone was verified on 2026-12-07 with isolated Compose ports: MiniLM was downloaded after consent, classifiers were trained, migrations applied and the application started. Ollama and qwen3:4b were already installed on the host. Docker build caches and the package network were available. Containers run CPU PyTorch; Ollama manages GPU use separately. The setup refuses to replace credentials when a PostgreSQL volume exists but `.env` is missing.

If PowerShell execution policy blocks scripts, run `powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1` to set the policy for that process only; this does not modify the system policy. Do not commit `.env`, model weights or local artifacts.

## Optional local backend development

Use Python 3.12, Git, Docker Desktop with Linux containers, VS Code, and PowerShell. Run commands from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements/requirements.txt
.\.venv\Scripts\python.exe -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu130
.\.venv\Scripts\python.exe -m pip install -r requirements/requirements-deep.txt
.\.venv\Scripts\python.exe -m pip install -r requirements/requirements.txt -r requirements/requirements-llm.txt
.\.venv\Scripts\python.exe -m pip install -r requirements/requirements.txt -r requirements/requirements-deep.txt -r requirements/requirements-llm.txt -r requirements/requirements-rag.txt
.\.venv\Scripts\python.exe -m pip install -r requirements/requirements.txt -r requirements/requirements-deep.txt -r requirements/requirements-llm.txt -r requirements/requirements-rag.txt -r requirements/requirements-agents.txt -r requirements/requirements-protocols.txt
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
docker compose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
```

The commands create a virtual environment, install dependencies and a CUDA PyTorch build, configure a local database, start PostgreSQL, and apply migrations. For CPU, use the PyTorch `cpu` index instead of `cu130`; see [PyTorch installation](https://pytorch.org/get-started/locally/). If `py` is unavailable, use the full path to Python 3.12. Set a local database password in `.env` and in `DATABASE_URL`; changing environment values does not change credentials in an existing PostgreSQL volume. The example password is for local development only.
## Optional local frontend development

Install Node.js LTS and npm for the following commands.

The React/TypeScript interface provides responsive navigation, English/Russian text, light/dark themes, chat, document upload/index/list/edit/delete, source-backed RAG answers, classification and agent approval. Agent runs started from the interface execute in a background process task; the interface polls persisted graph checkpoints for completed nodes. A process restart can interrupt an active run; only pending approvals can be resumed. Document index status reflects PostgreSQL chunks, not an independent Qdrant availability check. Conversations and messages are stored in PostgreSQL per owner; up to 20 recent messages are sent as model context. Thinking mode is off by default and can be enabled for Qwen3. To prevent tagged reasoning from reaching users or storage, the backend buffers each full response before sending its final visible text over SSE; this increases time to first visible text. Existing assistant messages are filtered on retrieval and before reuse as context, but existing database rows are not rewritten. Untagged reasoning with no detectable delimiter cannot be reliably distinguished from an answer. Interrupted generation can leave a user message without a reply. Chat data is not encrypted at rest. Edited documents must be reindexed before they can be searched; the interface provides an Index action. Start the backend as documented below, then run in PowerShell from the project root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd test
npm.cmd run dev
```

The development server prints its local address and proxies `/api` to the backend on `127.0.0.1:8000`. Configure `AGENT_USERS_JSON` on the backend, open the account button in the upper-right corner, and enter a corresponding token. Use the document upload area to browse for a file or drag and drop it. Use `npm.cmd run build` to type-check and build, and `npm.cmd run lint` for linting. The `.cmd` form avoids requiring a change to PowerShell's script execution policy. `python -m scripts.smoke_frontend_proxy` exercises authenticated document CRUD through the development proxy using temporary processes and synthetic data.

![Local workspace interface](screenshots/workspace.png)

[View the dark theme](screenshots/workspace-dark.png).

From the project root, run `.\.venv\Scripts\python.exe -m scripts.smoke_e2e` with PostgreSQL, Qdrant, Ollama, the approved embedding model and trained classifier available. The script starts temporary local servers, uses an ephemeral test user, and cleans that user's documents, vectors and agent checkpoints. On Windows it uses installed Chrome; elsewhere install Playwright Chromium first. Five local browser scenarios passed on 2026-12-07, covering bilingual streaming, document management, RAG citation, classification and agent approval. CI skips model-dependent scenarios because no models or Ollama server are supplied. A finance example was labeled `hr` in one real classification run: this small educational model needs further evaluation and should not be relied on for business decisions.
## Application containers and CI

After configuring `.env` and an `AGENT_USERS_JSON` user, run the following from the project root. The example PostgreSQL password in `.env.example` is for local development only; change it before use. Database credentials placed in `DATABASE_URL` must be URL-safe or percent-encoded.

```powershell
docker compose --profile app build
docker compose --profile app up -d postgres qdrant
docker compose --profile app run --rm --no-deps backend python -m alembic upgrade head
docker compose --profile app up -d backend frontend a2a
```

Open `http://127.0.0.1:8080`. The frontend proxies `/api` to the backend; the backend and frontend ports bind to loopback. The backend uses CPU PyTorch, mounts `models/` and `artifacts/` read-only, and contacts the existing Ollama server through Docker Desktop's `host.docker.internal`. Model files are excluded from the image and are never downloaded during a build. The containers were tested with a temporary database and synthetic document CRUD; GPU passthrough and a complete containerized RAG workflow have not been verified. Run `.\.venv\Scripts\python.exe -m scripts.smoke_containers` to repeat the isolated container smoke test. It creates and removes only its uniquely named test project and volumes.

GitHub Actions defines Python, frontend and browser jobs. Ruff currently checks syntax and undefined names, and MyPy checks `app/security.py`; this is not full-project type or style coverage. On 2026-12-07, the initial local `pip-audit` reported 163 known vulnerabilities across 16 packages. After dependency updates the audit reported no known vulnerabilities in the packages it could inspect. It skipped the installed CUDA-specific PyTorch wheel; a separate audit of the base `torch==2.14.1` release also reported no known vulnerabilities, but does not independently assess the CUDA wheel. The CI workflow performs both checks without suppressing findings. `npm audit --audit-level=high` reported no vulnerabilities in the frontend lockfile. Advisory results change over time and are not a complete security review. Do not treat this project as production-ready.
## Local monitoring

The API exposes authenticated Prometheus metrics at `/metrics`, including request counts and latency until response headers. Labels use route templates rather than raw paths and do not contain user IDs or message text. Operation counters and duration histograms measure chat and RAG LLM calls, indexing, retrieval, MCP tool calls and agent stages/outcomes in the backend process. The separate A2A process is not included in the backend scrape. HTTP streaming response duration measures time to headers; LLM operation duration includes generation. Metrics and rate limits are per process; production multi-worker aggregation is not configured. Logs record exception types for model failures without request contents. Historical 502s cannot be diagnosed precisely if older logs lack the exception type.

Configure the API with an `AGENT_USERS_JSON` user for monitoring and set its token in the private PowerShell process. From the project root, while the local API is running:

```powershell
$env:A2A_USER_TOKEN = '<configured monitoring user token>'
[IO.File]::WriteAllText((Join-Path (Get-Location) 'monitoring\prometheus-token.txt'), $env:A2A_USER_TOKEN, [Text.Encoding]::ASCII)
$env:GRAFANA_ADMIN_PASSWORD = '<unique local Grafana password>'
docker compose --profile monitoring up -d prometheus grafana
```

The ignored token file is mounted read-only into Prometheus. Grafana is available on `http://127.0.0.1:3000` with user `admin`, and Prometheus on `http://127.0.0.1:9090`; both are bound to loopback. Set the Grafana password before its first startup: Grafana persists credentials in its volume. The provisioned dashboard displays request rates, 5xx fraction, latency quantiles, and measured LLM/RAG/MCP/agent operations. Panels can be empty until matching events have occurred and Prometheus has scraped them. Do not commit credentials. `python -m scripts.smoke_monitoring` uses temporary credentials and an isolated Compose project to verify Grafana and an authenticated Prometheus scrape, then removes the resources it created.

A subsequent isolated first-run check downloaded MiniLM, trained both classifiers, copied the generated token, authenticated and indexed all 20 demo documents. Qwen3 was already present; its download path was not exercised.
