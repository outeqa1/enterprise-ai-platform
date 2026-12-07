# Enterprise AI Platform

An educational platform for English and Russian documents, local AI chat, retrieval-augmented generation, classification and agents. It combines a React workspace with a Python/FastAPI modular monolith, local Ollama inference and PostgreSQL/Qdrant storage. See [ROADMAP.md](ROADMAP.md) for progress. This is a local learning project, not a production service; do not expose it publicly.

## Architecture

```mermaid
flowchart LR
    Browser[React workspace] -->|HTTP / SSE| API[FastAPI application]
    API --> Auth[Bearer identity and local rate limit]
    API --> Chat[LangChain / Ollama provider]
    Chat --> Ollama[Local Qwen3 in Ollama]
    API --> Graph[LangGraph agents]
    API --> RAG[Ingestion and hybrid retrieval]
    Graph --> MCP[MCP client and read-only tool]
    Graph --> RAG
    RAG --> Embeddings[Local multilingual embeddings]
    RAG --> PG[(PostgreSQL / pgvector)]
    RAG --> Qdrant[(Qdrant)]
    Graph --> PG
    A2A[A2A worker] --> PG
    A2A --> MCP
    Prometheus[Prometheus] -->|authenticated scrape| API
    Grafana[Grafana] --> Prometheus
```

PostgreSQL is authoritative for documents, agent checkpoints and A2A tasks; Qdrant is reconciled from it. RAG returns verified quotes and source references when available. The frontend keeps the bearer token only in memory. Tools, retrieved content and model output remain subject to the limitations described below. Metrics and rate limits are per process, and the current token scheme is intended for a trusted local machine.

The browser exchanges its access token for an eight-hour HttpOnly, SameSite=Strict session cookie. Sessions are held in backend process memory and are revoked at logout or process restart; they are not shared across workers. The token is never stored in browser localStorage. Language and theme preferences are stored locally. Local HTTP uses a non-Secure cookie; HTTPS deployments require a Secure cookie and correctly configured TLS. This local authentication design is not production-ready.

The chat history panel supports creating, selecting, renaming and deleting conversations, with a confirmation before deletion. The first message supplies a default title. Drafts are separate per section and conversation while the page remains open. Generation may be canceled; an interrupted user message can remain without a reply. Model responses support Markdown, GFM tables and KaTeX through `react-markdown`, `remark-gfm`, `remark-math` and `rehype-katex`; raw HTML is not rendered and KaTeX trust is disabled. Genuine incremental text streaming remains disabled because an orphan closing reasoning tag can arrive after arbitrary earlier text; buffering is retained to prevent that prefix from leaking.

Thinking mode uses a keyboard-accessible switch with English and Russian descriptions. Chat rename and deletion use accessible modal dialogs, and operation messages remain scoped to their original workspace section.

## Windows setup

