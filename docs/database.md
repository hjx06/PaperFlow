# MySQL 8 数据结构

初始版本 0001。项目库 paperflow 使用 utf8mb4，Alembic 管理 alembic_version。database/schema.sql 由离线迁移生成，供审阅，避免与在线升级重复执行。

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

|user_settings 字段|类型|约束或用途|
|---|---|---|
|user_id|INT|主键兼外键，关联 users.id，级联删除|
|theme|VARCHAR(16)|默认 light|
|language|VARCHAR(16)|默认 zh-CN|

两表均有非空 DATETIME 字段 created_at 和 updated_at，插入默认数据库当前时间，更新由 SQLAlchemy onupdate 设置 updated_at。直接执行 SQL 更新需显式维护更新时间。除标记可空的字段外均非空。每个账号可以有零或一条偏好。尚无文献、问答或笔记表。
