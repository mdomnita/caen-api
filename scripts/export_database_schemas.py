"""Export runtime SQLite and PostgreSQL schema metadata as JSON.

This command is read-only with respect to the databases. It reads catalogs and
SQLite metadata only; it never queries application rows or executes DDL.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / ".ai" / "schemas"


def _load_project_environment() -> None:
    """Load simple KEY=VALUE entries from .env without printing values."""
    env_file = REPO_ROOT / ".env"
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if name:
            os.environ.setdefault(name, value)


def _sqlite_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path.resolve()


def _quote_sqlite_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _sqlite_checks(create_sql: str | None) -> list[dict[str, str]]:
    if not create_sql:
        return []
    checks: list[dict[str, str]] = []
    cursor = 0
    while True:
        match = re.search(r"\bCHECK\s*\(", create_sql[cursor:], re.I)
        if match is None:
            break
        opening = cursor + match.end() - 1
        depth = 1
        position = opening + 1
        quote: str | None = None
        while position < len(create_sql) and depth:
            char = create_sql[position]
            if quote:
                if char == quote:
                    if quote == "'" and position + 1 < len(create_sql) and create_sql[position + 1] == "'":
                        position += 2
                        continue
                    quote = None
            elif char in "'\"`":
                quote = char
            elif char == "[":
                quote = "]"
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            position += 1
        if depth == 0:
            checks.append({"expression": create_sql[opening + 1 : position - 1].strip()})
            cursor = position
        else:
            break
    return checks


def _sqlite_object(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    name = row["name"]
    kind = row["type"]
    create_sql = row["sql"]
    columns: list[dict[str, Any]] = []
    primary_key: list[dict[str, Any]] = []
    foreign_key_groups: dict[int, dict[str, Any]] = {}
    unique_constraints: list[dict[str, Any]] = []
    indexes: list[dict[str, Any]] = []
    triggers: list[dict[str, Any]] = []

    if kind == "table":
        quoted = _quote_sqlite_identifier(name)
        for col in conn.execute(f"PRAGMA table_xinfo({quoted})"):
            hidden = int(col[6])
            column = {
                "name": col[1],
                "type": col[2] or "",
                "nullable": not bool(col[3]),
                "default": col[4],
                "primary_key_position": int(col[5]),
                "generated": hidden in (2, 3),
                "hidden_code": hidden,
            }
            columns.append(column)
            if col[5]:
                primary_key.append({"column": col[1], "position": int(col[5])})

        for fk in conn.execute(f"PRAGMA foreign_key_list({quoted})"):
            group = foreign_key_groups.setdefault(
                int(fk[0]),
                {
                    "id": int(fk[0]),
                    "referenced_table": fk[2],
                    "columns": [],
                    "referenced_columns": [],
                    "on_update": fk[5],
                    "on_delete": fk[6],
                    "match": fk[7],
                },
            )
            group["columns"].append({"position": int(fk[1]), "column": fk[3]})
            group["referenced_columns"].append({"position": int(fk[1]), "column": fk[4]})

        for index_row in conn.execute(f"PRAGMA index_list({quoted})"):
            index_name = index_row[1]
            index_quoted = _quote_sqlite_identifier(index_name)
            terms = []
            for term in conn.execute(f"PRAGMA index_xinfo({index_quoted})"):
                if int(term[5]) != 1:
                    continue
                terms.append(
                    {
                        "position": int(term[0]),
                        "column": term[2],
                        "descending": bool(term[3]),
                        "collation": term[4],
                    }
                )
            index_sql_row = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name=?", (index_name,)
            ).fetchone()
            index = {
                "name": index_name,
                "unique": bool(index_row[2]),
                "origin": index_row[3],
                "partial": bool(index_row[4]),
                "terms": terms,
                "definition_sql": index_sql_row[0] if index_sql_row else None,
            }
            indexes.append(index)
            if index_row[3] == "u":
                unique_constraints.append(
                    {"name": index_name, "columns": [term["column"] for term in terms]}
                )

        for trigger_row in conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='trigger' AND tbl_name=? ORDER BY name",
            (name,),
        ):
            triggers.append({"name": trigger_row[0], "definition_sql": trigger_row[1]})

    primary_key.sort(key=lambda item: item["position"])
    autoincrement = bool(
        kind == "table"
        and create_sql
        and re.search(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", create_sql, re.I)
    )
    return {
        "schema": None,
        "name": name,
        "type": kind,
        "columns": columns,
        "primary_key": primary_key,
        "foreign_keys": list(foreign_key_groups.values()),
        "unique_constraints": unique_constraints,
        "check_constraints": _sqlite_checks(create_sql),
        "indexes": indexes,
        "triggers": triggers,
        "autoincrement": autoincrement,
        "definition_sql": create_sql,
    }


def inspect_sqlite(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise RuntimeError(f"SQLite database is unavailable: {path.name}")
    uri = path.as_uri() + "?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        version = conn.execute("SELECT sqlite_version()").fetchone()[0]
        metadata = {
            "engine": "sqlite",
            "database_name": path.name,
            "location": path.name,
            "source": "runtime introspection",
            "sqlite_version": version,
            "encoding": conn.execute("PRAGMA encoding").fetchone()[0],
            "page_size": conn.execute("PRAGMA page_size").fetchone()[0],
            "journal_mode": conn.execute("PRAGMA journal_mode").fetchone()[0],
            "user_version": conn.execute("PRAGMA user_version").fetchone()[0],
            "application_id": conn.execute("PRAGMA application_id").fetchone()[0],
            "foreign_keys_enabled_for_inspection_connection": bool(
                conn.execute("PRAGMA foreign_keys").fetchone()[0]
            ),
        }
        rows = conn.execute(
            "SELECT type, name, sql FROM sqlite_master "
            "WHERE name NOT LIKE 'sqlite_%' AND type IN ('table', 'view') "
            "ORDER BY type, name"
        ).fetchall()
        objects = [_sqlite_object(conn, row) for row in rows]
        conn.close()
    except Exception as exc:
        raise RuntimeError(
            f"Could not inspect SQLite database {path.name} ({type(exc).__name__}); "
            "verify the file is readable and any required virtual-table modules are available"
        ) from exc
    return {"metadata": metadata, "objects": objects, "sequences": [], "extensions": []}


def unselected_sqlite_files(selected_paths: list[Path]) -> list[dict[str, str]]:
    selected = {path.resolve() for path in selected_paths}
    found: list[dict[str, str]] = []
    for path in sorted(REPO_ROOT.glob("*.db")):
        resolved = path.resolve()
        if resolved in selected or not path.is_file():
            continue
        try:
            with path.open("rb") as handle:
                is_sqlite = handle.read(16) == b"SQLite format 3\x00"
        except OSError:
            continue
        if is_sqlite:
            found.append(
                {
                    "database_name": path.name,
                    "inspection_status": "not_selected",
                    "reason": "Not the configured database; pass --sqlite explicitly to export its schema.",
                }
            )
    return found


def _postgres_url() -> str:
    value = os.getenv("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is not configured in the environment or project .env file")
    for driver in ("postgresql+psycopg://", "postgresql+psycopg2://"):
        if value.startswith(driver):
            value = "postgresql://" + value[len(driver) :]
            break
    return value


def inspect_postgresql() -> dict[str, Any]:
    database_url = _postgres_url()
    try:
        conn = psycopg.connect(database_url, connect_timeout=5)
        conn.execute("SET TRANSACTION READ ONLY")
        database_name = conn.execute("SELECT current_database()").fetchone()[0]
        version = conn.execute("SHOW server_version").fetchone()[0]
        encoding = conn.execute("SHOW server_encoding").fetchone()[0]
        schemas = [
            row[0]
            for row in conn.execute(
                "SELECT nspname FROM pg_namespace "
                "WHERE nspname <> 'information_schema' AND nspname NOT LIKE 'pg_%' "
                "ORDER BY nspname"
            ).fetchall()
        ]
        objects: list[dict[str, Any]] = []
        relation_rows = conn.execute(
            """
            SELECT ns.nspname, cls.relname, cls.relkind,
                   CASE WHEN cls.relkind IN ('v', 'm') THEN pg_get_viewdef(cls.oid, true) END
            FROM pg_class cls
            JOIN pg_namespace ns ON ns.oid = cls.relnamespace
            WHERE ns.nspname <> 'information_schema' AND ns.nspname NOT LIKE 'pg_%'
              AND cls.relkind IN ('r', 'p', 'v', 'm', 'f')
            ORDER BY ns.nspname, cls.relname
            """
        ).fetchall()
        kind_names = {"r": "table", "p": "partitioned_table", "v": "view", "m": "materialized_view", "f": "foreign_table"}

        for schema_name, table_name, relkind, definition in relation_rows:
            relation = conn.execute(
                "SELECT to_regclass(%s)::oid", (f'"{schema_name}"."{table_name}"',)
            ).fetchone()[0]
            cols = conn.execute(
                """
                SELECT attr.attnum, attr.attname, pg_catalog.format_type(attr.atttypid, attr.atttypmod),
                       NOT attr.attnotnull, pg_get_expr(def.adbin, def.adrelid),
                       attr.attidentity, attr.attgenerated,
                       CASE WHEN coll.oid IS NULL THEN NULL ELSE coll.collname END
                FROM pg_attribute attr
                LEFT JOIN pg_attrdef def ON def.adrelid = attr.attrelid AND def.adnum = attr.attnum
                LEFT JOIN pg_collation coll ON coll.oid = attr.attcollation
                WHERE attr.attrelid = %s AND attr.attnum > 0 AND NOT attr.attisdropped
                ORDER BY attr.attnum
                """,
                (relation,),
            ).fetchall()
            columns = [
                {
                    "name": c[1],
                    "type": c[2],
                    "nullable": bool(c[3]),
                    "default": c[4],
                    "identity": c[5] or None,
                    "generated": c[6] or None,
                    "collation": c[7],
                }
                for c in cols
            ]
            constraints_rows = conn.execute(
                """
                SELECT conname, contype, pg_get_constraintdef(oid, true),
                       condeferrable, condeferred, convalidated
                FROM pg_constraint WHERE conrelid = %s ORDER BY conname
                """,
                (relation,),
            ).fetchall()
            constraints = [
                {
                    "name": c[0],
                    "type": {"p": "primary_key", "f": "foreign_key", "u": "unique", "c": "check", "x": "exclusion"}.get(c[1], c[1]),
                    "definition": c[2],
                    "deferrable": bool(c[3]),
                    "initially_deferred": bool(c[4]),
                    "validated": bool(c[5]),
                }
                for c in constraints_rows
            ]
            indexes = conn.execute(
                """
                SELECT idx.relname, am.amname, pg_get_indexdef(ind.indexrelid),
                       ind.indisunique, ind.indisprimary, ind.indisvalid
                FROM pg_index ind
                JOIN pg_class idx ON idx.oid = ind.indexrelid
                JOIN pg_am am ON am.oid = idx.relam
                WHERE ind.indrelid = %s ORDER BY idx.relname
                """,
                (relation,),
            ).fetchall()
            triggers = conn.execute(
                "SELECT tgname, pg_get_triggerdef(oid, true) FROM pg_trigger "
                "WHERE tgrelid = %s AND NOT tgisinternal ORDER BY tgname",
                (relation,),
            ).fetchall()
            objects.append(
                {
                    "schema": schema_name,
                    "name": table_name,
                    "type": kind_names[relkind],
                    "columns": columns,
                    "primary_key": [
                        {"name": c[0], "definition": c[2]}
                        for c in constraints_rows if c[1] == "p"
                    ],
                    "foreign_keys": [
                        {"name": c[0], "definition": c[2]}
                        for c in constraints_rows if c[1] == "f"
                    ],
                    "unique_constraints": [
                        {"name": c[0], "definition": c[2]}
                        for c in constraints_rows if c[1] == "u"
                    ],
                    "check_constraints": [
                        {"name": c[0], "expression": c[2]}
                        for c in constraints_rows if c[1] == "c"
                    ],
                    "constraints": constraints,
                    "indexes": [
                        {
                            "name": i[0],
                            "method": i[1],
                            "definition_sql": i[2],
                            "unique": bool(i[3]),
                            "primary": bool(i[4]),
                            "valid": bool(i[5]),
                        }
                        for i in indexes
                    ],
                    "triggers": [{"name": t[0], "definition_sql": t[1]} for t in triggers],
                    "definition_sql": definition,
                }
            )

        sequences = conn.execute(
            """
            SELECT ns.nspname, cls.relname, format_type(seq.seqtypid, NULL), seq.seqstart,
                   seq.seqincrement, seq.seqmin, seq.seqmax, seq.seqcache, seq.seqcycle,
                   owner_ns.nspname, owner.relname, attr.attname
            FROM pg_class cls
            JOIN pg_namespace ns ON ns.oid = cls.relnamespace
            JOIN pg_sequence seq ON seq.seqrelid = cls.oid
            LEFT JOIN pg_depend dep ON dep.objid = cls.oid AND dep.deptype IN ('a', 'i')
            LEFT JOIN pg_class owner ON owner.oid = dep.refobjid
            LEFT JOIN pg_namespace owner_ns ON owner_ns.oid = owner.relnamespace
            LEFT JOIN pg_attribute attr ON attr.attrelid = owner.oid AND attr.attnum = dep.refobjsubid
            WHERE ns.nspname <> 'information_schema' AND ns.nspname NOT LIKE 'pg_%'
            ORDER BY ns.nspname, cls.relname
            """
        ).fetchall()
        extensions = conn.execute("SELECT extname, extversion FROM pg_extension ORDER BY extname").fetchall()
        conn.close()
    except Exception as exc:
        raise RuntimeError(
            f"Could not inspect PostgreSQL schema ({type(exc).__name__}); verify database "
            "availability and catalog-read permissions (connection details are suppressed)"
        ) from exc

    return {
        "metadata": {
            "engine": "postgresql",
            "database_name": database_name,
            "source": "runtime introspection",
            "server_version": version,
            "server_encoding": encoding,
            "schemas": schemas,
        },
        "objects": objects,
        "sequences": [
            {
                "schema": s[0], "name": s[1], "type": s[2], "start": s[3],
                "increment": s[4], "minimum": s[5], "maximum": s[6],
                "cache": s[7], "cycle": bool(s[8]),
                "owned_by": {"schema": s[9], "table": s[10], "column": s[11]} if s[10] else None,
            }
            for s in sequences
        ],
        "extensions": [{"name": e[0], "version": e[1]} for e in extensions],
    }


def _write_outputs(payloads: dict[Path, dict[str, Any]]) -> None:
    temporary: list[tuple[Path, Path]] = []
    try:
        for destination, payload in payloads.items():
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="\n", dir=destination.parent,
                prefix=f".{destination.name}.", suffix=".tmp", delete=False,
            ) as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
                temporary.append((Path(handle.name), destination))
        for temp_path, destination in temporary:
            os.replace(temp_path, destination)
    finally:
        for temp_path, _ in temporary:
            if temp_path.exists():
                temp_path.unlink()


def main(argv: list[str] | None = None) -> int:
    _load_project_environment()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sqlite", action="append", type=Path,
        help="SQLite database to inspect (repeatable; defaults to SQLITE_DB or caen.db).",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)

    configured_sqlite = os.getenv("SQLITE_DB", "caen.db")
    sqlite_paths = [_sqlite_path(value) for value in (args.sqlite or [configured_sqlite])]
    sqlite_paths = list(dict.fromkeys(sqlite_paths))
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir

    try:
        inspected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        sqlite_instances = [inspect_sqlite(path) for path in sqlite_paths]
        postgres = inspect_postgresql()
        sqlite_payload = {
            "format_version": "1.0",
            "metadata": {
                "engine": "sqlite",
                "inspection_mode": "runtime",
                "generated_at_utc": inspected_at,
                "configured_by": "SQLITE_DB",
                "configured_database": Path(configured_sqlite).name,
                "other_sqlite_files_not_exported": unselected_sqlite_files(sqlite_paths),
                "limitations": [
                    "Only SQLite schema metadata was read; no application rows were queried.",
                    "SQLite foreign-key declarations are reported separately from the connection-level enforcement setting.",
                    "Generated/check expressions are exposed as declared SQL where SQLite metadata does not normalize them.",
                ],
            },
            "databases": sqlite_instances,
        }
        postgres_payload = {
            "format_version": "1.0",
            "metadata": {
                "engine": "postgresql",
                "inspection_mode": "runtime",
                "generated_at_utc": inspected_at,
                "configured_by": "DATABASE_URL from environment or project .env",
                "limitations": [
                    "Only PostgreSQL catalogs were read; no application rows were queried.",
                    "Catalog visibility is limited to objects visible to the configured database role.",
                ],
            },
            "databases": [
                {
                    "metadata": postgres["metadata"],
                    "objects": postgres["objects"],
                    "sequences": postgres["sequences"],
                    "extensions": postgres["extensions"],
                }
            ],
        }
        _write_outputs(
            {
                output_dir / "sqlite.json": sqlite_payload,
                output_dir / "postgresql.json": postgres_payload,
            }
        )
    except Exception as exc:
        print(f"Schema export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote runtime schemas: sqlite ({len(sqlite_instances)} database file(s)), PostgreSQL ({len(postgres['objects'])} objects).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