Use Python 3.12, Git, Docker Desktop with Linux containers, VS Code, and PowerShell. Run commands from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu130
.\.venv\Scripts\python.exe -m pip install -r requirements-deep.txt
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-llm.txt
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-deep.txt -r requirements-llm.txt -r requirements-rag.txt
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-deep.txt -r requirements-llm.txt -r requirements-rag.txt -r requirements-agents.txt -r requirements-protocols.txt
Copy-Item .env.example .env
docker compose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
```

The commands create a virtual environment, install dependencies and a CUDA PyTorch build, configure a local database, start PostgreSQL, and apply migrations. For CPU, use the PyTorch `cpu` index instead of `cu130`; see [PyTorch installation](https://pytorch.org/get-started/locally/). If `py` is unavailable, use the full path to Python 3.12. Set a local database password in `.env` and in `DATABASE_URL`; changing environment values does not change credentials in an existing PostgreSQL volume. The example password is for local development only.

## Models and training

Model weights, checkpoints, caches, and large binary files must not be committed or pushed. Obtain models from Hugging Face with required approval, or train locally. Git LFS requires user approval. The approved [multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) weights are about 471 MB plus tokenizer files. Its exact ID and revision are recorded in `app/nlp/embeddings.py`; download explicitly:

```powershell
.\.venv\Scripts\python.exe -m app.nlp.download
.\.venv\Scripts\python.exe -m app.nlp.training
```

The first command downloads model files to ignored `models/`. The second trains a small PyTorch classifier on frozen embeddings, compares it against TF-IDF logistic regression and gradient boosting on the same stratified split, and saves local artifacts in ignored `artifacts/`. CPU is used when CUDA is unavailable. Token batches use padding and attention masks; inputs are truncated to 128 tokens. The 96 synthetic documents include English and Russian in all three categories. The small, artificial evaluation set cannot establish production quality. For model selection, use a separate validation set and retain a truly untouched test set. Load only trusted artifacts: joblib files can execute code.

## API and tests

```powershell
.\.venv\Scripts\python.exe -m app.server
```

Open http://127.0.0.1:8000/docs for Swagger UI. `/health` checks the application only. `/documents` provides CRUD; `/classification` uses the classical model; `/nlp/embeddings`, `/nlp/similarity`, and `/nlp/classify` use locally downloaded or trained models. Missing models return 503. Stop the server with Ctrl+C.

```powershell
$env:TEST_DATABASE_URL = (Get-Content .env | Where-Object { $_ -like 'DATABASE_URL=*' }) -replace '^DATABASE_URL=', ''
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
docker compose stop
```

The tests use rollback transactions against PostgreSQL; use a separate test database when data is valuable. Without `TEST_DATABASE_URL`, database integration tests are skipped. The local-model test is skipped when weights are absent. Stopping Compose preserves its data volume. Run `.\.venv\Scripts\python.exe -m jupyter lab` and open the educational notebooks in `notebooks/` with that directory as the working directory.

## Local LLM chat

Install and start [Ollama for Windows](https://ollama.com/download/windows) separately. No LLM model is downloaded automatically by the application. After obtaining explicit approval, download the model locally; its weights are stored by Ollama outside Git:

```powershell
ollama pull qwen3:4b
ollama list
```

The first command downloads the approximately 2.5 GB Q4_K_M model; the second lists local models. Configure `OLLAMA_MODEL` and `OLLAMA_BASE_URL` in `.env` if needed. The defaults are `qwen3:4b` and `http://127.0.0.1:11434`. Each request is independent: conversation history is not persisted.

`POST /chat` accepts `{"message":"Hello"}` and returns an answer. `/chat/structured` requests a Pydantic-validated answer and uncertainty field. `/chat/tools` permits at most one read-only `count_words` tool call and one follow-up; tool support varies by model. `/chat/stream` emits Server-Sent Events containing JSON tokens, followed by a `done` event or an `error` event. Errors after streaming begins cannot change the HTTP status. The system prompt asks for English or Russian according to the request and explicitly communicates uncertainty. The prompt is not a security boundary; chat requires the bearer token described below.

