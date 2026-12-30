# MySQL 8 数据结构

初始版本 0001，当前版本 0003。项目库 paperflow 使用 utf8mb4，Alembic 管理 alembic_version。database/schema.sql 由离线迁移生成，供审阅，避免与在线升级重复执行。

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

两表均有非空 DATETIME 字段 created_at 和 updated_at，插入默认数据库当前时间，更新由 SQLAlchemy onupdate 设置 updated_at。直接执行 SQL 更新需显式维护更新时间。除标记可空的字段外均非空。每个账号可以有零或一条偏好。文献表见 0003。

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

## 0003 个人文献

四张表沿用 utf8mb4 和 UTC 时间字段。除关联表外，主键为自增 INT。分组名称去首尾空白后在各自表内按用户判重。

|表|字段与约束|
|---|---|
|folders、tags|id、user_id、name VARCHAR(64)，分别唯一约束 (user_id,name) 和 (user_id,id)|
|papers|user_id、可空 folder_id、title(512)、可空 authors(1024)、year INT、venue(512)、doi(255)、abstract TEXT。filename(255)、storage_key(36)、size 字节、pages、sha256(64)、favorite 默认假、deleted_at 可空。唯一键 (user_id,sha256) 和 (user_id,id)|
|paper_tags|联合主键 (user_id,paper_id,tag_id)，分别复合引用同一用户的论文和标签，删除父记录级联解除关联|

papers 通过 (user_id,folder_id) 引用 folders，默认限制删除。业务删除文件夹时，先把本人全部相关文献含回收站的 folder_id 置空，再删除文件夹。删除标签保留文献。users 到三张主表配置级联，未开放物理删除账号。维护时需先清理关联文献，再处理所属账号，以免文件夹外键阻止操作。

ix_library_updated、ix_library_folder、ix_library_star 按用户和回收状态支持不同查询。ix_tag_papers 从用户与标签定位论文。软删除保留原件和唯一键，恢复清空 deleted_at。原件放在 storage/papers 下的用户目录，内部标识和散列不参与对外序列化。

已验证隔离库从 0002 升级后账号与偏好保留，一次性库完成 0003 回退到 0002 再升级。开发库只执行正向升级，current 为 0003，check 无差异。回退会移除文献表，不清理磁盘原件。
