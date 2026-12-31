# Existing conventions and agent rules

## Authoritative instructions

Read [AGENTS.md](../AGENTS.md) first; it carries repository-wide multi-agent and non-conflict
rules. [CLAUDE.md](../CLAUDE.md) supplements those rules for Claude Code. This document summarizes
implementation patterns and does not replace either file.

## Code and API patterns

- Python modules use the repository's existing style and type hints in many newer modules. Do not
  reformat unrelated files or introduce a formatter-only diff.
- Keep endpoints in their router modules. Existing public routes use GET and should remain
  read-only unless the task explicitly changes that contract.
- Use FastAPI dependency injection for database access: `get_sqlite_connection` for SQLite routes,
  `get_company_session` for PostgreSQL routes. Do not open unmanaged connections in handlers.
- Keep response schemas in the corresponding router schema module where that separation exists;
  use explicit `response_model` declarations where established.
- SQLAlchemy company tables/models live in `routers/company_models.py`; shared parsing and address
  helpers are in `routers/company_utils.py`.
- Rate-limit each new endpoint with `@limiter.limit(_dynamic_limit)` (or match the route's
  established equivalent), not a hard-coded rate string.
- Single-resource misses should be 404. Search/filter/aggregate no-match results should normally
  be a successful empty/zero response; confirm the route's existing contract.
- Normalize text with shared helpers when the target router already uses them. Do not assume every
  data source has identical normalization semantics.

## Databases and scripts

- Keep SQLite reference-data access separate from PostgreSQL company access.
- Do not add a write endpoint to this read-only API. Data changes belong in intentional scripts.
- Do not add/remove/pin dependencies without explicit instruction. Do not alter deployment
  configuration as collateral work.
- Treat import scripts as potentially destructive: inspect truncate/drop/upsert behavior and
  required inputs before execution. Preserve seed data and never regenerate source datasets as a
  side effect of unrelated work.
- `init_postgres()` performs runtime schema initialization/compatibility DDL; it is not a
  migration framework. Coordinate schema changes with model, importer and API consumers.

## Errors, logging and tests

- Use the project's FastAPI `HTTPException` conventions and preserve response semantics.
- Do not add logging, metrics or middleware unless requested. Current request logging is
  best-effort by design.
- Tests are under `tests/` and use pytest fixtures in `tests/conftest.py`; tests often build
  temporary SQLite schemas and use dependency overrides. Add or run checks appropriate to a code
  change, but report exactly what ran. Do not claim a script was tested when it was only inspected.

## Documentation and coordination

- Before substantial work read `.ai/PROJECT.md` and the relevant `.ai/` references.
- Make a brief plan before substantial modifications, including the affected files.
- Update the relevant docs when architecture or behavior changes; finish with a modification and
  test/check summary.
- Preserve the multi-agent coordination rules in `AGENTS.md`; never stage, commit or push without
  explicit instruction.
