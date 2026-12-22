# 金融智能知识库 · V0.2 开发任务

**当前阶段**　P9-01 导入与检索代码完成，远程年报迁移受阻。P8-04 已统一加载项目根目录环境文件。冷启动与排练见[交接](HANDOVER.md)。AT-01～12、PT-01～08 已通过，BT-06 的 GPU 对照待部署。逐项结果见[验收记录](ACCEPTANCE.md)。

[需求](PRD_Demo.md) · [接口](SPECS.md) · [权限](PERMISSIONS.md) · [架构](../ARCHITECTURE.md) · [协作规则](../AGENTS.md) · [验收](ACCEPTANCE.md)

## 已完成任务卡 · P1-01 离线入库骨架

**目标**　用一段固定的虚构年报文本，单独运行任一节点和整条顺序流程。检查从输入到模拟发布的字段与顺序。只用 Python 3.11 标准库，不读取真实文件、不访问网络、数据库、模型或 HTTP，不实现业务权限。

**新增文件**　`backend/app/`、`pipelines/`、`ingest/` 和 `nodes/` 对应的包初始化文件。下表相对 `backend/app/pipelines/ingest/`。另建 `tests/unit/test_ingest_skeleton.py`，同步根 README、ARCHITECTURE 和本任务状态。

| 文件 | 输入 → 输出 |
|---|---|
| `graph.py`、`state.py`、`base.py`、`README.md` | `run_ingest(state: IngestState) -> IngestState`，声明顺序、类型、错误上下文及运行说明 |
| `nodes/a_validate_document.py` | task_id、knowledge_base_id、document_id、filename、sample_text → validated |
| `nodes/b_parse_document.py` | sample_text → blocks |
| `nodes/c_clean_content.py` | blocks → cleaned_blocks |
| `nodes/d_describe_figures.py` | cleaned_blocks → figure_descriptions |
| `nodes/e_split_chunks.py` | cleaned_blocks → chunks |
| `nodes/f_enrich_metadata.py` | chunks、figure_descriptions → search_texts |
| `nodes/g_generate_embeddings.py` | search_texts → embeddings |
| `nodes/h_store_indexes.py` | embeddings、chunks → indexed_chunk_ids |
| `nodes/i_extract_relations.py` | chunks → relations |
| `nodes/j_verify_and_publish.py` | indexed_chunk_ids、relations → simulated_result |

**状态与风险**　明确注释每个字段，使用类型化的内容块、切片和模拟产物。各节点统一 `process(state)`，单独运行时自备固定输入。显示模拟标记，不把样例写成真实任务完成状态。脚手架通用的 intermediate/result 字典要换成上表的字段。

**验证命令**　在项目根目录打开 PowerShell。

```powershell
Push-Location backend
try {
    & 'D:\env\python3.11\python.exe' -m app.pipelines.ingest.nodes.e_split_chunks
    & 'D:\env\python3.11\python.exe' -m app.pipelines.ingest.graph
    & 'D:\env\python3.11\python.exe' -m unittest discover -s ../tests/unit -p 'test_ingest_skeleton.py' -v
} finally {
    Pop-Location
}
```

**通过条件**　测试覆盖 10 个节点独立运行、顺序 a～j、输入标识保留和模拟结果可复现。单节点和全流程均可直接阅读输出。结构检查通过，交付本轮提交号及 diff。

**实测结果**　Python 3.11.18 下，e 节点输出 1 个切片，整条流程依次执行 a～j，输出 2 个模拟索引切片和 1 条模拟关系。5 项单元测试通过，其中包含 10 个独立节点入口。结构检查未发现超长源码文件或函数。

## 已完成任务卡 · P1-02 Python 项目环境

**交付**　根目录新增 `.python-version`、`pyproject.toml` 和 `uv.lock`。需要 Python 3.11，pytest 与 Ruff 放在开发依赖组。pytest 从根目录发现 `tests/` 下的测试。Ruff 检查 `backend/` 和 `tests/` 中的基础语法、导入与名称使用。

