# Data pipeline

## Scope and evidence

Operations below were mapped by inspecting source and CLI arguments, not by running them. Inputs
are the conventional paths/defaults in code or `DATABASE_SETUP.md`; actual local files can differ.
Unless called out as dry-run capable, assume no preview mode is established. Review each script's
help and code before executing it: several initializers replace tables and several importers have
explicit `--truncate` options.

## SQLite reference data

`init_db.py` calls `scripts.data_pipeline.run_pipeline()`. Its manifest order is CAEN Rev.3,
SIRUTA (base and extended), BNR, holidays, postal codes, locality centroids, then company identity
import. Postal loading needs SIRUTA lookup data; locality centroid loading needs
`LOCALITIES_DATABASE_URL`; company import needs its configured ONRC source and PostgreSQL. The
pipeline records provenance in the default SQLite DB and aborts on a failing step. It does not
initialize CAEN Rev.2 correspondences. This means `init_db.py` is not a standalone SQLite-only
bootstrap and can fail in environments lacking optional external inputs. Also, the pipeline
defaults to the repository `caen.db` path; API connections use `SQLITE_DB`, while Compose sets
`DB_PATH`. Verify these paths align before running a containerized initialization.

| Operation | Inputs → outputs | Behavior / flags / dependencies |
|---|---|---|
| `scripts/init_caen_db.py` | bundled CAEN Rev.3 source → SQLite hierarchy tables | Drops/recreates CAEN tables; no dry-run. Called by `init_db.py`. |
| `scripts/init_caen_v2_db.py` | Rev.2 and correspondence input files → `caen_v2`, `caen_corespondenta` | Drops/recreates both tables; separate optional operation, not called by `init_db.py`. |
| `scripts/init_siruta_db.py` | SIRUTA CSV/DBF inputs → `judete`, `localitati`, then `regiuni`, `localitati_componente` | Rebuilds tables; run core then extended loader. Called by `init_db.py`. |
| `scripts/init_exchange_db.py` | BNR yearly XML, cached/downloaded as coded → `cursuri_valutare` | Creates table/indexes and imports available yearly files; network may be used. Called by `init_db.py`. |
| `scripts/update_exchange_db.py` | current BNR feed → exchange-rate rows | Refresh path; inspect script for exact conflict behavior; no dry-run established. |
| `scripts/init_zile_libere_db.py` | holiday CSV → `zile_libere` | Loads source rows; called by `init_db.py`. |
| `scripts/init_coduri_postale_db.py` | Poșta Română CSV inputs and SIRUTA lookup → `coduri_postale` | Drops/recreates table and indexes; called after SIRUTA by `init_db.py`. |
| `scripts/init_localitati_geo_db.py` | `public.localities` via `LOCALITIES_DATABASE_URL` → SQLite `localitati_geo` | Drops/recreates geo table and spatial index structures; separate optional loader. |
| `scripts/match_localitati_geo_siruta.py` | local geo and SIRUTA tables → SIRUTA match values in geo data | SQLite update/matching operation; requires both datasets populated; no dry-run established. |
| `scripts/convert_xls_to_csv.py` | XLS/XLSX in selected directory → CSV files | File conversion only; flags control source/output, recursion and overwrite behavior. |
| `scripts/convert_to_spatialite.py` | source SQLite → destination SpatiaLite | Copies tables/indexes and adds geometry; defaults `caen.db` → `caen_spatial.db`; not API database initialization. |
| `scripts/data_pipeline.py` | loader operations → SQLite datasets plus `dataset_provenance` | Sequential manifest orchestrator, records successes/failure and re-raises; optional DB path/version in API function; no demonstrated dry-run. Company manifest step imports identity data to PostgreSQL. |
| `scripts/data_sources.py` | run metadata → `dataset_provenance` | Creates metadata table/indexes and appends run records; not dataset content. |

## Company and representative pipeline (PostgreSQL)

The usual dependency chain is identity first, then enrichments keyed by company CUI or registration
number. Snapshot acquisition and Excel conversion are inputs, not mandatory imports. “Optional”
means the API can run without the enrichment, not that every use case has equivalent data.

```mermaid
flowchart TD
  Get[get_onrc_datasets.py: ONRC / MFP downloads] --> Identity[import_companies.py or import_all_companies.py]
  Identity --> CAEN[import_company_caen.py]
  Identity --> Financial[import_company_financials.py]
  Financial --> Stats[refresh_company_financial_stats.py]
  Identity --> Fiscal[import_company_fiscal_info.py]
  Identity --> Reps[import_company_representatives.py]
  Reps --> Backfill[update_company_representatives.py when older rows lack identifier]
  Identity --> Status[update_company_stare.py]
  Status --> Closure[derive_company_closure_window.py]
  CAEN --> Principal[update_company_caen_principal.py via ANAF]
  Identity --> Geocode[geocode_companies.py via ArcGIS]
  Identity --> Refresh[update_companies.py for identity snapshot refresh]
```

