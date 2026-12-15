# Enterprise AI Platform roadmap

Develop the project in agreed stages. After each stage, report the outcome and checks, then wait for the user's confirmation before starting another stage. Stage boundaries may be adjusted for learning.

## Language and documentation requirements

- Support English and Russian only; Kazakh support is not required. KazLLM and AlemLLM are not mandatory integrations.
- Choose models for demonstrated English and Russian quality. Cover both languages in datasets, NLP, embeddings, RAG, and tests, including separate evaluation where practical.
- Project source code, comments, and documentation must be in English. Communicate with the user and explain code in Russian.
- Maintain bilingual coverage and English project text in subsequent work; evaluate future datasets and models separately in both languages.

## Current status

- **Docker Quick Start.** Windows users need Git, Docker Desktop and Ollama. The setup script uses containerized Python and Node.js. The dependency groups are in `requirements/`; local development instructions are in [Installation](INSTALLATION.md).

- **Browser navigation and library operations (2026-12-08).** All five sections have direct URLs and restore on reload, Back and Forward. Each library page loads up to 100 documents, indexing statuses and the owner's Orion membership count in one HTTP request. Previously, each successful deletion triggered a list request plus a status request for every remaining document; the live API logged HTTP 429 on DELETE. Bulk deletion validates and locks the full selection before deleting. The UI confirms destructive actions and shows the server's retry interval. Indexed deletions commit to PostgreSQL before Qdrant reconciliation; a reconciliation outage can temporarily leave stale vectors and requires a retry.
- **RAG manual regression (2026-12-08).** After rebuilding the previously stale backend, the English Atlas budget response still contained two paraphrases of USD 120,000. Their measured embedding similarity was 0.923 against a 0.95 merge threshold. The revised structured response attaches corroborating quotes to one claim and validates each reference separately. With the existing Qwen3 4B, the final live responses were “The Project Atlas budget is USD 120,000. [1] [2]” and “Бюджет проекта Atlas составляет 120 000 долларов США. [1] [2]”. An intermediate Russian run also included unrelated reporting and revenue facts. These two final responses do not establish overall relevance; exact quotation and numeric checks do not prove entailment. The earlier six-question evaluation remains a separate measurement.
- **Verification.** 72 Python tests passed against a freshly migrated disposable database, including Qdrant cleanup, mixed-owner selection rejection and preservation of personal documents during demo removal. 27 frontend tests and 9 Playwright scenarios passed, the latter against the Docker deployment at `localhost:8080` using a temporary identity. The installed A2A SDK still warns about its legacy tracing API.

- **Orion workspace:** The four prompt-based sections share collapsible example cards. Documents groups demo actions separately from personal uploads. The [latest RAG evaluation](../data/rag_quality_evaluation.md) records the remaining Russian vacation-answer validation failure and the risk of filtering useful indirect answers.

- **Orion evaluation and clean-clone verification:** A clean local clone installed the previously approved MiniLM model, trained both classifiers, applied migrations and started isolated containers; Qwen3 and Ollama were already installed. Twenty corrected bilingual demo documents were imported and re-imported without duplicates. On six synthetic questions, all RAG responses had relevant cited sources but the numeric-answer proxy matched only one of three Russian answers; some Russian responses repeated the question. See `docs/BENCHMARKS.md` for actual results and limitations. Seven isolated browser scenarios passed, including demo import/removal; this is not production validation.

- **Setup health checks:** Start now verifies the ports actually published by Compose; this was checked with the existing project. The clean-clone run used isolated published ports and passed.

- **Setup isolation:** Setup now checks PostgreSQL volumes for its own Compose project and resolves the configured backend image, enabling a separate clean-clone test without reusing another project's volume. A clean-clone installation passed with isolated service ports, preinstalled Ollama/Qwen3 and available Docker build caches.

- **Orion scenarios:** Added localized example prompts in the workspace and a scenario guide. Expected answers are synthetic ground truth, not measured performance. A real English RAG result screenshot is included; the complete scenario catalogue has not been exhaustively evaluated.

- **Orion demo foundation:** Added 20 fictional English/Russian documents in PDF, DOCX, TXT and Markdown, owner-scoped demo membership, duplicate-safe import/removal and localized workspace controls. Migration and isolation passed against a disposable PostgreSQL database. An initial encoding issue in Russian demo data was corrected; bilingual evaluation was repeated on the corrected documents. Full 20-document import and E2E were checked in an isolated clone; broader scenarios and representative quality remain to be evaluated.

