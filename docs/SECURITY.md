# Security

This is a local educational prototype, not a production multi-tenant security design. Do not expose it publicly.

- API ownership scopes documents, conversations, agent state and memories to the authenticated user. PostgreSQL and Qdrant access bypasses those application checks.
- Configure unique, random bearer tokens in ignored environment files; never commit credentials. The browser exchanges a token for an eight-hour HttpOnly, SameSite=Strict session cookie. Sessions are process-local, revoked on logout or restart, and not shared across workers. Local HTTP does not use a Secure cookie; HTTPS requires TLS and Secure cookies.
- The per-user request limiter is process-local, resets on restart and does not limit invalid-token attempts. Static tokens lack built-in rotation, expiry and auditing.
- Chat data, checkpoints and memories are not encrypted at rest. Restrict access to the machine, containers and volumes.
- Retrieved content is untrusted. Injection screening and source-quote verification are partial defenses, not guarantees that a claim follows from a quote.
- Only the fixed, read-only MCP word-count tool is available. A2A is intended for trusted loopback use.
- Model weights, checkpoints, caches, secrets and large binaries must not enter Git. Review the index and **every unpublished commit**, including files subsequently removed, before committing and pushing. Git LFS requires explicit approval. Follow the [repository checks](TESTING.md#repository-checks-before-commits-and-pushes). Load only trusted model artifacts; joblib files can execute code.

See [architecture and integrations](ARCHITECTURE.md), [installation](INSTALLATION.md), and [limitations](LIMITATIONS.md). Dependency audit results change over time and are not a complete security assessment.

## JSON dependency migration (2026-12-15)

CI reported PYSEC-2026-4403 through PYSEC-2026-4406 in `orjson==3.13.0`. Three existing dependencies now request the patched fork directly: LangGraph SDK 0.4.17, LangGraph PostgreSQL checkpointer 3.3.0 and LangSmith 0.16.12. A clean install resolved `meteorjson==3.13.0` without the upstream `orjson` distribution or import alias. Recreate existing environments during rollout because pip can retain obsolete transitive packages. Revisit this choice before the fork's security maintenance commitment ends on May 31, 2027. [Trail of Bits migration guidance](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/)

On Windows with a clean Python 3.12 environment and CPU PyTorch, all 72 Python tests passed, including PostgreSQL, Qdrant and local model integration. Pytest reported two warnings about deprecated A2A tracing and a local cache write permission. In a separate compatibility check, the former 3.2.1 checkpointer persisted a synthetic task awaiting approval. A fresh process using 3.3.0 read the same task, approved it through the API and retrieved its completed classification result. The test used deterministic routing, planning and review decisions.

The backend Docker image built successfully. Both the Windows environment and the Linux image passed `pip check`, contained no upstream `orjson`, and passed the installed-package audit without advisory exclusions. The auditor skipped the CPU-specific PyTorch wheel because PyPI does not list it. The separate CI-style audit of the base PyTorch release passed. Ruff, the configured MyPy check, Alembic migrations and schema drift checks passed locally.
