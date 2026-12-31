# Architectural decisions and established behavior

This records current behavior. “Evidence” points to implementation/docs; reasoning is marked as
documented or inferred so an inference is not mistaken for a recorded project decision.

## Separate SQLite and PostgreSQL datasets

- **Context:** Reference catalogs and the company dataset have different sources and access needs.
- **Current implementation:** SQLite serves CAEN, SIRUTA, exchange rates, holidays, postal codes,
  locality centroids and request observability. PostgreSQL serves companies and representatives.
  `api_dependencies.py` dispatches by route section.
- **Reasoning:** The separation is evident in the distinct access layers and setup pipelines;
  rationale beyond that is not formally recorded.
- **Consequences:** No shared transaction or database FK; scripts and environment configuration
  must target the correct database. `init_db.py` is not the full PostgreSQL setup.
- **Evidence:** `api_dependencies.py`, `auth.py`, `routers/company_database.py`, `init_db.py`.

## Live ANAF balance sheets versus imported financials

- **Context:** Similar financial response concepts come from two sources.
- **Current implementation:** `/companii/{cui}/bilant` and `/bilant/ultimul-an` call ANAF live;
  `/financiar`, `/financiar/evolutie`, `/financiar/indicatori`, rankings, statistics and comparison
  use local PostgreSQL imported financial tables.
- **Reasoning:** The source separation is explicit in route implementation/docs; latency and
  availability trade-offs are evident but not a single formal ADR.
- **Consequences:** Do not merge or silently substitute response semantics. ANAF calls can fail or
  vary independently of the local snapshot.
- **Evidence:** `routers/companies.py`, `company_models.py`, `DATABASE_SETUP.md`.

## Principal CAEN is separate from bulk authorized codes

- **Context:** ONRC bulk authorized-code rows are sorted and do not identify the principal code.
- **Current implementation:** `import_company_caen.py` imports activity rows with principal false;
  `update_company_caen_principal.py` queries ANAF and only flags a matching row already imported.
  If the ANAF code is absent locally, status is `cod_lipsa`; no new code row is inserted.
- **Reasoning:** Correctness is documented in `DATABASE_SETUP.md` and script comments.
- **Consequences:** Principal data can be unknown/missing; do not infer it from row order or
  manufacture a CAEN row from ANAF response.
- **Evidence:** `scripts/import_company_caen.py`, `scripts/update_company_caen_principal.py`,
  `routers/companies.py`.

## Company operating status and closure window

- **Context:** Bulk identity exports do not provide a simple reliable current status or exact
  closure date in the identity row.
- **Current implementation:** `update_company_stare.py` derives `is_active` from the whole set of
  ONRC status codes. `derive_company_closure_window.py` replays dated historical snapshots for
  already inactive companies and stores last-active/first-inactive bounds plus first observed
  deregistration date.
- **Reasoning:** Status-code precedence and snapshot method are documented in the scripts and
  `DATABASE_SETUP.md`. The interval is an estimate because snapshots are periodic.
- **Consequences:** Closure bounds are not legal event dates; filenames labeled radiate/neradiate
  are not trusted as status. Status and history operations are separate pipeline steps.
- **Evidence:** `scripts/update_company_stare.py`, `scripts/derive_company_closure_window.py`,
  `routers/company_models.py`.

## Precomputed financial statistics

- **Context:** Live aggregation over the large `company_financials` table can be expensive.
- **Current implementation:** `refresh_company_financial_stats.py` builds aggregates for national,
  county-only and CAEN-only scopes. Other scope combinations can fall back to live calculation;
  precomputed medians are null while live paths calculate them.
- **Reasoning:** The performance motivation and scope are documented in `DATABASE_SETUP.md` and
  model comments.
- **Consequences:** Refresh after source imports/changes; stale existing precomputed rows may not
  automatically trigger recomputation. Check response `sursa` to know which path was used.
- **Evidence:** `company_models.py`, `routers/companies.py`,
  `scripts/refresh_company_financial_stats.py`, `DATABASE_SETUP.md`.

## Company geocoding

- **Context:** Company coordinate lookup should reuse stored coordinates when available and can
  resolve an address otherwise.
- **Current implementation:** `geocode_companies.py` batch-populates company coordinate/status
  fields through ArcGIS; `GET /companii/{cui}/coordonate` can return stored or live results.
  Postal address resolution tries local matches then ArcGIS. Provider abstraction is in
  `services/geocoding.py`.
- **Reasoning:** Stored-first behavior reduces repeated calls and is documented in README/setup;
  no broader formal ADR found.
- **Consequences:** Geocoding is approximate and external-service dependent. Company address
  changes can invalidate coordinates; status supports resumable runs.
- **Evidence:** `services/geocoding.py`, `scripts/geocode_companies.py`,
  `routers/companies.py`, `routers/coduripostale.py`.

## Representative identity is inferred

- **Context:** ONRC representative source does not include CNP or an authoritative person key.
- **Current implementation:** Import computes deterministic SHA-256 `person_identifier` from
  normalized name and available birth attributes; when birth date is absent the key is scoped to
  company. Public output limits representatives to name and role.
- **Reasoning:** The conservative scoping and privacy choices are documented in setup/model and
  schema behavior.
- **Consequences:** This is a matching aid, not a legal identity identifier; collisions/duplicates
  remain possible, and identity inputs are not exposed by company responses.
- **Evidence:** `scripts/import_company_representatives.py`, `company_models.py`,
  `company_schemas.py`, `DATABASE_SETUP.md`.

## Uncertainties and inconsistencies to keep visible

- `AGENTS.md` and `CLAUDE.md` contain historical summaries that do not mention the currently
  registered representatives router and sometimes describe Docker inaccurately. Source and
  `docker-compose.yml` show the current behavior; this documentation does not rewrite those
  protected coordination files beyond the requested agent-reading additions.
- `scripts/data_pipeline.py` (called by `init_db.py`) includes `localitati_geo` and a company
  identity import, unlike the older summaries in some agent guidance. Its fixed sequence is not
  the complete company enrichment order.
- `CAEN.sql` is a separate SQL reference, while runtime CAEN loaders create multiple hierarchy
  tables; do not treat it as the sole runtime schema.
- Runtime database state, data freshness, source file completeness, and whether optional loaders
  have been run remain environment-specific.
