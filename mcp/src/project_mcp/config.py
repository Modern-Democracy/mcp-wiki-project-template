"""Configuration loading for the project MCP server.

Resolution order (highest precedence first):
  1. Environment variables (PROJECT_MCP_DATABASE_URL, PROJECT_MCP_DDL_DIR, ...)
  2. config.toml in the working directory
  3. Defaults defined here
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DatabaseConfig:
    url: str = "sqlite:///./dev.db"
    max_rows: int = 1000
    query_timeout_seconds: int = 10


@dataclass
class PathsConfig:
    ddl_dir: Path = field(default_factory=lambda: Path("../schema/ddl"))
    wiki_dir: Path = field(default_factory=lambda: Path("../wiki"))


@dataclass
class RenderingConfig:
    chart_style: str = "seaborn-v0_8-whitegrid"
    figure_size: tuple[float, float] = (8.0, 5.0)
    dpi: int = 120


@dataclass
class Config:
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    rendering: RenderingConfig = field(default_factory=RenderingConfig)


def load_config(config_path: Path | None = None) -> Config:
    """Load configuration from TOML file and environment variables."""
    cfg = Config()

    # Load from TOML if present.
    if config_path is None:
        candidate = Path.cwd() / "config.toml"
        if candidate.exists():
            config_path = candidate

    if config_path is not None and config_path.exists():
        with open(config_path, "rb") as f:
            data = tomllib.load(f)

        if "database" in data:
            db = data["database"]
            cfg.database = DatabaseConfig(
                url=db.get("url", cfg.database.url),
                max_rows=db.get("max_rows", cfg.database.max_rows),
                query_timeout_seconds=db.get(
                    "query_timeout_seconds", cfg.database.query_timeout_seconds
                ),
            )

        if "paths" in data:
            paths = data["paths"]
            base = config_path.parent
            cfg.paths = PathsConfig(
                ddl_dir=(base / paths.get("ddl_dir", cfg.paths.ddl_dir)).resolve(),
                wiki_dir=(base / paths.get("wiki_dir", cfg.paths.wiki_dir)).resolve(),
            )

        if "rendering" in data:
            r = data["rendering"]
            fig = r.get("figure_size", list(cfg.rendering.figure_size))
            cfg.rendering = RenderingConfig(
                chart_style=r.get("chart_style", cfg.rendering.chart_style),
                figure_size=(float(fig[0]), float(fig[1])),
                dpi=r.get("dpi", cfg.rendering.dpi),
            )

    # Environment variable overrides.
    if v := os.environ.get("PROJECT_MCP_DATABASE_URL"):
        cfg.database.url = v
    if v := os.environ.get("PROJECT_MCP_DDL_DIR"):
        cfg.paths.ddl_dir = Path(v).resolve()
    if v := os.environ.get("PROJECT_MCP_WIKI_DIR"):
        cfg.paths.wiki_dir = Path(v).resolve()
    if v := os.environ.get("PROJECT_MCP_MAX_ROWS"):
        cfg.database.max_rows = int(v)

    return cfg
