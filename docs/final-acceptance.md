# 0.11.0 本机验收记录

基线 d4815ae，开发库仅前向迁移。Edge 使用从压缩包解出的 ASGI 站点、独立恢复库、分别授权的普通用户与临时管理员，切断外部模型连接。下表文件名对应本机 .runtime/stage11/index.html 和同目录 PNG。浏览器实测和自动化覆盖分别写明，未把历史生成计入新请求。

|编号与前提|操作及预期|本轮结果与证据|
|---|---|---|
|U01 空账号|注册、登录、保存个人资料、退出，期望空库无示例数字|Edge 完成，blank、newdesk。退出触发的重复概览请求已修正。test_accounts 覆盖过期、刷新竞争和隔离|
|U02 专用管理员和第二普通用户|检索用户、翻页后返回、查看详情、禁用和恢复，旧凭据应持续失效|Edge 两次旧会话均 401，重新登录正常。普通账号管理路由转 403，接口 403。自禁拒绝、请求编号与事件一致见 test_operations。events|
|L01 两份合成 PDF 与公开论文|批量导入、重复、无效、超限、建库、筛选，预期状态与列表一致|Edge 批量两份成功，移入回收站后恢复、空回收站验证通过，重复两份识别，部署接口无效 422、超 50 MiB 返回 413。缺模型时两篇仅关键词，工作台与 /papers 总数相同。library、newdesk。test_library 核对题录、分类和回收恢复，test_retrieval 另测无文本、失败重建及取消|
|R01 原版 DPR、FiD|目录与缩略图、搜索 passage、翻页、选段翻译、保存松绿批注、缩放、刷新|Edge 阅读双栏，刷新回到第 4 页。outline、search、translate、mark、readerEnd。翻译为离线流，未评价译文。旋转裁剪另由坐标与分块测试覆盖|
|P01 历史精读|打开版本核对原文和缺失项，预览时排除来源，确认后才可生成|Edge 读取已保存 DPR 报告，review，reviewScope 取消一条证据。test_review 的 stream、guard、outline、private、metric_boundaries 验证选材、版本、缺失项和行引用，生成用隔离响应。未新增真实精读|
|Q01 两篇合成论文|选篇、预览取消、取消部分证据、停止并重新生成、编号回跳、第二篇追问、刷新历史|Edge 在无模型部署用 BM25 找到证据，MockTransport 分片，追问仅显示第 2 篇，刷新后两条引用仍可见。qapreview、qastopped、qacitation、qaorigin、qasecond。test_chat 验证失效和越权，混合实测单列|
|M01 隔离副本已有导图|新增节点、搜索、刷新、SVG 导出、两窗口分别保存|Edge 折叠再展开，双窗口看到了保存冲突，后写未静默覆盖。map、conflict、tree.svg。节点来源和折叠沿用 review 与前端树测试，未切换 Markmap|
|C01 公开两篇与合成四篇|核对缺项、实验条件、调换列、按结果筛选、回跳，下载 CSV 与 Markdown|真实对比已保存分析可读，realmatrix、insights、matrix.csv、matrix.md。合成样本 B 左移后 A3 仍回到第 2 页，返回列序及焦点保持。synthmatrix、drawer。2–4 篇、基准方向与不可比较规则见 test_comparison、comparison.mjs|
|N01 公开引文和合成问答|选段及问答存笔记，检查综述、单章预览取消、旧稿恢复、三种下载|Edge 通过，excerpt、capture、section、history、check.docx/md/xlsx。Edge 从真实对比按篇转存进写作，在隔离副本改标题并撤销，fromComparison。重排按 writing.mjs 和 test_writing 回归。Office 实开 Word 2 页、Excel 2 表，导出 PDF 分别 2 和 15 页，逐页渲染。Excel 长来源附录占页较多，建议正文展示用 Word|
|N02 FiD 同页两个键|预览合并入口，逐段打开并返回，不能串篇|桌面第 1 段、390 手机第 2 段分别落到第 3 页不同区域并恢复焦点，group1440、group390、quote1/2、paper1/2。历史直出 27 次和修订稿 24 次定位重新核对，见专项记录|
|S01 调用和事件|五种状态、日期与账号筛选、未知值、耗时、分页、CSV|闰日 5 次，结束 4，完成 2，占 50%，总量 330，未知 2。换页大小结论相同，次日零用量与只有输入独立。管理员无个人记录时比例为空。账号操作、管理员动作筛选返回、CSV 下载已测。day1366、night390、events|
|S02 独立部署|检查刷新、Cookie、CORS、PDF Range、流式和数据库故障|Edge 1440×900、1366×768、390×844 明暗，统计表可聚焦、横滑，无页面横向溢出，修复 MIME 后工作流无未捕获脚本异常。健康检查模拟断库 503 无内部异常。详见 deployment.md|