- **Employer demonstration work in progress:** Initial Windows setup, start and stop scripts check local prerequisites, preserve existing configuration, and request consent before missing model downloads. A repeat setup using existing models and volumes passed locally; clean-clone installation, approved MiniLM download and classifier training passed on a machine with Ollama and Qwen3 already present. Demo workspace, example scenarios, a small synthetic evaluation and documentation are implemented; broader representative evaluation remains future work.

- **Portfolio documentation:** The README provides a concise project overview, and detailed setup, architecture, API, model, benchmark, security, testing and limitation guidance is organized under `docs/`. The prior repository description and topics were published.

- **Visual refinement:** Repaired corrupted Russian chat-history labels, moved sign-in and logout to the account dialog, styled document drag-and-drop and empty states, and widened the conversation list. Browser checks passed for all five sections in English and Russian with light and dark themes, plus a mobile viewport. The frontend suite passed 25 tests; six browser scenarios passed with the existing local model.

- **Publication stability checks:** Thinking mode has an accessible localized switch, chat actions use modal dialogs, and section messages are isolated. Real RAG indexing/search, MCP calls and agent completions were observed in Prometheus and through Grafana's datasource. Full Python, frontend and browser checks were repeated before publication; model quality and local security limitations remain unchanged.

- **Workspace improvements implemented locally:** Local browser login issues an eight-hour revocable HttpOnly SameSite session; language and theme preferences are stored without credentials. Sessions are per process and reset on backend restart. Security checks cover expiry, logout and cross-origin rejection. The checks passed 60 Python tests, 16 frontend tests and five browser E2E scenarios with Qwen3; the runtime dashboard and Prometheus scrape were checked with real operations.
- Chat history, automatic titles, rename/delete confirmation, separate drafts, Markdown/LaTeX rendering, copying and generation cancellation were added. Tagged reasoning remains buffered instead of streamed incrementally because a late unmatched closing tag can identify earlier text as reasoning. Grafana panels use backend HTTP and measured operation metrics; A2A runs in a separate unscripted process and is not represented in the backend scrape.

- **Reasoning and duplicate-document fixes:** Qwen thinking is optional and off by default. The backend buffers generated content and filters tagged reasoning before returning, saving or reusing answers; existing database rows are not rewritten. New uploads are checked per owner using file SHA-256 and extracted-text equality; existing duplicate documents are preserved and duplicate retrieved chunks are collapsed. Historical logs record two failed RAG attempts without the underlying error type, so the precise cause of the reported incident cannot be established from those logs. New logs record exception type and HTTP status without document contents. Real Qwen3 checks passed in both thinking modes, and RAG agent checks with two identical documents passed in English and Russian; the tests do not prove all failures resolved.

- **Manual-testing fixes in progress:** Explicit English/Russian word-count and document requests now take precedence over LLM routing. Tool arguments are extracted from one quotation or after a colon, and an independent word-count check rejects incorrect results. Structured prompts retain Unicode; the displayed plan uses a route-specific description rather than trusting a model paraphrase. Real Qwen3/MCP checks covered two word-count and two document-routing examples; broader intent coverage remains necessary.
- Conversation storage, owner-scoped create/list/delete and streaming with up to 20 recent context messages were added with migration `0007_conversations`. Navigation keeps the workspace mounted so an ongoing stream can continue; interrupted streams may leave an unanswered user message. Integration checks cover persistence and cross-owner access; UI polish and full end-to-end verification remain in progress.
- The interface validates authentication, reports upload/indexing progress and PostgreSQL index status, translates common status labels, and polls completed LangGraph nodes from persisted checkpoints. Background execution uses an in-process task, so a restart can interrupt an active run; pending approvals remain resumable.
- The current local verification passed 51 Python tests, 10 frontend tests and five browser E2E scenarios; the latter used the existing Qwen3 model. Real English and Russian word-count, document-question and multi-turn chat scenarios were checked. Concurrent first-time checkpoint setup is serialized across processes.

