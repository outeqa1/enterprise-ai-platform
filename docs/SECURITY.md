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
