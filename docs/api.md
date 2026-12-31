# PaperFlow API 0.10.0

## 专项增量

/dashboard 的综述项与 /syntheses 摘要增加 question（当前保存稿前 42 字符）、revision 和稳定 id，沿用所属用户权限。个人与管理 /ai/calls 和 .csv 增加可选 error 精确匹配，长度最多 32。无新路由与表。

## 0.11.0 增量 · /api/v1

- GET /dashboard 使用当前身份，返回 index、totals、recent。GET /papers?stage=keyword 复用同一查询，支持 none、busy、keyword、ready、failed、retry，原 indexed 参数保留。
- GET /admin/system 仅管理员可读，返回 database、files、loaded、configured、last 和 index。配置存在不能证明上游可用，接口本身不发模型请求。GET /admin/events 接受 start、end、action（enable 或 disable）、result（success 或 denied）、page，每页 20 条，rows 和 more。PATCH /admin/users/{id}/status 写入审计。
- GET /ai/calls 与 /admin/ai/calls 支持 start、end、model、action、status、request_id、page 和 size（1–50）。模型按请求名或返回名精确匹配。UTC 自然日含首尾，两端齐全时最多 366 天。返回原有明细和 states、modules、errors、usage、finished、percent、latency、trend、refreshed。趋势最多 366 个有记录日。GET /ai/calls.csv 和 /admin/ai/calls.csv 同条件导出最近 5000 条，忽略分页，UTF-8 BOM，公式前缀转义，不含正文。
- 明细读取走 Me 或 Admin，普通响应包含 code、message、data、request_id。CSV、PDF、SSE 走原生响应。当前 OpenAPI 119 个操作。

开发代理与后端共用前缀 /api/v1。以下路径省略前缀。交互文档位于 http://127.0.0.1:8000/docs，完整类型、必填字段和返回结构见 /openapi.json。共 114 个操作，其中第十阶段新增 23 个。

## 调用规则

普通接口返回 code、message、data 和 request_id，后者与 X-Request-ID 一致。成功 code 为 0。HTTP 异常 code 为 10000 加状态码，参数校验失败为 422 / 10001，内部异常为 500 / 20000。认证失败返回 401，权限不足或来源不受信任返回 403，资源不存在返回 404，重复注册和自禁用返回 409，图片超限返回 413，过于频繁返回 429。除重复导入外，错误 data 为 null。

认证模块的四个 POST 需要可信浏览器 Origin，默认允许 http://localhost:5173、http://127.0.0.1:5173 和同源 Swagger。前端经 Vite 代理调用，直接使用 HTTP 客户端时需带 Origin 并保存 Cookie。个人中心、管理后台和 GET /auth/me 使用 Authorization Bearer。管理员接口还会依据数据库角色检查权限。

## 公开服务

|方法与路径|说明|
|---|---|
|GET /health|应用健康检查，成功返回 status=ok|
|GET /health/db|执行 SELECT 1，未配置或失败返回 503|
|GET /system/info|公开名称、版本、环境和状态|

实测系统信息响应如下。

```json
{"code":0,"message":"操作成功","data":{"status":"ok","name":"PaperFlow","version":"0.2.0","environment":"development"},"request_id":"43887184a7f1498386467d5238b16778"}
```

## 认证

|方法与路径|请求数据|成功时的 data|
|---|---|---|
|POST /auth/register|username、email、password，不允许角色等额外字段|201，公开给本人的资料 Person|
|POST /auth/login|account 为用户名或邮箱，password、可选 remember|access_token、user、settings，同时设置 pf_refresh|
|POST /auth/refresh|无正文，自动携带刷新 Cookie|轮换 Cookie 并返回登录结构，缺少 Cookie 返回 null，失效返回 401|
|POST /auth/logout|无正文，携带 Cookie 和当前 Bearer|撤销当前会话，清除 Cookie，返回 null|
|GET /auth/me|无|user 和 settings，供前端核对身份|

用户名以英文字母开头，3 至 32 位字母、数字或下划线。邮箱验证后转小写。密码为 8 至 128 位，包含字母和数字。确认密码在浏览器内比对。Person 包括 id、username、email、nickname、bio、avatar、role、is_active、created_at、last_login_at。时间按 UTC 存储，前端转换为本地时间。

