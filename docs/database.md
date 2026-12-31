# MySQL 8 数据结构

## 0011 账号操作审计

admin_events 的 request_id 是单次请求主键，actor 和 target 为管理者与目标账号 ID，目标类型固定为账号。action 只写 enable 或 disable，result 只写 success 或 denied，error 只存拒绝状态码。按 created_at、request_id 建复合索引供倒序翻页。无正文、账号名、凭证、URL 或异常。无级联外键，删除用户后保留历史数字 ID，不复用。系统没有自动清理任务。建议管理员每月核对，按学校要求确定期限，无其他要求可按 90 天留存，先归档再分批按 created_at 清理过期行，留存清理记录。本轮未清理历史数据。

沿用 ai_call_logs 的请求号主键及 owner_time、time、state_time 索引，避免对每个低基数分类额外建索引。全量和每日统计基于 started_at，结束日次日零点排除。不补推缺失用量。迁移只新增事件表，schema.sql 已同步。一次性库从空库升级、回退 0010、再升级。开发与非空隔离库仅 0010 → 0011，对照身份、偏好、论文、标签、批注、进度、任务、块版本、会话、消息、引用、报告、导图、对比、笔记、稿件与调用快照。current 为 0011，check 无差异。

初始版本 0001，当前版本 0010。项目库 paperflow 使用 utf8mb4，Alembic 管理 alembic_version。database/schema.sql 由离线迁移生成，供审阅，避免与在线升级重复执行。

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

## 0004 阅读进度和批注

迁移以 0003 为父版本。两表均使用 utf8mb4，含 created_at 和 updated_at，时间按 UTC 存储。复合外键 (user_id,paper_id) 指向 papers(user_id,id)，物理删除文献时级联。软删除只变更 papers.deleted_at，保留进度和标记。

|表|字段|约束及用途|
|---|---|---|
|reading_progress|user_id、paper_id|联合主键，每用户每篇一行|
|reading_progress|page INT、position FLOAT、mode VARCHAR(10)、zoom FLOAT、rotation INT|1 起算页码、页内比例、适宽或适页或自定倍率、用户附加旋转|
|reading_progress|last_read DATETIME(6)|ix_recent_reading 按用户、阅读时间与文献编号查询|
|annotations|id、user_id、paper_id、page|id 自增，ix_annotation_page 按用户、文献、页码及 id 查询|
|annotations|rects JSON、quote TEXT、note TEXT、color VARCHAR(12)|未旋转的 PDF 矩形数组、摘录、批注和颜色。纯高亮的 note 为空字符串|

已复核隔离库账号、偏好、文献和分组关联的迁移前后快照。临时库完成升级、回退至 0003、重新升级与 check。降级直接删表，由 MySQL 一并移除依赖外键的索引，降级会丢失阅读数据。开发库只做正向升级，当前 0004 (head)，check 无结构差异。

## 0005 ai_call_logs

独立迁移 0005_ai_calls.py 创建一张表。request_id 为服务端生成的 32 位十六进制主键，user_id 引用 users.id 并级联删除。索引为 (user_id, started_at)、(started_at)、(status, started_at)。无文献名称、内容、问题、回答、密钥和请求头字段。

|字段|含义|
|---|---|
|action、requested_model、model|动作、请求模型、上游实际返回的模型名，未返回时 model 为空|
|started_at、ended_at|UTC DATETIME(6)，开始及结束时间，另有公共 created_at、updated_at|
|first_ms、elapsed_ms|首个正文增量及总耗时，毫秒，缺失为 NULL|
|input_tokens、output_tokens、total_tokens|仅记录上游累计用量，未返回为 NULL，缓存与推理子项不重复相加|
|status、error|running、completed、stopped、truncated、failed 以及可空的脱敏分类|

启动将遗留 running 标记 failed / restart，结束时间为恢复时刻，未知耗时和用量不补值。开发库和隔离库均由 0004 正向升级到 0005，check 无差异。隔离库迁移前后比对旧表，包括 reading_progress、annotations。一次性库验证回退到 0004 后重新升级，回退会删除全部调用日志。

## 0006 检索索引

index_jobs.id 同时标识任务和索引版本。记录归属、文件 SHA-256、策略、模型、维度、度量、处理计数、时间和错误。paper_chunks 使用用户、论文、版本的复合外键，按页码和块顺序查询。块 ID 也是 Chroma ID，Chroma 仅存向量和归属、版本元数据。原文、检索文本、章节与位置映射保留在 MySQL。

