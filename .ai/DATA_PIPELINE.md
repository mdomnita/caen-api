# Data acquisition, transformation, import, and refresh inventory

## 1. Overview

This document records behavior visible in repository source as inspected on 2026-12-31. No data pipeline was executed for this inventory. â€œSource-inspectedâ€ means control flow, SQL, file paths, and options were read; it does not prove a successful run or the state of a remote provider. Unknown values are called out instead of inferred.

The project has two distinct data domains: SQLite reference/API data and PostgreSQL company data. Some scripts download or convert source files; most import scripts expect those files to already exist. `init_db.py` invokes the ordered manifest in `scripts/data_pipeline.py`, but that manifest is not the full company enrichment workflow and is not a transactional whole-project deployment procedure.

## 2. Data sources

| Source/provider | What source code documents | Acquisition / caveat |
|---|---|---|
| Eurostat CAEN Rev. 3 classification | URL in `PIPELINE_STEPS`: `https://ec.europa.eu/eurostat/ramon/documents/codelists/codelist_caen_en.pdf`; loader actually reads a local semicolon CSV. | Provenance URL is a reference, not a downloader. Exact CSV production/download process is not in this repository. |
| INSSE SIRUTA | `https://insse.ro/cms/`; local SIRUTA CSV and DBF inputs. | No acquisition script for these exact inputs was found. |
| Banca NaÈ›ionalÄƒ a RomÃ¢niei | `https://curs.bnr.ro/files/xml/years/nbrfxrates{year}.xml`. | `init_exchange_db.py` downloads XML, parses to in-memory rows, writes intermediate CSV, imports to SQLite. |
| Romanian legal holiday references | `https://legislatie.just.ro` is listed in the manifest; local CSV is consumed. | No acquisition/update script for the CSV was found. Exact current owner/provider and cadence are unknown. |
| PoÈ™ta RomÃ¢nÄƒ / data.gov.ro | `https://data.gov.ro/dataset/coduri-postale-romania`; local XLS-derived CSV resources. | `get_onrc_datasets.py` searches selected organization pages for files, but no evidence confirms it downloads the exact postal dataset expected by the importer. |
| ONRC and MFP / data.gov.ro | Organizations `onrc`, `mfp`; company and supplementary exports. | Generic crawler downloads CSV/XLS/XLSX/TXT/ZIP resources. Individual importer expects specific files/layouts. Provider publication cadence is not declared by code. |
| ANAF | `https://webservicesp.anaf.ro/api/PlatitorTvaRest/v9/tva`. | Principal CAEN updater calls API dynamically; no downloaded dataset. |
| ArcGIS geocoding service | Service URL is defined in `scripts/geocode_companies.py`. | Company address geocoding is a live external request; source/service availability and policy can change. |
| PostGIS locality source | `LOCALITIES_DATABASE_URL`, query of `public.localities`; manifest references `https://geoportal.ancpi.ro/`. | `init_localitati_geo_db.py` reads this separate database. Its actual URL/schema/version and acquisition pipeline were not inspected in Prompt 03. |

## 3. Dataset inventory

â€œTarget schemaâ€ references the catalogs generated in Prompt 03: [`schemas/sqlite.json`](schemas/sqlite.json), [`schemas/postgresql.json`](schemas/postgresql.json), and [`DATABASE.md`](DATABASE.md). The catalogs are point-in-time runtime snapshots; they do not prove that every listed importer has run against the same target.