## 个人中心

|方法与路径|请求数据|成功时的 data|
|---|---|---|
|GET /users/me|无|Person，区别于同时返回偏好的 /auth/me|
|PATCH /users/me|nickname 最长 64、bio 最长 300，按提供字段更新|更新后的 Person|
|PUT /users/me/password|current_password 和 new_password|撤销全部会话，返回 null|
|POST /users/me/avatar|multipart/form-data 的 file 字段，静态 JPG、PNG 或 WebP，最多 3 MiB、每边最多 4096 像素|更新后的 Person|
|DELETE /users/me/avatar|无|恢复默认头像后的 Person|
|GET /users/me/avatar/{name}|资料中的随机文件名，限本人或管理员|直接返回 256×256 WebP 文件|
|GET /users/me/settings|无|theme 和 compact|
|PATCH /users/me/settings|theme 为 light、dark、system，compact 为默认折叠导航的布尔值|保存后的偏好|

例如向 PATCH /users/me/settings 提交以下 JSON，可跟随系统主题并默认展开侧边栏。

```json
{"theme":"system","compact":false}
```

## 管理员

|方法与路径|请求数据|成功时的 data|
|---|---|---|
|GET /admin/statistics|无|total、active、disabled、recent，recent 按滚动七天计算|
|GET /admin/users|可选 q 搜索用户名或邮箱、role 为 admin 或 user、active 为布尔值、page 从 1 起、size 默认 10 最大 50|total 和 items，按 ID 降序|
|GET /admin/users/{id}|路径中的用户 ID|Person|
|PATCH /admin/users/{id}/status|is_active 布尔值|更新后的 Person，禁用时撤销会话|

没有开放管理员注册、用户角色变更、第三方登录或永久删除接口。

## 个人文献库

全部接口使用当前账号的 Bearer 凭证。普通用户和管理员都只能操作本人资源。跨账号和目标不存在统一返回 404。禁止指定 user_id。下表路径省略 /api/v1，示例 ID 需替换为本人记录。

|方法与路径|请求与结果|
|---|---|
|POST /papers/upload|multipart/form-data 的 file 字段传一个 PDF。201 返回题录，空、损坏、伪装、零页或需密码返回 422，超限 413，保存失败 503|
|GET /papers|返回 total 和 items。q 检索题名、作者、DOI、原文件名。folder=0 查未分类，正数查指定文件夹。可叠加 tag、year、favorite=true。trash=true 仅查回收站|
|GET /papers/overview|返回 total、favorites、unfiled、recent 最近五篇、max_file_mb，统计排除回收站|
|GET /papers/{key}|返回完整个人题录，包含 tags、页数、大小及原文件名|
|PATCH /papers/{key}|仅更改传入的 title、authors、year、venue、doi、abstract、folder_id、tag_ids。文件夹传 null 解除，标签数组整体替换，空数组清空。标题不能为空，年份 1000 到 9999|
|GET /papers/{key}/download|返回 application/pdf 与原文件名，缺失返回 404|
|PUT /papers/{key}/favorite|传 {"favorite":true} 或 false，返回更新后题录。回收站文献编辑或收藏返回 409|
|DELETE /papers/{key}、POST /papers/{key}/restore|分别软删除和恢复，返回命中的记录数，可重复请求|
|POST /papers/batch|ids 含 1 到 100 个本人 ID。move 必传 folder_id，可为 null。tag 必传 tag_id，每篇最多 100 个标签。trash 和 restore 无需目标。失败整批回滚，成功返回去重后的目标数量|
|GET、POST /folders 或 /tags|GET 按名称列出分组。POST 传 {"name":"信息检索"}，成功返回 201 和 id、name|
|PATCH、DELETE /folders/{key} 或 /tags/{key}|PATCH 传 name 改名，去空白后 1 到 64 字符，重名 409。DELETE 保留文献，返回 null|

GET /papers?folder=0&year=2025&favorite=true&sort=year&page=1&size=15 按年份降序，次序由 ID 降序稳定。sort 还可选 created 默认、updated、deleted 或 title 题名升序。每页默认 15，最多 50。空结果的 data 为 {"total":0,"items":[]}。