批次写入独立版本并校验全部 ID 后，事务切换 active，旧版标记 cleanup，后台幂等清理。失败保留旧版。回收后禁止召回，恢复时只复用匹配版本。中断的运行任务重启后标为失败，可重试，排队任务继续执行。删除索引时先撤销访问再清理。降级到 0005 会删除两张索引表，Chroma 在数据库迁移之外，需单独管理。开发库只做正向升级，回退验证使用一次性库。

## 0007 会话与引用

chat_sessions 保存 user_id、标题、默认范围、检索方式和时间。chat_messages 通过 user_id、chat_id 复合外键约束归属，按 id 排序。用户提问兼作准备记录，ticket 唯一且限时，回答的 request_id 唯一关联 ai_call_logs。context 含范围、实际模式、论文序号、检索耗时、有限问题上下文和提示。

message_citations 的联合主键是消息 ID 和当轮编号，保存论文 ID、块 ID、版本、页码和证据指纹。预览引用确认后改由回答保存选中的引用。无旧块强外键，不重复保存摘录。回收和重建可使定位失效，原回答继续留在用户会话。删除会话级联删除消息与引用，脱敏日志独立保留。降级按引用、消息、会话的顺序删除表，只在一次性库验证。

## 0008 单篇精读

paper_reviews 每行对应一次准备及其后续版本。user_id、paper_id 以复合外键关联论文，物理删除级联。id 也是唯一导图 ID。version 指向建库任务版本号，schema_version 为报告契约版本。按 user_id、paper_id、id 查询历史，按 state、expires 清理准备记录。唯一 ticket 十分钟内单次消费。request_id 唯一关联 ai_call_logs，日志删除置空。model 记录请求模型。

sources 为有序 JSON 数组，下标加一即引用编号。仅存 chunk_id、物理页、章节组、字符开销与摘要指纹，分块可独立清理。coverage 保存预算、题名、组名、块数和检索模式。report 保存通过校验的结构，tree 保存独立编辑树，revision 从 1 开始。时间戳使用公共基类。

prepared 可取消或在以后准备时清理过期行。确认后转为 outline 或 running。后者完成校验才进入 completed，未完成的任务进入 failed、truncated 或 stopped，重启时遗留 running 记失败。回收期间不可读，恢复后重验。索引变化保留已有报告和人工编辑，不显示失效来源原文。删除版本同时清理导图，不删除统计日志。仅在一次性库测试 downgrade 0007，会移除全部精读版本。

## 0009 多文献对比

comparison_runs 按 user_id、updated_at、id 分页。id 是独立历史版本。保存标题、关注问题、维度、成员数、状态、唯一 ticket 及 expires、offer 摘要和用量 request_id。票据十分钟后失效，再次准备清理过期摘要。删除用量日志会将关联置空。

comparison_members 主键为 run_id 和 letter，run_id 和 paper_id 唯一。两个复合外键同时限制本人的对比与论文，删除任一父记录级联删除该成员。保存 review_id、索引 version 和取材 mode。报告和索引是逻辑引用，避免阻塞删除、重建。每篇最多 32 个有序 sources，按数组下标加一生成编号，保存块标识、页、分组和内容指纹，读取时再取原文。小型 JSON 与成员一起原子写入，无需单独复制全文表。analysis 按成员保存已验证的 v1 分项与组信息。成员缺失时禁止重组综合分析，剩余列仍能查证。展示顺序和基准是浏览器历史状态。

## 0010 笔记、综述与引用

新增五张 utf8mb4 表，时间沿用 UTC。note_topics 按用户和名称唯一。research_notes 包含正文、归纳、标题、标签、专题、收藏、软删除、来源键数组及 revision，按用户、删除状态、更新时间和 ID 建索引。删除专题清空关联并递增 revision，删除笔记保留恢复能力。

research_sources 的稳定键由用户、来源类型、父记录、原编号和定位信息产生。复合外键绑定本人论文，永久删除论文时级联清理。块引用只保存块 ID、版本、页和摘要，选段保存核对后的原文、上下文与 PDF 用户坐标。批注、问答、精读与对比按原父记录复查，删除父记录后引用失效，独立选段不依赖索引。重建成功后旧块失效，回收期间禁止读取，恢复后需原版本仍可用。解除引用只修改当前引用列表，不破坏其他历史。

syntheses 关联用户、当前工作稿 revision、状态、请求标识、票据摘要和过期时间。synthesis_versions 以稿件 ID 和 revision 为联合主键，级联随稿件删除。正数为工作稿快照，负数为候选稿内部标识。JSON schema_version=1，章节和段落用稳定随机 ID，引用保留来源键。恢复创建新工作稿，候选必须与当前基稿匹配。论文删除后隐藏含失效引用的段落、失效题录补录及相关归纳。个人笔记正文和无引文段落仍保留。导出文件是用户本地副本，不受后续回收影响。
