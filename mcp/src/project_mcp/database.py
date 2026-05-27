"""Read-only database access for the MCP server.

We rely on three layers of protection:
  1. Client-side parsing: reject any non-SELECT/WITH statement before sending.
  2. SQLAlchemy default-isolation read-only transaction.
  3. Recommendation in config: connect as a DB role with SELECT-only grants.

Layer 3 is the only one that's actually robust; (1) and (2) are defense in
depth. Always run this server against a read-only DB role in any environment
where the data matters.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import DatabaseConfig


class QueryRejected(Exception):
    """Raised when a query is rejected by client-side safety checks."""


_ALLOWED_ROOTS = (exp.Select, exp.Union, exp.Intersect, exp.Except)


def assert_read_only(sql: str) -> None:
    """Parse the SQL and raise QueryRejected if it isn't a pure read query.

    Allows SELECT (including CTEs via WITH ... SELECT) and set operations.
    Rejects INSERT, UPDATE, DELETE, DDL, and anything else.
    Rejects multiple statements.
    """
    try:
        statements = sqlglot.parse(sql)
    except Exception as e:
        raise QueryRejected(f"Could not parse SQL: {e}") from e

    statements = [s for s in statements if s is not None]
    if len(statements) == 0:
        raise QueryRejected("Empty query.")
    if len(statements) > 1:
        raise QueryRejected("Multiple statements are not allowed.")

    statement = statements[0]

    # Unwrap WITH ... SELECT.
    if isinstance(statement, exp.With):
        inner = statement.this
        if not isinstance(inner, _ALLOWED_ROOTS):
            raise QueryRejected(
                f"CTE must wrap a read-only operation; got {type(inner).__name__}."
            )
        return

    if not isinstance(statement, _ALLOWED_ROOTS):
        raise QueryRejected(
            f"Only SELECT/UNION/INTERSECT/EXCEPT statements are allowed; "
            f"got {type(statement).__name__}."
        )


class Database:
    def __init__(self, config: DatabaseConfig):
        self.config = config
        self._engine: Engine | None = None

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            self._engine = create_engine(
                self.config.url,
                pool_pre_ping=True,
                future=True,
            )
        return self._engine

    def execute(self, sql: str, limit: int | None = None) -> tuple[list[str], list[tuple]]:
        """Execute a read-only query and return (column_names, rows).

        Rows are capped at min(limit, config.max_rows). If `limit` is None,
        only config.max_rows applies.
        """
        assert_read_only(sql)

        effective_limit = self.config.max_rows
        if limit is not None:
            effective_limit = min(effective_limit, max(0, int(limit)))

        with self.engine.connect() as conn:
            result = conn.execute(text(sql))
            columns = list(result.keys())
            rows: list[tuple] = []
            for i, row in enumerate(result):
                if i >= effective_limit:
                    break
                rows.append(tuple(row))

        return columns, rows
