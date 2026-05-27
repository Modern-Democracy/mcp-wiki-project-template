"""Rendering: charts (matplotlib) and ER diagrams (graphviz).

All renders return raw PNG bytes. The server wraps them in MCP image content
blocks. Optionally, the same bytes can be persisted to
`wiki/shared/assets/` via the save_to_wiki parameter on tool calls.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Literal

import matplotlib

matplotlib.use("Agg")  # Server-side rendering, no display required.

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .config import RenderingConfig  # noqa: E402
from .schema import Schema  # noqa: E402


ChartKind = Literal["bar", "line", "scatter", "hist", "pie", "area"]


def render_chart(
    df: pd.DataFrame,
    *,
    x: str | None,
    y: str | list[str] | None,
    kind: ChartKind = "bar",
    title: str | None = None,
    config: RenderingConfig,
) -> bytes:
    """Render a chart from a DataFrame and return PNG bytes."""
    if df.empty:
        raise ValueError("Cannot render chart: query returned no rows.")

    plt.style.use(config.chart_style)
    fig, ax = plt.subplots(figsize=config.figure_size, dpi=config.dpi)

    if kind == "hist":
        if y is None:
            raise ValueError("`hist` requires `y` (column to bin).")
        cols = [y] if isinstance(y, str) else y
        df[cols].plot.hist(ax=ax, alpha=0.7, bins=30)
    elif kind == "pie":
        if x is None or y is None or isinstance(y, list):
            raise ValueError("`pie` requires `x` (labels) and a single `y` (values).")
        df.set_index(x)[y].plot.pie(ax=ax, autopct="%1.1f%%")
        ax.set_ylabel("")
    elif kind == "scatter":
        if x is None or y is None or isinstance(y, list):
            raise ValueError("`scatter` requires `x` and a single `y`.")
        df.plot.scatter(x=x, y=y, ax=ax)
    else:
        # bar, line, area: x optional (uses index), y can be list.
        plot_method = getattr(df.set_index(x) if x else df, "plot")
        getattr(plot_method, kind)(y=y, ax=ax)

    if title:
        ax.set_title(title, fontsize=13, weight="semibold")
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=config.dpi, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def render_er_diagram(
    schema: Schema,
    *,
    tables: list[str] | None = None,
) -> bytes:
    """Render an ER diagram of the schema as PNG bytes via graphviz.

    If `tables` is None, all tables are included. Otherwise only the named
    tables (plus FK targets, for context) are shown.
    """
    import graphviz

    selected = set(tables) if tables else set(schema.tables.keys())
    # Include FK targets even if not explicitly requested, so edges resolve.
    if tables:
        for t_name in list(selected):
            t = schema.tables.get(t_name)
            if t is None:
                continue
            for fk in t.foreign_keys:
                selected.add(fk.ref_table)

    dot = graphviz.Digraph("er", format="png")
    dot.attr(rankdir="LR", fontname="Helvetica", bgcolor="white")
    dot.attr("node", shape="plaintext", fontname="Helvetica")
    dot.attr("edge", fontname="Helvetica", fontsize="10", arrowhead="crow")

    for table_name in sorted(selected):
        table = schema.tables.get(table_name)
        if table is None:
            continue
        rows = [
            f'<TR><TD BGCOLOR="#2c3e50"><FONT COLOR="white"><B>{table.name}</B></FONT></TD></TR>'
        ]
        for col in table.columns:
            marker = ""
            if col.name in table.primary_key:
                marker = "🔑 "
            elif any(col.name in fk.columns for fk in table.foreign_keys):
                marker = "🔗 "
            null_marker = "" if col.nullable else " *"
            rows.append(
                f'<TR><TD ALIGN="LEFT">{marker}{col.name}'
                f' <FONT COLOR="#7f8c8d">{col.type}{null_marker}</FONT></TD></TR>'
            )
        label = (
            '<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="4">'
            + "".join(rows)
            + "</TABLE>>"
        )
        dot.node(table.name, label=label)

    for table_name in sorted(selected):
        table = schema.tables.get(table_name)
        if table is None:
            continue
        for fk in table.foreign_keys:
            if fk.ref_table in selected:
                edge_label = (
                    f"{','.join(fk.columns)} → {','.join(fk.ref_columns)}"
                    if fk.ref_columns
                    else ",".join(fk.columns)
                )
                dot.edge(table.name, fk.ref_table, label=edge_label)

    return dot.pipe(format="png")


def save_to_wiki_assets(png_bytes: bytes, wiki_dir: Path, filename: str) -> Path:
    """Persist a rendered PNG into `wiki/shared/assets/`. Returns the path."""
    assets_dir = wiki_dir / "shared" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    out_path = assets_dir / filename
    out_path.write_bytes(png_bytes)
    return out_path