PATCH /papers/12 可提交 {"year":2025,"folder_id":3,"tag_ids":[4,5]}。批量打标签的请求和响应示例如下。

```http
POST /api/v1/papers/batch
Content-Type: application/json
Authorization: Bearer <access_token>

{"action":"tag","ids":[12,15],"tag_id":4}
```

```json
{"code":0,"message":"操作成功","data":2,"request_id":"ce298e15aecf4d2b9e0cca2927fb6120"}
```

重复上传返回 HTTP 409。库内重复为 31001，提示查看已有文献。回收站重复为 31002，用户确认后调用恢复接口。

```json
{"code":31002,"message":"同一文件已在回收站","data":{"id":12,"trash":true},"request_id":"69d18a070f9341d392bff0c41cb2c73a"}
```

## 文献阅读

以下接口都要求当前用户的 Bearer 令牌，管理员同样受归属限制。key 表示文献编号，mid 表示标记编号。跨用户、文献与标记不匹配、文献已回收或不存在均返回 404。参数越界返回 422。不允许提交 user_id。除二进制接口外继续使用统一响应。

|方法与路径|行为|
|---|---|
|GET /papers/{key}/content|在库原件，application/pdf，原件缺失返回中文 404。原有 download 接口仍可取回本人回收站中的原件|
|GET /papers/{key}/progress|返回位置、paper_id 和 last_read，从未打开时 data 为 null|
|PUT /papers/{key}/progress|保存页码、比例、模式、缩放和旋转，允许回看前页|
|GET /reading/recent?page=1&size=5|返回含 title、pages 的进度数组，按 last_read 和 paper_id 降序，每页最多 50 条|
|GET /papers/{key}/annotations|按页码与编号升序返回标记数组|
|POST /papers/{key}/annotations|201，返回新标记，包含 id、paper_id 和创建及更新时间|
|PATCH /papers/{key}/annotations/{mid}|只允许更新 note 或 color，至少提供一个，返回更新后的标记|
|DELETE /papers/{key}/annotations/{mid}|删除所属标记，成功 data 为 null|

进度请求示例，position 取 0 至 1，mode 支持 width、page、custom，zoom 取 0.25 至 4，rotation 为 0、90、180 或 270。页码从 1 到实际总页数。

```json
{"page":2,"position":0.35,"mode":"custom","zoom":1.5,"rotation":0}
```

新增跨行标记示例，rects 支持 1 至 256 个正面积矩形，坐标为绝对值不超过一百万的有限数值。quote 去首尾空白后为 1 至 12000 字符，note 最多 8000 字符，可留空。颜色支持 gold、mint、blue、rose、violet。详情见架构中的坐标约定。

```json
{"page":2,"rects":[[50,590,450,610],[50,560,220,580]],"quote":"跨行原文摘录","note":"核对实验条件","color":"mint"}
```

## 选段助手

以下路径省略 /api/v1。均需登录，普通 JSON 接口沿用 Result。未配置密钥时状态可查看，生成拒绝。状态检测不访问供应商。

|方法与路径|说明|
|---|---|
|GET /ai/status|configured、model、actions、selection_limit、question_limit、per_minute|
|POST /papers/{key}/ai/stream|本人在库文章，POST SSE，浏览器提交选段，服务端核对归属、页码和长度，不能证明文字出自该页|
|GET /ai/calls|只返回本人的记录及汇总|
|GET /admin/ai/calls|管理员全站统计，不提供对话、文献与密钥|

请求示例为合成数据。action 支持 translate、explain、summarize、ask。仅 ask 需要 question，target 支持中文和英文，默认中文。confirmed 必须为 true，不接受模型、服务地址等额外字段。

```json
{"action":"ask","page":1,"quote":"A sample sentence.","question":"选段是否提供数据？","target":"中文","confirmed":true}
```

响应 Content-Type 为 text/event-stream，Cache-Control 为 no-store，X-Accel-Buffering 为 no。以下是协议示意，ID 简写，非真实调用。每个事件以空行结束，request_id 对应响应头和日志。只有 done 且 status 为 completed 才完整。

