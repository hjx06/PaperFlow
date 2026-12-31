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

-- Running upgrade 0005 -> 0006

CREATE TABLE index_jobs (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    sha VARCHAR(64) NOT NULL,
    strategy VARCHAR(96) NOT NULL,
    model VARCHAR(128) NOT NULL,
    dimension INTEGER NOT NULL,
    metric VARCHAR(16) NOT NULL,
    status VARCHAR(24) NOT NULL,
    active BOOL NOT NULL,
    cleanup BOOL NOT NULL,
    done INTEGER NOT NULL,
    total INTEGER NOT NULL,
    skipped INTEGER NOT NULL,
    chunks INTEGER NOT NULL,
    error VARCHAR(160),
    started_at DATETIME,
    ended_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id, paper_id) REFERENCES papers (user_id, id) ON DELETE CASCADE,
    UNIQUE (user_id, paper_id, id)
)CHARSET=utf8mb4;

CREATE INDEX ix_jobs_active ON index_jobs (user_id, active, paper_id);

CREATE INDEX ix_jobs_state ON index_jobs (status, id);

CREATE TABLE paper_chunks (
    id VARCHAR(32) NOT NULL,
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    page INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    section VARCHAR(255),
    text TEXT NOT NULL,
    normalized TEXT NOT NULL,
    mapping JSON NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id, paper_id, version) REFERENCES index_jobs (user_id, paper_id, id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE INDEX ix_chunks_job ON paper_chunks (version);

CREATE INDEX ix_chunks_version ON paper_chunks (user_id, paper_id, version, page, ordinal);

UPDATE alembic_version SET version_num='0006' WHERE alembic_version.version_num = '0005';

-- Running upgrade 0006 -> 0007

CREATE TABLE chat_sessions (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    title VARCHAR(100) NOT NULL,
    scope JSON NOT NULL,
    mode VARCHAR(12) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (user_id, id)
)CHARSET=utf8mb4;

CREATE INDEX ix_chat_recent ON chat_sessions (user_id, updated_at);

CREATE TABLE chat_messages (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    chat_id INTEGER NOT NULL,
    `role` VARCHAR(12) NOT NULL,
    content TEXT NOT NULL,
    status VARCHAR(16) NOT NULL,
    context JSON NOT NULL,
    ticket VARCHAR(32),
    expires DATETIME,
    request_id VARCHAR(32),
    warning VARCHAR(200),
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(request_id) REFERENCES ai_call_logs (request_id) ON DELETE SET NULL,
    FOREIGN KEY(user_id, chat_id) REFERENCES chat_sessions (user_id, id) ON DELETE CASCADE,
    UNIQUE (request_id),
    UNIQUE (ticket)
)CHARSET=utf8mb4;

CREATE INDEX ix_chat_order ON chat_messages (user_id, chat_id, id);

CREATE TABLE message_citations (
    message_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    chunk_id VARCHAR(32) NOT NULL,
    version INTEGER NOT NULL,
    page INTEGER NOT NULL,
    digest VARCHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (message_id, number),
    FOREIGN KEY(message_id) REFERENCES chat_messages (id) ON DELETE CASCADE
)CHARSET=utf8mb4;

UPDATE alembic_version SET version_num='0007' WHERE alembic_version.version_num = '0006';

-- Running upgrade 0007 -> 0008

CREATE TABLE paper_reviews (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    schema_version INTEGER NOT NULL,
    state VARCHAR(16) NOT NULL,
    ticket VARCHAR(32),
    expires DATETIME,
    request_id VARCHAR(32),
    model VARCHAR(96),
    sources JSON NOT NULL,
    coverage JSON NOT NULL,
    report JSON,
    tree JSON,
    revision INTEGER NOT NULL,
    error VARCHAR(160),
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(request_id) REFERENCES ai_call_logs (request_id) ON DELETE SET NULL,
    FOREIGN KEY(user_id, paper_id) REFERENCES papers (user_id, id) ON DELETE CASCADE,
    UNIQUE (request_id),
    UNIQUE (ticket)
)CHARSET=utf8mb4;

CREATE INDEX ix_review_expiry ON paper_reviews (state, expires);

CREATE INDEX ix_review_history ON paper_reviews (user_id, paper_id, id);

UPDATE alembic_version SET version_num='0008' WHERE alembic_version.version_num = '0007';

-- Running upgrade 0008 -> 0009

CREATE TABLE comparison_runs (
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    title VARCHAR(120) NOT NULL,
    question VARCHAR(300) NOT NULL,
    dimensions JSON NOT NULL,
    size INTEGER NOT NULL,
    state VARCHAR(16) NOT NULL,
    ticket VARCHAR(32),
    expires DATETIME,
    offer JSON,
    request_id VARCHAR(32),
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(request_id) REFERENCES ai_call_logs (request_id) ON DELETE SET NULL,
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (request_id),
    UNIQUE (ticket),
    UNIQUE (user_id, id)
)CHARSET=utf8mb4;

CREATE INDEX ix_comparison_history ON comparison_runs (user_id, updated_at, id);

CREATE TABLE comparison_members (
    run_id INTEGER NOT NULL,
    letter VARCHAR(1) NOT NULL,
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    review_id INTEGER,
    version INTEGER NOT NULL,
    mode VARCHAR(12) NOT NULL,
    sources JSON NOT NULL,
    analysis JSON,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, letter),
    FOREIGN KEY(user_id, paper_id) REFERENCES papers (user_id, id) ON DELETE CASCADE,
    FOREIGN KEY(user_id, run_id) REFERENCES comparison_runs (user_id, id) ON DELETE CASCADE,
    UNIQUE (run_id, paper_id)
)CHARSET=utf8mb4;

