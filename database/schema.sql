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

