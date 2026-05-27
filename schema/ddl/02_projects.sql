CREATE TABLE projects (
    id              BIGINT       PRIMARY KEY,
    organization_id BIGINT       NOT NULL,
    name            VARCHAR(200) NOT NULL,
    description     TEXT,
    created_by      BIGINT       NOT NULL,
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    archived_at     TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE tasks (
    id           BIGINT       PRIMARY KEY,
    project_id   BIGINT       NOT NULL,
    title        VARCHAR(300) NOT NULL,
    description  TEXT,
    status       VARCHAR(20)  NOT NULL DEFAULT 'open',
    priority     INTEGER      NOT NULL DEFAULT 0,
    assignee_id  BIGINT,
    created_at   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (assignee_id) REFERENCES users(id) ON DELETE SET NULL
);
