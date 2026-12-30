# 架构与数据流

前端使用 Vite 开发服务器，浏览器通过 /api 代理访问单个 FastAPI 应用。后端采用模块化单体，避免个人课程设计引入额外服务。MySQL 8 负责业务数据，本地目录预留文件和向量存储。

## 当前调用路径

1. Vue Router 切换首页与 AppLayout。Pinia 管理折叠、移动菜单和主题，主题写入 localStorage，尚未读取用户偏好表。
2. 个人设置页调用 useStatus，通过 api/system.ts 并发请求三个接口。Axios 处理超时、令牌提供函数、取消、统一错误及上传下载扩展。离开页面取消未完成请求。
3. FastAPI 中间件生成请求 ID 并记录路由、状态和耗时。api/v1 选择响应结构，services/health.py 在五秒总时限内从连接池执行 SELECT 1。数据库失败独立返回 503。
4. db/session.py 的会话依赖通过事务上下文提交或回滚。身份依赖验证 JWT 后经 repositories/users.py 查询账号状态，管理员检查使用数据库角色。当前三个接口公开，登录业务尚未接入。
5. 应用启动时创建文件目录，退出生命周期释放引擎。Web 和 MySQL 使用独立进程，本地 PowerShell 根据进程号、启动时间与程序路径识别项目服务。

## 后续模块边界

- ai/contracts.py 只定义普通、JSON 与流式生成接口及用量、耗时结构。未来在适配器实现 DeepSeek、超时和错误映射，按任务集中管理提示词。SSE 将使用独立的 api/stream.ts，通过 fetch 读取事件流、支持取消和结束事件，绕开普通 JSON 解包。
- rag/evidence.py 定义页码、坐标和引用编号。计划由 PyMuPDF 分页解析，清洗分块并保存原文位置。先按用户和选定论文限定检索范围，再融合 BGE-M3 / ChromaDB 与 BM25 结果，构建编号上下文。回答引用回到 PDF.js 双栏阅读器，无证据时明确提示。
- 按实际功能增加 prompts、tasks、PDF.js、Markmap、ECharts 等模块。当前没有模型、向量索引、业务文献或后台任务。
