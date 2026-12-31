# Database reference

## Evidence and limits

This document describes DDL and model declarations in source (`scripts/*`, `auth.py`, and
`routers/company_models.py`). It does **not** assert the live PostgreSQL schema, data counts,
extensions, applied manual migrations, or current contents of any SQLite file. SQLite schemas can
vary by which initialization functions have run; PostgreSQL can also contain historical columns
or indexes. Confirm runtime state against the target database before a migration or data operation.

## SQLite

Default file: `SQLITE_DB`, default `caen.db`. `init_db.py` orchestrates CAEN Rev.3, SIRUTA core and
extended data, exchange rates, public holidays and postal codes. Locality centroids are optional
and initialized separately. The source definitions are the authoritative schema documentation.
SQLite has no declared cross-dataset foreign-key relationships in the inspected loaders; matching
fields such as SIRUTA codes are logical joins performed by query code.

| Table(s) | Purpose / relevant shape | Access / population |
|---|---|---|
| `sectiuni`, `diviziuni`, `grupe`, `clase` | All use `TEXT` code PK and non-null `TEXT` name; child tables have non-null `TEXT` parent code FKs (`diviziuni.sectiune_cod`, `grupe.diviziune_cod`, `clase.grupa_cod`). `clase.denumire` is indexed. | CAEN and hierarchy routers; `scripts/init_caen_db.py` rebuilds from CAEN source data. |
| `caen_v2`, `caen_corespondenta` | `caen_v2`: text code PK and non-null text name. Correspondence: autoincrement integer PK; nullable Rev.2 text FK; required Rev.3 text FK; required text type constrained to the six declared correspondence values. Indexes on both code columns. | `routers/caen.py`; `scripts/init_caen_v2_db.py` rebuilds from its input files. |
| `judete`, `localitati` | `judete`: integer PK `cod_judet`, non-null text `denumire`. `localitati`: integer PK `cod_siruta`, text names, integer `tip_cod`, text `tip_abrev`/`tip_denumire`, integer county FK. | `routers/siruta.py`, postal loader county lookup; `scripts/init_siruta_db.py`. Indexes support names, county and type. |
| `regiuni`, `localitati_componente` | `regiuni`: integer PK, text name, unique text NUTS2. Components: integer SIRUTA PK, text names, integer type, parent SIRUTA and county integer FKs. `judete` is extended with region FK, text abbreviation and SIRUTA county code. | SIRUTA endpoints; extended phase of `scripts/init_siruta_db.py`. |
| `localitati_geo` | Integer `gid` PK; required text name/normalized name/county/normalized county; optional text national level/code, real latitude/longitude and integer SIRUTA code. R-tree table stores coordinate bounding boxes. | `routers/localitati.py`, optional SIRUTA matching; `scripts/init_localitati_geo_db.py`. Indexes on normalized name, county and SIRUTA. |
| `coduri_postale` | Integer autoincrement PK; required text postal code, normalized county/locality, source and source version; optional integer county/SIRUTA/sector/number-range fields, text raw/normalized address fields and flags. | `routers/coduripostale.py`; `scripts/init_coduri_postale_db.py` replaces table and indexes postal, normalized location/street and SIRUTA fields. |
| `cursuri_valutare` | Required text date/currency, required real rate, integer multiplier default 1; composite PK `(data, valuta)`. | `routers/schimb.py`; `scripts/init_exchange_db.py` initializes historical years and `update_exchange_db.py` refreshes. Indexes on currency and date. |
| `zile_libere` | Required text date, weekday, holiday name, legal basis, source; integer weekend flag default 0; optional text notes/source calendar/verification. Composite PK `(data, denumire_sarbatoare)`. | `routers/zilelibere.py`; `scripts/init_zile_libere_db.py`; index on date. |
| `api_keys` | API key records created by CAEN initialization/key-management code. | `auth.py` validates keys; `manage_keys.py` manages them. Confirm exact operational use against current deployment. |
| `api_ip_request_counts`, `api_route_request_counts`, `api_recent_requests` | Request-limit/observability records, created idempotently at application startup by `auth.py`. | `auth.py`; independent of domain dataset initialization. |
| `dataset_provenance` | Import/run source, version, status and row-count metadata. | `scripts/data_sources.py`; written by `scripts/data_pipeline.py`; it does not store the datasets themselves. |

The SQLite loaders define columns, types, keys and indexes explicitly. Inspect the corresponding
`CREATE TABLE` blocks before relying on a particular nullable field or constraint. `init_db.py`
calls the manifest pipeline, which includes the optional locality-geo loader and company identity
import; it does not call the CAEN Rev.2 loader. These steps can require PostGIS/ONRC inputs and
PostgreSQL, so “SQLite initialization” is not operationally SQLite-only.

