# Test Data Manager (TDM)

Generate, manage, version, taint and clean test data for E2E tests, from a React UI, REST API or CLI.
Design and architecture: [docs/SOLUTION.md](docs/SOLUTION.md).

```
backend/    FastAPI API, Faker generator, SQLAlchemy models, pytest suite
frontend/   React (Vite) UI: Dashboard, Templates, Generate, Records, Maintenance
cli/tdm.py  zero-dependency CLI for any machine/pipeline
deploy/     Terraform (Azure) + extra Azure DevOps pipelines
azure-pipelines.yml   Test -> Build (ACR) -> Deploy (Container Apps)
Dockerfile, docker-compose.yml
```

## Run locally

**Docker (with Postgres):**
```bash
docker compose up --build        # UI: http://localhost:8000   API docs: http://localhost:8000/docs
```

**Without Docker (SQLite):**
```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
# in another terminal
cd frontend && npm install && npm run dev    # http://localhost:5173 (proxies /api to :8000)
```

**Tests:** `cd backend && pytest` (set `DATABASE_URL=postgresql+psycopg://...` to run against Postgres).

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./tdm.db` | SQLAlchemy URL, e.g. `postgresql+psycopg://user:pw@host:5432/tdm?sslmode=require` |
| `TDM_API_KEYS` | empty (no auth) | Comma-separated keys accepted in `X-API-Key` |

Clients may send `X-User` so history shows who changed what.

## CLI quick reference
```bash
export TDM_URL=https://<app>  TDM_API_KEY=<key>
python3 cli/tdm.py template-create -f customer.json
python3 cli/tdm.py generate customer -n 100 --release R5 --app-version 5.0.0 --env sit --feature payments --tag smoke
python3 cli/tdm.py generate customer --set tier=GOLD --set address.city=Leeds --preview
python3 cli/tdm.py import -f mydata.json --template product --release R5
python3 cli/tdm.py checkout customer -n 2 --by run-42 --release R5 --where tier=GOLD
python3 cli/tdm.py release 12 13 --consumed
python3 cli/tdm.py taint --release R4 --before 2026-12-01 --reason "R5 schema change"
python3 cli/tdm.py promote --release R4 --to-release R5 --to-app-version 5.0.0
python3 cli/tdm.py cleanup              # dry run;  add --apply to delete
python3 cli/tdm.py stats
```

## Deploy to Azure
See [docs/SOLUTION.md §5](docs/SOLUTION.md#5-deployment-azure-devops): `terraform apply` once, then the Azure DevOps pipeline deploys every merge to `main`.
