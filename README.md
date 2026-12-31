# PaperFlow · 研析智库

[本机部署与备份](docs/deployment.md) · [全系统验收](docs/final-acceptance.md) · [答辩路线](docs/defense-demo.md) · [课程交付](docs/course-delivery.md)

开发环境从 [工作台](http://localhost:5173/dashboard) 继续研究，管理员从 [管理概览](http://localhost:5173/admin) 核对调用和账号变更。源码打包执行 python scripts/package.py。验收产物仅保存在本机 .runtime/stage11，勿分享整个目录。

基于 RAG 的学术文献智能问答与对比分析系统。第十一阶段 0.11.0 支持个人工作台、索引筛选、管理员审计与调用趋势、科研笔记、逐段引用综述、Word、Excel 和 Markdown 导出、多文献对比、实验条件核对、分项溯源、单篇精读报告、可编辑导图、多轮文献问答、原文引用、本地全文建库、混合检索、证据回跳，并保留 DeepSeek 选段助手、调用统计、 PDF 阅读、文内检索、高亮与批注、进度恢复、个人文献库、用户认证、个人中心和管理后台。

## 在本机启动

Windows PowerShell 在项目根目录执行以下命令。当前机器已完成安装，直接启动即可。

```powershell
Set-Location 'E:\学习\web课设\PaperFlow'
.\scripts\start-dev.ps1
```

打开 [注册](http://localhost:5173/register)、[登录](http://localhost:5173/login)、[首页](http://localhost:5173/)、[个人设置](http://localhost:5173/settings) 或 [Swagger](http://127.0.0.1:8000/docs)。启动脚本在后台运行，重复调用会检查进程身份。修改后端代码后停止再启动，Vite 支持热更新。

```powershell
.\scripts\check-env.ps1
.\scripts\stop-dev.ps1
# 也可分别启动
.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
```

若脚本执行策略受限，可用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-dev.ps1` 仅运行本次脚本。

## 第十阶段使用

从 0.9.0 更新需在 backend 虚拟环境使用 requirements.lock 安装依赖，确认目标库并备份后执行 python -m alembic upgrade head。原生导出使用 python-docx 1.2.0 和 openpyxl 3.1.5，服务端不依赖 Office。

打开[科研笔记](http://localhost:5173/notes)，从已有批注转存或新建个人笔记。也可从 PDF 选区、文献问答、精读和文献对比保存来源。勾选笔记加入[综述助手](http://localhost:5173/reviews)，调整提纲、插入段落并核对原文。保存后可下载完整稿件。对比的实验数据可直接导出 Excel。删除专题保留未分类笔记，删除笔记不删除论文。来源失效会隐藏关联摘录和引用段落，请及时另存个人观点。

写作、引用编号和导出均可离线操作。仅确认生成才外发预览中的材料，个人文字须单独勾选。生成成功后先查看候选稿，再决定采用。用量动作 synthesis。详见[第十阶段验收](docs/research-output-evaluation.md)。

## 第九阶段使用

打开[文献对比](http://localhost:5173/comparison)，也可从文献库勾选 2 至 4 篇，或在精读版本中加入对比。先建索引，再为各列指定已有精读或原文候选。选择维度、填写可选关注问题并建立本地矩阵。换列不改变来源编号。实验指标页选择基准，按条件筛选，点击引文查看物理页，返回可继续追问或在浏览器导出完整 Markdown 和 UTF-8 CSV。

本地流程无需密钥。综合分析要先预览并逐条勾选，只有确认才向后端配置的模型发送所选原文、题名、关注问题和维度。COMPARE_BUDGET 默认限制摘录共 12000 字符，按篇均分。新分析需另存版本。用量查看 paper_compare。运行 backend/.venv/Scripts/python scripts/comparison_samples.py 生成演示 PDF，再从文献库上传 .runtime/comparison-samples/ 中的文件。详见[实测及边界](docs/comparison-evaluation.md)。

## 第八阶段使用

从[精读工作区](http://localhost:5173/review)、文献库单篇操作或阅读器打开论文。先建立索引，再预览并勾选章节原文。无密钥时可创建、修改和导出本地章节提纲。已保存版本通过历史打开。PDF 回跳只做临时高亮。

后端 REVIEW_BUDGET 默认 9000 字符，可在 1000 至 20000 间调整。只在明确获准后确认生成，选中的原文、章节、物理页、编号与任务指令将发送给 DeepSeek。一次确认至多一次请求，失败不自动重试。导图修改、浏览和导出都在本地完成。见[精读验收记录](docs/paper-review-evaluation.md)。

## 新环境安装

准备 Windows、Python 3.11 或 uv、Node.js 22.18、npm 10、Git、MySQL 8。执行 `.\scripts\setup.ps1` 创建 backend/.venv、按依赖锁安装包并补全缺失的 .env。已有配置会保留。前端可在干净目录使用 npm ci。后端使用 requirements.lock，直接依赖范围见 requirements.txt。

本机有独立的 .runtime/mysql8，绑定 127.0.0.1:3308，使用项目随机凭据。启动后端时会尝试启动此实例，停止脚本只管理项目记录的进程。不要删除 .runtime，其中含数据库数据、管理凭据、进程记录和日志。不要将整个目录发送给他人。

新克隆不含数据库二进制和凭据。由管理员创建空库 paperflow（utf8mb4），为专用用户授予该库的迁移与读写权限。按 backend/.env.example 填写 DB_HOST、DB_PORT、DB_NAME、DB_USER、DB_PASSWORD。没有凭据可留空，数据库探测将返回 503。迁移前确认指向新建的项目库。

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
Set-Location ..
.\scripts\start-dev.ps1
```

JWT_SECRET 由初始化脚本生成。LLM_API_KEY 可留空。存储目录相对项目根解析。修改 PORT 时同步 frontend/.env 的 VITE_PROXY_TARGET，修改 VITE_PORT 时同步后端 CORS_ORIGINS。VITE_ 变量对浏览器公开，不可存放密钥。

## 技术与目录

|位置|职责|
|---|---|
|frontend/src|Vue 3、TypeScript、Vite、Router、Pinia、Element Plus 按需加载、Tailwind CSS、Lucide、Axios|
|backend/app|FastAPI、Pydantic Settings、SQLAlchemy asyncio、asyncmy、Argon2、PyJWT|
|backend/alembic、database|迁移及离线结构快照|
|backend/tests|pytest、HTTPX 接口与安全测试|
|storage|papers、avatars、exports、vectors、temp，启动时创建|
|scripts|初始化、启动、停止和诊断|
|docs|[架构](docs/architecture.md)、[数据表](docs/database.md)、[接口](docs/api.md)、[计划](docs/development-plan.md)、[进度](docs/progress.md)、[变更](docs/changelog.md)|

## 常见问题

- 服务无法启动时检查 .runtime 中对应的 err.log。端口冲突会报告端口，保留已有进程，修改配置后再启动。
- 设置页数据库失败时检查目标端口、服务和账号，修复后点击重新检测。连接成功只代表查询正常，表结构请用 Alembic 检查。
- 本机默认 Python 为 3.12，执行测试请在 backend 使用 `.\.venv\Scripts\python.exe -m pytest -q`。
- 前端在 frontend 运行 `npm run lint`、`npm run typecheck`、`npm run build`。单独部署 dist 时需要配置 SPA 回退和 /api 反向代理。


## 演示个人文献库

1. 在首页按作者、题名或 DOI 搜索三篇公开示例，按年份筛选，点题名核对来源。首页示例保存在前端，与账号数据隔离。
2. 点“导入自己的 PDF”，首次使用可先注册再登录。回到 [文献库](http://localhost:5173/library) 后选择或拖入两份内容不同的 PDF。一次最多十份，并行两份，单份默认上限 50 MB，由 MAX_FILE_MB 控制。关闭弹窗后可从侧栏查看当前队列。
3. 打开“管理分组”新建文件夹和标签，点击题名修正作者、年份等字段。可全选本页批量移动、添加标签和回收。使用星标及组合筛选，刷新后下载原件。
4. 检查 [工作台](http://localhost:5173/dashboard) 最近导入、[收藏](http://localhost:5173/favorites) 和 [回收站](http://localhost:5173/trash) 恢复。退出后换账号核对隔离。同一文件在其他账号可以独立导入。

扫描件只保存原件并读取已有元数据。当前没有 OCR、全文检索、永久删除或自动清空。存储目录需支持同卷硬链接，本机使用 NTFS。备份时一并保存数据库和 storage。刷新浏览器后需在列表核对导入结果，重传重复文件不会覆盖。

## 在线阅读与批注

从 [文献库](http://localhost:5173/library)、收藏、题录详情或工作台点击“阅读”。路径为 /reader/文献编号，也可追加 ?page=3 或 ?mark=标记编号。书签、缩略图和搜索跳转均在同一页面完成。返回箭头回到原列表，直接打开阅读地址时回到文献库。

- Ctrl+F 搜索本篇。选中同一页内的文字，可复制、快速高亮或输入批注。批注面板支持检索、改色和删除。点击原文标记与右侧摘录可以双向定位。跨页选区需分开标记，扫描页不提供 OCR。
- 工作台“继续阅读”按最后打开时间排列。滚动停下后自动保存，看到“进度已同步”再关闭标签页。回收站中不可继续阅读，恢复后保留原有标记。
- 使用 Node 22.18 和 npm ci 安装锁定的 pdfjs-dist 5.4.624。Vite 启动及构建时从依赖中复制 CMap、标准字体、ICC 和 WASM 资源，打包同版本 Worker。部署需提供完整 dist 并保留 /pdfjs/ 与 /assets/。前端首次打开阅读器才加载 PDF.js。
- 运行前端坐标回归时在 frontend 执行 `node --experimental-strip-types tests/location.mjs`。Edge 验收截图索引保存在本机 .runtime/stage4/index.html。

## 账号使用

首次使用请通过 /register 创建普通用户，用户名以字母开头，3–32 位，密码需包含字母和数字且至少 8 位。可用用户名或邮箱登录。工作区右上角头像菜单可进入个人设置、切换主题或退出。系统状态位于 /settings?tab=system。上传头像时选择图片后再确认上传。修改密码会退出所有设备。

本机已迁移到 0011。更新旧版环境时，先执行 setup.ps1 更新依赖，将 backend/.env 的 TOKEN_MINUTES 设为 20，确认目标库和备份，再在 backend 执行 Alembic 升级。后端沿用 PyMuPDF，前端需要更新依赖。

### 创建管理员

在 MySQL 已启动的情况下，从项目根目录运行以下命令。选择未注册的用户名与邮箱，按提示输入两次密码，输入时终端不会回显。命令只创建新账号，不会提升已有用户权限。

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.cli.create_admin
Set-Location ..
```

登录管理员后可访问 [管理概览](http://localhost:5173/admin) 和 [用户列表](http://localhost:5173/admin/users)。首个注册用户仍为普通用户。没有默认密码。生产环境请设置 ENVIRONMENT=production、独立随机 JWT_SECRET、HTTPS 和明确的 CORS_ORIGINS。开发地址使用同一主机名，避免混用 localhost 与 127.0.0.1 的 Cookie。

### 完整测试

本机已配置隔离库。在项目根目录运行以下命令。

```powershell
.\backend\.venv\Scripts\python.exe scripts/test-backend.py
.\backend\.venv\Scripts\ruff.exe check backend/app backend/tests
```

迁移与测试只使用本机 3308 上的独立测试库。其他机器需先建库并在 .runtime/stage2.json 填写 DB_NAME、DB_USER、DB_PASSWORD 三个字符串。库名须以 paperflow_test_ 开头，后缀只含小写字母或数字，账号仅授权该测试库。直接在普通开发库运行 pytest 会跳过数据库用例。本轮 114 项后端测试通过，Edge 截图索引位于 .runtime/stage7/index.html，仅保存在本机。

## 使用选段助手

在 backend/.env 中手动设置 LLM_BASE_URL=https://api.deepseek.com、LLM_MODEL=deepseek-flash 和 LLM_API_KEY。仅在本机后端填写自己的密钥，禁止贴入聊天、前端或版本库。旧环境不会自动换模型。2026-12-31 按 [模型与价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) 与 [对话补全](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/) 核对，文档当前列出 deepseek-flash 和 deepseek-v4-pro，旧默认 deepseek-chat 未列入可用名称。默认使用 Flash 非思考模式，按输入缓存和输出分别计价，本站只记录 Token。

首次从 0004 升级请先备份，按上面的迁移步骤升级至 0011。修改配置后在根目录执行 .\scripts\stop-dev.ps1 和 .\scripts\start-dev.ps1。在 [系统状态](http://localhost:5173/settings?tab=system) 查看配置和自己的调用记录。配置检测不会消费，也不能证明密钥有效。未配置时其他功能照常可用。

在阅读器中选择同页文字，窄屏点“更多”，选择翻译、解释、概括或提问。核对摘录与输出语言，再点“确认发送”。这会把选段和主动填写的问题发送给外部 DeepSeek 服务，可能计费。可停止、返回原文、复制或另存批注。另存后仍须点击“保存标记”。未保存的回答随页面关闭或更换选段清除。管理员在 [管理后台](http://localhost:5173/admin) 核对脱敏记录。

- 默认单人并发 1，每分钟 8 次。选段 6000 字、问题 500 字、输出 2048 Token。超时及限额见 backend/.env.example。单进程运行，反向代理禁用缓冲、自动重试和断开后继续转发。
- 生成失败时按 [接口文档](docs/api.md) 检查配置、授权、余额、限流和超时。已产生的输出不会自动重播，停止前产生的 Token 仍可能收费。请勿发送无权共享的内容。
- 本轮使用合成 PDF 与 HTTPX MockTransport 验证，无真实扣费或真实模型质量评估。详见 [验收记录](docs/progress.md)。

## 多轮文献问答

从文献库勾选论文后选择“针对所选论文提问”，或打开[智能问答](http://localhost:5173/chat)。先选范围和检索方式，输入问题，Enter 在本机检索，Shift + Enter 换行。可以查看原文、取消预览或修改问题。只有确认后才通过后端向 DeepSeek 发送当前问题、显示的上文问题与勾选的片段、来源序号、章节及页码。此步骤可能产生费用。不要发送无权外传的材料。未配置密钥时仍可在本机查证。

模型配置沿用后端 LLM_* 环境变量。QA_BUDGET 默认 4400 字符，QA_EXCERPT 为 1100，每轮 QA_SOURCES 默认 6，生成上限用 LLM_MAX_TOKENS。准备有效期 10 分钟。更换范围后不会带入原问题。点击回答编号查看来源，再选择“查看原文”。问题和回答在本机 MySQL 留存，可删除会话，脱敏用量记录保留。索引重建后旧引用可能失效，请重新检索。

隔离库执行 `backend\.venv\Scripts\python.exe scripts\retrieval_eval.py --qa` 可复测本地查证，前置条件见[检索实验](docs/retrieval-evaluation.md)。[问答验收报告](docs/rag-qa-evaluation.md)区分本地检索和模拟生成。

## 本地全文检索

新环境先按上文安装依赖并升级数据库。仅模型准备需要联网，从项目根目录运行以下命令。已有文件通过 SHA-256 校验时会直接复用。服务本身不会下载模型。

```powershell
.\backend\.venv\Scripts\python.exe scripts\prepare-model.py
.\scripts\start-dev.ps1
```

在文献库上传 PDF 或勾选已有论文，点击「建立索引」。每批最多 50 篇。等待解析、分块、编码及校验完成，再打开 [全文检索](http://localhost:5173/retrieval)，指定文献、文件夹或全部范围，选择关键词、语义或混合模式，提交后点击「查看原文」。回到检索页可继续查看结果。查询和论文只在本机处理，检索不需要 DeepSeek 密钥。

模型目录默认 models-cache/bge-m3，向量目录 storage/vectors。缺模型时可建关键词索引，准备好模型后重建。出现存储错误时检查剩余空间和目录权限，恢复后重试。若向量目录丢失，先重启服务再重建受影响的文献。请勿在运行中移动 Chroma 数据文件。移除索引会保留 PDF 和批注。单进程启动后端，避免多个任务执行器争用同一库。详见[评测与复现](docs/retrieval-evaluation.md)。
