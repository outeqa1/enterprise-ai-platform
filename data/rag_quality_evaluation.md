# RAG quality check

Measured on 2026-12-08 using the existing Qwen3 4B and multilingual MiniLM on Windows with RTX 4060 Laptop 8 GiB and 15.3 GiB system RAM. The six-query Orion evaluation used the same synthetic corpus, K=3 and temporary PostgreSQL/Qdrant resources as `orion_benchmark_results.json`. Each result is a single run; numeric matching is an exact-digit proxy and citation relevance does not prove entailment.

| Run | English numeric matches | Russian numeric matches | English relevant-citation cases | Russian relevant-citation cases |
| --- | ---: | ---: | ---: | ---: |
| Previous Orion benchmark | 3/3 | 1/3 | 3/3 | 3/3 |
| Current code before conflict-marker fix | 3/3 | 2/3 | 2/3 | 2/3 |
| Current code after conflict-marker fix | 3/3 | 2/3 | 2/3 | 2/3 |

Per-case outputs are in `rag_quality_before.json` and `rag_quality_after.json`; previous results remain unchanged in `orion_benchmark_results.json`. Numerical changes on this tiny nondeterministic set are not evidence of a general improvement.

Four separate synthetic checks bypass retrieval and pass controlled source excerpts to the real model. Before the fix, English and Russian 24/28-day examples listed both values without a conflict notice, and a bilingual budget example repeated the fact. After the fix, both conflict examples displayed a potential-conflict notice with two source references, and the bilingual budget example combined the references. In the exact-duplicate example, the model cited only one source in both runs; the application cannot add a source that the model did not select. The Russian conflict response contained a malformed phrase despite valid quotes. The complete outputs are in `rag_quality_cases_before.json` and `rag_quality_cases_after.json`; rerun using `python -m scripts.evaluate_rag_cases`.

The conflict detector uses high lexical similarity after replacing numbers; it can miss paraphrases, cross-language conflicts or cases where the model omits a source, and can flag different contexts as possible conflicts. Citation validation checks exact quotes and numeric presence, not entailment. No production-quality or broad language-quality claim is supported.


## Question relevance filter retest (2026-12-08)

The saved before/after runs in `rag_quality_before.json` and `rag_quality_after.json` were generated before the question-to-claim relevance filter. The comparable rerun is `rag_quality_relevance_retested.json`, using the same six questions, K=3, existing Qwen3 4B, MiniLM, RTX 4060 Laptop 8 GiB, 15.3 GiB system RAM, and isolated PostgreSQL/Qdrant setup.

| Measure | Before filter EN / RU | After filter EN / RU |
| --- | ---: | ---: |
| Numeric proxy | 3/3 / 2/3 | 3/3 / 2/3 |
| Relevant-source check | 2/3 / 2/3 | 3/3 / 2/3 |

The English Atlas response no longer includes the unrelated USD 3,000 monthly service fee, restoring English source relevance to 3/3 without changing numeric matches. Russian relevance remains 2/3 because the vacation answer was rejected as insufficiently verifiable; the filter did not repair that generation/validation failure. Thus the requested 3/3 Russian citation criterion was not met. The per-case UTF-8 JSON is preserved as a new artifact; older benchmark files were not modified.

The similarity threshold is 0.35 using the existing multilingual MiniLM. It removes claims scoring below that threshold. It can discard valid indirect answers; the threshold is only smoke-tested against a relevant and an unrelated claim and is not calibrated on a representative set. Exact-quote validation still does not prove entailment. The source-relevance metric requires every cited document be in the judged relevant set, so adding one off-topic claim invalidates that case.
