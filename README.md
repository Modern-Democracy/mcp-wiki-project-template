# Project Template

A scaffolded software development project with:

- **HTML-based wiki** (`wiki/`) — dual-audience documentation: an internal
  development wiki and a release-facing docs site, both built from the same
  hand-authored HTML and shared stylesheet.
- **Project MCP server** (`mcp/`) — a Python Model Context Protocol server
  that exposes schema introspection, read-only SQL, chart rendering, and ER
  diagram generation. Lets an LLM client bring visual representations of
  the data model and project data into conversation.
- **Canonical schema** (`schema/ddl/`) — SQL DDL as the single source of
  truth for the data model. The wiki's schema pages are generated from it.

Read [`PROJECT.md`](./PROJECT.md) for the conventions the AI authoring
agent follows when working in this template. The instructions are written
for both Claude Code and Codex-style coding agents.

## Setup

### Wiki

The wiki is static HTML. Open `wiki/index.html` in a browser, or serve the
directory with any static file server:

```bash
python3 -m http.server --directory wiki 8080
```

For a release build, copy `wiki/release/` and `wiki/shared/` into the
application's static assets. Exclude `wiki/internal/`.

### MCP server

Requirements: Python 3.11+, and `graphviz` (system binary) for ER diagrams.

```bash
cd mcp
pip install -e .
cp config.example.toml config.toml
# Edit config.toml: set database.url to your project DB connection string.
```

Register the server with your MCP client.

For Claude Desktop, add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "project": {
      "command": "project-mcp",
      "cwd": "/absolute/path/to/this/repo/mcp"
    }
  }
}
```

For Codex, register the same command and working directory in the Codex MCP
configuration used by your environment:

```toml
[mcp_servers.project]
command = "project-mcp"
cwd = "/absolute/path/to/this/repo/mcp"
```

If your Codex environment exposes MCP servers through a workspace or app
configuration instead of TOML, use the same values: command `project-mcp`
and cwd `/absolute/path/to/this/repo/mcp`.

### Database

**Connect as a read-only role.** The server enforces read-only at the SQL
parser level, but a read-only DB role is the only robust guarantee. Example:

```sql
CREATE ROLE project_mcp_reader LOGIN PASSWORD '...';
GRANT CONNECT ON DATABASE myapp_dev TO project_mcp_reader;
GRANT USAGE ON SCHEMA public TO project_mcp_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO project_mcp_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT ON TABLES TO project_mcp_reader;
```

## Working with the schema

1. Edit or add `.sql` files in `schema/ddl/`.
2. Apply changes to your database via your migrations tool (Alembic, Flyway,
   etc. — not included in the template; pick what suits your stack).
3. Call the MCP server's `generate_schema_docs` tool to refresh
   `wiki/internal/schema/`.

## What's included vs. what you add

Included: the wiki shell, the MCP server, example DDL (`users`,
`organizations`, `memberships`, `projects`, `tasks`), and a working
end-to-end demo.

You add: the application itself under `app/`, real migrations under
`schema/migrations/`, narrative documentation pages alongside the
auto-generated schema reference, and any project-specific MCP tools you
need beyond the built-in set.

## Backlog (deferred from v1)

- 3D visualizations in the MCP server (deferred; reconsider when use case
  materializes).
- Markdown source for the wiki (intentionally rejected — the wiki is
  hand-authored HTML maintained by the AI authoring agent).
