# Project guide for AI agents

## Purpose

`caen-api` is a read-only FastAPI service for Romanian reference datasets and company information.
It serves CAEN Rev. 3 classifications, SIRUTA administrative localities, postal codes, locality
centroids, BNR exchange rates, legal holidays, company records, company financials and legal
representatives. The public route catalogue and parameter detail are in [README.md](../README.md);
examples are in [EXAMPLES.md](../EXAMPLES.md).

## Start here

1. Read [AGENTS.md](../AGENTS.md) for coordination and scope constraints, and [CLAUDE.md](../CLAUDE.md)
   when working with Claude Code.
2. Read [ARCHITECTURE.md](ARCHITECTURE.md) for module and request flow.
3. Read [DATABASE.md](DATABASE.md) before changing any database access or data model.
4. Read [DATA_PIPELINE.md](DATA_PIPELINE.md) before touching data loading or refresh operations.
5. Read [API.md](API.md), [CONVENTIONS.md](CONVENTIONS.md), and [DECISIONS.md](DECISIONS.md) as relevant.

## Stack and runtime

- Python, FastAPI, Pydantic, slowapi; synchronous SQLite access and SQLAlchemy ORM for PostgreSQL.
- API SQLite access uses `SQLITE_DB` (default `caen.db`). Company endpoints use `DATABASE_URL`;
  `LOCALITIES_DATABASE_URL` is used by the locality database loader, not by normal API reads.
- Optional `.env` loading occurs in `main.py` before `auth.py` reads environment settings.
- Local environment convention is `.venv/`; install from `requirements.txt` and run
  `uvicorn main:app --reload`. Company routes need a reachable PostgreSQL database.
- `Dockerfile` builds the API image. Despite the historical wording in coordination docs,
  `docker-compose.yml` currently declares the API service only; PostgreSQL is external.
- Verify database path wiring before container initialization: Compose sets `DB_PATH`, but app
  code reads `SQLITE_DB`; `init_db.py`'s pipeline defaults to repository `caen.db` rather than
  consulting `SQLITE_DB` when no path is passed.

## Components

| Area | Entry points |
|---|---|
| App, middleware, startup | `main.py`, `auth.py` |
| Route-to-database dispatch | `api_dependencies.py` |
| Reference-data routes | `routers/caen.py`, `ierarhie.py`, `siruta.py`, `localitati.py`, `coduripostale.py`, `schimb.py`, `zilelibere.py` |
| Company and representative routes | `routers/companies.py`, `routers/representatives.py` |
| PostgreSQL engine/schema/models | `routers/company_database.py`, `company_models.py`, `company_schemas.py` |
| Shared helpers/services | `helpers/text_normalization.py`, `routers/company_utils.py`, `services/geocoding.py` |
| SQLite setup and import orchestration | `init_db.py`, `scripts/` |
| Tests | `tests/`, using pytest and fixtures in `tests/conftest.py` |

## Constraints for changes

- The service exposes GET-only public API routes. Keep it read-only unless explicitly directed.
- Keep SQLite reference data and PostgreSQL company data distinct; see [DECISIONS.md](DECISIONS.md).
- Do not modify CAEN source files/datasets, `CAEN.sql`, `LICENSE`, dependency pins, deployment
  configuration, or shared agent instructions outside the user-authorized task scope.
- Avoid reformatting, renaming, or restructuring unrelated files. Do not stage, commit, push, or
  perform destructive Git operations without explicit instruction.
- Never infer live database state from model definitions. [DATABASE.md](DATABASE.md) marks what is
  established by source and what needs runtime access.

## Deployment and configuration

The app uses `root_path="/api"`; direct local Uvicorn requests omit `/api`, while a reverse proxy
may mount it there. Runtime environment examples are in `.env.example`. The checked-in `Dockerfile`
and `docker-compose.yml` are the source of truth for container behavior; deployment details can
differ from older README or agent text. Do not expose secrets from `.env` or key files in docs.