For example, start the API and run this in another PowerShell terminal:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/chat -Headers @{ Authorization = "Bearer $env:A2A_USER_TOKEN" } -ContentType 'application/json' -Body '{"message":"Explain the purpose of an invoice."}'
```

The request returns 502 if the local provider or configured model is unavailable or the model produces no final answer. The provider uses Qwen3 thinking mode, separates reasoning from the final answer, and caps output at 2048 tokens including reasoning. Complex questions can exhaust that budget. Automated chat tests use a fake provider; real model capabilities must also be checked separately. The embedding model remains a separate local download.

### Local verification and measurement

On the development Windows machine, Ollama 0.40.21 and `qwen3:4b` (model ID `359d7dd4bcda`, Q4_K_M) ran on an RTX 4060 Laptop GPU with 8 GiB VRAM. English and Russian invoice questions produced intelligible answers; structured output, a `count_words` call, and SSE streaming were verified with the real model. One Russian API request exhausted the previous 1024-token limit; after increasing it to 2048, the same request returned 200. This limited check does not establish broad bilingual quality or reliable behavior on every prompt.

`python -m scripts.benchmark_ollama` through `.venv\Scripts\python.exe` repeats two short streaming requests directly to Ollama and checks the chat endpoints. On a warm model with a 4096-token context, temperature 0, thinking enabled, and a 1024-token output limit, the measured English/Russian times to first **visible answer** were 4.83/8.50 seconds, total times 5.17/8.98 seconds, and generation speeds 78.4/77.7 tokens per second. Token counts include reasoning, not just visible answer text. These are individual runs, not statistically representative benchmarks.

Sampling every approximately 0.5 seconds showed total system RAM in use peaking at 12,289 MiB and total GPU VRAM in use peaking at 3,961 MiB across the two runs; these are system-wide values, not isolated model allocation. Baselines were already warm (12,177–12,240 MiB system RAM and 3,955–3,961 MiB VRAM). `ollama ps` reported approximately 3.2 GB for the loaded model with 100% GPU offload. Other applications, context length, model loading and concurrent requests affect these measurements. The test suite passed 18 tests, including PostgreSQL and local embedding-model checks; its chat tests use mocks.

### Model candidates for 8 GB VRAM

The sizes below are approximate Ollama model download sizes, not peak VRAM requirements. Runtime memory also depends on context, quantization, GPU offloading, concurrency, and other processes. Verify current model cards and licenses before use. English and Russian quality, structured output, and tools remain unbenchmarked in this project.

| Candidate | Approximate download | License and language considerations |
| --- | --- | --- |
| [Llama 3.2 3B](https://ollama.com/library/llama3.2:3b) | 2.0 GB | Meta community license and acceptable-use conditions; English is officially supported, Russian is not listed among officially supported languages. |
| [Qwen3 4B](https://ollama.com/library/qwen3:4b) | 2.5 GB | Apache 2.0; multilingual training includes English and Russian. Candidate for bilingual evaluation on this hardware. |
| [Mistral 7B v0.3](https://ollama.com/library/mistral:7b) | 4.4 GB | Apache 2.0; the card highlights English and tool calling. Russian quality needs separate evaluation. |
| [DeepSeek-R1 Distill Qwen 7B](https://ollama.com/library/deepseek-r1) | 4.7 GB | Distilled weights are described as MIT; the Qwen base is Apache 2.0. Check the exact model terms. Reasoning-focused; English and Russian need separate evaluation. |
| [gpt-oss 20B](https://ollama.com/library/gpt-oss:20b) | 14 GB | Apache 2.0; model documentation describes at least 16 GB system memory. It does not fit fully in 8 GB VRAM, and this computer's roughly 15.3 GiB RAM makes it a poor starting choice. Russian quality requires evaluation. |

Sources for the integration: [Ollama chat API](https://docs.ollama.com/api/chat), [structured outputs](https://docs.ollama.com/capabilities/structured-outputs), [tool calling](https://docs.ollama.com/capabilities/tool-calling), and [LangChain ChatOllama](https://docs.langchain.com/oss/python/integrations/chat/ollama).

## Local RAG prototype

Compose uses PostgreSQL 16 with pgvector and a separate Qdrant container. The existing `postgres_data` volume is retained when the service image changes; back up valuable data before infrastructure changes. `docker compose up -d` may recreate the PostgreSQL container but does not remove its named volume. `alembic upgrade head` installs the pgvector extension and creates the page and chunk tables. Qdrant is bound to `127.0.0.1:6333` with a separate persistent volume. Do not use `docker compose down -v` unless you intend to delete the data. Chunking uses LlamaIndex with a lightweight English/Russian punctuation-based sentence boundary function; this avoids loading or downloading NLTK corpora, but abbreviations and unusual punctuation may produce imperfect boundaries.

Uploads with the same SHA-256 file hash or identical extracted text as an existing document owned by the same user return HTTP 409; another user may upload the same file. Hashes for old uploads cannot be reconstructed because original file bytes were not stored, so old records are compared by extracted text. Existing duplicates are not removed. Search collapses matching normalized chunks, selecting one source; this can omit alternative citations to the same text.

Upload a UTF-8 TXT or Markdown file, a text-based PDF, or a DOCX file through `POST /rag/documents` as multipart field `file` (maximum 5 MiB). Extraction retains the filename and, for PDFs, the original page number; DOCX, TXT and Markdown do not provide reliable page numbers. Scanned PDFs require OCR, which is not included. DOCX extraction covers paragraphs and table cells in document order, but not headers, footers, or embedded media.

Call `POST /rag/documents/{id}/index` with `{"chunk_size":80,"overlap":12}`. LlamaIndex `SentenceSplitter` runs asynchronously in a worker thread, preserving PDF page boundaries. Chunk size is 32–100 splitter tokens and overlap must be smaller; the application rejects chunks exceeding the existing embedding model's 128-token limit instead of silently truncating them. Indexing awaits completion and is not a durable background job. It writes embeddings to pgvector and Qdrant, using the existing local MiniLM model without downloading other models. Uploaded content changes invalidate old chunks until reindexing.

`POST /rag/search` accepts `{"query":"invoice payment","backend":"pgvector","mode":"hybrid","limit":5}`; choose `qdrant` for Qdrant dense retrieval, or select `mode` as `dense`, `bm25`, or `hybrid`. Hybrid combines dense and Unicode-token BM25L rankings through RRF. The returned RRF score is the pre-reranking score. The local BM25 path loads at most 10,000 chunks and is intended for learning, not production-scale corpora. To enable an optional cross-encoder reranker, set `RERANKER_MODEL_PATH` to an approved, locally available Hugging Face sequence-classification model with one relevance logit, then send `"rerank":true`. No model is downloaded; the interface is unit-tested with a fake reranker, but no trained reranker has been loaded or evaluated.

`POST /rag/ask` accepts the same fields and calls the locally configured Qwen3. It screens common English/Russian instruction-override patterns, treats excerpts as untrusted data, exposes no tools, and requires structured claims with an exact supporting quote and valid source reference. It returns document ID, title, page when known, and verified source quotes. Pattern screening can miss attacks or exclude legitimate text, and an exact quote does not prove that a claim follows from it. Documents and answers require review.

PostgreSQL is authoritative. Indexing commits chunks there first, then reconciles Qdrant under a PostgreSQL advisory lock. Reconciliation re-upserts all active points, removes orphans, and is retried before Qdrant search or through `POST /rag/reconcile`; it is idempotent after interruption. PostgreSQL share locks prevent updates to existing documents during a reconciliation, and PostgreSQL filters stale content hashes. If Qdrant is unavailable after the PostgreSQL commit, indexing returns 503 and reconciliation must be retried. Deletion/update cleanup is eventual: stale points are removed at the next reconciliation. The two stores do not share a transaction; availability, full-rebuild cost, multi-tenant isolation and independent failure modes require further hardening for production.

`app/rag/metrics.py` implements binary-relevance precision@K, recall@K, per-query reciprocal rank, and nDCG@K, plus averaging across queries (MRR). `POST /rag/evaluate` accepts `{"k":2,"cases":[{"retrieved":["a","b"],"relevant":["b"]}]}` using manually judged IDs. These calculations are tested with synthetic examples; no benchmark quality claim is made. To run the local integration checks after migrations and model setup:

```powershell
$env:TEST_DATABASE_URL = (Get-Content .env | Where-Object { $_ -like 'DATABASE_URL=*' }) -replace '^DATABASE_URL=', ''
$env:TEST_RAG_INTEGRATION = '1'
$env:TEST_RAG_LLM = '1'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
Remove-Item Env:TEST_DATABASE_URL, Env:TEST_RAG_INTEGRATION, Env:TEST_RAG_LLM
```

These flags exercise local PostgreSQL, Qdrant, the existing embedding model, and Qwen3. Without the integration flag, RAG service tests are skipped. Tests use database rollback and a temporary Qdrant collection. Tests include a simulated Qdrant outage, recovery and orphan cleanup, plus limited English/Russian adversarial inputs; these do not establish complete resilience or security.

### Synthetic bilingual retrieval evaluation

The small `data/rag_evaluation.json` contains 12 synthetic documents and 12 questions, six in each language, with one relevant document per question. Run `.\.venv\Scripts\python.exe -m scripts.evaluate_rag` against a dedicated, empty local test database; the script refuses databases containing indexed chunks, rolls back its records and removes its temporary Qdrant collection. It compares pgvector dense search, BM25L, and hybrid RRF with reranking disabled at K=3.

| Mode | Precision@3 | Recall@3 | MRR@3 | nDCG@3 |
| --- | ---: | ---: | ---: | ---: |
| Dense | 0.333 | 1.000 | 0.958 | 0.969 |
| BM25L | 0.333 | 1.000 | 1.000 | 1.000 |
| Hybrid | 0.333 | 1.000 | 1.000 | 1.000 |

Dense MRR@3 was 1.000 for English and 0.917 for Russian; BM25L and hybrid scored 1.000 for both on this set. With one relevant item, precision@3 cannot exceed 0.333. The queries and documents are short and share obvious terms, so these scores are only a smoke test, not evidence of real-world quality or a basis for model selection.

### Vector and search infrastructure comparison

| System | Capabilities and trade-offs |
| --- | --- |
| [Qdrant](https://qdrant.tech/documentation/search/hybrid-queries/) | Purpose-built vector search with filtering and hybrid query facilities. This prototype uses Qdrant only for dense retrieval; BM25, RRF and reranking run in Python. |
| [pgvector](https://github.com/pgvector/pgvector) | PostgreSQL extension with exact vector search and optional HNSW/IVFFlat indexes; integrates naturally with relational transactions. This prototype uses exact search and application-side BM25. |
| [Milvus](https://milvus.io/docs/full-text-search.md) | Dedicated vector database with dense and sparse retrieval and BM25 facilities; a separate deployment and operational stack. Not integrated here. |
| [OpenSearch](https://docs.opensearch.org/latest/vector-search/ai-search/hybrid-search/index/) | Search engine supporting lexical and vector hybrid queries with score/rank fusion; potentially useful for broader search workloads, with a separate operational stack. Not integrated here. |

Compare current versions, resource usage, English/Russian analyzers, retrieval metrics and operational cost on representative data before choosing a production system. No performance comparison has been measured here.

## Frontend

The React/TypeScript interface provides responsive navigation, English/Russian text, light/dark themes, chat, document upload/index/list/edit/delete, source-backed RAG answers, classification and agent approval. Agent runs started from the interface execute in a background process task; the interface polls persisted graph checkpoints for completed nodes. A process restart can interrupt an active run; only pending approvals can be resumed. Document index status reflects PostgreSQL chunks, not an independent Qdrant availability check. Conversations and messages are stored in PostgreSQL per owner; up to 20 recent messages are sent as model context. Thinking mode is off by default and can be enabled for Qwen3. To prevent tagged reasoning from reaching users or storage, the backend buffers each full response before sending its final visible text over SSE; this increases time to first visible text. Existing assistant messages are filtered on retrieval and before reuse as context, but existing database rows are not rewritten. Untagged reasoning with no detectable delimiter cannot be reliably distinguished from an answer. Interrupted generation can leave a user message without a reply. Chat data is not encrypted at rest. Edited documents must be reindexed before they can be searched; the interface provides an Index action. Start the backend as documented below, then run in PowerShell from the project root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd test
npm.cmd run dev
```

