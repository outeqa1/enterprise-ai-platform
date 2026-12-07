# Known limitations

- This educational local prototype is not production-ready; authentication, authorization, rate limiting, encryption, deployment and operations require further hardening. See [security](SECURITY.md).
- English/Russian checks use small synthetic datasets and limited real-model examples; they do not establish general language quality. Classifier predictions should not guide business decisions. See [benchmarks](BENCHMARKS.md).
- On a six-question Orion smoke test, Russian RAG answers sometimes repeated the question instead of answering, despite relevant citations. Model output and retrieved documents can contain errors or malicious instructions. Citation checks verify source references and exact quotes, not factual entailment. OCR is not included.
- Model weights are not distributed with the repository and must be obtained separately. A trained reranker has not been evaluated.
- Visible chat output is buffered before delivery over SSE to reduce reasoning leakage; it is not genuine incremental streaming. Untagged reasoning cannot be reliably identified.
- PostgreSQL and Qdrant do not share a transaction; Qdrant reconciliation and stale-vector cleanup are eventual. Large-scale performance and multi-tenant isolation require further work.
- Active agent runs can be interrupted on process restart; pending approvals and explicitly resumed A2A tasks have narrower recovery behavior.
- Monitoring and rate limits are per process; the separate A2A process is not included in the backend Prometheus scrape. Local tests and dependency audits are not a full security or reliability assessment.
- The documented container smoke test does not establish GPU passthrough or full containerized RAG verification.

See [architecture](ARCHITECTURE.md), [models](MODELS.md), and [testing](TESTING.md) for the scope of each check.
