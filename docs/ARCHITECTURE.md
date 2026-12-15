# Architecture and integrations

Run commands from the repository root unless stated otherwise. See the [project README](../README.md) for an overview.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Interface | React, TypeScript, Vite |
| API and data | Python, FastAPI, PostgreSQL, pgvector, Qdrant |
| AI and retrieval | PyTorch, Transformers, scikit-learn, LlamaIndex, Ollama |
| Agents and protocols | LangChain, LangGraph, MCP, A2A |
| Operations and tests | Docker Compose, GitHub Actions, Prometheus, Grafana, Pytest, Playwright |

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
## Multi-agent workflow

Install the pinned agent dependencies together with the existing requirements to avoid dependency upgrades, then apply migrations:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements/requirements.txt -r requirements/requirements-deep.txt -r requirements/requirements-llm.txt -r requirements/requirements-rag.txt -r requirements/requirements-agents.txt -r requirements/requirements-protocols.txt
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
## MCP and A2A local demonstration

Install protocol SDKs together with all existing requirement files to preserve the FastAPI and Starlette constraints:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements/requirements.txt -r requirements/requirements-deep.txt -r requirements/requirements-llm.txt -r requirements/requirements-rag.txt -r requirements/requirements-agents.txt -r requirements/requirements-protocols.txt
.\.venv\Scripts\python.exe -m pytest tests/test_protocols.py -q
```

The local MCP client launches a fixed stdio server subprocess, discovers its capabilities and only permits the read-only `count_words` tool. The server also publishes the `policy://tools` resource and `count_instruction` prompt. Input is capped at 2,000 characters. LangGraph's `tool` route extracts a single quoted passage or text after a colon; ambiguous requests are rejected. On Windows the MCP subprocess uses a separate Proactor event loop because the PostgreSQL checkpointer needs a Selector loop. This transport assumes trusted local processes.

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