```text
event: meta
data: {"request_id":"a","model":"deepseek-flash"}

event: delta
data: {"request_id":"a","text":"示意增量"}

event: usage
data: {"request_id":"a","input_tokens":null,"output_tokens":null,"total_tokens":null}

event: done
data: {"request_id":"a","status":"completed"}

```

达到输出限制时末帧改为以下事件，前端提示截断。用户主动停止直接中断连接，服务端关闭上游并记录 stopped，此时没有末帧。

```text
event: done
data: {"request_id":"b","status":"truncated","model":"deepseek-flash"}

```

开流后失败以下列事件结束，不再发 done。若连接直接消失或上游缺少 [DONE]，保留部分内容并标记未完成。上游 usage 跟随末块或独立返回均可，未收到不估算。

```text
event: error
data: {"request_id":"c","category":"protocol","message":"模型响应不完整，请重试"}

```

开流前按 HTTP 返回 JSON。应用 401 可续签一次，跨用户或已回收 404，参数 422，本地或上游限流 429。上游 401/403 转 502 credentials，余额不足 503 balance，服务异常 503 upstream，连接失败 503 network，超时 504 timeout，未配置 503。失败不会自动重调模型。校验拒绝的请求不会记作调用。

统计参数 start、end 为包含两端的 UTC 日期，action、status 与 model 为精确筛选，模型匹配请求名或实际名，page 从 1 开始，size 默认 10，最大 50。count 包含全部匹配请求，successes 只计 completed，成功率为二者比值，停止、截断、失败及进行中均在分母中。tokens 仅汇总非空 total_tokens，unknown 为未知次数，avg_ms 仅统计有耗时的记录。rows 按时间倒序，字段见数据库文档。无费用估算。

## 0.6.0 本地知识库

所有接口要求当前登录身份，管理员也只访问自己的文献。批量请求含未授权 ID 时整批拒绝。搜索正文只放在 POST 请求体。

|方法和路径|作用|
|---|---|
|GET /retrieval/status|返回本地模型、向量可用性、模式和本人可见文献|
|POST /indexes/batch、POST /indexes/status|提交或批量查询，传 ids 数组，1 至 50 篇，提交时可设 rebuild|
|POST /papers/{id}/index|提交单篇，查询参数 rebuild=true 强制重建|
|GET、DELETE /papers/{id}/index|查询状态或移除索引|
|GET /index-jobs/{id}、POST /index-jobs/{id}/cancel|查看或停止本人任务|
|POST /retrieval/search|返回 items、mode、indexed、total、elapsed_ms、notice|
|GET /papers/{id}/evidence/{chunk_id}|按当前活动版本复核证据，失效返回 404，需重新检索|

```json
{"query":"降水对地铁客流有何影响","scope":{"ids":[12,17]},"mode":"hybrid","top_k":5}
```

scope 省略或 {} 表示全部，ids 最多 200 项，空数组表示零篇。folder 为文件夹 ID，与 ids 互斥。query 为 1 至 500 个字符，top_k 为 1 至 10，mode 可选 bm25、vector、hybrid。向量模式不可用时返回 409 或 503，界面可显式切换关键词模式。

第七阶段可直接调用 app.rag.search 的 await retrieve(user_id, Scope(ids=[12]), query, top_k=5, mode="hybrid")。user_id 必须来自当前认证上下文。Results.items 中 Evidence 含 paper_id、title、chunk_id、version、page、section、text、boxes、channels 和 citation。引用编号只在当前结果有效，长期链接使用 /reader/{paper_id}?evidence={chunk_id}。取证时调用 await locate(db, user_id, paper_id, chunk_id)，授权失败或失效时不显示旧摘录。

## 0.7.0 文献问答

以下均使用登录凭证，路径省略 /api/v1。JSON 成功响应沿用 data 外层封装。提问和确认只用 POST 正文。