| Dataset | Purpose / source format | Acquisition and lifecycle | Target database / tables | Evidence and unknowns |
|---|---|---|---|---|
| CAEN Rev. 3 | Activity classification; local `caen_rev3_coduri_clase.csv` (semicolon-delimited). | Static/bundled input; transformed into hierarchy rows by `init_caen_db.py`; no downloader verified. | SQLite: `sectiuni`, `diviziuni`, `grupe`, `clase` (cataloged). | Loader source confirms drops/recreates four tables. Update cadence/source-file provenance not verified. |
| CAEN Rev. 2 and correspondence | Prior classification plus mapping CSVs `caen_v2_clase.csv`, `caen_corespondenta_v2_v3.csv`. | Local files; transformed/imported by `init_caen_v2_db.py`; separate optional operation, not in manifest. | SQLite: `caen_v2`, `caen_corespondenta` (cataloged). | Full table replacement confirmed. Source provider and refresh cadence unknown. |
| SIRUTA base | Romanian counties and administrative localities; `siruta_cu_diacritice.csv`. | Local source; importer maps rows and recreates base tables. | SQLite: `judete`, `localitati` (cataloged). | Exact acquisition URL/workflow and cadence unknown. |
| SIRUTA extended | Regions, county codes/abbreviations and component localities; `SIRUTA.csv`, `JUDET.DBF`. | Local inputs; `init_siruta_extins()` follows base SIRUTA and recreates extended tables, then alters/updates county records. | SQLite: `regiuni`, `localitati_componente`, plus updates to `judete` (cataloged). | Input provenance/cadence not verified. Depends on base `judete`/`localitati`. |
| Locality names and coordinates | UAT names, codes and centroid coordinates from PostGIS `public.localities`. | Obtained by DB query, normalized, copied to SQLite; separate PostGIS source, not a file download in this script. | Source PostgreSQL: `public.localities` (not inspected); SQLite: `localitati_geo`, `localitati_geo_rtree` (cataloged). | Full refresh confirmed: destination tables dropped/recreated. `LOCALITIES_DATABASE_URL` target identity and source lineage unknown. |
| Locality-to-SIRUTA matches | Joins names/county text from the two SQLite locality datasets. | Derived locally by matching script. | SQLite: updates `localitati_geo.cod_siruta`. | Depends on both `localitati_geo` and SIRUTA already loaded; match quality validation/rollback unknown. |
| Postal codes | Romanian postal-code/address data; three CSVs converted from PoÈ™ta RomÃ¢nÄƒ XLS resources. | External source files are downloaded generically or supplied; import parses and transforms addresses/ranges. | SQLite: `coduri_postale` (cataloged); reads `judete`. | Loader drops/recreates destination. Acquisition of exact files and refresh cadence unknown. Requires SIRUTA counties. |
| Exchange rates | BNR XML annual rates, years 2005â€“2026 in source constant. | `init_exchange_db.py` fetches/cache-checks XML, parses it, writes intermediate CSV, then replaces matching `(date,currency)` rows. `update_exchange_db.py` fetches newer/current-year data based on max stored date. | SQLite: `cursuri_valutare` (cataloged). | Periodic/dynamic source; current-year download is forced by initializer. Per-year exceptions are caught and skipped. No overall all-years success guarantee. |
| Public holidays | Local `zile_libere_legale_romania_2026.csv`. | CSV import with `INSERT OR REPLACE`; no acquisition script found. | SQLite: `zile_libere` (cataloged). | File reflects a specific named year; exact update cadence/source curation unknown. |
| Company identity/status | ONRC exports such as `od_firme.csv` and historical snapshots. | Downloaded via generic crawler or provided locally; identity import/reconciliation and status update are separate actions. | PostgreSQL: `companies` (cataloged). | Multiple modes: insert-only, full historical reconciliation, update-only, and status updates. No single cadence is configured. |
| Company authorized CAEN | ONRC `od_caen_autorizat.csv`. | File import/upsert; principal status is not reliably supplied by this feed. | PostgreSQL: `company_caen_codes` (cataloged). | Optional `--truncate`; principal CAEN is a separate ANAF process. |
| Principal CAEN / ANAF verification | ANAF VAT-payer API response, dynamically queried. | API calls update existing company CAEN rows and company verification status; a missing matching CAEN is marked, not inserted. | PostgreSQL: `company_caen_codes`, `companies` (cataloged). | External API; retry, delay, proxy and dry-run flags exist. Rate limits/service behavior are not verified. |
| Financial statements | MFP year/form files with legend CSVs. | Local file discovery, parse/transform and PostgreSQL upsert by company/year; optional destructive year replacement. | PostgreSQL: `company_financials` (cataloged). | `--dry-run` reports discovered mappings only. Full data validation and source cadence unknown. |
| Financial statistics | Derived aggregates from company financial rows joined to company county/CAEN. | Full recomputation in one streamed source pass, followed by delete and insert of aggregate rows. | PostgreSQL: `company_financial_stats` (cataloged). | Source doc says run after identity or financial changes; no dry-run or rollback workflow documented. Staleness risk confirmed by code comments. |
| Fiscal information | MFP taxpayer registry `_a.csv`. | Local file import/upsert for matched companies; optional full destination clear. | PostgreSQL: `company_fiscal_info` (cataloged). | Depends on identity rows. Exact source acquisition/update cadence unknown. |
| Company representatives | ONRC `od_reprezentanti_legali.csv`. | Local file upsert; importer also ensures search extension/indexes. Separate script adds/backfills inferred identifiers. | PostgreSQL: `company_representatives` (cataloged). | Import depends on companies. Runtime/model differences documented in `DATABASE.md`; do not reconcile as part of this inventory. |
| Geocoding | Company address fields sent to ArcGIS. | Dynamic API requests, then batch updates of coordinates/status; resumable based on status. | PostgreSQL: `companies` (cataloged). | External service, retries/proxy/sleep options. Accuracy and rate limits not verified. |
| Dataset provenance | Metadata derived from manifest and run outcomes, not a source dataset. | `data_pipeline.py` appends one outcome record per completed/failed step. | SQLite: `dataset_provenance` expected by source; absent from Prompt 03 runtime `sqlite.json`. | Runtime/source mismatch is documented in `DATABASE.md`; pipeline execution was not performed. |
| SpatiaLite derivative | Spatial copy of SQLite tables with geometry/indexes. | `convert_to_spatialite.py` copies database content, adds geometry and spatial index. | `caen_spatial.db` (not fully cataloged in Prompt 03). | Derived output, not APIâ€™s configured SQLite target. Destination replacement behavior and source/destination collision require review in script before use. |

