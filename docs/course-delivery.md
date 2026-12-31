# 课程交付清单

课题为《基于 RAG 的学术文献智能问答与对比分析系统》。一人完成，按个人完成的模块和设计取舍组织材料。当前交付源码与验收记录。说明书成品、答辩 PPT、视频、教师指定平台提交和 GitHub 发布均待确认。可提取的任务书文本未给出明确的视频分钟数，按教师最终要求执行。

|模块|建议展示图（本机 stage11）|表与核心代码|
|---|---|---|
|用户管理|blank、admin、events|users、user_settings、admin_events，services/accounts.py、api/v1/admin.py、AdminUsers.vue|
|文献管理|library、newdesk|papers、folders、tags、index_jobs，repositories/desk.py、services/pdf_store.py、LibraryPage.vue|
|在线阅读|search、mark、paper2|reading_progress、annotations，ReaderPage.vue、components/reader/usePages.ts|
|精读|review、section（综述选材另示）|paper_reviews，services/review.py、ReviewPage.vue|
|问答|qapreview、qacitation、qaorigin、qasecond|paper_chunks、chat_sessions、chat_messages、message_citations，app/rag、ChatPage.vue|
|思维导图|map、conflict|paper_reviews 内结构化导图，components/review/ReviewMap.vue，原生 SVG 替代预期 Markmap|
|对比|realmatrix、synthmatrix、drawer|comparison_runs、comparison_members，ComparisonPage.vue、components/comparison|
|笔记及成果|capture、audit、group390、check-word0|research_notes、research_sources、syntheses、synthesis_versions，NotesPage.vue、WritingPage.vue、services/synthesis.py、outputs.py|
|运行统计|day1366、night390|ai_call_logs，repositories/ai.py、AiReport.vue|

前端文件从 frontend/src/views 或 frontend/src 起查，后端从 backend/app 起查。ER 图按 database/schema.sql 核对主键、所有权、版本与删除策略。不要展示管理账号、配置、私人内容或整个运行目录。源码包由 scripts/package.py 生成。截图用 .runtime/stage11/index.html 选择，问答流和测试账号统计必须保留隔离说明。

## 说明书章节提要

1. 研究问题与范围。以检索命中和答案正确的区别说明溯源需求。
2. 需求与约束。八模块用例、普通用户与管理员权限、CPU 环境、论文隐私。
3. 架构与数据。Vue 状态、FastAPI 分层、MySQL ER 图、PDF 存储、向量索引。
4. 关键算法。双栏解析、分块与坐标、本地向量和 BM25、RRF、证据筛选、编号校验与拒答。
5. 交互实现。阅读、流式停止、引用回跳、导图冲突、实验归属及版本导出。
6. 实验与测试。区分真实论文、历史模型、合成样本和离线流，报告失败样例、时延及限制。
7. 部署运维和总结。单进程、迁移恢复、统计与后续验证。

## 答辩逐页提纲与视频素材

1. 封面与独立完成范围。2. 从一个学术问题展示证据需求。3. 交互流程和八模块分工。4. 架构与权限边界。5. ER 图与索引切换。6. 双栏定位和多段回跳。7. 三算法比较，12 题混合命中 11 题及反例。8. 多轮问答和证据确认。9. 精读与导图冲突。10. 实验对比及分母误读。11. 笔记、修订和 Office 导出。12. 统计、202 项后端与 48+22 项前端验证、部署恢复及限制。

视频按 [演示路线](defense-demo.md) 录制，保留从问题到证据再到成果的连续操作，插入恢复与异常场景。用量与结果来源单独标注，不剪掉失败原因。
