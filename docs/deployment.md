# PaperFlow 0.11.0 本机部署与恢复

## 三种运行环境

开发用 localhost:5173 的 Vite 代理 /api 至 8000，MySQL 8 在回环地址 3308。项目根目录执行下列 PowerShell 命令。准备 Git、Python 3.11、Node 22.18+、npm 10 和 MySQL 客户端。首次安装需要依赖源。已有环境不要重建数据目录。

    .\scripts\setup.ps1
    .\scripts\check-env.ps1
    .\scripts\start-dev.ps1
    .\scripts\stop-dev.ps1

setup 只在缺失时生成配置和随机 JWT_SECRET。按 backend/.env.example 填 DB_HOST、DB_PORT、DB_USER、DB_PASSWORD、DB_NAME，空实例先新建 utf8mb4 库，账号仅授权该库。后端依赖锁为 backend/requirements.lock，前端用 package-lock.json 和 npm ci。先停写备份，再在 backend 目录执行以下命令。已有管理员时跳过最后一步，注册不会自动提权。

    .\.venv\Scripts\python -m alembic current
    .\.venv\Scripts\python -m alembic upgrade head
    .\.venv\Scripts\python -m alembic check
    .\.venv\Scripts\python -m app.cli.create_admin

隔离测试按 README 建专库，使用独立的 .runtime/stage2.json 和专属存储。paperflow_test_ 前缀会禁用开发 .env 读取。不要并行跑共享同库的 pytest、评测和验收。迁移失败保留现场，切回已验证的备份副本与配套代码。0011 降级会删除事件，仅在一次性库演练。

## 生产静态包演练

打包前确认新增源码已纳入 Git，脚本仅读取 Git 跟踪路径的工作区内容。检查 git status 后从根目录运行 python scripts/package.py，将 .runtime/stage11/PaperFlow-source.zip 解压到独立目录。进入解压目录重做初始化，单独配置库、STORAGE_DIR、VECTOR_DIR、MODEL_DIR、JWT_SECRET。回环演练 CORS_ORIGINS 设为 ["http://127.0.0.1:8021"]，同一浏览器统一使用这个地址。禁止指向开发库和开发 Chroma。

    cd frontend
    npm.cmd ci
    npm.cmd run build
    cd ../backend
    .\.venv\Scripts\python -m uvicorn serve:app --host 127.0.0.1 --port 8021 --workers 1

Ctrl+C 停服务。serve.py 先匹配 FastAPI 接口与 Swagger，最后分发 dist 和 HTML 导航，API 未命中不会回退到首页。生产演练在同一进程直接分发 API，省去第二跳代理。需要反代时保留 Origin、Cookie、Range、Content-Range，禁用 SSE 响应缓冲，读取超时大于生成上限，代理上传上限预留 multipart 开销。正式域名启用 HTTPS、ENVIRONMENT=production、明确 CORS 与独立强密钥，刷新 Cookie 使用 Secure、HttpOnly、SameSite=Lax。单进程持有后台任务和向量客户端，多个 worker 会争抢任务并触发恢复逻辑。

本轮从 zip 解压启动 serve:app，复用本机已安装虚拟环境与刚构建的 dist，回环 8021，独立库与存储，未做全新机器断网安装或公网部署。外联被测试夹具阻断，DeepSeek 仅 MockTransport。浏览器刷新深链、静态模块、Cookie 可用，CORS 允许与拒绝分别 200/400。Windows 把 .mjs 标为 text/plain 导致 PDF.js 失败，显式设置 JavaScript MIME 后恢复。PDF 前 100 字节 206，非 PDF 422，50 MiB 多 5 字节返回 413，SSE 10 条 data 跨约 0.78 秒。用户端 5173 和后端 8000 保留作日常验收。

## 备份与恢复

1. 停止写入和索引，记录版本、迁移号、配置项名、文件清单与 SHA-256。私密配置单独保管。使用权限受限的客户端配置文件，口令不进命令行。示例在 PowerShell 中用原生输出文件规避管道转码。

       mysqldump --defaults-file=client.ini --single-transaction --no-tablespaces --set-gtid-purged=OFF --hex-blob --result-file=sample.sql paperflow_sample

2. 同步复制完整 STORAGE_DIR，包括 papers、avatars 等，保留用户子目录和 storage_key。需保留向量能力时停机复制整个 VECTOR_DIR，记录嵌入模型快照和维度。数据库与文件同一时点，禁止单独覆盖在线目录。
3. 在空 utf8mb4 库以 mysql --defaults-file=client.ini paperflow_restore 登录，执行 SOURCE sample.sql。恢复文件到新路径，更新配置，核对 Alembic、用户、PDF 校验和、分块与引用，再启动。避免用生产账号登录测试环境。备份含身份和私人数据，限制访问、加密离线存放，按周期清理。
4. 本次仅复原隔离样本。MySQL 同一服务中新空库、新用户、独立文件目录，备份 1.375 秒，恢复 3.265 秒，耗时不含后续比对。两套演示存储共 41 个 PDF 逐字节一致。数据库对照 161 条论文、2141 块、12 会话、399 引用、14 笔记、27 个稿件版本、104 次调用。库还含历次自动测试元数据，41 份文件仅覆盖演示样本。验证了真实 PDF 阅读、综述引文、笔记和会话。未恢复向量文件，测试了关键词降级。
5. 有网时从根目录执行 backend/.venv/Scripts/python scripts/prepare-model.py，离线机器复制校验后的同版本模型到 MODEL_DIR。缺模型可先用 BM25。恢复不匹配时在文献库重建，旧块与版本绑定的引用可能失效，需重选证据，不把旧引用指向近似匹配。扫描件先 OCR。密钥仅在 backend/.env 配置，未配置仍可本地查证。503 检查 MySQL 服务及权限，401 重新登录，403 确认角色，模型失败按请求编号核对分类后再手动确认。