## 可复跑的命令与结果

从项目根目录用 backend/.venv/Scripts/python 执行 scripts/test-backend.py，隔离 MySQL 全部 202 项通过，172.41 秒。包含原 199 项与新增统计审计、断库、严格 JSON。test_ai、test_chat 和 test_writing 覆盖无密钥、超时、限流、格式错误、停止、断流及来源失效。Ruff check app tests alembic serve.py、python -m pip check、alembic current 和 check 通过。0011 前向、一次性回退再升级及数据核对见 database.md。

frontend 下 node tests/location.mjs 通过 48 组，node --test tests/review.mjs tests/comparison.mjs tests/writing.mjs tests/desk.mjs 通过 22 项。npm run typecheck、npm run lint、npm run build 通过。原构建需显式设置 .mjs 的内容类型，修复后生产包正常阅读。

另行运行 scripts/retrieval_eval.py --qa，4 篇合成论文、13 页、48 块，12 道有答案题。三项指标依次为 Hit@1、Hit@5、MRR@5。BM25 为 0.500/0.500/0.500，26.4 ms。BGE-M3 为 0.917/0.917/0.917，202.6 ms。RRF 为 0.917/0.917/0.917，196.9 ms。冷启动 5.52 秒，建库 16.37 秒，工作集峰值 1214.7 MiB。第 12 题仍未找到直接证据，拒绝作答。第 13–15 题无答案均拒绝。混合与向量本次打平。不能将小样本外推为通用准确率。

## 边界

本轮线上请求 0，费用未估算。历史三次真实综述总用量 14950，完成一份另两份被拒。脱敏统计包含失败请求及隔离测试，截图非真实用户流量。历史模型直出与人工修订见 [逐项核对](research-output-evaluation.md)。未测并发容量、异机全新安装、公网 HTTPS、完整向量快照恢复或最新提示词线上稳定性。规则不能证明学术陈述为真。

## 提交前复核

原套件 202 项全部通过（174.25 秒）。修订后通过 PYTEST_ADDOPTS 指定 tests/test_operations.py、tests/test_ai.py、tests/test_writing.py 复跑 43 项（54.27 秒），包括十条同类会话取最新八条的新用例。两批有重叠。0011 head、Alembic check、pip check 和 Ruff 正常。前端 48 组坐标、22 项功能测试通过，改动后重新执行 ESLint 与含类型检查的生产构建。

源码包 253 文件校验通过。从解包目录加载后端，使用当前构建的 dist 和隔离恢复库，Edge 验证 119 个接口定义、健康检查均 200、普通账号访问管理系统状态 403、PDF 前 100 字节 206、阅读器渲染。工作台显示 8 条，综述 1440 和 390 宽度无整页溢出。管理员模型统计越界页回到有效页，清除筛选后导出 CSV，操作日志原条件再次查询 200。未捕获页面脚本错误。未新增线上生成。保留问题有同名草稿辨识、移动端工具区高度、统计密度和新版真实生成效果待验证。