## 4. Script inventory

The inventory covers **29 script/module files**: 28 pipeline orchestration, acquisition, transformation, import, and refresh files (including root `init_db.py`) plus the schema-export utility. Behaviors below are source-inspected, not execution-verified. â€œUnknownâ€ means no corresponding flag or recovery mechanism was established in inspected implementation. PostgreSQL scripts use `DATABASE_URL` through `routers.company_database`; SQLite scripts use `SQLITE_DB` in most cases, with path inconsistencies called out below.

| Script | Inputs / services â†’ outputs and target | Operations, dependencies, arguments and safeguards |
|---|---|---|
| `init_db.py` | Calls orchestrator; then creates API observability tables. | Sequential; no CLI flags. No global transaction/rollback. Calls listed below; provenance recorded per step. Uses orchestratorâ€™s default path, then `auth.py` observability default; path alignment must be checked. |
| `data_pipeline.py` | Manifest sources â†’ SQLite reference tables, PostgreSQL `companies`, SQLite provenance. | Calls CAEN, base+extended SIRUTA, BNR, holidays, postal, geo, and company import in fixed order. Stops/re-raises on first failed step after recording failure. No dry-run. Default SQLite path is repository `caen.db`; company source defaults to `temp/onrc/od_firme.csv`; company step uses PostgreSQL session. |
| `data_sources.py` | Run metadata â†’ `dataset_provenance`. | `CREATE TABLE/INDEX IF NOT EXISTS`, append run records; read helpers query metadata. No CLI, no data-source acquisition. |
| `init_caen_db.py` | Local CAEN CSV â†’ SQLite CAEN hierarchy. | Drops/recreates four tables, inserts rows, creates/preserves `api_keys`; called by orchestrator. No dry-run/backup/CLI flags. `SQLITE_DB`. |
| `init_caen_v2_db.py` | Two local CAEN Rev.2/mapping CSVs â†’ SQLite CAEN v2 tables. | Drops/recreates both tables and inserts; not orchestrated. No dry-run/backup; `SQLITE_DB`; no CLI args. Requires Rev.3 `clase` for correspondence FK logically. |
| `init_siruta_db.py` | Local SIRUTA CSV + CSV/DBF extended files â†’ SQLite base/extended locality tables. | Base phase drops/recreates `judete` and `localitati`; extended phase drops/recreates `regiuni`/`localitati_componente`, then alters/updates `judete`. Orchestrator calls base then extended. No dry-run/backup; `SQLITE_DB`. |
| `init_coduri_postale_db.py` | Three local postal CSVs and SQLite `judete` â†’ `coduri_postale`. | Reads county lookup, drops/recreates table/indexes and inserts transformed rows. Requires SIRUTA first. No dry-run/backup; `SQLITE_DB`; no CLI flags. |
| `init_localitati_geo_db.py` | PostGIS `public.localities` via `LOCALITIES_DATABASE_URL` â†’ SQLite `localitati_geo` + RTree. | Drops/recreates destination tables; fetches source rows then inserts. Separate DB connection, no dry-run/backup; `SQLITE_DB`, `LOCALITIES_DATABASE_URL`; no CLI flags. |
| `match_localitati_geo_siruta.py` | SQLite locality/SIRUTA tables â†’ update SIRUTA matches. | Reads both tables and updates `localitati_geo.cod_siruta`; depends on those datasets. No dry-run/backup; `SQLITE_DB`; no CLI flags. |
| `init_exchange_db.py` | BNR HTTP XML â†’ cached XML, generated CSV, SQLite exchange table. | Creates table/indexes if absent; `INSERT OR REPLACE`. Per-year errors rollback that year and continue. No all-or-nothing transaction, dry-run, or backup. `SQLITE_DB`; fixed year range. |
| `update_exchange_db.py` | Latest BNR XML â†’ exchange rows newer than stored max date. | Reads `MAX(data)`, downloads/parses/imports with replace semantics; depends on helpers in initializer. No dry-run/backup or CLI args. `SQLITE_DB`. |
| `init_zile_libere_db.py` | Local holiday CSV â†’ SQLite holiday rows. | Creates table/indexes if absent; `INSERT OR REPLACE`; does not clear unrelated rows. No dry-run/backup; `SQLITE_DB`; no CLI args. |
| `get_onrc_datasets.py` | data.gov.ro organization/dataset HTML pages and download URLs â†’ files under `temp/<org>/<dataset>`. | Network crawl for configured organizations; skips existing files, removes partial failed file, logs and continues some page/resource errors. No CLI args, checksum/manifest or atomic rename established. No DB writes. |
| `convert_xls_to_csv.py` | XLS/XLSX files â†’ per-sheet CSV files. | File transformation; skips existing destination absent `--overwrite`; flags include `--dir`, `--out`, recursion, sheet, encoding and overwrite. No DB writes. Optional `openpyxl`/`xlrd`; no dependency changes made. |
| `convert_to_spatialite.py` | SQLite source â†’ SpatiaLite destination. | Copies regular tables/data and indexes, adds geometry and spatial indexes; uses extension-specific DDL. CLI `--src`, `--dst`; destination handling and recovery need review before use. Not part of `init_db.py`. |
| `import_companies.py` | One ONRC company CSV â†’ PostgreSQL `companies`. | Inserts new CUIs; optional `--truncate` first deletes destination rows; batches can commit. `--file`, `--batch-size`, observed-date option. Depends on `DATABASE_URL`; calls PostgreSQL setup. No dry-run/backup. |
| `import_all_companies.py` | Recursive current/historical ONRC snapshots â†’ PostgreSQL `companies`; may write an error log. | Chronological reconciliation/inserts/updates; CLI `--root`, `--batch-size`, `--scan-only`, `--keep-geocoding`. Scan-only avoids database writes; no global rollback across committed batches. Depends on `import_companies.py`, `update_companies.py`, closure snapshot helper. |
| `update_companies.py` | One ONRC identity snapshot â†’ existing PostgreSQL company rows. | Updates existing matches; does not add new companies. `--file`, batch-size, `--dry-run` and options in parser. Batch commits mean partial progress possible. |
| `import_company_caen.py` | ONRC CAEN CSV â†’ PostgreSQL `company_caen_codes`. | Upsert; optional `--truncate` clears destination first; batches. `--file`, `--batch-size`. Depends on company rows; no dry-run/backup. |
| `import_company_financials.py` | MFP year/form data and legends â†’ PostgreSQL `company_financials`. | Upsert; optional `--truncate-year` deletes a selected year; `--years`, `--root`, `--dry-run` (source mapping/discovery only), `--batch-size`. Depends on companies. No backup/rollback beyond transaction/batch behavior in implementation. |
| `refresh_company_financial_stats.py` | `company_financials` joined with `companies` â†’ aggregate table. | Reads source, computes national/county/CAEN aggregates, deletes all `company_financial_stats`, inserts rebuilt rows. No dry-run, backup or multi-stage swap. Depends on prior financial/identity changes for freshness. |
| `import_company_fiscal_info.py` | MFP taxpayer CSV â†’ PostgreSQL `company_fiscal_info`. | Upsert matched firms; optional `--truncate`; `--file`, `--batch-size`. Depends on identity import; no dry-run/backup. |
| `import_company_representatives.py` | ONRC representatives CSV â†’ PostgreSQL `company_representatives`. | Upsert; optional `--truncate`; batch-size; also creates pg_trgm/search indexes/extension. Depends on identity import; no dry-run/backup. |
| `update_company_representatives.py` | Existing representative rows â†’ additive column/index and inferred person identifier values. | `ALTER TABLE` if needed, creates index, batch updates; `--batch-size`. No dry-run/backup. Runtime `normalized_name` mismatch is separately documented in `DATABASE.md`. |
| `update_company_stare.py` | Current and historical ONRC status/identity snapshots â†’ company status and closure fields. | Updates existing company rows; default includes historical closure processing; `--file`, history-root, `--skip-history`, observed-at, batch-size, `--dry-run`. Batch partial updates possible. |
| `derive_company_closure_window.py` | Historical ONRC snapshots â†’ inactive company closure-window fields. | Updates existing inactive rows; callable from status updater. `--root`, `--since`, `--until`, `--batch-size`, `--dry-run`. Snapshot bracket is approximate, not legal date. |
| `update_company_caen_principal.py` | Existing companies/CAEN + live ANAF API â†’ company CAEN principal flag and verification status. | Batch API calls and database updates; `--limit`, delay, retry, dry-run, proxy controls and query date. Run after CAEN imports; no insert for missing code. |
| `geocode_companies.py` | Company addresses + ArcGIS API â†’ company coordinates/status. | Selects pending/retry rows, network geocoding, batched updates. `--batch-size`, `--limit`, sleep, workers, retry-failed, no-proxy, dry-run. Resumable by status; no backup. |
| `export_database_schemas.py` | SQLite and PostgreSQL catalogs â†’ `.ai/schemas/*.json`. | Read-only introspection/export utility, not a data pipeline. Explicit/repeated SQLite paths and output directory options; requires `DATABASE_URL`. No application row reads or database writes. |

