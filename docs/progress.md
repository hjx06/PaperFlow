# 第一阶段验收 · 0.1.0

## 当前状态

已完成基础服务、用户与偏好模型、初始迁移、接口和安全基础、首页及工作区、16 条前端路由、明暗主题、真实系统状态、开发脚本和迭代文档。AI 只定义生成协议，RAG 只定义引用证据结构。未启用大模型、未下载向量模型。当前没有进行中的业务开发。

## 本机环境

- Windows 机器原有 D:\新建文件夹\python.exe 为 3.12.4。通过 uv 获取 3.11.15 并创建 backend/.venv，未更改全局 Python 包。
- Node 22.18.0、npm 10.9.3、Git 2.47.1.windows.2。初始 E 盘可用 42.66 GiB，验收时约 39.71 GiB。
- 原 MySQL 服务占用 3306，本机客户端版本 9.7.0。独立 MySQL 8.4.10 使用 127.0.0.1:3308。前后端使用原先空闲的 5173 和 8000。
- 前端 Vue 3.5.48、TypeScript 5.9.3、Vite 7.3.8、Vue Router 4.6.5、Pinia 3.0.4、Element Plus 2.14.10、Tailwind CSS 4.3.5、Axios 1.23.0、Lucide Vue Next 0.525.0、ESLint 9.39.4、Prettier 3.10.3。
- 后端 FastAPI 0.170.5、Uvicorn 0.58.0、SQLAlchemy 2.0.59、asyncmy 0.2.18、Alembic 1.20.1、Pydantic 2.14.4、Pydantic Settings 2.16.4、HTTPX 0.29.0、PyJWT 2.15.1、argon2-cffi 25.1.0、pytest 9.2.0。完整版本见两个锁文件。

## 验收记录

|项目|运行结果|
|---|---|
|setup.ps1、check-env.ps1|已有环境重复初始化通过，pip check 无损坏依赖|
|start-dev、stop-dev|连续停止两次、重新启动、重复启动通过。Windows PowerShell 再次启动能识别项目进程|
|Alembic|upgrade head 成功，current 为 0001，check 无差异。查询确认两张业务表及 alembic_version 使用 utf8mb4_0900_ai_ci|
|pytest|5 项通过，覆盖系统响应及请求 ID、无数据库、密码和令牌、敏感配置、路径边界|
|真实联调|三接口经 Vite 代理均返回 200。关闭项目数据库后 /health/db 返回 503，后端正常，恢复后重新检测成功|
|前端工具|npm install、typecheck、lint、build 通过|
|Edge 浏览器|使用本机 Playwright 打开实际页面，1366×768、1024×720、390×844 截图检查。导航与折叠、菜单、主题刷新保留、动态路由、404、空状态、加载和失败反馈通过。延迟放行真实数据库请求观察加载态。正常流程无控制台错误，Swagger 显示 3 个接口|

本机截图和浏览器检查脚本位于被忽略的 .runtime 下，未作为应用运行依赖。未验证其他浏览器和生产部署。

## 已知事项与下一步

- 本机 .runtime/mysql8 保存运行中的项目数据库。另有一份不参与运行的 .runtime/mysql-8.4.10-winx64 解压副本，约 1.17 GiB，自动审批阻止递归清理。数据库数据与本地配置不纳入 Git。
- 登录、注册、个人资料、文献管理、阅读、智能问答、对比、笔记、综述、导图、管理后台等仅提供页面入口。文件上传下载仅有前端请求扩展。尚无真实用户或论文。
- 下一步建议开展第二阶段账号和权限模块，优先完成注册、登录、身份查询、退出与禁用校验，再增加跨用户资源隔离测试。