The development server prints its local address and proxies `/api` to the backend on `127.0.0.1:8000`. Configure `AGENT_USERS_JSON` on the backend, open the account button in the upper-right corner, and enter a corresponding token. Use the document upload area to browse for a file or drag and drop it. Use `npm.cmd run build` to type-check and build, and `npm.cmd run lint` for linting. The `.cmd` form avoids requiring a change to PowerShell's script execution policy. `python -m scripts.smoke_frontend_proxy` exercises authenticated document CRUD through the development proxy using temporary processes and synthetic data.

![Local workspace interface](docs/screenshots/workspace.png)

[View the dark theme](docs/screenshots/workspace-dark.png).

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

## MCP and A2A local demonstration

Install protocol SDKs together with all existing requirement files to preserve the FastAPI and Starlette constraints:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-deep.txt -r requirements-llm.txt -r requirements-rag.txt -r requirements-agents.txt -r requirements-protocols.txt
.\.venv\Scripts\python.exe -m pytest tests/test_protocols.py -q
```

The local MCP client launches a fixed stdio server subprocess, discovers its capabilities and only permits the read-only `count_words` tool. The server also publishes the `policy://tools` resource and `count_instruction` prompt. Input is capped at 2,000 characters. LangGraph's `tool` route counts the words in the entire submitted message; it does not extract a quoted passage. On Windows the MCP subprocess uses a separate Proactor event loop because the PostgreSQL checkpointer needs a Selector loop. This transport assumes trusted local processes.

