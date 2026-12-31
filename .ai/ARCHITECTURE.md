# Architecture

## Runtime shape

`main.py` loads environment values, creates the FastAPI app, installs rate limiting, CORS,
security-header and request-logging middleware, registers startup work, then includes the routers.
Startup creates SQLite observability tables and attempts PostgreSQL schema initialization; a
PostgreSQL connection failure is printed as a warning and does not prevent app startup.

```mermaid
flowchart TD
  Client --> Main[main.py / FastAPI]
  Main --> Auth[auth.py: API key, rate limit, cache, request logging]
  Main --> Routers[GET routers]
  Routers --> Dispatch[api_dependencies.py]
  Dispatch --> SQLite[(SQLite: reference datasets)]
  Dispatch --> PGSession[company_database.py: SQLAlchemy session]
  PGSession --> PG[(PostgreSQL: company datasets)]
  Routers --> Geo[services/geocoding.py]
  Geo --> ArcGIS[ArcGIS geocoding service]
  Companies[routers/companies.py] --> ANAF[ANAF balance sheet / taxpayer web services]
  Scripts[scripts/] --> SQLite
  Scripts --> PG
```

The diagram shows principal dependencies, not every route-level call. `routers/coduripostale.py`
also uses the geocoding provider when local address matching finds no candidate. PostgreSQL company
search and representative search depend on `pg_trgm` indexes initialized by application startup
or import scripts.

## Database selection and access

`api_dependencies.py` parses the request path into one of `SQLITE_SECTIONS` or `POSTGRES_SECTIONS`.
SQLite sections receive a request-scoped `sqlite3.Connection` with `sqlite3.Row`; company and
representative sections receive a request-scoped SQLAlchemy `Session`. Route handlers generally
declare `Depends(get_sqlite_connection)` or `Depends(get_company_session)`. An unknown section
raises HTTP 500. `auth.py:get_db()` is a separate context manager used by startup/request logging
and some older setup code; do not assume all SQLite route access flows through it.

There is a path configuration inconsistency to account for during deployment work: API access
uses `SQLITE_DB`, Compose sets `DB_PATH`, and `scripts.data_pipeline.run_pipeline()` defaults to
the repository `caen.db` path rather than reading `SQLITE_DB` when called without an argument.
This documentation reports source behavior without choosing a replacement configuration.

## Component responsibilities

- `main.py`: app metadata, root path, middleware, startup hook and route registration.
- `auth.py`: API key validation, dynamic rate-limit policy, SQLite request counters/recent-request
  observability, and cache response helper. `ensure_observability_tables()` creates operational
  tables on startup; these are not domain datasets.
- `api_dependencies.py`: URL-section dispatch and request-scoped database dependencies.
- `routers/`: HTTP validation, SQL queries, business rules and Pydantic response models. Company
  concerns are split into route logic, SQLAlchemy models, response schemas and utilities.
- `services/geocoding.py`: provider protocol and ArcGIS implementation; shared by address
  resolution and company coordinate lookup/import.
- `helpers/text_normalization.py`: diacritic and whitespace normalization shared by searches.
- `scripts/`: one-off or repeatable dataset acquisition, transformation, import, refresh and
  maintenance operations. These are not part of ordinary request handling.

## Principal flows

1. A request enters global `Security(get_api_key)`. Missing keys are allowed at a lower dynamic
   rate; a valid key gets the higher tier; invalid keys are rejected. slowapi enforces the route
   limit using the remote address/key policy.
2. A route receives its database dependency. SQLite and PostgreSQL are not joined in a single
   transaction; routes may combine data only through explicit separate lookups.
3. A stored company coordinate is returned when available; otherwise the coordinate route can
   call ArcGIS live. Bulk geocoding stores its results separately.
4. `/companii/{cui}/bilant` makes live ANAF calls. `/companii/{cui}/financiar` reads imported
   PostgreSQL financial rows. They are intentionally separate.
5. `scripts/data_pipeline.py` is SQLite-oriented metadata orchestration. It records provenance
   per step and re-raises a failed step; its company step is an ONRC identity import into
   PostgreSQL despite the manifest's broad pipeline label. It is not a complete company pipeline.

## External integrations

- ANAF: live company balance sheets and live principal CAEN lookup (see routers and scripts).
- ArcGIS: live address geocoding and batch company geocoding; no API key is required by the
  implementation. Optional proxy rotation exists in `scripts/proxies.py`.
- ONRC and MFP: downloaded or locally supplied bulk CSV datasets, not normally fetched per API
  request. `scripts/get_onrc_datasets.py` discovers/downloads source exports.
- BNR: annual XML exchange-rate feeds consumed by `scripts/init_exchange_db.py`.
- External locality source: `scripts/init_localitati_geo_db.py` reads a separate PostGIS source.

## Observability and caching

`RequestLoggingMiddleware` logs requests to SQLite in a worker thread and suppresses logging
failures so observability cannot take the API down. `auth.cached_json()` sets HTTP cache headers;
individual routes choose whether to use it. There is no general application-level response cache
or background job system established by the inspected code.