- **Preparation and stage 1:** completed; the initial repository setup was published.
- **Stage 2:** document CRUD, PostgreSQL in Docker Compose, asynchronous SQLAlchemy and asyncpg, configuration, and Alembic migration were implemented and published.
- **Environment:** Python 3.12.10 in `.venv`; Docker Desktop 4.101.0 and Docker Engine 29.10.1 were available. PostgreSQL 16 passed its healthcheck during the last database stage.
- **Machine learning foundations:** implemented with a synthetic bilingual dataset, TF-IDF, classical model comparison, model persistence, API, and notebook. The small dataset cannot establish production quality.
- **Deep learning and NLP:** implemented with PyTorch, Transformers, embeddings, similarity, and a neural classifier. Thirteen tests passed against the local model and PostgreSQL; models were evaluated on the same bilingual stratified test split. Documentation and comments were translated to English. The user authorized publication of this stage.
- **Local repository policy updates:** model weights, checkpoints, caches, and large binaries must remain outside Git; pre-commit and pre-push checks are documented in `README.md`. Git LFS requires user approval.
- **Local LLM integration:** implemented and tested locally with Ollama 0.40.21 and the user-approved Qwen3 4B. English and Russian answers, Pydantic structured output, a restricted tool call, and SSE streaming were verified. All 18 automated tests passed; chat unit tests use a fake provider. Warm-model timing and system-wide RAM/VRAM observations are documented in `README.md`; broader bilingual quality and robustness remain unevaluated. Publication requires user approval.
- **RAG prototype:** PostgreSQL-authoritative reconciliation, exact-quote checks, basic bilingual injection screening, optional local cross-encoder interface, DOCX tables, and a small bilingual retrieval evaluation were added. Dense, BM25L and hybrid results are recorded in the README. Tests cover a simulated Qdrant failure and repair; no cross-encoder weights were downloaded. Cross-store operations remain eventually consistent and prompt-injection screening cannot guarantee safety. Representative bilingual evaluation and production hardening remain open.
- **Multi-agent stage:** PostgreSQL checkpoints, user-owned runs, memories and documents, context integration, structured LLM routing/planning/review with rule-based fallback, and advisory-lock protection for simultaneous resume are implemented. Two real Qwen3 classification scenarios completed in English and Russian; integration checks exercise fresh-process checkpoint recovery and concurrent resume. Production-wide security, token lifecycle, stronger review and broader bilingual evaluation remain open. Dependency warnings are documented in the README.
- **MCP/A2A stage:** Official SDKs provide MCP tool/resource/prompt discovery and a restricted tool integrated with LangGraph, plus authenticated A2A Agent Card discovery, user-scoped task execution and status/result retrieval between local coordinator and worker processes. English and Russian word-count examples were exercised through A2A/MCP and LangGraph with Qwen3. This stage was published.
- **Final stage:** A2A tasks are stored in PostgreSQL, can be canceled or explicitly resumed using their original input after restart, and use owner checks, terminal state guards and execution leases. The responsive bilingual React frontend connects to chat, document, RAG, classification and agent APIs; agent stages are reported from checkpoints, chats retain bounded model context, document editing and reindexing are available, and CRUD text size is validated. All API routes except health require authentication and have a per-process user rate limit. Structured HTTP logs and authenticated Prometheus metrics with a provisioned Grafana dashboard were tested with temporary containers. Backend and frontend images, isolated Compose CRUD smoke, and CI configuration were added. Five local browser scenarios passed with real bilingual generation, RAG citation and agent approval; one finance example was incorrectly classified as HR. A clean local clone of `c5a21bc` passed the documented smoke test. In the final audit, 39 Python tests passed against an isolated migrated database; nine frontend tests, build, lint and npm audit passed. `pip-audit` reported no known findings in inspected packages, and an independent check of base PyTorch 2.14.1 also reported none; the CUDA-specific wheel itself was skipped. One old LangGraph checkpoint was resumed on an isolated database after the upgrade. Distributed limits, token lifecycle, broader static analysis and model quality remain open. Node.js 26.14.0 and npm 11.21.3 are available; use `npm.cmd` in PowerShell when execution policy blocks `npm.ps1`.

## Target scenario

Users upload English or Russian documents. The platform prepares and indexes them, then answers questions using retrieved passages and source references. Later, an agent gets limited tool access; MCP and A2A integrations extend the scenario. Start locally with small examples and evaluate both languages.