Choose one initial identity path: `import_companies.py --truncate` for one explicit snapshot, or
`import_all_companies.py` for recursive historical/modern snapshot reconciliation. Do not treat
the manifest in `data_pipeline.py` as a replacement for the complete company workflow.

| Script | Source → table(s) | Mutation and notable options |
|---|---|---|
| `scripts/get_onrc_datasets.py` | data.gov.ro ONRC/MFP endpoints → downloaded CSV files under `temp/` | Network download; creates/overwrites downloaded files; no database writes or dry-run. |
| `scripts/import_companies.py` | one `od_firme.csv` → `companies` | Inserts new identity rows; existing CUIs are skipped. `--file`, `--batch-size`, `--truncate`, observed-date option. Truncate clears destination before import. |
| `scripts/import_all_companies.py` | recursively discovered modern and historical ONRC identity snapshots → `companies` | Chronological reconciliation/upsert, enriches populated records while preferring newer non-empty observations; `--root`, `--batch-size`, `--scan-only`, `--keep-geocoding`. Scan-only avoids DB connection/writes. |
| `scripts/update_companies.py` | one ONRC identity snapshot → existing `companies` | Updates changed existing rows; no inserts; `--file`, `--batch-size`, `--dry-run`, related options. |
| `scripts/import_company_caen.py` | `od_caen_autorizat.csv` → `company_caen_codes` | Upsert by company/code; optional `--truncate`; `--batch-size`. Does not reliably identify principal code; initial principal flag is false. |
| `scripts/import_company_financials.py` | MFP year folders and corresponding legend CSVs → `company_financials` | Upserts company/year; `--years`, `--root`, `--dry-run` (discovery only), `--truncate-year`, `--batch-size`. Depends on companies. |
| `scripts/refresh_company_financial_stats.py` | `company_financials` + company county/CAEN → `company_financial_stats` | Rebuilds precomputed aggregates; run after financial imports and identity changes affecting groups; batch-size option; no dry-run documented. |
| `scripts/import_company_fiscal_info.py` | MFP taxpayer `_a.csv` (legal entities) → `company_fiscal_info` | Upsert matched existing company; optional `--truncate`, batch-size; depends on identity import. |
| `scripts/import_company_representatives.py` | ONRC `od_reprezentanti_legali.csv` → `company_representatives` | Upsert by company/name/role, then creates search indexes; optional truncate and batch size; depends on identity import. |
| `scripts/update_company_representatives.py` | existing representative rows → schema/backfill | Adds nullable inferred `person_identifier` column/index if absent and updates existing rows in batches; no dry-run. |
| `scripts/update_company_stare.py` | current and optionally dated `od_stare_firma.csv` snapshots → company active status and snapshot observations | Updates existing companies; `--file`, `--history-root`, `--skip-history`, `--observed-at`, `--batch-size`, `--dry-run`. By default it also processes historical closure observations; use `--skip-history` to omit that work. No external calls. |
| `scripts/derive_company_closure_window.py` | dated ONRC historical identity/status snapshots → closure-window columns on already inactive companies | Updates only inactive existing rows; `--root`, `--since`, `--until`, `--batch-size`, `--dry-run`; also callable from `update_company_stare.py`. Dates bracket snapshots, not exact legal closure dates. |
| `scripts/update_company_caen_principal.py` | existing company CUIs → ANAF response → `company_caen_codes.is_principal` and company verification status | Updates only existing CAEN rows/status; batch size, limit, sleep, retry-failed, dry-run, proxy controls and query date. Run after CAEN import; a missing matching CAEN is status `cod_lipsa`, not inserted. |
| `scripts/geocode_companies.py` | company addresses → company coordinates/status | ArcGIS calls and PostgreSQL updates; batch-size, limit, workers, sleep, retry-failed, no-proxy and dry-run options. Resumable by status. |
| `scripts/proxies.py`, `scripts/proxies_sample.py`, `scripts/testproxies.py` | proxy sources/configuration → proxy selection or diagnostics | Support utilities for outbound calls; not domain data importers. Inspect before using because proxy source/runtime availability may change. |

`scripts/import_company_financials.py` has no table-wide truncate flag; `--truncate-year` affects
only a selected year. Financial stats may become stale after financial imports or company
reconciliation. Bulk ONRC CAEN data does not mark a principal code; the live ANAF update is a
separate enrichment. Status uses source status codes, while closure windows are estimates from
snapshot dates. See [DECISIONS.md](DECISIONS.md).
