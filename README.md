# Enterprise AI Platform

A local-first AI engineering portfolio project for document intelligence, retrieval-augmented generation and agent workflows. Built for learning and evaluation, not production deployment.

[![CI](https://github.com/outeqa1/enterprise-ai-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/outeqa1/enterprise-ai-platform/actions/workflows/ci.yml) ![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-149ECA?logo=react&logoColor=white) ![Ollama](https://img.shields.io/badge/LLM-Ollama-black) ![License MIT](https://img.shields.io/badge/License-MIT-blue)

[Screenshots](#screenshots) ? [Features](#key-features) ? [Quick Start](#quick-start) ? [Try the Demo](#try-the-demo) ? [Architecture](#architecture) ? [Tech Stack](#tech-stack) ? [Testing](#testing--benchmarks) ? [Documentation](#documentation) ? [Limitations](#known-limitations) ? [License](#license)

## Screenshots

![Enterprise AI Platform workspace, light theme](docs/screenshots/workspace.png)

<details>
<summary>View the dark theme</summary>

![Enterprise AI Platform workspace, dark theme](docs/screenshots/workspace-dark.png)

</details>

## Key Features

- **Document intelligence:** ingest PDF, DOCX, TXT and Markdown; search with dense retrieval, BM25 and reciprocal rank fusion; generate answers with source references.
- **Local LLM inference and ML/NLP:** Qwen3 via Ollama, embeddings, and classical and neural document classification.
- **Agent workflows:** LangGraph routing, human approval, PostgreSQL checkpoints, a restricted MCP tool and A2A task exchange.
- **Workspace:** persistent user-scoped conversations, document management, light/dark themes and accessible controls.
- **Observability:** Prometheus metrics and Grafana dashboard for API and selected AI operations.

## Quick Start
Install Python 3.12, Git, Node.js LTS, Docker Desktop and Ollama. Setup prints official installation links for missing tools. Start Docker Desktop and Ollama, then run in PowerShell:

```powershell
git clone https://github.com/outeqa1/enterprise-ai-platform.git
cd enterprise-ai-platform
.\setup.ps1
```

If script execution is blocked, use `powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1`; this changes only the new process. Setup asks before downloading missing models, builds images and initializes local credentials. A clean local clone was tested with isolated ports and an already installed Ollama/Qwen3; see [installation](docs/INSTALLATION.md) for details. Open [the workspace](http://127.0.0.1:8080), then sign in with the token in your private `.env`. Use `.\start.ps1` to start again and `.\stop.ps1` to stop without removing volumes. See [installation](docs/INSTALLATION.md).

## Try the Demo
Sign in, open **Documents**, and choose **Load Demo Workspace** to import and index fictional Orion Technologies documents. Ask “How many paid vacation days are available?” in **Document Q&A** and inspect the source. Remove only demo-created records with **Remove demo**. See the [walkthrough and business scenarios](docs/DEMO.md).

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

## Testing & Benchmarks

Automated coverage includes Python, frontend, integration and browser checks, with model-dependent cases requiring local services and models. CI does not run all real-model scenarios. Retrieval evaluations use small synthetic sets; on the latest six-question Orion run, numeric matches and relevant citations each reached 3/3 in English and 2/3 in Russian. The Russian vacation answer was rejected during validation. See the [per-case evaluation](data/rag_quality_evaluation.md). These checks are not a real-world quality claim. See [testing](docs/TESTING.md) and [benchmarks](docs/BENCHMARKS.md) for commands, results and caveats.

## Documentation

- [Demo walkthrough](docs/DEMO.md)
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
