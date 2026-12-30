# PaperFlow · 研析智库

基于 RAG 的学术文献智能问答与对比分析系统。第一阶段 0.1.0 已实现工程基础、界面框架和系统状态检查。论文阅读、问答与对比仍在规划中。

## 在本机启动

Windows PowerShell 在项目根目录执行以下命令。当前机器已完成安装，直接启动即可。

```powershell
Set-Location 'E:\学习\web课设\PaperFlow'
.\scripts\start-dev.ps1
```

打开 [首页](http://localhost:5173/)、[个人设置](http://localhost:5173/settings) 或 [Swagger](http://127.0.0.1:8000/docs)。启动脚本在后台运行，重复调用会检查进程身份。修改后端代码后停止再启动，Vite 支持热更新。

```powershell
.\scripts\check-env.ps1
.\scripts\stop-dev.ps1
# 也可分别启动
.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
```

若脚本执行策略受限，可用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-dev.ps1` 仅运行本次脚本。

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

