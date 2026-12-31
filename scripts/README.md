# Data scripts: what they do and how to run them

Run commands from the repository root in PowerShell. Activate the project environment first if you use one:

```powershell
.\.venv\Scripts\Activate.ps1
```

For most scripts, `python scripts\name.py --help` shows the available options. SQLite scripts normally use `caen.db`; many honor `SQLITE_DB`. PostgreSQL scripts need a reachable database configured through `DATABASE_URL` (and any other settings documented in `DATABASE_SETUP.md`). Examples below use `<...>` for a path or value you supply.

## SQLite reference data

These scripts load or update shared SQLite reference tables. Check the source files and target database before running; initializers may replace or rebuild their tables.

| Script | Purpose | Example |
|---|---|---|
| `init_caen_db.py` | Rebuild CAEN Rev. 3 hierarchy from `temp\caen_rev3_coduri_clase.csv`. Replaces CAEN hierarchy tables. | `python scripts\init_caen_db.py` |
| `init_caen_v2_db.py` | Load CAEN Rev. 2 classes and Rev. 2 → Rev. 3 correspondence from CSVs in `temp`. Replaces these two tables. | `python scripts\init_caen_v2_db.py` |
| `init_siruta_db.py` | Load SIRUTA counties/localities, then extended regions, county abbreviations and component localities. Requires `temp\siruta_cu_diacritice.csv`, `temp\SIRUTA_an_2025\SIRUTA.csv` and `JUDET.DBF`. | `python scripts\init_siruta_db.py` |
| `init_coduri_postale_db.py` | Load Romanian postal codes from converted Posta Romana CSV files in `temp`; expects SIRUTA county data to be loaded first. | `python scripts\init_coduri_postale_db.py` |
| `init_exchange_db.py` | Download BNR annual XML, convert/cache it under `temp\exchange_rates`, and load exchange rates (years 2005–2026). Requires network. | `python scripts\init_exchange_db.py` |
| `update_exchange_db.py` | Incrementally fetch and import BNR rates newer than the latest stored date. Requires network. | `python scripts\update_exchange_db.py` |
| `init_zile_libere_db.py` | Import public holidays from `temp\zile_libere_legale_romania_2026.csv`. | `python scripts\init_zile_libere_db.py` |
| `init_localitati_geo_db.py` | Copy locality names and centroid coordinates from PostGIS `public.localities` into SQLite. Requires `LOCALITIES_DATABASE_URL` and access to that database. | `$env:LOCALITIES_DATABASE_URL='postgresql+psycopg://...'; python scripts\init_localitati_geo_db.py` |
| `match_localitati_geo_siruta.py` | Match `localitati_geo` records to SIRUTA codes in SQLite. Run after locality geo and SIRUTA data are loaded. | `python scripts\match_localitati_geo_siruta.py` |
| `convert_to_spatialite.py` | Copy the SQLite database to a SpatiaLite database and create spatial metadata/indexes for coordinate tables. | `python scripts\convert_to_spatialite.py --help` (defaults: `caen.db` → `caen_spatial.db`) |

## Downloading and preparing source files

| Script | Purpose | Example |
|---|---|---|
| `get_onrc_datasets.py` | Crawl data.gov.ro datasets for configured organizations and download CSV/XLS/XLSX/TXT/ZIP resources below `temp\<organization>\<dataset>`. Existing files are skipped. Requires network. | `python scripts\get_onrc_datasets.py` |
| `convert_xls_to_csv.py` | Convert `.xls` and `.xlsx` workbooks in `temp` to CSV, one file per worksheet. Needs `openpyxl` for XLSX and `xlrd` for XLS; these are optional runtime packages. | `python scripts\convert_xls_to_csv.py --dir temp --out temp\csv_out --recursive` |

## PostgreSQL company data imports and updates

Configure PostgreSQL before running. Import/update scripts write in batches and can leave earlier batches committed if a later batch fails. Read `--help` before using destructive options such as `--truncate` or `--truncate-year`.

