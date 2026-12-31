# Database architecture and runtime schemas

## Runtime evidence

The machine-readable catalogs in [`schemas/sqlite.json`](schemas/sqlite.json) and
[`schemas/postgresql.json`](schemas/postgresql.json) were generated on 2026-12-31 by
[`../scripts/export_database_schemas.py`](../scripts/export_database_schemas.py). The exporter
used SQLite read-only mode and PostgreSQL catalog queries in a read-only transaction. It queried
no application rows and includes no credentials or connection strings.

- SQLite: configured `caen.db`; 24 runtime tables/views (including R-Tree support tables).
- PostgreSQL: configured database `companies`; schemas `public` and `tema2026`; 29 runtime
  tables/views visible to the configured role.
- PostgreSQL version and all inspected columns, defaults, constraints, indexes, triggers,
  sequences, views and extensions are in the JSON catalog. SQLite includes declared SQL,
  `table_xinfo`, foreign keys, unique indexes, checks, triggers and index terms.
- These are snapshots of the runtime databases visible at generation time, not a promise that a
  different deployment has the same schema. Regenerate after schema changes.

The repository also contains `caen_spatial.db`, a derived SpatiaLite output produced by
`scripts/convert_to_spatialite.py`. It is not the API-configured SQLite database. Full introspection
of its SpatiaLite virtual tables requires the matching extension modules; the standard read-only
exporter fails clearly if this file is explicitly passed and does not replace existing JSON on
failure. Its full schema is therefore not claimed by `sqlite.json`.

## Purpose and access

| Database | Purpose | Connection/access |
|---|---|---|
| SQLite | CAEN, SIRUTA, postal codes, locality centroids, BNR rates, holidays, API keys and request observability. | API handlers receive request-scoped `sqlite3.Connection` values from `api_dependencies.py`; `SQLITE_DB` selects the file (default `caen.db`). `auth.py:get_db()` is a separate context manager used by auth/logging operations. |
| PostgreSQL | Company records, authorized CAEN codes, imported financial/fiscal data, representatives, and deployment-local datasets. | `DATABASE_URL`; SQLAlchemy engine and session factory in `routers/company_database.py`. `api_dependencies.py` routes `/companii` and `/representatives` to request-scoped sessions. |

`LOCALITIES_DATABASE_URL` is used by `scripts/init_localitati_geo_db.py` to read source PostGIS
localities; it is not the API's normal read connection. `main.py` attempts `init_postgres()` at
startup. That routine calls `Base.metadata.create_all`, enables `pg_trgm`, and adds compatibility
columns/indexes on `companies`; it is runtime schema setup, not a versioned migration framework.

## Main runtime tables and relationships

The JSON is the authoritative detailed table/column reference for the inspected databases. Main
application areas are:

| Area | SQLite tables | PostgreSQL tables |
|---|---|---|
| CAEN | `sectiuni`, `diviziuni`, `grupe`, `clase`, `caen_v2`, `caen_corespondenta` | `company_caen_codes` |
| Localities and postal codes | `judete`, `localitati`, `regiuni`, `localitati_componente`, `localitati_geo`, `localitati_geo_rtree`, `coduri_postale` | `localities` plus other deployment-specific locality/population tables |
| Financial and companies | — | `companies`, `company_financials`, `company_financial_stats`, `company_fiscal_info` |
| Representatives | — | `company_representatives` |
| Exchange rates and holidays | `cursuri_valutare`, `zile_libere` | — |
| Keys, observability and auxiliary data | `api_keys`, `api_ip_request_counts`, `api_route_request_counts`, `api_recent_requests`, plus runtime-only legacy tables | other tables/views in `public` and `tema2026`, listed in JSON |

```mermaid
erDiagram
  sectiuni ||--o{ diviziuni : contains
  diviziuni ||--o{ grupe : contains
  grupe ||--o{ clase : contains
  caen_v2 ||--o{ caen_corespondenta : maps
  clase ||--o{ caen_corespondenta : maps
  judete ||--o{ localitati : contains
  localitati ||--o{ localitati_componente : contains
  judete ||--o{ localitati_componente : contains
```

The CAEN and SIRUTA foreign keys above are declared in the inspected SQLite schema. Some joins,
such as postal-code or geo-to-SIRUTA matches, are logical field matches rather than foreign keys.
SQLite foreign-key declarations are connection-enforced: the inspection connection reported
`foreign_keys=OFF`; do not assume every API connection enables enforcement.

```mermaid
erDiagram
  companies ||--o{ company_caen_codes : has
  companies ||--o{ company_financials : reports
  companies ||--o| company_fiscal_info : fiscal_profile
  companies ||--o{ company_representatives : represented_by
```

Those PostgreSQL FKs are present at runtime and cascade on company deletion. `company_financial_stats`
is an aggregate snapshot with no FK to financial rows. Its lookup index is not a unique constraint.

## Indexes and query considerations

