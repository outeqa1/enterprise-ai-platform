# Enterprise AI Platform

An educational backend for English and Russian documents, classification, embeddings, and a future RAG system. See [ROADMAP.md](ROADMAP.md) for the plan. This is a local learning project without authentication; do not expose it publicly.

## Windows setup

Use Python 3.12, Git, Docker Desktop with Linux containers, VS Code, and PowerShell. Run commands from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
.\.venv\Scripts\python.exe -m pip install -r requirements-deep.txt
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
