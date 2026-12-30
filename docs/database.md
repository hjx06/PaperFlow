# MySQL 8 数据结构

初始版本 0001，当前版本 0002。项目库 paperflow 使用 utf8mb4，Alembic 管理 alembic_version。database/schema.sql 由离线迁移生成，供审阅，避免与在线升级重复执行。

|users 字段|类型|约束或用途|
|---|---|---|
|id|INT|自增主键|
|username|VARCHAR(64)|必填，唯一|
|email|VARCHAR(254)|必填，唯一|
|password_hash|VARCHAR(255)|必填，仅保存哈希|
|nickname|VARCHAR(64)|可空|
|avatar|VARCHAR(512)|可空，头像路径|
|role|VARCHAR(24)|默认 user，管理员检查值为 admin|
|is_active|BOOLEAN|默认真|
|bio|VARCHAR(300)|可空，个人简介|
|last_login_at|DATETIME|可空，最近成功登录的 UTC 时间|

|user_settings 字段|类型|约束或用途|
|---|---|---|
|user_id|INT|主键兼外键，关联 users.id，级联删除|
|theme|VARCHAR(16)|默认 light|
|language|VARCHAR(16)|默认 zh-CN|
|compact|BOOLEAN|默认假，是否默认折叠导航|

两表均有非空 DATETIME 字段 created_at 和 updated_at，插入默认数据库当前时间，更新由 SQLAlchemy onupdate 设置 updated_at。直接执行 SQL 更新需显式维护更新时间。除标记可空的字段外均非空。每个账号可以有零或一条偏好。尚无文献、问答或笔记表。

## user_sessions

一个账号可以有多个设备会话。0002 仅追加字段和会话表，保留 0001 及原有数据。theme 支持 light、dark、system。

|字段|类型|含义与约束|
|---|---|---|
|id|VARCHAR(32)|会话主键，JWT 的 sid|
|user_id|INT|关联 users.id，级联删除|
|digest|VARCHAR(64)|刷新令牌摘要，唯一，不存原文|
|remember|BOOLEAN|是否启用持久 Cookie|
|expires_at|DATETIME|绝对到期时间，单列索引|
|revoked_at|DATETIME|可空，撤销时间|
|last_used_at|DATETIME|登录或最近轮换时间|
|created_at、updated_at|DATETIME|与基础模型一致|

除 revoked_at 外均非空。组合索引 ix_session_owner 覆盖 user_id 和 revoked_at，支持批量撤销。ix_session_expiry 用于按到期时间检索。当前不自动删除已过期的会话。所有新应用连接使用 UTC，前端在显示时转换为本地时间。
