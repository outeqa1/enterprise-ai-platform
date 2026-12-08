# Testing and benchmarks

These historical measurements are small local checks, not production benchmarks. See [testing](TESTING.md) for reproducible commands.

## Synthetic bilingual retrieval evaluation


The small `data/rag_evaluation.json` contains 12 synthetic documents and 12 questions, six in each language, with one relevant document per question. Run `.\.venv\Scripts\python.exe -m scripts.evaluate_rag` against a dedicated, empty local test database; the script refuses databases containing indexed chunks, rolls back its records and removes its temporary Qdrant collection. It compares pgvector dense search, BM25L, and hybrid RRF with reranking disabled at K=3.

| Mode | Precision@3 | Recall@3 | MRR@3 | nDCG@3 |
| --- | ---: | ---: | ---: | ---: |
| Dense | 0.333 | 1.000 | 0.958 | 0.969 |
| BM25L | 0.333 | 1.000 | 1.000 | 1.000 |
| Hybrid | 0.333 | 1.000 | 1.000 | 1.000 |

Dense MRR@3 was 1.000 for English and 0.917 for Russian; BM25L and hybrid scored 1.000 for both on this set. With one relevant item, precision@3 cannot exceed 0.333. The queries and documents are short and share obvious terms, so these scores are only a smoke test, not evidence of real-world quality or a basis for model selection.


## Local LLM verification and measurement


On the development Windows machine, Ollama 0.40.21 and `qwen3:4b` (model ID `359d7dd4bcda`, Q4_K_M) ran on an RTX 4060 Laptop GPU with 8 GiB VRAM. English and Russian invoice questions produced intelligible answers; structured output, a `count_words` call, and SSE streaming were verified with the real model. One Russian API request exhausted the previous 1024-token limit; after increasing it to 2048, the same request returned 200. This limited check does not establish broad bilingual quality or reliable behavior on every prompt.

`python -m scripts.benchmark_ollama` through `.venv\Scripts\python.exe` repeats two short streaming requests directly to Ollama and checks the chat endpoints. On a warm model with a 4096-token context, temperature 0, thinking enabled, and a 1024-token output limit, the measured English/Russian times to first **visible answer** were 4.83/8.50 seconds, total times 5.17/8.98 seconds, and generation speeds 78.4/77.7 tokens per second. Token counts include reasoning, not just visible answer text. These are individual runs, not statistically representative benchmarks.

Sampling every approximately 0.5 seconds showed total system RAM in use peaking at 12,289 MiB and total GPU VRAM in use peaking at 3,961 MiB across the two runs; these are system-wide values, not isolated model allocation. Baselines were already warm (12,177–12,240 MiB system RAM and 3,955–3,961 MiB VRAM). `ollama ps` reported approximately 3.2 GB for the loaded model with 100% GPU offload. Other applications, context length, model loading and concurrent requests affect these measurements. The test suite passed 18 tests, including PostgreSQL and local embedding-model checks; its chat tests use mocks.

## Orion synthetic evaluation (2026-12-08)

The separate [ground-truth set](../data/orion_evaluation.json) contains six questions (three English and three Russian) about three topics, with both language versions marked relevant. The 20-document Orion corpus was indexed in a disposable PostgreSQL database and a temporary Qdrant collection. K=3, pgvector dense search, BM25L and hybrid RRF were compared on the same questions; reranking was disabled. Duplicate document IDs count as a hit only once. These small, synthetic, partly lexical questions do not establish production or cross-language quality.

| Method | Language | Precision@3 | Recall@3 | MRR@3 | nDCG@3 |
| --- | --- | ---: | ---: | ---: | ---: |
| Dense | English | 0.667 | 1.000 | 1.000 | 0.973 |
| Dense | Russian | 0.667 | 1.000 | 1.000 | 0.973 |
| BM25 | English | 0.333 | 0.500 | 1.000 | 0.613 |
| BM25 | Russian | 0.444 | 0.667 | 1.000 | 0.742 |
| Hybrid | English | 0.556 | 0.833 | 1.000 | 0.844 |
| Hybrid | Russian | 0.444 | 0.667 | 1.000 | 0.742 |

For answer checks, a narrow exact numeric-sequence proxy after removing formatting characters matched the expected number in **0/3 English and 0/3 Russian** plain Qwen3 answers, versus **3/3 English and 1/3 Russian** RAG answers. This is not a semantic correctness assessment; the plain model was not given the fictional documents. All six RAG answers had relevant cited documents and nonempty quotes. Relevance and presence of quotes are proxies, not proof of entailment. Numeric matching can miss correctly written numbers and can match an unrelated number elsewhere in an answer. Several Russian answers repeated the question or lacked the numeric answer despite relevant source quotes.

Mean end-to-end latency in this single run was 3.281 s plain / 1.643 s RAG for English and 3.212 s plain / 2.398 s RAG for Russian. Four explicit English/Russian routing cases matched their expected route; two MCP word-count calls returned 3 as expected. These are tiny smoke checks, not representative accuracy estimates. An earlier evaluation was discarded after finding corrupted Russian input; it is not included in these figures.

Hardware: Windows, RTX 4060 Laptop GPU (8 GiB), 15.3 GiB system RAM; existing `qwen3:4b` via Ollama and multilingual MiniLM embeddings. Qwen3 thinking was disabled for RAG. Other processes were running. See [per-case results](../data/orion_benchmark_results.json) and reproduce with `python -m scripts.evaluate_orion` after setting `DATABASE_URL` to an **empty disposable migrated** database and starting Qdrant and Ollama. Use `--output .cache/orion-results.json` to save per-case answers as UTF-8. The script uses a temporary Qdrant collection and rolls back database records; never point it at valuable data. Quality, latency and memory use can change with hardware, load, model versions and prompts.

## Later RAG quality checks

The subsequent six-question retest recorded numeric proxy and relevant-source results of 3/3 English and 2/3 Russian each. The Russian vacation answer failed citation validation. A later single Atlas check returned one budget claim with two citations in both languages after corroborating quotes were added. An earlier Russian response included unrelated facts. These individual checks do not establish broad reliability. See the [full evaluation](../data/rag_quality_evaluation.md) and [roadmap](../ROADMAP.md).
