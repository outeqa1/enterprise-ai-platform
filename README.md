# Enterprise AI Platform

An educational backend for English and Russian documents, classification, embeddings, and a future RAG system. See [ROADMAP.md](ROADMAP.md) for the plan. This is a local learning project without authentication; do not expose it publicly.

## Windows setup

Use Python 3.12, Git, Docker Desktop with Linux containers, VS Code, and PowerShell. Run commands from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
.\.venv\Scripts\python.exe -m pip install -r requirements-deep.txt
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-llm.txt
Copy-Item .env.example .env
docker compose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
```

The commands create a virtual environment, install dependencies and a CUDA PyTorch build, configure a local database, start PostgreSQL, and apply migrations. For CPU, use the PyTorch `cpu` index instead of `cu124`; see [PyTorch installation](https://pytorch.org/get-started/locally/). If `py` is unavailable, use the full path to Python 3.12. Set a local database password in `.env` and in `DATABASE_URL`; changing environment values does not change credentials in an existing PostgreSQL volume. The example password is for local development only.

## Models and training

Model weights, checkpoints, caches, and large binary files must not be committed or pushed. Obtain models from Hugging Face with required approval, or train locally. Git LFS requires user approval. The approved [multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) weights are about 471 MB plus tokenizer files. Its exact ID and revision are recorded in `app/nlp/embeddings.py`; download explicitly:

```powershell
.\.venv\Scripts\python.exe -m app.nlp.download
.\.venv\Scripts\python.exe -m app.nlp.training
```

The first command downloads model files to ignored `models/`. The second trains a small PyTorch classifier on frozen embeddings, compares it against TF-IDF logistic regression and gradient boosting on the same stratified split, and saves local artifacts in ignored `artifacts/`. CPU is used when CUDA is unavailable. Token batches use padding and attention masks; inputs are truncated to 128 tokens. The 96 synthetic documents include English and Russian in all three categories. The small, artificial evaluation set cannot establish production quality. For model selection, use a separate validation set and retain a truly untouched test set. Load only trusted artifacts: joblib files can execute code.

## API and tests

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for Swagger UI. `/health` checks the application only. `/documents` provides CRUD; `/classification` uses the classical model; `/nlp/embeddings`, `/nlp/similarity`, and `/nlp/classify` use locally downloaded or trained models. Missing models return 503. Stop the server with Ctrl+C.

```powershell
$env:TEST_DATABASE_URL = (Get-Content .env | Where-Object { $_ -like 'DATABASE_URL=*' }) -replace '^DATABASE_URL=', ''
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
docker compose stop
```

The tests use rollback transactions against PostgreSQL; use a separate test database when data is valuable. Without `TEST_DATABASE_URL`, database integration tests are skipped. The local-model test is skipped when weights are absent. Stopping Compose preserves its data volume. Run `.\.venv\Scripts\python.exe -m jupyter lab` and open the educational notebooks in `notebooks/` with that directory as the working directory.

## Local LLM chat

Install and start [Ollama for Windows](https://ollama.com/download/windows) separately. No LLM model is downloaded automatically by the application. After obtaining explicit approval, download the model locally; its weights are stored by Ollama outside Git:

```powershell
ollama pull qwen3:4b
ollama list
```

The first command downloads the approximately 2.5 GB Q4_K_M model; the second lists local models. Configure `OLLAMA_MODEL` and `OLLAMA_BASE_URL` in `.env` if needed. The defaults are `qwen3:4b` and `http://127.0.0.1:11434`. Each request is independent: conversation history is not persisted.

`POST /chat` accepts `{"message":"Hello"}` and returns an answer. `/chat/structured` requests a Pydantic-validated answer and uncertainty field. `/chat/tools` permits at most one read-only `count_words` tool call and one follow-up; tool support varies by model. `/chat/stream` emits Server-Sent Events containing JSON tokens, followed by a `done` event or an `error` event. Errors after streaming begins cannot change the HTTP status. The system prompt asks for English or Russian according to the request and explicitly communicates uncertainty. The prompt is not a security boundary; the local API has no authentication.