|路径|方法与内容|
|---|---|
|/chat/sessions|GET 的 page 从 1 开始，每页 20 条，返回 items 和 more。POST 接受 scope、mode，返回新会话|
|/chat/sessions/{id}|PATCH 传 title，最多 100 字。DELETE 级联删除，运行中请先停止|
|/chat/sessions/{id}/messages|GET 返回 session、items、configured。每条消息独立携带 context 及 sources|
|/chat/sessions/{id}/prepare|POST 传 question、scope、mode。返回单次 ticket、用户消息、候选来源、历史、通知与配置状态|
|/chat/sessions/{id}/cancel|POST 撤销待确认预览，不产生调用|
|/chat/sessions/{id}/stream|POST 传 ticket、按预览顺序勾选的 chunk_id 数组 ids、confirmed=true|
|/chat/messages/{id}/citations/{number}|GET 重新检查当前登录者和证据，返回保留原编号的 Evidence|

```json
{"question":"两篇论文分别报告了哪些指标？","scope":{"ids":[32,18]},"mode":"hybrid"}
```

scope 同全文检索，范围顺序决定“第二篇”的含义。确认最多 8 项，禁止覆盖正文和页码。未授权或失效来源 404，版本变化、过期、重复确认或没有有效证据 409，参数错误 422，调用受限 429，未配置 503。检索弱相关或范围不足可返回 200 和提示，ticket 为空时不能生成。

POST SSE 开始前可返回 JSON 错误。握手后依次发送 meta、多个 delta.text、usage、done，done 包含 status、model 和文献问答的 warning。错误以 error 结束。断开连接停止上游，不自动重试。usage 未知为 null。前端仅在应用本身 401 时续签一次。上游凭证拒绝转换为网关错误。结束时重新读取消息，核验引用和状态。日志筛选 action=rag_qa。

## 单篇精读与导图

路径中的 pid 为文献 ID，key 为版本 ID，number 从 1 开始。均须登录，管理员也只读自己的内容。

|方法和路径|作用|
|---|---|
|POST /papers/{pid}/reviews/prepare|空请求体，返回 id、ticket、items、refs、coverage、configured 和 model，不消耗模型额度|
|POST /papers/{pid}/reviews/stream|提交 ticket、confirmed=true 及按预览顺序筛选的 chunk_id 数组 ids。SSE meta → phase 校验及保存 → usage → done，失败为 error，不发送 JSON 片段|
|POST /papers/{pid}/mindmaps|同一确认结构，消费准备记录并建立本地提纲，返回版本 ID|
|GET /papers/{pid}/reviews 或 /papers/{pid}/mindmaps|page 从 1 开始，每页 15 条共享历史，返回 paper、items、more，略过准备记录|
|GET /reviews/{key} 或 /mindmaps/{key}|返回已发布版本、report、tree、initial、revision、coverage、refs 和 stale|
|GET /reviews/{key}/citations/{number}|核验后返回含物理页、原文与坐标的 Evidence|
|PUT /mindmaps/{key}|提交 revision 和完整 tree，成功返回新 revision 和规范化 tree|
|DELETE /mindmaps/{key}?revision=1|报告导图重置为初始树，独立提纲删除|
|DELETE /reviews/{key}|取消准备或永久删除指定版本，运行中需先停止|

报告 version=1，summary、background、methods、experiments、contributions、limitations 为 text、kind、refs 数组，kind 取 author 或 inference。results 保存 dataset、setting、method、metric、value、unit、refs 及服务端计算的 pending。questions 和 gaps 为字符串数组。引用仅在当前版本内有效。树按数组顺序排列同级节点，节点字段为 id、parent、title、note、folded、refs、origin、edited。根为 root，自建 ID 以 u- 开头，最多 240 个节点、8 层子节点。

不可访问返回 404，过期、索引变化或写入冲突为 409，结构非法为 422，限流为 429，未配置生成服务为 503。普通结果保留统一信封。统计筛选 action=paper_review。

## 文献对比

路径相对 /api/v1/comparisons，均需当前用户。普通结果沿用统一包装。

