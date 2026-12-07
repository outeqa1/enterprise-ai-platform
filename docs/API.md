# API reference

Run commands from the repository root unless stated otherwise. See the [project README](../README.md) for an overview.

## API and tests

```powershell
.\.venv\Scripts\python.exe -m app.server
```

Open http://127.0.0.1:8000/docs for Swagger UI. `/health` checks the application only. `/documents` provides CRUD; `/classification` uses the classical model; `/nlp/embeddings`, `/nlp/similarity`, and `/nlp/classify` use locally downloaded or trained models. Missing models return 503. Stop the server with Ctrl+C.

```powershell
$env:TEST_DATABASE_URL = (Get-Content .env | Where-Object { $_ -like 'DATABASE_URL=*' }) -replace '^DATABASE_URL=', ''
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
docker compose stop
```

The tests use rollback transactions against PostgreSQL; use a separate test database when data is valuable. Without `TEST_DATABASE_URL`, database integration tests are skipped. The local-model test is skipped when weights are absent. Stopping Compose preserves its data volume. Run `.\.venv\Scripts\python.exe -m jupyter lab` and open the educational notebooks in `notebooks/` with that directory as the working directory.