An independent A2A coordinator uses the official SDK to discover the authenticated worker's Agent Card, submit a task and obtain its result. The worker calls MCP, publishes submitted, working, completed or failed task states, and scopes tasks to the authenticated user. Start the worker in a separate PowerShell terminal after configuring `AGENT_USERS_JSON` as described below:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.protocols.a2a_server:app --host 127.0.0.1 --port 41241
```

In another private PowerShell terminal set `A2A_USER_TOKEN` to the configured user's bearer token, then run either example. Do not paste credentials into project files or commit them.

```powershell
$env:A2A_USER_TOKEN = '<your local bearer token>'
.\.venv\Scripts\python.exe -m scripts.delegate_a2a "A local document"
.\.venv\Scripts\python.exe -m scripts.delegate_a2a "Локальный учебный документ"
```

The coordinator accepts only the fixed loopback worker URL and rejects other advertised interfaces. Card discovery has a bounded retry; submitted tasks are not retried because their outcome might be unknown. MCP calls have bounded timeouts and retries. Logs contain task identifiers and error types, not input text or credentials; avoid enabling third-party debug logs for sensitive inputs. Run `alembic upgrade head` before starting the worker: tasks are stored in PostgreSQL and can be read after a restart. To resume an interrupted nonterminal task, its owner sends an A2A `SendMessageRequest` with the existing `message.task_id`; the worker reuses the original message. Recovery is explicit, not automatic. An A2A `CancelTaskRequest` cancels an active or interrupted nonterminal task; terminal tasks cannot be canceled. PostgreSQL advisory locks prevent concurrent execution of the same task, and terminal state updates cannot be reversed. The worker tool is read-only: stopping a subprocess cannot guarantee cancellation of arbitrary external side effects. Authentication uses the same static bearer-token configuration as `/agents`; the per-process limit described below also applies. Do not expose the worker to a network.

Run `.\.venv\Scripts\python.exe -m scripts.smoke_protocols` from the project root to start a temporary worker with ephemeral credentials and check English and Russian A2A/MCP and LangGraph examples against the already installed Qwen3 model. The worker process is stopped afterward. This small example demonstrates interoperability, not language-quality evaluation. The A2A SDK currently emits a legacy tracing deprecation warning; it does not affect this local demonstration.

## Multi-agent workflow

Install the pinned agent dependencies together with the existing requirements to avoid dependency upgrades, then apply migrations:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-deep.txt -r requirements-llm.txt -r requirements-rag.txt -r requirements-agents.txt -r requirements-protocols.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Configure `AGENT_USERS_JSON` as a JSON object mapping user IDs to unique, randomly generated bearer tokens of at least 32 ASCII characters. The default is `{}` and agent endpoints fail closed until credentials are configured. Keep this value in an ignored `.env` or process environment, never in Git; restart the server after changes. For example, create a token in a private PowerShell session with `[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))` on PowerShell 7; use a secure equivalent if your PowerShell version does not support it. Send it as `Authorization: Bearer <token>` over a protected connection. No real credentials are included in the repository.

Start the server on Windows with `.\.venv\Scripts\python.exe -m app.server`; this selects the event loop required by async Psycopg before Uvicorn starts. Launching `uvicorn app.main:app` directly with the default Windows Proactor loop cannot run the PostgreSQL checkpointer. Checkpointer tables are initialized on first use. Existing memory records with no `owner_id` are preserved but inaccessible until explicitly migrated by an administrator.

`POST /agents/runs` accepts `{"message":"Classify an invoice","route":"classification","require_approval":true,"memory_namespace":"work"}`. The namespace is optional. It returns a run ID and an approval request; `GET /agents/runs/{id}` retrieves the pending state, and `POST /agents/runs/{id}/resume` with `{"approved":true}` resumes it, while `false` rejects it. Set `route` to `rag`, `classification`, or `tool`, or omit it for LLM routing. The planner and reviewer also use Pydantic-validated structured LLM output, with deterministic fallbacks after two failures or timeouts. The graph has no retry loop, uses a recursion limit of 12, and returns failure states. RAG and tool calls have bounded retries and timeouts; only the read-only word-count tool is available.

Explicit English and Russian requests for word counts, classification, or questions about documents are routed by rules before model routing. For word counts, supply one quoted text or place the text after a colon; ambiguous inputs are rejected. The reviewer independently checks the whitespace-separated count. The approval plan is a fixed route description to avoid changing the request's meaning. These rules do not cover every possible intent.

LangGraph checkpoints and user-owned run records are stored in PostgreSQL, so pending approvals can be recovered by a new process. A PostgreSQL advisory transaction lock rejects simultaneous resume attempts for the same run. Checkpoint deserialization rejects pickle and unapproved constructor types. The upgraded checkpointer can apply its own schema migrations on first use; back up valuable data before upgrading, since compatibility was checked with one representative older checkpoint. `POST /agents/memories` stores explicit user-owned notes and `GET /agents/memories/{namespace}` retrieves them; up to three matching notes are passed to routing, planning and review as untrusted data. They are not a substitute for an instruction hierarchy or a verified factual source.

All application API routes require a bearer token; `/health` remains public. Search is restricted to the authenticated owner's documents in PostgreSQL and Qdrant; agent RAG calls inherit the authenticated owner. Existing documents without an owner are preserved but inaccessible through these endpoints until an administrator assigns ownership deliberately. `REQUEST_LIMIT_PER_MINUTE` limits authenticated requests per user, defaulting to 120, with HTTP 429 and `Retry-After` when exceeded. This limiter is per process, resets on restart and does not coordinate workers or limit invalid-token attempts. Static bearer tokens have no built-in rotation, expiration, audit system, or TLS; direct PostgreSQL and Qdrant access bypasses API ownership. Checkpoints and memories are stored unencrypted. Use only on a trusted local machine; this is not a production multi-tenant security design. The reviewer checks word counts, classification labels and source presence deterministically; an LLM opinion is advisory. Quote presence does not prove that a generated claim is entailed by the quote.

| Framework | Design emphasis |
| --- | --- |
| [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) | Explicit state graphs, checkpoints and interrupts; used here for an inspectable workflow. |
| [CrewAI](https://docs.crewai.com/en/concepts/flows) | Crews and event-driven flows with state and orchestration; not integrated or benchmarked here. |
| [AutoGen](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/tutorial/teams.html) | Agent teams and message-based coordination with human interaction; not integrated or benchmarked here. |

The two real local smoke scenarios classified an English invoice as `finance` and a Russian leave request as `hr`; this is not a representative evaluation. Automated tests cover a fresh-process checkpoint probe, owner isolation, and simultaneous resume rejection. No additional model was downloaded. A suspended checkpoint created with the previous LangGraph release was resumed after upgrading using a separate temporary PostgreSQL database; this verifies one migration scenario, not every possible historical checkpoint. The checkpointer uses a restricted serializer that permits only the expected interrupt constructor.

## Clean-clone verification

With Docker Desktop running, execute the following from the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_clean_clone
```

