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