CREATE INDEX ix_member_owner_run ON comparison_members (user_id, run_id);

UPDATE alembic_version SET version_num='0009' WHERE alembic_version.version_num = '0008';

-- Running upgrade 0009 -> 0010

CREATE TABLE note_topics (
    name VARCHAR(64) NOT NULL,
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (user_id, name)
)CHARSET=utf8mb4;

CREATE TABLE syntheses (
    revision INTEGER NOT NULL,
    title VARCHAR(150) NOT NULL,
    state VARCHAR(16) NOT NULL,
    ticket VARCHAR(32),
    expires DATETIME,
    offer JSON,
    request_id VARCHAR(32),
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (request_id),
    UNIQUE (ticket)
)CHARSET=utf8mb4;

CREATE INDEX ix_writing_recent ON syntheses (user_id, updated_at);

CREATE TABLE research_notes (
    title VARCHAR(150) NOT NULL,
    body TEXT NOT NULL,
    summary TEXT NOT NULL,
    edited BOOL NOT NULL,
    favorite BOOL NOT NULL,
    deleted BOOL NOT NULL,
    tags JSON NOT NULL,
    refs JSON NOT NULL,
    topic INTEGER,
    revision INTEGER NOT NULL,
    id INTEGER NOT NULL AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (id),
    FOREIGN KEY(topic) REFERENCES note_topics (id) ON DELETE SET NULL,
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE INDEX ix_notes_recent ON research_notes (user_id, deleted, updated_at, id);

CREATE TABLE synthesis_versions (
    draft_id INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    label VARCHAR(80) NOT NULL,
    content JSON NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (draft_id, revision),
    FOREIGN KEY(draft_id) REFERENCES syntheses (id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE TABLE research_sources (
    `key` VARCHAR(32) NOT NULL,
    user_id INTEGER NOT NULL,
    paper_id INTEGER NOT NULL,
    kind VARCHAR(16) NOT NULL,
    parent INTEGER NOT NULL,
    code VARCHAR(40) NOT NULL,
    locator JSON NOT NULL,
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (`key`),
    FOREIGN KEY(user_id, paper_id) REFERENCES papers (user_id, id) ON DELETE CASCADE
)CHARSET=utf8mb4;

CREATE INDEX ix_source_paper ON research_sources (user_id, paper_id);

UPDATE alembic_version SET version_num='0010' WHERE alembic_version.version_num = '0009';

-- Running upgrade 0010 -> 0011

CREATE TABLE admin_events (
    request_id VARCHAR(32) NOT NULL,
    actor INTEGER NOT NULL,
    target BIGINT NOT NULL,
    action VARCHAR(12) NOT NULL,
    result VARCHAR(12) NOT NULL,
    error VARCHAR(16),
    created_at DATETIME NOT NULL DEFAULT now(),
    updated_at DATETIME NOT NULL DEFAULT now(),
    PRIMARY KEY (request_id)
)CHARSET=utf8mb4;

CREATE INDEX ix_events_time ON admin_events (created_at, request_id);

UPDATE alembic_version SET version_num='0011' WHERE alembic_version.version_num = '0010';