## Stages

### 1. Environment and repository foundation

- Check Python, Git, and Windows/PowerShell capabilities; agree on and carry out required setup.
- Create a virtual environment, minimal project structure, dependency configuration, `.gitignore`, and README; initialize Git if needed.
- **Done when:** the setup is reproducible from the README, basic checks pass, and environment limitations are recorded.

### 2. Python, AsyncIO, and FastAPI

- Build a minimal application with a health endpoint, configuration, and meaningful Pytest coverage. Study routes, schemas, dependencies, lifecycle, and asynchronous I/O.
- **Done when:** the application starts locally, endpoints and tests work, and commands are documented.

### 3. SQL and PostgreSQL

- Design document entities and metadata; connect PostgreSQL with migrations and asynchronous data access.
- Implement basic operations and error handling; study SQL, transactions, and integration tests.
- **Done when:** migrations, operations, and tests work in the documented local environment.

### 4. Docker and local infrastructure

- Containerize the application and arrange local API and PostgreSQL startup; add Qdrant when required by a later stage.
- Study images, containers, networking, volumes, and environment variables.
- **Done when:** documented startup and shutdown are verified and data persists as expected.

### 5. Models, embeddings, and vector search

- Study PyTorch and Hugging Face on small examples; select an embedding model based on English and Russian quality and available resources.
- Connect Qdrant and index and retrieve document chunks. Record memory and model download constraints.
- **Done when:** indexing and semantic search are reproducible and evaluated with examples in both supported languages.

### 6. RAG

- Implement supported document ingestion, chunking, indexing, context retrieval, and source-backed generation for English and Russian.
- Add evaluation questions and measurable criteria for both languages, including insufficient-context behavior.
- **Done when:** the complete workflow works on bilingual test documents and its quality and limitations are recorded.

### 7. LangChain and LangGraph

- Study LangChain components and LangGraph graphs in a real project scenario; add constrained tools and agent state management.
- Verify routing, errors, and invocation limits; document the architecture.
- **Done when:** the agent workflow is reproducible, tested, and documented.

### 8. MCP and A2A

- Study and implement justified examples of MCP tools and A2A agent interaction using current specifications.
- Document trust boundaries, configuration, and integration error handling.
- **Done when:** local interaction examples and checks are reproducible.

### 9. Quality, security, and portfolio

- Complete and verify the following sub-stages in order, with tests, a roadmap update and a local commit for each: (1) A2A recovery and cancellation; (2) React/TypeScript/Vite frontend; (3) frontend/backend integration; (4) authentication, authorization and security; (5) Prometheus and Grafana monitoring; (6) Docker and GitHub Actions; (7) end-to-end tests; (8) documentation and clean-clone verification. Keep all final-stage commits local until publication is explicitly approved.
- Implement persistent A2A lifecycle and recovery; harden identity, access control, rate limits and input validation.
- Add an English/Russian React frontend with chat, documents, RAG, classification and agent approval.
- Add container builds, CI, linting, security scanning, monitoring and integration/end-to-end checks.
- A clean local clone of `c5a21bc` passed frontend installation and tests, Docker builds, all database migrations, authenticated CRUD and A2A card checks. The repeatable command and scope are documented in README. Containerized model inference was not exercised by this smoke test.
- The eight requested sub-stages have implementations and commits. Static bearer tokens, process-local rate limiting, limited static-analysis coverage and in-process background execution are documented limitations; no production-readiness claim is made.
- The first published CI run passed the frontend and browser jobs but failed Python chunking because NLTK refused the LlamaIndex bundled corpus directory permissions. Chunking now supplies a bilingual punctuation-based sentence splitter and does not load NLTK corpora; abbreviations can yield imperfect boundaries. The fix has a regression test and requires a new CI run.
- Improve error handling, observability, configuration, and tests; consider authentication and access control for the chosen scenario.
- Prepare CI, an architecture diagram, setup instructions, a demonstration, and a GitHub description of decisions and limitations.
- **Done when:** checks pass in the documented environment and a new developer can reproduce the demonstration.

Select and pin model, library, and protocol versions at the relevant stage. Discuss cloud APIs and paid services before use; local options depend on the computer's resources.