The script clones the current local commit into a temporary directory, installs frontend dependencies, runs frontend tests, builds both images and checks migrations, authenticated document CRUD, the frontend proxy and the A2A card in an isolated Compose project. It removes its own temporary clone, images, containers and volumes. It uses package registries and may reuse the Docker build cache; it does not download AI models or copy local credentials. This smoke test does not verify containerized model inference or replace the browser and security tests. The local commit `c5a21bc` passed this check.

## Repository checks before commits and pushes

Before every commit, inspect the index and its blob sizes:

```powershell
git diff --cached --name-status
git ls-files --stage | ForEach-Object {
    $parts = $_ -split '\s+', 4
    if ($parts.Length -eq 4 -and $parts[0] -ne '160000') {
        $size = git cat-file -s $parts[1]
        "{0,12} bytes  {1}" -f $size, $parts[3]
    }
}
```

Before every commit and push, inspect the tree of every unpublished commit, including files deleted later. Fetch the remote state with `git fetch origin` when network access is available, then run:

```powershell
$unpublished = git rev-list origin/main..HEAD
foreach ($commit in $unpublished) {
    "COMMIT $commit"
    git ls-tree -r -l --full-tree $commit
}
```

Review paths, sizes, and suspicious contents for weights, checkpoints, caches, secrets, and large binaries. Replace `origin/main` with the correct upstream for other branches. `.gitignore` does not protect already tracked or forcibly added files and cannot enforce a size limit. Stop and correct unpublished history before pushing a prohibited file.