The inventory count is based on the 28 rows through `geocode_companies.py` plus `export_database_schemas.py`. `scripts/testproxies.py`, `scripts/proxies.py`, and `scripts/proxies_sample.py` are support/diagnostic configuration, not dataset pipelines; `testproxies.py` makes external diagnostic requests but writes no project dataset. Counts are based on source files in this repository, not runtime execution.

## 5. Pipeline dependencies

```mermaid
flowchart TD
  subgraph SQLite_reference[SQLite reference data]
    CAENCSV[Local CAEN Rev 3 CSV] --> CAEN[init_caen_db]
    SIRUTAfiles[Local SIRUTA CSV and DBF] --> SIRUTA[init_siruta_db base then extended]
    SIRUTA --> Postal[init_coduri_postale_db]
    PostalFiles[Postal CSV files] --> Postal
    LocalitiesDB[(Separate PostGIS public.localities)] --> Geo[init_localitati_geo_db]
    Geo --> Match[match_localitati_geo_siruta]
    SIRUTA --> Match
    BNR[BNR annual XML API] --> Rates[init_exchange_db or update_exchange_db]
    HolidayCSV[Local holiday CSV] --> Holidays[init_zile_libere_db]
    CAENv2[Local CAEN v2 and mapping CSVs] --> V2[init_caen_v2_db]
    CAEN --> V2
  end
  subgraph PostgreSQL_companies[PostgreSQL company data]
    ONRC[ONRC snapshots / CSVs] --> Identity[import_companies OR import_all_companies]
    ONRC --> UpdateIdentity[update_companies]
    Identity --> CAENimp[import_company_caen]
    ONRC --> CAENimp
    CAENimp --> Principal[update_company_caen_principal via ANAF]
    Identity --> Financial[import_company_financials from MFP]
    MFP[MFP financial files + legends] --> Financial
    Financial --> Stats[refresh_company_financial_stats]
    Identity --> Stats
    MFPtax[MFP taxpayer CSV] --> Fiscal[import_company_fiscal_info]
    Identity --> Fiscal
    ONRC --> Reps[import_company_representatives]
    Identity --> Reps
    Reps --> Backfill[update_company_representatives]
    ONRC --> Status[update_company_stare]
    Status --> Closure[derive_company_closure_window]
    Identity --> Geocode[geocode_companies via ArcGIS]
  end
  Download[get_onrc_datasets generic crawler] -. obtains available files .-> ONRC
  Convert[convert_xls_to_csv] -. optional conversion .-> ONRC
```

