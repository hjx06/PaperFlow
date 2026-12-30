# PaperFlow 开发约定

本项目为个人 Web 课程设计，目标是对学术论文提供带原文证据的问答和横向比较。先阅读 docs/progress.md 和相关模块，保持已有功能与任务书一致，不随意重构完成的模块。代码和文档限定在 PaperFlow 内。

- Vue 3 使用 Composition API、script setup 和严格 TypeScript。views 负责页面，components 放公共交互，composables 管理异步流程，api 处理通信，stores 存共享状态。复用 CSS 变量、Lucide 和 Element Plus，检查明暗主题、焦点、窄屏和加载失败状态。未接入功能标明进度，不用虚假数据冒充真实功能。
- Python 3.11 遵守 PEP 8 和完整类型注解，复杂逻辑用中文解释原因。FastAPI 路由负责协议，services 组织业务，repositories 访问数据，models 与 schemas 分离，core 管理通用设施。单体架构按需扩展。
- 异步 MySQL 8 使用 utf8mb4。变更模型后在 Alembic 注册元数据并生成独立版本，审查升级降级 SQL，在隔离库验证 upgrade head 和 check。禁止对已有无关库执行写操作。更新 database/schema.sql 和 docs/database.md。
- /api/v1 普通响应保留 HTTP 状态和 code、message、data、request_id。下载、PDF 和 SSE 使用原生协议。接口变更同步 OpenAPI 与 docs/api.md。
- 密码仅存 Argon2 哈希。JWT 必须验证，资源归属在服务端检查。禁止记录请求正文、令牌、数据库密码或密钥。禁止提交 .env、.runtime、用户文献、向量和模型。未经授权不调用付费接口或推送远程。
- 每轮执行相关测试，完整验收包括 pytest、ESLint、类型检查、生产构建、真实接口和浏览器交互。记录实际测试、未覆盖项和已知问题到进度与变更记录。
