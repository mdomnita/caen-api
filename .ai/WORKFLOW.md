# AI development workflow

Follow this process for non-trivial development tasks. Keep the plan short for a small, contained
change; use enough detail for cross-component, API, schema, pipeline, or data-integrity work.

## Start and choose references

1. Read [PROJECT.md](PROJECT.md) and the repository instructions in `AGENTS.md`. Claude Code must
   also follow `CLAUDE.md`.
2. Read the relevant project references before changing a component:

   | Task | Read |
   |---|---|
   | General development | `PROJECT.md`, `CONVENTIONS.md` |
   | API or request/response behavior | `API.md`, `ARCHITECTURE.md`, `CONVENTIONS.md` |
   | Database access, models, schema, or queries | `DATABASE.md`, `schemas/sqlite.json`, `schemas/postgresql.json`, `ARCHITECTURE.md` |
| Data acquisition, transformation, import, or refresh | `DATA_PIPELINE.md`, `pipelines.json`, `DATABASE.md`, relevant schema catalog(s) |
   | Architectural behavior or trade-offs | `ARCHITECTURE.md`, `DECISIONS.md` |

3. Inspect the implementation files and nearby tests. Documentation is a guide, not proof of
   current behavior. When it conflicts with source, verify the implementation and correct the
   relevant docs if they are stale. For database work, inspect the actual target schema when
   available; source models and DDL describe intended/source-defined schema, not necessarily what
   is deployed. If runtime access is unavailable, state that uncertainty and do not invent schema.

## Plan and implement

Before a non-trivial change, briefly identify the requested behavior, dependencies and affected
components/files, intended edits, compatibility or data-integrity risks, and tests/validation.
For a straightforward small fix, a short plan is enough. Check whether existing functionality or
tests already cover the request. Then make the smallest correct change, preserve project
conventions and architecture, and avoid unrelated refactoring. Do not change public API behavior
unless requested. Do not add a dependency without justification and explicit authorization under
the repository rules.

## Database and data-pipeline precautions

- Before modifying a data acquisition, transformation, import, or refresh script, consult
  `DATA_PIPELINE.md`, `pipelines.json`, `DATABASE.md`, and the relevant runtime schema catalog(s).
  Identify the operational impact and target database/tables before editing. For potentially
  destructive operations, explicitly explain what data is affected, whether existing data is
  preserved, whether the application remains available, and how failure and recovery are handled.
- Identify whether the change affects SQLite reference data, PostgreSQL company data, a separate
  source database, or more than one. Keep their access paths and lifecycle distinct.
- For database-related code, consult `DATABASE.md` and both schema catalogs
  (`schemas/sqlite.json`, `schemas/postgresql.json`); inspect the relevant objects in each without
  requiring a full-schema review for unrelated tasks. Verify the current target database schema
  before proposing structural changes; the JSON catalogs are snapshots, so refresh or query the
  actual target when they may be stale.
- Inspect the relevant models, source DDL, queries, and actual target schema before proposing
  schema or database-access changes. Consider row volume, query cost, lock duration, execution time,
  and compatibility with existing data.
- Do not perform destructive operations unless explicitly requested, except for an operation
  narrowly identified as always safe in `AGENTS.md` and only within the exact local scope named
  there. Never extend that allowance to production. Never assume an import or update script is safe
  for production data; inspect its inputs, target, batching, transaction and failure behavior first.
- For every changed data operation, describe whether it inserts, updates, deletes, replaces, or
  recreates records/tables, and whether it has a dry-run. Preserve existing acquisition and
  transformation logic unless the requested change requires altering it.
- Distinguish application-code changes from changes to the underlying datasets. Do not silently
  regenerate, edit, or replace source datasets as part of a code change.

## Validate and review

- Run targeted tests for changed behavior and relevant regression tests. Run appropriate static
  checks or other project validation tools when available and relevant. Check related behavior for
  regressions. Do not claim a check passed if it was not run; report checks that could not run and
  why.
- Review the finished diff as a pull request: correctness, security, performance, database/data
  implications, API compatibility, error handling, maintainability, and unintended scope.
- Update the relevant `.ai/` document whenever implementation changes make its architecture,
  database, API, conventions, or pipeline description inaccurate. Keep docs factual and distinguish
  verified behavior from assumptions or runtime facts that were unavailable.

## Parallel work

When parallel agents are explicitly used, assign clearly separated tasks and file ownership. Do
not have agents edit the same files at the same time. Share dependencies and assumptions, avoid
overlapping implementations, and review and integrate each change before considering the task
complete. Follow the coordination rules in `AGENTS.md`; this workflow does not require an agent
framework or authorize parallel work by itself.

## Final report

Report what changed and why, the files changed, tests/checks performed and their results, and any
known limitations or unresolved issues. Include validation that could not be performed. Do not
stage, commit, or push unless explicitly requested under `AGENTS.md`.