The dotted acquisition/conversion edges are optional file-preparation relationships inferred from compatible file types and paths; they are not hard dependencies enforced by scripts. No execution order is asserted between unrelated SQLite loaders. The manifest order is explicit in source. Company enrichment ordering is documented by source dependencies/foreign keys and script comments, but no master orchestrator for all enrichments exists.

## 6. Execution order

1. For `init_db.py`, source order is CAEN Rev.3 â†’ base and extended SIRUTA â†’ BNR rates â†’ holidays â†’ postal codes â†’ localities geo â†’ company identity. `dataset_provenance` is created before this sequence; one step failure records an error and aborts subsequent steps. This entry point then calls API observability setup only if the orchestrator returns successfully.
2. Postal import must follow SIRUTA because it resolves county references from `judete`.
3. Locality matching requires both the geo import and SIRUTA data. The manifest does **not** call the matching script.
4. CAEN Rev.2 correspondence requires the Rev.3 `clase` table, but `init_caen_v2_db.py` is not in the manifest.
5. PostgreSQL company identity must exist before dependent CAEN, fiscal, representative, financial imports and company enrichment. The scripts do not all enforce this with an orchestrator.
6. Refresh financial statistics after source financial or identity changes; source comments warn a present aggregate can become stale.
7. Geocoding and ANAF enrichment require external services and target company/CAEN rows as appropriate.