For example, start the API and run this in another PowerShell terminal:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/chat -ContentType 'application/json' -Body '{"message":"Explain the purpose of an invoice."}'
```

The request returns 502 if the local provider or configured model is unavailable or the model produces no final answer. The provider uses Qwen3 thinking mode, separates reasoning from the final answer, and caps output at 2048 tokens including reasoning. Complex questions can exhaust that budget. Automated chat tests use a fake provider; real model capabilities must also be checked separately. The embedding model remains a separate local download.

### Local verification and measurement

On the development Windows machine, Ollama 0.40.21 and `qwen3:4b` (model ID `359d7dd4bcda`, Q4_K_M) ran on an RTX 4060 Laptop GPU with 8 GiB VRAM. English and Russian invoice questions produced intelligible answers; structured output, a `count_words` call, and SSE streaming were verified with the real model. One Russian API request exhausted the previous 1024-token limit; after increasing it to 2048, the same request returned 200. This limited check does not establish broad bilingual quality or reliable behavior on every prompt.

`python -m scripts.benchmark_ollama` through `.venv\Scripts\python.exe` repeats two short streaming requests directly to Ollama and checks the chat endpoints. On a warm model with a 4096-token context, temperature 0, thinking enabled, and a 1024-token output limit, the measured English/Russian times to first **visible answer** were 4.83/8.50 seconds, total times 5.17/8.98 seconds, and generation speeds 78.4/77.7 tokens per second. Token counts include reasoning, not just visible answer text. These are individual runs, not statistically representative benchmarks.

Sampling every approximately 0.5 seconds showed total system RAM in use peaking at 12,289 MiB and total GPU VRAM in use peaking at 3,961 MiB across the two runs; these are system-wide values, not isolated model allocation. Baselines were already warm (12,177–12,240 MiB system RAM and 3,955–3,961 MiB VRAM). `ollama ps` reported approximately 3.2 GB for the loaded model with 100% GPU offload. Other applications, context length, model loading and concurrent requests affect these measurements. The test suite passed 18 tests, including PostgreSQL and local embedding-model checks; its chat tests use mocks.

### Model candidates for 8 GB VRAM

The sizes below are approximate Ollama model download sizes, not peak VRAM requirements. Runtime memory also depends on context, quantization, GPU offloading, concurrency, and other processes. Verify current model cards and licenses before use. English and Russian quality, structured output, and tools remain unbenchmarked in this project.

| Candidate | Approximate download | License and language considerations |
| --- | --- | --- |
| [Llama 3.2 3B](https://ollama.com/library/llama3.2:3b) | 2.0 GB | Meta community license and acceptable-use conditions; English is officially supported, Russian is not listed among officially supported languages. |
| [Qwen3 4B](https://ollama.com/library/qwen3:4b) | 2.5 GB | Apache 2.0; multilingual training includes English and Russian. Candidate for bilingual evaluation on this hardware. |
| [Mistral 7B v0.3](https://ollama.com/library/mistral:7b) | 4.4 GB | Apache 2.0; the card highlights English and tool calling. Russian quality needs separate evaluation. |
| [DeepSeek-R1 Distill Qwen 7B](https://ollama.com/library/deepseek-r1) | 4.7 GB | Distilled weights are described as MIT; the Qwen base is Apache 2.0. Check the exact model terms. Reasoning-focused; English and Russian need separate evaluation. |
| [gpt-oss 20B](https://ollama.com/library/gpt-oss:20b) | 14 GB | Apache 2.0; model documentation describes at least 16 GB system memory. It does not fit fully in 8 GB VRAM, and this computer's roughly 15.3 GiB RAM makes it a poor starting choice. Russian quality requires evaluation. |

Sources for the integration: [Ollama chat API](https://docs.ollama.com/api/chat), [structured outputs](https://docs.ollama.com/capabilities/structured-outputs), [tool calling](https://docs.ollama.com/capabilities/tool-calling), and [LangChain ChatOllama](https://docs.langchain.com/oss/python/integrations/chat/ollama).

## Repository checks before commits and pushes

Before every commit, inspect the index and its blob sizes:

```powershell
git diff --cached --name-status
git ls-files --stage | ForEach-Object {
    $parts = $_ -split '\s+', 4
    if ($parts.Length -eq 4 -and $parts[0] -ne '160000') {
        $size = git cat-file -s $parts[1]
        "{0,12} bytes  {1}" -f $size, $parts[3]
    }
}
```

Before every commit and push, inspect the tree of every unpublished commit, including files deleted later. Fetch the remote state with `git fetch origin` when network access is available, then run:

```powershell
$unpublished = git rev-list origin/main..HEAD
foreach ($commit in $unpublished) {
    "COMMIT $commit"
    git ls-tree -r -l --full-tree $commit
}
```

Review paths, sizes, and suspicious contents for weights, checkpoints, caches, secrets, and large binaries. Replace `origin/main` with the correct upstream for other branches. `.gitignore` does not protect already tracked or forcibly added files and cannot enforce a size limit. Stop and correct unpublished history before pushing a prohibited file.
