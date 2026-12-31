CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE users (
    id INTEGER NOT NULL AUTO_INCREMENT,
    username VARCHAR(64) NOT NULL,
    email VARCHAR(254) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    nickname VARCHAR(64),
    avatar VARCHAR(512),
    `role` VARCHAR(24) NOT NULL DEFAULT 'user',
    is_active BOOL NOT NULL DEFAULT true,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    UNIQUE (username),
    UNIQUE (email)
)CHARSET=utf8mb4;

CREATE TABLE user_settings (
    user_id INTEGER NOT NULL,
    theme VARCHAR(16) NOT NULL DEFAULT 'light',
    language VARCHAR(16) NOT NULL DEFAULT 'zh-CN',
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)CHARSET=utf8mb4;

INSERT INTO alembic_version (version_num) VALUES ('0001');

-- Running upgrade 0001 -> 0002

ALTER TABLE users ADD COLUMN bio VARCHAR(300);

ALTER TABLE users ADD COLUMN last_login_at DATETIME;

ALTER TABLE user_settings ADD COLUMN compact BOOL NOT NULL DEFAULT false;

CREATE TABLE user_sessions (
    id VARCHAR(32) NOT NULL,
    user_id INTEGER NOT NULL,
    digest VARCHAR(64) NOT NULL,
    remember BOOL NOT NULL,
    expires_at DATETIME NOT NULL,
    revoked_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    last_used_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (digest)
)CHARSET=utf8mb4;

CREATE INDEX ix_session_owner ON user_sessions (user_id, revoked_at);

CREATE INDEX ix_session_expiry ON user_sessions (expires_at);

UPDATE alembic_version SET version_num='0002' WHERE alembic_version.version_num = '0001';

-- Running upgrade 0002 -> 0003

CREATE TABLE folders (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    name VARCHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (user_id, id),
    UNIQUE (user_id, name)
)CHARSET=utf8mb4;

CREATE TABLE tags (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    name VARCHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (user_id, id),
    UNIQUE (user_id, name)
)CHARSET=utf8mb4;

CREATE TABLE papers (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    folder_id INTEGER,
    title VARCHAR(512) NOT NULL,
    authors VARCHAR(1024),
    year INTEGER,
    venue VARCHAR(512),
    doi VARCHAR(255),
    abstract TEXT,
    filename VARCHAR(255) NOT NULL,
    storage_key VARCHAR(36) NOT NULL,
    size INTEGER NOT NULL,
    pages INTEGER NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    favorite BOOL NOT NULL DEFAULT false,
    deleted_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id, folder_id) REFERENCES folders (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (user_id, id),
    CONSTRAINT uq_paper_content UNIQUE (user_id, sha256)
)CHARSET=utf8mb4;

CREATE INDEX ix_library_folder ON papers (user_id, folder_id, deleted_at);

CREATE INDEX ix_library_star ON papers (user_id, deleted_at, favorite);

CREATE INDEX ix_library_updated ON papers (user_id, deleted_at, updated_at, id);

CREATE TABLE paper_tags (
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    tag_id INTEGER NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, paper_id, tag_id),
    FOREIGN KEY(user_id, paper_id) REFERENCES papers (user_id, id) ON DELETE CASCADE,
    FOREIGN KEY(user_id, tag_id) REFERENCES tags (user_id, id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE INDEX ix_tag_papers ON paper_tags (user_id, tag_id, paper_id);

UPDATE alembic_version SET version_num='0003' WHERE alembic_version.version_num = '0002';

-- Running upgrade 0003 -> 0004

CREATE TABLE annotations (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    page INTEGER NOT NULL,
    rects JSON NOT NULL,
    quote TEXT NOT NULL,
    note TEXT NOT NULL,
    color VARCHAR(12) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id, paper_id) REFERENCES papers (user_id, id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE INDEX ix_annotation_page ON annotations (user_id, paper_id, page, id);

CREATE TABLE reading_progress (
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    page INTEGER NOT NULL,
    position FLOAT NOT NULL,
    mode VARCHAR(10) NOT NULL,
    zoom FLOAT NOT NULL,
    rotation INTEGER NOT NULL,
    last_read DATETIME(6) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, paper_id),
    FOREIGN KEY(user_id, paper_id) REFERENCES papers (user_id, id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE INDEX ix_recent_reading ON reading_progress (user_id, last_read, paper_id);

UPDATE alembic_version SET version_num='0004' WHERE alembic_version.version_num = '0003';

-- Running upgrade 0004 -> 0005

CREATE TABLE ai_call_logs (
    request_id VARCHAR(32) NOT NULL,
    user_id INTEGER NOT NULL,
    action VARCHAR(16) NOT NULL,
    requested_model VARCHAR(96) NOT NULL,
    model VARCHAR(96),
    started_at DATETIME(6) NOT NULL,
    ended_at DATETIME(6),
    first_ms INTEGER,
    elapsed_ms INTEGER,
    input_tokens INTEGER,
    output_tokens INTEGER,
    total_tokens INTEGER,
    status VARCHAR(16) NOT NULL,
    error VARCHAR(32),
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (request_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE INDEX ix_ai_owner_time ON ai_call_logs (user_id, started_at);

CREATE INDEX ix_ai_state_time ON ai_call_logs (status, started_at);

CREATE INDEX ix_ai_time ON ai_call_logs (started_at);

UPDATE alembic_version SET version_num='0005' WHERE alembic_version.version_num = '0004';
