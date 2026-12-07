# Enterprise AI Platform

A local-first, bilingual AI engineering portfolio project for document intelligence, retrieval-augmented generation and agent workflows. Built for learning and evaluation, not production deployment.

[![CI](https://github.com/outeqa1/enterprise-ai-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/outeqa1/enterprise-ai-platform/actions/workflows/ci.yml) ![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-149ECA?logo=react&logoColor=white) ![Ollama](https://img.shields.io/badge/LLM-Ollama-black) ![License MIT](https://img.shields.io/badge/License-MIT-blue)

![Enterprise AI Platform workspace, light theme](docs/screenshots/workspace.png)

<details>
<summary>View the dark theme</summary>

![Enterprise AI Platform workspace, dark theme](docs/screenshots/workspace-dark.png)

</details>

## Key Features

- **Document intelligence:** ingest PDF, DOCX, TXT and Markdown; search with dense retrieval, BM25 and reciprocal rank fusion; generate answers with source references.
- **Local AI:** Qwen3 via Ollama, multilingual embeddings, classical and neural document classification.
- **Agent workflows:** LangGraph routing, human approval, PostgreSQL checkpoints, a restricted MCP tool and A2A task exchange.
- **Workspace:** English/Russian interface, persistent user-scoped conversations, document management, light/dark themes and accessible controls.
- **Observability:** Prometheus metrics and Grafana dashboard for API and selected AI operations.

## Architecture

```mermaid
flowchart LR
    UI[React workspace] --> API[FastAPI]
    API --> AI[LangChain / LangGraph]
    AI --> Ollama[Local Ollama]
    AI --> MCP[MCP and A2A]
    API --> RAG[Hybrid retrieval]
    RAG --> PG[(PostgreSQL / pgvector)]
    RAG --> Q[(Qdrant)]
    API --> PG
    API --> Metrics[Prometheus / Grafana]
```

[Architecture and integration details](docs/ARCHITECTURE.md)

## Tech Stack

| Layer | Technologies |
| --- | --- |
| Interface | React, TypeScript, Vite |
| API and data | Python, FastAPI, PostgreSQL, pgvector, Qdrant |
| AI and retrieval | PyTorch, Transformers, scikit-learn, LlamaIndex, Ollama |
| Agents and protocols | LangChain, LangGraph, MCP, A2A |
| Operations and tests | Docker Compose, GitHub Actions, Prometheus, Grafana, Pytest, Playwright |

## Quick Start

Requires Windows with PowerShell, Docker Desktop and Git. Local inference additionally requires Ollama and separately obtained model files; see [model setup](docs/MODELS.md). From a PowerShell terminal:

```powershell
git clone https://github.com/outeqa1/enterprise-ai-platform.git
Set-Location enterprise-ai-platform
Copy-Item .env.example .env
# Edit .env: configure a private database password, DATABASE_URL and AGENT_USERS_JSON.
docker compose --profile app build
docker compose --profile app up -d postgres qdrant
docker compose --profile app run --rm --no-deps backend python -m alembic upgrade head
docker compose --profile app up -d backend frontend a2a
```

Open [the workspace](http://127.0.0.1:8080) and sign in with a configured token; [Swagger UI](http://127.0.0.1:8000/docs) documents the API. Model-dependent features require local models and Ollama. Follow [installation and operation](docs/INSTALLATION.md) for credentials, model setup, monitoring and data persistence.

## Testing & Benchmarks

Automated coverage includes Python, frontend, integration and browser checks, with model-dependent cases requiring local services and models. CI does not run all real-model scenarios. The bilingual retrieval evaluation uses only 12 synthetic questions; the recorded numbers are a smoke test, not a real-world quality claim. See [testing](docs/TESTING.md) and [benchmarks](docs/BENCHMARKS.md) for commands, results and caveats.

## Documentation

- [Installation and operation](docs/INSTALLATION.md)
- [Architecture and integrations](docs/ARCHITECTURE.md)
- [API reference](docs/API.md)
- [Models and local inference](docs/MODELS.md)
- [Testing and benchmarks](docs/BENCHMARKS.md)
- [Security](docs/SECURITY.md)
- [Test commands and repository checks](docs/TESTING.md)
- [Known limitations](docs/LIMITATIONS.md)
- [Development roadmap](ROADMAP.md)

## Known Limitations

This is a local educational prototype. Security controls are not production-ready, the synthetic evaluations are small, generated answers require review, and chat output is buffered before SSE delivery rather than streamed incrementally. [Read all limitations](docs/LIMITATIONS.md).

## License

[MIT](LICENSE).