## PostgreSQL

Connection: `DATABASE_URL`; fallback in source is a Docker-network URL. SQLAlchemy engine/session
is in `routers/company_database.py`; models are in `routers/company_models.py`. `init_postgres()`
calls `Base.metadata.create_all`, enables `pg_trgm` for PostgreSQL, and adds a set of compatibility
columns/indexes on `companies`. This startup DDL is not a versioned migration system.

| Table | Keys, relationship and purpose | Index/constraint highlights |
|---|---|---|
| `companies` | `id` integer PK; required `name` text, `normalized_name` varchar(512), unique `cui` bigint. Identity/registration: `registration_number`, `registration_date`, `euid`, `legal_form`, `country`; address: `county`, `locality`, `street`, `street_number`, `building`, `staircase`, `floor`, `apartment`, `postal_code`, `sector`, `address_extra`; also `website`, `parent_company_country`; geocoding: `latitude`, `longitude`, `geocode_score`, `geocode_status`, `geocoded_at`; status: `is_active`, `stare_verificata_la`, `caen_principal_status`, `caen_principal_verificat_la`; closure observations: `ultima_data_activa_cunoscuta`, `prima_data_inactiva_cunoscuta`, `prima_data_radiata_cunoscuta`, `fereastra_inchidere_tip`; `created_at`, `updated_at`. Types are declared in the model. | Unique CUI; indexes on normalized name, registration number, geocode status, county, locality; runtime initializer adds GIN trigram normalized-name index and CAEN-principal status index. |
| `company_caen_codes` | FK `company_id → companies.id` with cascade; authorized CAEN code/version and principal flag. | Unique `(company_id, caen_code)`; indexes company and code. |
| `company_financials` | FK `company_id → companies.id` with cascade; `an`, `sursa`, `caen`; bigint nullable indicators: `cifra_afaceri`, `venituri_totale`, `cheltuieli_totale`, `profit_brut`, `profit_net`, `capitaluri_total`, `capital_social`, `active_imobilizate_total`, `active_circulante_total`, `stocuri`, `creante`, `casa_conturi`, `datorii`, `provizioane`, `patrimoniul_public`, `patrimoniul_regiei`, `numar_salariati`; timestamps. | Unique `(company_id, an)`; indexes company and year. |
| `company_financial_stats` | Aggregate snapshot keyed operationally by year, field, county and CAEN; nullable county/CAEN mean broader groups. | Lookup index `(an, camp, judet, caen)`; model does not declare a unique constraint for that logical key. |
| `company_fiscal_info` | One-to-one FK to company with cascade; `tva_platitor`, fiscal registration/deregistration dates, fiscal status/date, phone/fax, fiscal locality/county/street/number/details/postal code, raw indicator flags and update timestamp. | Unique `company_id` plus explicit unique index. |
| `company_representatives` | FK to company with cascade; inferred `person_identifier`, required `nume`, `calitate`, birth date/locality/county/country and residence locality/county/country. | Unique `(company_id, nume, calitate)`; company/person/name indexes; import script creates GIN trigram name and lower(role) indexes. |

Types are declared by SQLAlchemy in `company_models.py`: identifiers use integer/bigint, dates use
`Date`, timestamps use timezone-aware `DateTime`, boolean status uses `Boolean`, geographic values
and averages use `Float`, bounded strings use `String(n)`, and free text uses `Text`. Nullable
annotations/defaults in the model are the source-level contract, not proof of deployed DDL.

### Relationships and access

```mermaid
erDiagram
  companies ||--o{ company_caen_codes : has
  companies ||--o{ company_financials : reports
  companies ||--o| company_fiscal_info : fiscal_profile
  companies ||--o{ company_representatives : represented_by
  company_financial_stats }o..o{ company_financials : aggregates
```

The last link is conceptual only: stats rows aggregate by dimensions and have no FK. Company
routes use `Company`, CAEN, financial, fiscal-info and representative models. Import/update scripts
target the same tables. SQLite and PostgreSQL do not share foreign keys.

## Schema risks to check at runtime

- `init_postgres()` can add columns and indexes on startup; it does not remove obsolete objects.
- Some indexes are created by the representative importer and may be absent until that operation
  has run.
- `company_financial_stats` has a lookup index but no model-level unique constraint, so refresh
  behavior must be checked before manual writes.
- Existing SQLite files may have tables from optional loaders or older schema versions. Do not
  infer they match a fresh initialization without checking `sqlite_master` and PRAGMA metadata.