Do not treat the list as an instruction to run pipelines. The task explicitly required inspection only; no pipeline was executed.

## 7. Database targets and catalog comparison

| Target | Catalog findings | Pipeline mapping / caveat |
|---|---|---|
| Configured API SQLite `caen.db` | 24 objects in [`schemas/sqlite.json`](schemas/sqlite.json). Contains reference tables including CAEN, SIRUTA, postal, geo, exchange rates and holidays. | Runtime `dataset_provenance` is absent although its helper creates it. Runtime has CAEN v2 tables although the central manifest omits their loader. These are source/runtime observations, not corrections. |
| Configured PostgreSQL `companies` | 29 relations in [`schemas/postgresql.json`](schemas/postgresql.json); six ORM company tables present. | Company pipelines target `companies`, `company_caen_codes`, `company_financials`, `company_financial_stats`, `company_fiscal_info`, `company_representatives`. Runtime/model differences described in `DATABASE.md`, including representative `normalized_name` and index differences. No attempt was made to correct them. |
| `caen_spatial.db` | Present in repository; not fully exported due SpatiaLite virtual-table extension limitations described in `DATABASE.md`. | Derived by `convert_to_spatialite.py`; not the API SQLite file and not in `init_db.py` manifest. |
| Separate `LOCALITIES_DATABASE_URL` database | Not inspected in Prompt 03; connection source and tables are not represented in PostgreSQL catalog. | `init_localitati_geo_db.py` reads `public.localities` with PostGIS centroid functions. Its schema and source provenance remain unverified. |

Every listed target table was cross-referenced against the runtime catalogs and `DATABASE.md` where represented. A tableâ€™s presence does not verify importer success, and absent `dataset_provenance` does not prove why it is absent. Never infer ownership of unrelated runtime PostgreSQL objects.

## 8. Operational risks

â€œConfirmedâ€ below means the relevant operation/behavior is present in source. Impact is a potential operational consequence unless explicitly marked as an observed incident.