|方法和路径|输入与 data|
|---|---|
|GET /catalog|本人的题录、文件夹、状态、索引版本和可选精读 ID|
|GET 根路径|page 从 1 起，每页 12 项，返回 items 和 more|
|POST 根路径|members 为 2 至 4 个有序 {paper_id, review_id?}，question 最长 300，dimensions 取 problem、object、methods、experiments、metrics、results、contributions、limitations 的非空无重复子集。返回新 ID|
|GET /{id}|摘要、dimensions、question、columns、pairs、analysis、configured。rows 是原值、字段来源、规范化字段、待核实状态。pairs 仅条件一致时有 delta 和 reverse 十进制字符串|
|PATCH /{id}、DELETE /{id}|title 为 1 至 120 字符。删除无请求体，生成中须先停止|
|POST /{id}/refresh|按原配置建立新版本，失效报告须先在页面调整范围|
|GET /{id}/citations/{code}|如 A1，重新验证后返回 Evidence 和 PDF 坐标|
|POST /{id}/prepare|不调用模型。返回 ticket、model、budget、output、dimensions、question、papers，各篇 sources 按预览顺序编号|
|DELETE /{id}/prepare|请求体 {ticket}，撤销对应预览|
|POST /{id}/stream|{ticket, confirmed:true, keys:["A1","B1"]}，按预览顺序，至少每篇一条。沿用 SSE，断开表示停止。完成后 GET 读取已验证的结果|

无权访问记录返回 404，输入或勾选组合非法返回 422，过期、冲突、来源变化及无法保留整块证据返回 409。未配置模型返回 503。限流与超时沿用 429、504 或流中错误事件。AI 统计新增 paper_compare。精读结果行新增可选 note，服务端补充 field_refs、number、normalized_unit 和 pending。

## 第十阶段科研成果

下表相对 /api/v1。均需当前用户身份，普通结果采用统一包装。管理员不能直接访问他人材料。权限缺失返回 404，范围、版本和过期冲突返回 409，类型或字段错误返回 422。

|资源|方法和协议|
|---|---|
|/note-topics、/note-topics/{id}|GET 专题，POST 提交 name，DELETE 删除指定专题|
|/notes/annotations|GET page，每页 20 条可转存批注|
|/notes/capture|POST kind、parent、codes、可选 summary、separate，selection 另带选区。返回 id 与 duplicate。kind 为 selection、annotation、chat、review、comparison 或 chunk|
|/notes|GET page、q、topic、tag、paper、kind、favorite、deleted，每页 15 条。POST 创建个人笔记|
|/notes/{id}|GET note 与 sources。PUT 提交 Personal 全量字段和 revision，包含引用增删、转移、收藏、软删除与恢复|
|/notes/bundle、/notes/export|GET 重复 ids 参数，最多 50 条。前者返回笔记及核验来源，后者原生下载|
|/research-sources/{code}|GET 已授权的单条来源及定位坐标|
|/syntheses|GET page，每页 15 条。POST Manuscript 创建工作稿|
|/syntheses/{id}|GET 可选 v 指定历史，返回 doc、sources、current、state、versions。PUT 全量稿件及 revision，DELETE 删除及级联清理历史|
|/syntheses/{id}/restore|POST 查询参数 v 和 revision，采用候选或恢复指定历史|
|/syntheses/{id}/prepare|POST revision 与可选 section，返回十分钟 ticket、题录、提纲、items、personal、预算和模型。DELETE 查询参数 ticket 取消|
|/syntheses/{id}/stream|POST ticket、confirmed=true、按原序 keys 和可选 private 笔记 ID。SSE 传输阶段、完成或错误，断开停止。完成后重新 GET 候选。个人和管理端可筛选 synthesis|
|/syntheses/{id}/export|GET 可选 v。与笔记导出共用 fmt=docx、xlsx 或 md，appendix 控制 Word 附表|
|/comparisons/{id}/export|GET 可选 base=A 到 D，下载 Excel，保留原有 CSV 和 Markdown|

第二轮兼容新增 Manuscript.strategy、章节 task 及 target（0 为自动分配）、段落 kind。prepare 的 outline 各项含 title、task、target、keys，另提供 neighbors、previous 和目标篇幅。stream 可选 previous 为本次预览中前一节的段落 ID 数组，默认空。排除任何来源后禁止同时携带前文与私人笔记。整篇按论文覆盖，单节依据确认后的论文分组；材料顺序、版本、用户、模型、任务、预算在后端复查。下载与旧稿接口沿用。

下载使用附件响应和 no-store，过期摘录不导出。无密钥拒绝外发，预算不足需调整材料。票据绑定材料和版本，准备与取消不消耗用量。
