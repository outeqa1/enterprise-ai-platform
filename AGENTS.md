# Enterprise AI Platform: development instructions

## Project and goal

Enterprise AI Platform is an educational GitHub portfolio project: a backend platform for documents and AI agents. Build it incrementally while teaching AI/LLM engineering. The target architecture does not imply that every component is implemented.

## Language requirements

- The product supports English and Russian only. Kazakh support is not required; KazLLM and AlemLLM integrations are not mandatory.
- Select and evaluate models for their quality in both English and Russian. Datasets, NLP, embeddings, RAG, and tests must cover both languages. Do not claim language quality without appropriate evaluation.
- Write project source code, comments, and documentation in English. User-facing explanations and conversation with the user must be in Russian. English and Russian text may both appear as data or test inputs.
- Apply these requirements to current and future work. Existing material that does not comply must be updated as part of the relevant work; do not represent incomplete migration as complete.

## Workflow

1. Before each stage, inspect repository status, existing files, and the tools needed for that stage. Report unavailable dependencies and never claim checks were run when they were not.
2. Follow `docs/ROADMAP.md` and perform only the agreed stage. After reporting results and checks, wait for the user's explicit confirmation before starting another stage.
3. Explain code, key decisions, commands, and verification results to the user in Russian, with the educational goal in mind. Provide Windows PowerShell commands and explain where to run them.
4. Review existing code and preserve user changes. Do not install global dependencies or change system settings without necessity and authorization.
5. Define a verifiable outcome for each stage, run suitable tests or checks, and state limitations honestly. Update the roadmap to reflect actual progress.
6. Do not add secrets, personal data, or real credentials to the repository, logs, or test data. Configure services with environment variables and document safe examples.

## Target architecture

- **API:** FastAPI and asynchronous Python with request validation and explicit response schemas.
- **Application layer:** document, search, and agent use cases with clear interfaces and independently testable components.
- **Data:** PostgreSQL for metadata and state; Qdrant for vector search. Make transaction boundaries and connection lifecycles explicit.
- **RAG:** document ingestion, preparation, chunking, embeddings, indexing, retrieval, and source-backed answers. Evaluate on a small reproducible set covering English and Russian.
- **AI and agents:** PyTorch and Hugging Face for models and embeddings; LangChain and LangGraph for orchestration where justified. Treat MCP and A2A as separate integration stages.
- **Operations:** Docker for reproducible local services, Pytest for tests, and progressively developed configuration, structured logging, and diagnostics.

Start with a simple modular monolith. Avoid premature microservices and infrastructure. Select and pin libraries, versions, and directory structure at the relevant stage after compatibility checks.

## Engineering conventions

- Use types, clear names, small modules, and explicit contracts. Separate business logic from HTTP and external services.
- Use `async` for genuinely asynchronous operations and do not block the event loop with long synchronous operations.
- Test meaningful behavior, isolate external services in unit tests, and verify integrations separately when the environment is available.
- Do not store generated data, virtual environments, models, or secrets in Git. Document setup, operation, and known limitations as work progresses.
- Do not add to Git or publish ML, NLP, or LLM model weights, checkpoints, caches, or large binary files. Download models from Hugging Face after required approval or train them locally; document source, revision, size, and retrieval commands in `README.md`.
- Before every commit, inspect the index and file sizes. Before every commit and push, inspect every unpublished commit, including files subsequently removed or replaced. Do not rely solely on `.gitignore`: it does not protect tracked or forcibly added files. Stop and correct unpublished history before publishing prohibited files. See `README.md` for checks.
- Do not use Git LFS without explicit user approval.
- Do not claim production readiness without verified security, reliability, and operational checks.

## Development environment

The target environment is Windows, VS Code, and PowerShell. Commands must work in PowerShell or explain alternatives. Use a project-local Python virtual environment; Docker is planned for dependent services. If a tool is unavailable, report it and suggest installation steps without assuming it is present.
