"""Project MCP server entry point.

Exposes tools for schema introspection, read-only SQL, chart rendering,
ER diagrams, and schema doc generation.

Run as:
    project-mcp                 # uses ./config.toml + env vars
    PROJECT_MCP_DATABASE_URL=... project-mcp
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
from mcp.server.fastmcp import FastMCP, Image

from .config import Config, load_config
from .database import Database, QueryRejected
from .docgen import generate as generate_docs
from .rendering import (
    render_chart,
    render_er_diagram,
    save_to_wiki_assets,
)
from .schema import Schema, load_schema


_config: Config | None = None
_db: Database | None = None


def _cfg() -> Config:
    global _config
    if _config is None:
        _config = load_config()
    return _config


def _db_handle() -> Database:
    global _db
    if _db is None:
        _db = Database(_cfg().database)
    return _db


def _load_schema_now() -> Schema:
    """Re-parse DDL on every call. Cheap, and ensures fresh results."""
    return load_schema(_cfg().paths.ddl_dir)


def _rows_to_markdown(columns: list[str], rows: list[tuple], max_rows_shown: int = 50) -> str:
    """Format query results as a Markdown table (truncated for display)."""
    if not columns:
        return "_Query returned no columns._"
    header = "| " + " | ".join(columns) + " |"
    separator = "| " + " | ".join("---" for _ in columns) + " |"
    body_rows = []
    shown = rows[:max_rows_shown]
    for row in shown:
        body_rows.append("| " + " | ".join(_format_cell(v) for v in row) + " |")
    table = "\n".join([header, separator, *body_rows])
    if len(rows) > max_rows_shown:
        table += f"\n\n_Showing first {max_rows_shown} of {len(rows)} rows._"
    else:
        table += f"\n\n_{len(rows)} row(s)._"
    return table


def _format_cell(value: Any) -> str:
    if value is None:
        return "_NULL_"
    s = str(value)
    if len(s) > 80:
        s = s[:77] + "..."
    return s.replace("|", "\\|").replace("\n", " ")


# ---------------------------------------------------------------------------
# MCP server definition
# ---------------------------------------------------------------------------

mcp = FastMCP("project-mcp")


@mcp.tool()
def list_tables() -> str:
    """List all tables defined in the project's DDL.

    Returns a JSON object with table names, column counts, and source files.
    """
    schema = _load_schema_now()
    payload = {
        "tables": [
            {
                "name": t.name,
                "columns": len(t.columns),
                "primary_key": t.primary_key,
                "foreign_keys": len(t.foreign_keys),
                "source_file": t.source_file,
            }
            for t in (schema.tables[name] for name in schema.table_names())
        ],
        "ddl_dir": str(_cfg().paths.ddl_dir),
    }
    return json.dumps(payload, indent=2)


@mcp.tool()
def describe_table(name: str) -> str:
    """Return full schema details for a single table.

    Args:
        name: Table name (case-insensitive).
    """
    schema = _load_schema_now()
    table = schema.table(name.lower())
    if table is None:
        return json.dumps({"error": f"Table '{name}' not found.", "available": schema.table_names()})

    return json.dumps(
        {
            "name": table.name,
            "source_file": table.source_file,
            "primary_key": table.primary_key,
            "columns": [
                {
                    "name": c.name,
                    "type": c.type,
                    "nullable": c.nullable,
                    "primary_key": c.primary_key,
                    "default": c.default,
                    "comment": c.comment,
                }
                for c in table.columns
            ],
            "foreign_keys": [
                {
                    "columns": fk.columns,
                    "references": {"table": fk.ref_table, "columns": fk.ref_columns},
                    "on_delete": fk.on_delete,
                    "on_update": fk.on_update,
                }
                for fk in table.foreign_keys
            ],
            "unique_constraints": table.unique_constraints,
        },
        indent=2,
    )


@mcp.tool()
def query(sql: str, limit: int = 100) -> str:
    """Execute a read-only SQL query against the project database.

    Only SELECT/WITH/UNION/INTERSECT/EXCEPT statements are allowed.
    Results are returned as a Markdown table.

    Args:
        sql: The SQL query to run. Must be a single read-only statement.
        limit: Maximum rows to return (capped by server config).
    """
    try:
        columns, rows = _db_handle().execute(sql, limit=limit)
    except QueryRejected as e:
        return f"**Query rejected:** {e}"
    except Exception as e:
        return f"**Query failed:** {type(e).__name__}: {e}"
    return _rows_to_markdown(columns, rows)


@mcp.tool()
def chart(
    sql: str,
    x: str | None = None,
    y: str | list[str] | None = None,
    kind: str = "bar",
    title: str | None = None,
    save_to_wiki: bool = False,
    save_as: str | None = None,
) -> Image:
    """Run a SQL query and render the result as a chart.

    Args:
        sql: Read-only SQL query.
        x: Column name for the x-axis (optional; uses row index if omitted).
        y: Column name(s) for the y-axis.
        kind: One of "bar", "line", "scatter", "hist", "pie", "area".
        title: Optional chart title.
        save_to_wiki: If true, also persist the PNG to wiki/shared/assets/.
        save_as: Filename when save_to_wiki=True (defaults to a timestamped name).

    Raises:
        ValueError: If the query is rejected, fails, or the chart cannot be
            rendered. The exception message is surfaced to the MCP client.
    """
    try:
        columns, rows = _db_handle().execute(sql)
    except QueryRejected as e:
        raise ValueError(f"Query rejected: {e}") from e
    except Exception as e:
        raise ValueError(f"Query failed: {type(e).__name__}: {e}") from e

    df = pd.DataFrame(rows, columns=columns)
    png_bytes = render_chart(
        df, x=x, y=y, kind=kind, title=title, config=_cfg().rendering  # type: ignore[arg-type]
    )

    if save_to_wiki:
        from datetime import datetime, timezone
        filename = save_as or f"chart-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.png"
        save_to_wiki_assets(png_bytes, _cfg().paths.wiki_dir, filename)

    return Image(data=png_bytes, format="png")


@mcp.tool()
def er_diagram(
    tables: list[str] | None = None,
    save_to_wiki: bool = False,
    save_as: str | None = None,
) -> Image:
    """Render an ER diagram of the project schema.

    Args:
        tables: Optional list of table names to include. If omitted, all tables.
                FK target tables are pulled in automatically for context.
        save_to_wiki: If true, also persist the PNG to wiki/shared/assets/.
        save_as: Filename when save_to_wiki=True.

    Raises:
        ValueError: If the diagram cannot be rendered.
    """
    schema = _load_schema_now()
    if not schema.tables:
        raise ValueError(f"No tables found in {_cfg().paths.ddl_dir}.")
    png_bytes = render_er_diagram(schema, tables=tables)

    if save_to_wiki:
        from datetime import datetime, timezone
        filename = save_as or f"er-diagram-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.png"
        save_to_wiki_assets(png_bytes, _cfg().paths.wiki_dir, filename)

    return Image(data=png_bytes, format="png")


@mcp.tool()
def generate_schema_docs() -> str:
    """Regenerate the auto-generated HTML schema pages under
    wiki/internal/schema/.

    Reads DDL from the configured directory and writes one index page plus one
    page per table. Existing auto-generated pages are overwritten.
    """
    schema = _load_schema_now()
    if not schema.tables:
        return f"No tables found in {_cfg().paths.ddl_dir}. Nothing generated."

    written = generate_docs(schema, _cfg().paths.wiki_dir)
    return json.dumps(
        {
            "tables": len(schema.tables),
            "files_written": len(written),
            "paths": [str(p.relative_to(_cfg().paths.wiki_dir.parent)) for p in written],
        },
        indent=2,
    )


def main() -> None:
    """Entry point for the `project-mcp` console script."""
    mcp.run()


if __name__ == "__main__":
    main()
