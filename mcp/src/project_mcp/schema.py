"""DDL parsing and schema introspection.

The canonical schema source of truth is the set of `.sql` files in the
configured DDL directory. We parse them with sqlglot to extract a structured
model that other tools (table listing, ER diagrams, schema doc generation)
operate on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import sqlglot
from sqlglot import exp


@dataclass
class Column:
    name: str
    type: str
    nullable: bool = True
    primary_key: bool = False
    unique: bool = False
    default: str | None = None
    comment: str | None = None


@dataclass
class ForeignKey:
    columns: list[str]
    ref_table: str
    ref_columns: list[str]
    on_delete: str | None = None
    on_update: str | None = None


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    primary_key: list[str] = field(default_factory=list)
    foreign_keys: list[ForeignKey] = field(default_factory=list)
    unique_constraints: list[list[str]] = field(default_factory=list)
    source_file: str | None = None


@dataclass
class Schema:
    tables: dict[str, Table] = field(default_factory=dict)

    def table(self, name: str) -> Table | None:
        return self.tables.get(name)

    def table_names(self) -> list[str]:
        return sorted(self.tables.keys())


def _norm(name: str | None) -> str:
    if name is None:
        return ""
    return name.strip().strip('"').strip("`").strip("[").strip("]").lower()


def _parse_options(options: list[str] | None) -> tuple[str | None, str | None]:
    """Extract ON DELETE / ON UPDATE clauses from a Reference's options list.

    sqlglot stores them as raw strings like "ON DELETE CASCADE".
    """
    on_delete = None
    on_update = None
    for opt in options or []:
        upper = opt.upper()
        if upper.startswith("ON DELETE "):
            on_delete = opt[len("ON DELETE "):].strip()
        elif upper.startswith("ON UPDATE "):
            on_update = opt[len("ON UPDATE "):].strip()
    return on_delete, on_update


def _column_from_def(col_def: exp.ColumnDef) -> Column:
    name = _norm(col_def.name)
    col_type = col_def.args.get("kind")
    type_str = col_type.sql(dialect="postgres") if col_type else "UNKNOWN"

    nullable = True
    primary_key = False
    unique = False
    default = None
    comment = None

    for constraint in col_def.args.get("constraints") or []:
        kind = constraint.args.get("kind")
        if isinstance(kind, exp.NotNullColumnConstraint):
            nullable = False
        elif isinstance(kind, exp.PrimaryKeyColumnConstraint):
            primary_key = True
            nullable = False
        elif isinstance(kind, exp.UniqueColumnConstraint):
            unique = True
        elif isinstance(kind, exp.DefaultColumnConstraint):
            default_expr = kind.args.get("this")
            default = default_expr.sql(dialect="postgres") if default_expr else None
        elif isinstance(kind, exp.CommentColumnConstraint):
            comment_expr = kind.args.get("this")
            if comment_expr is not None:
                comment = (
                    comment_expr.this if hasattr(comment_expr, "this") else str(comment_expr)
                )

    return Column(
        name=name,
        type=type_str,
        nullable=nullable,
        primary_key=primary_key,
        unique=unique,
        default=default,
        comment=comment,
    )


def _parse_foreign_key(fk_node: exp.ForeignKey) -> ForeignKey | None:
    cols = [_norm(c.name) for c in fk_node.expressions]
    ref = fk_node.args.get("reference")
    if not isinstance(ref, exp.Reference):
        return None

    ref_inner = ref.this
    ref_table = ""
    ref_columns: list[str] = []
    if isinstance(ref_inner, exp.Schema):
        # REFERENCES users (id) — Schema wraps Table + column list.
        ref_table_node = ref_inner.this
        ref_table = _norm(ref_table_node.name if hasattr(ref_table_node, "name") else None)
        ref_columns = [_norm(c.name) for c in ref_inner.expressions]
    elif isinstance(ref_inner, exp.Table):
        # REFERENCES users — no column list, FK targets the PK.
        ref_table = _norm(ref_inner.name)

    on_delete, on_update = _parse_options(ref.args.get("options"))

    return ForeignKey(
        columns=cols,
        ref_table=ref_table,
        ref_columns=ref_columns,
        on_delete=on_delete,
        on_update=on_update,
    )


def _parse_create_table(node: exp.Create, source_file: str) -> Table | None:
    if node.args.get("kind") != "TABLE":
        return None
    if not isinstance(node.this, exp.Schema):
        return None

    schema_node = node.this
    table_ident = schema_node.this  # exp.Table
    if not hasattr(table_ident, "name"):
        return None
    table_name = _norm(table_ident.name)
    if not table_name:
        return None

    table = Table(name=table_name, source_file=source_file)

    for expression in schema_node.expressions:
        if isinstance(expression, exp.ColumnDef):
            table.columns.append(_column_from_def(expression))
        elif isinstance(expression, exp.PrimaryKey):
            table.primary_key = [_norm(c.name) for c in expression.expressions]
        elif isinstance(expression, exp.ForeignKey):
            fk = _parse_foreign_key(expression)
            if fk is not None:
                table.foreign_keys.append(fk)

    # Promote inline primary-key columns if a table-level PRIMARY KEY isn't set.
    if not table.primary_key:
        table.primary_key = [c.name for c in table.columns if c.primary_key]

    # Promote inline UNIQUE columns to single-column unique constraints.
    for c in table.columns:
        if c.unique and [c.name] not in table.unique_constraints:
            table.unique_constraints.append([c.name])

    return table


def load_schema(ddl_dir: Path) -> Schema:
    """Parse all `.sql` files in `ddl_dir` and return a Schema."""
    schema = Schema()
    if not ddl_dir.exists():
        return schema

    sql_files = sorted(ddl_dir.glob("**/*.sql"))
    for sql_path in sql_files:
        sql_text = sql_path.read_text(encoding="utf-8")
        try:
            parsed = sqlglot.parse(sql_text, dialect="postgres")
        except Exception:
            parsed = sqlglot.parse(sql_text)

        for statement in parsed:
            if isinstance(statement, exp.Create):
                table = _parse_create_table(statement, source_file=sql_path.name)
                if table is not None:
                    schema.tables[table.name] = table

    return schema