**实测结果**　uv 0.14.0 用 Python 3.11.18 建立 `.venv`，并在另一个空环境中用本地缓存离线重建。两次均通过 5 项 pytest 测试及 15 个子测试。锁文件检查、Ruff、e 节点和入库流程冒烟通过。命令见[本地开发](../README.md#本地开发)和[入库流程](../backend/app/pipelines/ingest/README.md#运行)。

## 已完成任务卡 · P1-03 五节点问答骨架

Python 3.11 下锁定 LangGraph 1.3.5。离线运行通过 9 项测试和 15 个子测试，Ruff、独立召回节点和三条流程冒烟通过。问答节点使用虚构样例。P2-01 优先从本机的 `金融知识库_汇总/官方文档/02_periodic_reports` 筛选一份来源和使用条件明确的年报，供后续运行真实入库链路。命令见[问答流程](../backend/app/pipelines/query/README.md)。

## 已完成任务卡 · P6-01 本人会话、三轮记忆和失权依赖

**目标**　本人会话与轮次持久化、三轮记忆选取，以及撤权或删除来源后的历史与记忆处理。SSE、停止、在途撤权与重启遗留状态留给 P6-03。

**新增文件**　`backend/app/repositories/conversations.py`、`backend/app/security/conversation_access.py`、`backend/app/pipelines/query/memory.py`、`backend/app/api/conversations.py` 和 `tests/unit/test_conversations_api.py`。`POST /query/txt` 增加可选 `conversation_id`。

**状态与风险**　轮次记录问题、回答、状态、选库、实际送入模型的全部本地来源、记忆依赖轮次和 Trace ID。记忆只取最近连续、已完成、来源有效且库集合相同的最多 3 轮，遇到第一个不满足条件的轮次即截断。来源被删除时引用标记 `available=false` 并排除记忆；失权时隐藏整轮、引用和标题，并连带隐藏依赖它的轮次。会话问答仅在 `mode=fast` 或 `smart` 下可用，省略 mode 时传 `conversation_id` 返回 422。网页来源本轮不落轮次。指代补全后的问题同时用于召回、重排和选证。

**验证命令**　在项目根目录打开 PowerShell。

```powershell
uv run --locked --offline pytest -q tests/unit/test_conversations_api.py tests/unit/test_protected_txt_api.py tests/unit/test_query_plan.py
uv run --locked --offline ruff check backend tests
```

**通过条件**　会话与轮次只对本人开放；记忆按连续性、状态、来源有效性和库集合筛选；删除来源与撤权在历史和记忆中表现不同；活动生成期间删除返回 409。

**实测结果**　5 项会话测试通过，全量 51 项测试与 15 个子测试通过，Ruff 与问答流程冒烟通过。测试使用内存 MongoDB 及模拟检索与模型替身，未做真实服务调用，因此 AT-08、AT-10、PT-06、PT-07 仍待 P6-03 的 SSE 入口实测。

## 已完成任务卡 · P6-02 有据回答、澄清、拒答和引用校验

**目标**　按意图与证据产出有据、部分有据、拒答、澄清和闲聊五类回答，服务端逐条校验引用并说明缺口。澄清、拒答与闲聊轮次不进入记忆。SSE、停止、在途撤权与重启遗留状态留给 P6-03。

**新增与改造文件**　新增 `backend/app/pipelines/query/answer_text.py` 和 `tests/unit/test_answer_kinds.py`。改造 `txt_answer.py`、`nodes/e_generate_answer.py`、`memory.py`、`repositories/conversations.py`、`api/conversations.py`、`api/txt_query.py`、`prompts/query/select_txt_evidence.txt`、`tests/unit/test_txt_answer.py` 和 `tests/unit/test_conversations_api.py`。

**状态与风险**　`TxtAnswer` 增加 `kind` 与 `missing`，轮次记录并回显回答类型，`POST /query/txt` 响应增加 `kind`。摘录至少覆盖一个所问年份即可成段，不含所问年份的摘录不单独成段，未覆盖年份写入缺口说明，拒答时同时列出缺失项。无效 match 记 warning 跳过且不写原文，整体结构非法仍按服务异常处理。冲突来源按编号并列原文与出处，不做数值比对、口径替代或推算。网页证据本轮仍不进入回答，AT-07 留待后续。假设文本不进入回答、引用与选证请求。

**验证命令**　在项目根目录打开 PowerShell。

```powershell
uv run --locked --offline pytest -q tests/unit/test_txt_answer.py tests/unit/test_answer_kinds.py tests/unit/test_conversations_api.py tests/unit/test_protected_txt_api.py tests/unit/test_query_plan.py
uv run --locked --offline ruff check backend tests
```

**通过条件**　摘录由服务端按原文行重建；部分有据时只答有据部分并说明缺口；缺证据时明确说明未找到依据；澄清与拒答轮次截断记忆；假设文本不出现在回答、引用与模型请求中。

**实测结果**　全量 59 项测试与 15 个子测试通过，Ruff 与问答流程冒烟通过。测试使用内存 MongoDB 及模拟检索与模型替身，未做真实服务调用，因此 AT-08、AT-09、AT-10、BT-08、PT-06、PT-07 仍待 P6-03 的 SSE 入口与 P8 实测。

## 阶段计划

每行列出交付目标。多节点目标按节点拆卡，首轮只生成离线骨架。完成时补充可复现证据和状态。状态使用待确认、待办、进行中、受阻、完成。阶段依次推进，服务受阻时优先做同阶段可独立验证的工作。

| 编号 | 状态 | 交付目标 | 验证依据 |
|---|---|---|---|
| P0-01 | 完成 | 保存原文，建立本地 Git、架构、权限、协作约束和规格 | 基线与文档差异可独立查看 |
| P1-01 | 完成 | 顺序入库离线骨架 | 上方任务卡与实测结果 |
| P1-02 | 完成 | Python 项目、uv、pytest、Ruff 和环境说明 | 上方任务卡与实测结果 |
| P1-03 | 完成 | 五节点 LangGraph 问答骨架 | 三条路径、范围过滤和空范围测试通过，见上方实测记录 |
| P2-01 | 完成 | [公开样本与标准答案](DEMO_SAMPLES.md)、基础配置、日志、Trace ID 和依赖探测 | [模型 API 实测](ACCEPTANCE.md#p2-01-依赖探测)，Neo4j 后续在 P2-02 验证 |
| P2-02 | 完成 | 对已部署的远程 MongoDB、Milvus、Neo4j 分别验证读写 | [临时数据写入、回读、清理均通过](ACCEPTANCE.md#p2-02-远程数据库读写) |
| P2-03 | 完成 | 本机 TXT 从 A 校验到 J 发布，含 Dense 和可选关系抽取 | [公开年报与合成关系的远程实测](ACCEPTANCE.md#p2-03-真实-txt-入库) |
| P2-04 | 完成 | 本地命令行实现真实召回、模型选证和原文引用 | [有据与缺证据实测](ACCEPTANCE.md#p2-04-真实-txt-问答) |
| P3-01 | 完成 | FastAPI 公共契约、账号初始化、登录、刷新、退出、密码与禁用 | HTTP 契约测试验证会话轮换和撤销，见 [API 运行说明](../backend/app/api/README.md) |
| P3-02 | 完成 | 固定角色、组、库授权、文档限制、范围计算 | HTTP 与范围测试验证个人和组授权、混选拒绝和文档名单 |
| P3-03 | 完成 | 把权限接入现有 TXT 读取与 Dense 检索，记录审计，验证撤权 | [真实服务实测](ACCEPTANCE.md#p3-现有-txt-链路的权限验收)，新增业务入口在各自阶段同步补鉴权 |
| P4-01 | 完成 | 库维护、单文件上传、去重、队列、取消与重启中断 | DM-01～02，AT-01、11，BT-01 |
| P4-02 | 完成 | Markdown、PyMuPDF、MinerU 离线及 API、清洗、标题与递归切片 | DM-03，AT-01～02 |
| P4-03 | 完成 | VLM 图表、图注、增强文本、原图回查 | DM-04，AT-03 |
| P4-04 | 完成 | BGE-M3 Dense、Sparse 和 Milvus BM25 三路索引 | DM-03，AT-06，BT-06 |
| P4-05 | 完成 | 按库、文档、章节或页码抽取三元组，保留资料来源 | DM-05，AT-04 |
| P4-06 | 完成 | 核验发布、删除、清理与在途写入冲突 | DM-01～05，AT-10～11，BT-02、07 |
| P5-01 | 完成 | 查询理解、改写、按需扩展和 HyDE | DM-06，AT-05，BT-08 |
| P5-02 | 完成 | 三路本地召回、图谱路径与真实 MCP，分别测试 | DM-07～08，AT-04～07，BT-03，PT-05 |
| P5-03 | 完成 | RRF、重排、邻接证据与实验接口 | DM-07、11，SP-05～06，BT-05～06 |
| P6-01 | 完成 | 本人会话、三轮记忆和失权依赖 | DM-10，AT-08、10，PT-06～07 |
| P6-02 | 完成 | 有据回答、澄清、拒答、引用校验 | DM-09，AT-08～09，BT-08 |
| P6-03 | 完成 | SSE、停止、故障降级、在途撤权与终态 | ASGI 断连、发送中撤权、部分降级与全通道失败有自动化覆盖。真实 SSE 记录见验收文档 |
| P6-04 | 完成 | 导出 OpenAPI，逐操作检查响应、鉴权、追踪头和错误 | 覆盖原 20 项、SP-12 的 18 项和 TXT 兼容接口。离线导出与测试命令见 [API 说明](../backend/app/api/README.md#导出-openapi)，实现差异见 [规格](SPECS.md) |
| P7-01 | 完成 | Vue 3、TypeScript、Vite、Element Plus、Pinia、路由、请求与流解析 | [运行与测试](../frontend/README.md)。SP-09～10 骨架及 BT-04 模拟流已验证，真实停止后历史核对留给 P7-04 和 P8 |
| P7-02 | 完成 | 登录、个人中心、系统管理、授权与审计界面 | [运行与测试](../frontend/README.md)。Chrome 双账号冒烟覆盖改密、退出、禁用、逐项撤权、文档限制与审计筛选；后端使用内存 MongoDB 替身，PT-01～04、08 的真实服务回归仍在 P8 |
| P7-03 | 完成 | 知识库管理、任务、切片、PDF、图表预览 | DM-01～05 的管理界面已接入。用内存 MongoDB 和虚构数据完成浏览器冒烟。AT-01～04 的真实服务联动按 P7-05 和 P8 验收。见[运行与测试](../frontend/README.md) |
| P7-04 | 完成 | 智能问答、历史、来源、追问与停止 | Chrome 使用真实 FastAPI 路由和内存替身验证历史、追问、停止后终态和桌面及窄屏来源预览。AT-08～10、PT-06～07 的真实服务回归在 P8 |
| P7-05 | 完成 | 检索实验台、对比视图与页面联动 | DM-11、SP-06 与 SP-10 的页面已接入。Chrome 使用真实 FastAPI 路由和内存替身验证 HyDE 开关对照、重排、两跳来源、Trace ID、页面联动和角色限制。远程通道与 PT-05 的真实服务回归在 P8 |
| P8-01 | 完成（GPU 对照待部署） | 真实服务、异常与边界回归 | [回归结果](#p8-01-回归结果) |
| P8-02 | 完成 | 多账号权限回归，包含直调、撤权和模型输入 | [PT-01～08 逐项通过](ACCEPTANCE.md#p8-02-权限回归) |
| P8-03 | 完成 | 冷启动、演示排练、交接与已知限制 | [启动](../README.md) · [排练范围与限制](HANDOVER.md) · [实测](ACCEPTANCE.md#p8-03-冷启动) |
| P8-04 | 完成 | 项目独立环境配置 | [配置模板](../.env.example) · [加载顺序](../README.md#冷启动真实应用) · API 和 CLI 共用配置 |
| P9-01 | 代码已验证，迁移受阻 | 金融多格式切片、本机双向量与 Milvus BM25、逐项召回和证据核验 | [本轮结果](#p9-01-金融文档导入和检索) |

## P8-01 回归结果

从 `13bd5ab` 执行 AT-01～12、BT-01～08。修复了 Windows 模型子进程的 UTF-8 通信、旧版 Dense 索引故障被无可用索引的通道掩盖、网页候选无法生成问答引用三个问题。网页引用沿用现有来源预览，轮次保留标题、地址和发布日期，文档入库与本地来源权限继续按原有流程处理。

横线年度表按对齐的年度列展开为带单位和指标的逐年记录。发布时保存对比年度，检索在已授权范围内同时匹配报告期和对比年度。AT-08 两轮已回查原 PDF 物理页 14。旧发布需重新解析入库才能获得新增的年度信息。

后端 122 项与 15 个子测试、Ruff、离线节点及流程冒烟通过。前端 39 项测试及生产构建通过。BT-05 用固定候选列表验证 RRF 贡献、重复键、非法重排位置与回退顺序。实测命令和服务配置入口见[运行说明](../README.md#真实服务回归)。

| 待补项 | 复测条件 |
|---|---|
| BT-06 | GPU 服务部署后，使用相同输入对照 Embedding 和 Rerank 服务，核对 Dense、Sparse 兼容性和切换重排时索引复用情况。 |

## P8-02 回归结果

从 `faf9fdb` 验证系统管理员、知识库管理员和普通用户的授权、检索、会话与审计边界。后端 122 项测试及 15 个子测试、Ruff、排序节点和入库与问答流程冒烟通过。前端 39 项测试、生产构建及 Chrome 同机切换通过。本卡仅更新文档，三路权限对照使用隔离应用接入的在线双向量编码，默认启动配置保持不变。

## 现场演示

1. 管理员导入公开年报，核对切片、表格、页码和图表。
2. 用户询问归母净利润，追问上一年，再问缺失年份。
3. 管理员比较单路与混合检索、HyDE 开关和同一候选集的重排结果，核对关系与网页来源。
4. 切换客服和投研账号对比同题结果。撤销授权后复查历史、文件链接、追问和审计。
5. 展示单路降级和全通道故障，结束后恢复联网关闭。按[验收记录](ACCEPTANCE.md)披露未通过或受阻项目。

## P9-01 金融文档导入和检索

按已确认的一张卡同步后端 adapters、ingest、query、repositories、api，前端知识库与实验台、依赖、配置样例、提示词、运行文档和回归测试。不改图谱抽取流程。输入为已授权文档或问题，产物为结构化来源、两张共享集合的版本数据、READY 指针和逐项引用。模型不兼容、撤权、写入或回读失败时不切换。

本轮 103 份财报 JSON 均识别出代码、主体和年度。逐条校验了 8,221 个正文切片、7,084 个父表切片与 45,583 个行切片的长度和来源。空白表不生成空证据。结构质量按保守规则判定，不代表人工确认的正确率。

从仓库根目录运行 `uv run --locked --offline pytest -q -p no:cacheprovider`、`uv run --locked --offline ruff check --no-cache backend tests`，137 项与 15 个子测试通过。入库 B、E、G 与问答 D、E 以及 ingest.graph、query.graph 的固定输入冒烟通过。frontend 下 `npm test` 40 项通过，`npm run build` 通过。真实与隔离验证边界见[验收记录](ACCEPTANCE.md#p9-01-本机编码和混合索引)。

年报重建未切换。服务恢复后先查当前 READY 和重建任务，单进程启动可使已中断任务进入 FAILED，清理按三元组限定。确认没有在途任务后从文档详情重新提交重建，复核第 5 页、三路命中和新旧版本隔离。保留旧集合及历史发布记录，未验证线上回退。
