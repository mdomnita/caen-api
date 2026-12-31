# API map

All public routes inspected are GET routes. `main.py` applies global `Security(get_api_key)` and
includes routers. Root `/` redirects to docs; `/health` is an unlisted health response. The app
sets `root_path="/api"`; see README for direct-run versus reverse-proxy URL behavior.

| Router | Route groups | Storage / external dependency |
|---|---|---|
| `routers/caen.py` | CAEN search/lookup, Rev.2 details and Rev.2↔Rev.3 correspondence | SQLite CAEN tables |
| `routers/ierarhie.py` | sections, divisions, groups and classes | SQLite CAEN hierarchy |
| `routers/siruta.py` | counties, regions, UATs/components, locality search/type catalogue | SQLite SIRUTA; some component output joins optional geo/postal data |
| `routers/localitati.py` | centroid search/lookup/by county/nearby | SQLite `localitati_geo` |
| `routers/coduripostale.py` | postal lookup/search/autocomplete/address resolution | SQLite postal table; ArcGIS fallback for unresolved free-form addresses |
| `routers/schimb.py` | current/historical rates, evolution and cross rates | SQLite BNR rates |
| `routers/zilelibere.py` | date/month listing and bridge-day suggestions | SQLite holidays |
| `routers/companies.py` | search/autocomplete/filter, CUI lookup, CAEN, representatives, live ANAF `bilant`, local financial data/aggregates/comparison, coordinates | PostgreSQL, plus ANAF/ArcGIS for specific routes |
| `routers/representatives.py` | representative search | PostgreSQL and trigram/role indexes |

Request and response models are declared beside most SQLite routes; company models are in
`routers/company_schemas.py`, representatives in `routers/representative_schemas.py`. FastAPI
parameter validation and declared response models are the primary schema mechanisms. Full route
parameters and examples are already in [README.md](../README.md) and [EXAMPLES.md](../EXAMPLES.md);
avoid maintaining a second full OpenAPI catalogue here.

## Authentication and rate limits

- `X-API-KEY` is optional: no key gets the default 10 requests/minute per remote IP; a valid key
  receives the configured higher tier; an invalid key is forbidden. `auth.py` is authoritative.
- slowapi uses `_dynamic_limit` on routes. Do not copy the default limit as a hard-coded decorator.
- API key auth is global through FastAPI dependencies; this is not endpoint-specific permission
  control.

## Errors, caching and logging

- Single-record lookups generally return 404 on absence. Searches, lists and aggregate queries
  generally return 200 with an empty result. Follow the specific router contract.
- FastAPI validation handles invalid request parameters; routers use `HTTPException` for domain
  errors. slowapi registers its standard rate-limit handler.
- `auth.cached_json()` is available and routes choose cache headers. `/health` explicitly uses
  `Cache-Control: no-store`; live data routes can have different caching behavior.
- Request logging is middleware-backed in SQLite and best-effort; logging failures are swallowed.
- Company `/bilant` is live ANAF data. Company `/financiar` and its reports are local PostgreSQL
  imports. These response families are intentionally distinct.