The full index definitions, methods, uniqueness, validity and SQLite partial-index details are in
the JSON files. Important paths include SQLite locality/name, postal, date and CAEN indexes;
PostgreSQL company CUI, county/locality, geocode-state and trigram name search; financial company
and year indexes; and representative trigram-name and lower(role) indexes. Large financial
aggregations can be slow; `company_financial_stats` is the precomputed path for national,
county-only and CAEN-only scopes. See [`DATA_PIPELINE.md`](DATA_PIPELINE.md) and
[`DECISIONS.md`](DECISIONS.md).

## Runtime schema versus source declarations

### PostgreSQL

- All six SQLAlchemy model tables exist in runtime `public`: `companies`, `company_caen_codes`,
  `company_financials`, `company_financial_stats`, `company_fiscal_info`, and
  `company_representatives`.
- Runtime `company_representatives` has a `normalized_name` column and its B-tree index; the
  current `CompanyRepresentative` model does not declare either. This is a verified model/runtime
  mismatch. Search implementation and importer behavior should be checked before changing it.
- Runtime `companies` has `idx_companies_county_locality` and partial
  `idx_companies_geocode_pending`; the model/initializer also declare different or additional
  indexes. In particular, the model declares B-tree `ix_companies_normalized_name`, while runtime
  has GIN `ix_companies_normalized_name_trgm` and no index with the B-tree model name.
- `company_fiscal_info` has the model's unique `company_id` constraint and a separate unique
  `ix_company_fiscal_info_company_id` index, so the runtime has redundant uniqueness enforcement.
- Runtime also contains public backup tables `companies_bk` and `companies_bk2709`, locality and
  population/statistics/export tables, and spatial catalog views/tables. The separate `tema2026`
  schema contains project-local analytical tables. They have no corresponding models in
  `company_models.py`; their ownership/lifecycle is not established by this API source.
- Runtime catalog details are visible in JSON. No automatic correction is made here; do not infer
  whether an extra table/index is safe to remove.

### SQLite

- Runtime `caen.db` contains `api_daily_stats` and `api_request_logs`, which are not created by
  current `auth.py`. Current source creates `api_ip_request_counts`, `api_route_request_counts`,
  and `api_recent_requests`; the latter three are present at runtime.
- `scripts/data_sources.py` defines `dataset_provenance`, but it is absent from the inspected
  `caen.db`. The source pipeline creates it when `run_pipeline()` runs; its absence means that
  initialization was not reflected in this file at inspection time (or a different DB file was
  used by that run).
- Runtime has `caen_v2` and `caen_corespondenta` although `init_db.py` does not invoke
  `init_caen_v2_db.py`; that loader is a separate operation.
- SQLite declarations are not SQLAlchemy models. Compare runtime catalog entries to the relevant
  `scripts/init_*` and `auth.py` definitions before modifying them.

### Relationships not enforced by the database

Treat the FKs in JSON as enforced only where the database reports them. Application-level joins
across SQLite and PostgreSQL are never cross-database FKs. `company_financial_stats` has logical
aggregate dimensions but no FK. Locality and postal matches are often based on codes/names without
declared constraints.

## Initialization and schema generation

- SQLite source loaders live under `scripts/init_*`; `init_db.py` runs
  `scripts.data_pipeline.run_pipeline()`. Some loaders drop/recreate tables. Do not run these as
  part of schema inspection. Runtime app SQLite path uses `SQLITE_DB`; the pipeline's default path
  and Compose's `DB_PATH` differ, so verify paths before any initialization.
- PostgreSQL models and startup DDL are in `routers/company_models.py` and
  `routers/company_database.py`. `scripts/update_company_representatives.py` is an additional
  additive schema/backfill operation; the representative importer creates search indexes.
- Regenerate both canonical JSON files with `python scripts/export_database_schemas.py` from a
  configured project environment. It uses `SQLITE_DB` and `DATABASE_URL` from process environment
  or `.env`, accepts repeated `--sqlite PATH` for explicit SQLite targets, uses SQLite read-only
  URI mode and a PostgreSQL read-only transaction, and writes nothing until both inspections
  succeed. It does not import rows or run DDL. It requires the already-declared `psycopg` package.
- `--sqlite caen.db --sqlite caen_spatial.db` fails if the SpatiaLite virtual-table modules
  needed for full introspection are unavailable. Existing output files are preserved on failure.

## Limitations

- PostgreSQL catalog visibility is limited to objects visible to the configured role. Only the
  `DATABASE_URL` database was inspected; the separate PostGIS source database configured through
  `LOCALITIES_DATABASE_URL` was not inspected.
- The runtime PostgreSQL snapshot includes application and deployment-local objects. JSON records
  their structure but does not establish which team/component owns every auxiliary table.
- `caen_spatial.db` is a detected secondary file, but its full virtual-table schema was not
  exported. The canonical `sqlite.json` describes the configured API SQLite file `caen.db`.
- Schema artifacts are point-in-time snapshots. Verify the target database again before structural
  changes; never infer production schema from these local files alone.