| Script | Purpose | Example |
|---|---|---|
| `import_companies.py` | Insert new companies from one ONRC identity snapshot; existing CUIs are skipped. | `python scripts\import_companies.py --file temp\onrc\<snapshot>.csv` |
| `import_all_companies.py` | Import/enrich companies across all ONRC identity snapshots under `temp\onrc`; deduplicates CUIs. `--scan-only` checks inputs without database writes. | `python scripts\import_all_companies.py --scan-only` then `python scripts\import_all_companies.py` |
| `update_companies.py` | Update existing companies from one ONRC identity snapshot; new CUIs are skipped. Use `--dry-run` to preview. | `python scripts\update_companies.py --file <snapshot.csv> --dry-run` |
| `import_company_caen.py` | Upsert company authorized CAEN codes from `od_caen_autorizat.csv`. | `python scripts\import_company_caen.py --file <od_caen_autorizat.csv>` |
| `import_company_financials.py` | Import MFP annual financial statement data, using data and legend files discovered below `--root`. `--dry-run` lists year/form source files. | `python scripts\import_company_financials.py --root temp\mfp --years 2020-2025 --dry-run` then omit `--dry-run` to import |
| `import_company_fiscal_info.py` | Import MFP taxpayer registry data from one `date_identificare_platitori_<year>_a.csv`. | `python scripts\import_company_fiscal_info.py --file <date_identificare_platitori_2025_a.csv>` |
| `import_company_representatives.py` | Import/upsert ONRC legal representatives from `od_reprezentanti_legali.csv`. | `python scripts\import_company_representatives.py --file <od_reprezentanti_legali.csv>` |
| `refresh_company_financial_stats.py` | Rebuild precomputed national, county and CAEN financial aggregates. Run after importing financials or companies; streams the financial table. | `python scripts\refresh_company_financial_stats.py` |
| `update_company_stare.py` | Update current company status and, by default, derive closure windows from ONRC history snapshots. Use `--dry-run` to preview and `--skip-history` to omit history processing. | `python scripts\update_company_stare.py --file <snapshot-or-folder> --dry-run` |
| `derive_company_closure_window.py` | Derive approximate closure date windows from historical ONRC snapshots and update inactive company records. | `python scripts\derive_company_closure_window.py --root temp\onrc --dry-run` |
| `update_company_caen_principal.py` | Check companies against the live ANAF VAT-payer API and set the principal CAEN flag. Network/database writes; supports `--limit`, `--dry-run` and `--no-proxy`. | `python scripts\update_company_caen_principal.py --limit 100 --dry-run` |
| `update_company_representatives.py` | Backfill inferred person identifiers for existing representative records. | `python scripts\update_company_representatives.py` |
| `geocode_companies.py` | Geocode company addresses through ArcGIS and store results in PostgreSQL. Supports `--limit`, `--dry-run`, `--retry-failed` and `--no-proxy`. | `python scripts\geocode_companies.py --limit 20 --dry-run` |

## Other utilities

| Script | Purpose | Example |
|---|---|---|
| `data_pipeline.py` | Python orchestration helpers and source manifest for reference-data imports; it has no command-line entry point. `run_pipeline()` runs CAEN, SIRUTA, exchange rates, holidays, postal codes, locality geo, and company import in sequence, recording provenance in SQLite. Review its hard-coded source paths and database targets before calling from Python. | No direct CLI; inspect/import `run_pipeline` from Python code. |
| `data_sources.py` | Shared helpers to record/read dataset provenance in SQLite; library module, not a standalone importer. | Not run directly. |
| `proxies.py` | Proxy configuration and request helper imported by network scripts. Configure credentials locally; do not share secrets. | Not run directly. |
| `proxies_sample.py` | Example proxy configuration template. Copy and configure only if the proxy-backed tools require it. | Not run directly. |
| `testproxies.py` | Makes repeated requests to `api.ipify.org` through the first configured proxy and prints the observed IP. | `python scripts\testproxies.py` |

## Typical sequence

For the local reference database, prepare source files under `temp`, then run the relevant `init_*` scripts. SIRUTA must precede postal-code loading; SIRUTA and locality-geo imports must precede their matching script. The exchange-rate updater is for subsequent refreshes.

For company data, configure PostgreSQL and load identity records first (`import_companies.py` or `import_all_companies.py`). Then load related CAEN, fiscal, representative and financial datasets as available. Refresh financial statistics after company/financial imports. Status, closure-window, principal-CAEN and geocoding scripts are follow-up enrichments.

Use the script's `--help` output for exact argument names and optional tuning flags. Avoid `--truncate` unless intentionally replacing that table's contents.