| Risk | Status | Affected process and consequence |
|---|---|---|
| Full table replacement | Confirmed operation; impact potential | CAEN Rev.3, CAEN Rev.2, SIRUTA base/extended, postal and geo loaders drop/recreate targets. A failure after a drop/recreate can leave an empty or partial table; transaction/atomic swap protection is not established for each script. |
| Company identity truncation | Confirmed gated behavior; impact potential | `import_companies.py --truncate` deletes company rows before import. Cascading FKs may remove dependent rows; verify target and backup before use. |
| Partial batch progress | Confirmed for batch-based company imports/updates | Earlier committed batches may remain if later input/DB processing fails. Rerun semantics vary; duplicates often guarded by keys, but exact replay safety is per script. |
| Financial stats replacement | Confirmed | Script computes aggregates, then deletes and reinserts all stats. Interruption can leave missing/partial aggregate data; no staging-table swap/backup established. Source data volume can make it long-running. |
| Financial year replacement | Confirmed gated behavior | `--truncate-year` clears one year before re-import. Missing/invalid source can leave that year absent or incomplete depending on transaction behavior. |
| Network/API failures and rate limits | Confirmed external dependencies; limits potential | BNR, ANAF, ArcGIS, data.gov downloads and PostGIS connectivity can fail, time out, change formats, throttle, or become unavailable. No provider SLA/rate limit was verified. |
| Interrupted generic downloads | Confirmed mitigation and residual risk | Downloader deletes a partial file when its request raises, but writes directly to final path; abrupt process termination may leave a file that a later run treats as existing. No checksums or atomic promotion. |
| Inconsistent targets | Confirmed configuration difference | Pipeline default uses repository `caen.db`; API config uses `SQLITE_DB`; Compose uses `DB_PATH` as documented in `DATABASE.md`. A script may populate a different SQLite file from the one served. |
| Relationship/order errors | Confirmed dependencies | Postal importer reads county table; locality matching needs both datasets; company child imports need identity rows. Wrong order can fail or omit unmatched data. SQLite foreign-key enforcement is connection-specific. |
| Duplicate/repeated inputs | Potential, implementation-specific | Upserts/unique keys guard some PostgreSQL imports; download crawler skips existing filenames without freshness comparison. Exact duplicate handling for each source variant must be reviewed before rerun. |
| Missing validation or rollback | Confirmed absence in selected interfaces; coverage may exist inside code | Many initializers lack dry-run, backup, row-count quality checks or rollback workflow. Do not equate transaction commits with recoverability. |
| Runtime schema mismatch | Confirmed in catalog/source comparison | Existing PostgreSQL model/runtime differences are recorded in `DATABASE.md`. Modifying importers based solely on model definitions can mismatch actual runtime structures. |

## 9. Validation and recovery mechanisms

- No pipeline was executed and no data/database was changed during this task.
- Source-level safeguards include BNR per-year rollback-and-continue, downloader partial-file removal on caught exceptions, conflict/upsert behavior, unique constraints, selected `--dry-run` options, and `import_all_companies.py --scan-only`.
- These safeguards are not equivalent to end-to-end validation, atomic full refresh, backup, or rollback. For destructive options, identify affected rows/tables, preservation behavior, app availability during operation, and failure recovery before any future change or run.
- The schema catalogs were read for target comparison; this task did not regenerate them or try to reconcile any runtime/model difference.
- No dry-run or validation mode was established for many SQLite initializers, `refresh_company_financial_stats.py`, or representative schema backfill. Verify each implementation and source artifact before execution.

## 10. Known limitations

- Provider cadence, file hashes/versions, licensing, and exact acquisition history are often absent. Manifest URLs are not proof that a script downloads from those URLs.
- `get_onrc_datasets.py` is a generic crawler; there is no verified manifest tying every saved resource to each importerâ€™s expected input.
- `caen_spatial.db` virtual-table schema could not be fully cataloged in Prompt 03. `LOCALITIES_DATABASE_URL` source database was not inspected. Their use is documented from source only.
- `scripts/data_pipeline.py` manifestâ€™s metadata refers to some source datasets/URLs, but its company import defaults to a file under `temp/onrc` and PostgreSQL, while the pipeline provenance table is in SQLite. It is not a single-database transaction.
- Source references, comments, and filenames can be stale. All findings here are source-inspected; there are no claims that a pipeline currently works or that source providers still publish the same formats.
- `init_db.py` has no explicit CLI flags, but individual functions and scripts have their own options. Most individual scripts use no scheduling mechanism; update frequency is unknown unless specified in source.
