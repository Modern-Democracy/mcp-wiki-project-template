-- Example DDL for the project template.
-- This is the *canonical source of truth* for the project's data model.
-- The MCP server's introspection tools, ER diagram, and schema doc generator
-- all read from .sql files in this directory.
--
-- Conventions:
--   - One logical bounded context per file (users.sql, orders.sql, ...).
--   - Use standard SQL types; project_mcp parses with the postgres dialect
--     by default. Other dialects work but are less precise.
--   - Add COMMENT columns where the semantics aren't obvious.

CREATE TABLE users (
    id            BIGINT       PRIMARY KEY,
    email         VARCHAR(255) NOT NULL UNIQUE,
    display_name  VARCHAR(100) NOT NULL,
    created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status        VARCHAR(20)  NOT NULL DEFAULT 'active'
);

CREATE TABLE organizations (
    id          BIGINT       PRIMARY KEY,
    name        VARCHAR(200) NOT NULL,
    slug        VARCHAR(100) NOT NULL UNIQUE,
    created_at  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE memberships (
    user_id          BIGINT       NOT NULL,
    organization_id  BIGINT       NOT NULL,
    role             VARCHAR(20)  NOT NULL DEFAULT 'member',
    joined_at        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, organization_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE
);
