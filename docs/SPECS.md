# 金融智能知识库 · V0.2 功能与接口规格

**使用顺序**　[Demo PRD](PRD_Demo.md) 定义范围，[权限设计](PERMISSIONS.md) 定义角色与数据边界，[架构](../ARCHITECTURE.md) 说明代码组织。本文约定接口、跨字段条件和失败语义。实现接口后从 FastAPI 导出 OpenAPI，与本规格逐项核对。

**P6-04 实现核对**　前端联调使用[离线导出的 OpenAPI](../backend/app/api/README.md#导出-openapi)。当前前台繁忙为 `409 RUN_BUSY`，入库队列满为 `503 QUEUE_FULL`，不支持的文件类型或解析器为 `422 INVALID_INPUT`。健康检查目前根据 MongoDB 探测返回公开摘要，管理员组件详情仍待实现。

**适用环境**　仅本机、多账号、公开资料。示例使用虚构机构与测试数字。下列均为待实现规格。

## SP-01　公共契约与读写规则

- URL 以 `/api/v1` 开头，下表省略该前缀。JSON 使用 UTF-8 和 snake_case。成功时返回资源本身，204 为空，原件与图片直接返回文件，问答使用事件流。所有响应带 `X-Trace-ID`，有正文追踪标识时与之相同。完整版统一响应封装不在本期。
- ID 视为不透明字符串。请求模型声明字段长度，必需文本去除首尾空白后不得为空，拒绝未声明字段。时间为 UTC ISO 8601，页码、切片序号、候选排名、引用号、事件序号从 1 开始。未知值用 null，不能以 0 代替。
- 分页参数 `offset=0&limit=30`，limit 为 1～100。响应 `items` 与过滤后的 `total` 同时返回，越界为空列表。不分页的知识库列表直接返回数组。同一排序值以 ID 确定次序。
- 问答和实验均显式传非空、无重复的 `kb_ids`。问答需全部可读，实验需全部可管理。缺库或不可见返回 404，正在删除返回 409，不自动回退到全部库。无可用文档时允许新建会话，页面按权限提示导入或联系管理员。启用联网仍可查询公开网页，必须明确来源。
- 请求开始时固定选库和参数，授权变化可以中止请求，不能扩张范围。切库、退出或切换账号时前端中止旧请求、清空候选与引用，忽略迟到响应。

| HTTP | 错误码示例 | 调用方处理 |
|---|---|---|
| 401 | UNAUTHENTICATED | 缺少有效身份或登录已失效，清空当前用户数据 |
| 403 | FORBIDDEN | 缺少操作权限，不返回隐藏资源信息 |
| 404 | NOT_FOUND | 资源不存在、不可见、非本人会话或资产归属不符，统一提示不可用 |
| 409 | INVALID_STATE、RESOURCE_DELETING、INDEX_MISMATCH | 停止当前操作并显示实际冲突 |
| 413 / 415 | FILE_TOO_LARGE / UNSUPPORTED_FILE | 说明大小或类型限制，不创建任务 |
| 422 | INVALID_INPUT、INVALID_SCOPE、PAGE_LIMIT | 标明无效字段或页数，不重发 |
| 429 | QUEUE_FULL、RUN_BUSY | 保留输入，等待用户再次提交 |
| 500 | INTERNAL_ERROR | 显示追踪标识，不返回堆栈和密钥 |
| 503 | DEPENDENCY_UNAVAILABLE、CLEANUP_INCOMPLETE、ALL_CHANNELS_FAILED | 显示不可用范围，删除失败允许再次删除，禁用隐式任务重试 |

普通错误符合 `Error`。健康检查 503 仍返回 `Health`。在已经开始的 SSE 流里使用 SP-09 的 error 事件。

```json
{"trace_id":"tr_01","code":"RUN_BUSY","message":"已有问答或检索实验正在执行。"}
```

## SP-02　知识库、文件和任务（DM-01～03、DM-13）

以下接口遵循 SP-12。列表先按权限过滤再分页，普通用户只读可见的已发布文档、原文和图表。增强文本、任务与库内写操作要求管理权限。知识库管理员和系统管理员可以建库，创建时同步给创建者管理权。

| 方法与路径 | 成功 | 约束 |
|---|---|---|
| GET `/health` | 200 Health | 公共入口只给出总体状态，核心依赖不可用时 503 unavailable。系统管理员可见组件详情，未做真实调用的组件为 unchecked |
| GET `/knowledge-bases` | 200 KnowledgeBase[] | 按创建时间倒序，只返回本人可见库和有效操作能力，清理中的库仅供管理 |
| POST `/knowledge-bases` | 201 KnowledgeBase | 要求 name；description 默认空，graph_enabled 默认 false |
| PUT `/knowledge-bases/{kb_id}` | 200 KnowledgeBase | 替换可写字段，省略可选项恢复默认。关闭图谱立即停止图谱查询，开启不会自动重加工旧文档 |
| DELETE `/knowledge-bases/{kb_id}` | 204 | UI 确认后调用，先阻断读取，再清理库内数据 |
| GET `/knowledge-bases/{kb_id}/documents` | 200 分页 Document | 创建时间倒序，含失败状态和独立增强告警 |
| POST `/knowledge-bases/{kb_id}/documents` | 202 或 200 UploadResult | multipart/form-data，单文件，见下文 |
| GET `/documents/{document_id}` | 200 Document | 含当前任务、解析器、图谱就绪和切片数 |
| DELETE `/documents/{document_id}` | 204 | 确认管理权限后清理派生数据。对同一操作者已成功删除的重复请求保持 204，可按审计记录核实；其他不存在或不可见资源统一 404 |
| GET `/documents/{document_id}/chunks` | 200 分页 Chunk | 按 ordinal 升序，未发布返回 409。管理者可看增强文本，普通用户预览只返回可引用原文与定位 |
| GET `/documents/{document_id}/file` | 200 文件 | 正确 MIME，PDF 内联预览；Markdown 和 TXT 按纯文本读取 |
| GET `/documents/{document_id}/file/pages/{page}` | 200 image/png | 与原件使用相同权限，渲染从 1 起算的 PDF 物理页。响应头 `X-PDF-Pages` 返回总页数。非 PDF 或页码越界返回 422 |
| GET `/documents/{document_id}/assets/{asset_id}` | 200 图片 | 校验归属后返回安全图片类型，禁止用户提供文件路径 |
| GET `/tasks/{task_id}` | 200 Task | 生成终态前建议每秒查询一次，离开页面停止轮询 |
| POST `/tasks/{task_id}/cancel` | 200 Task | 无请求体；已取消保持原状态，完成或失败后取消返回 409 |

**上传行为**

1. file 是唯一文件字段。parser 默认为 auto。mineru、mineru_api 和 pymupdf 仅适用于 PDF。可附带 company、year、document_type。上传前后均按实际字节检查上限，默认 52,428,800 字节；PDF 默认不超过 500 页。
2. graph_scope 默认 off。库启用图谱后可指定 document、sections 或 pages。sections 必传按换行分隔的完整章节路径，pages 仅限 PDF 且必传 graph_pages。只有对应模式可携带范围字段。关闭图谱的库显式选择抽取返回 422。章节未匹配时给出警告，禁止改为全文抽取。
3. 同库可见活动记录已存在时返回 200、duplicate=true，沿用原文档和任务，不改变其配置。与不可见记录冲突时只返回通用 409 INVALID_STATE，不提供原记录信息。新文件返回 202、duplicate=false。并发同内容上传最多一个新任务。失败或取消后可再次上传。不同库独立。
4. 队列满、类型无效、超限时释放临时资源。已接收后才发现的解析错误由任务终态报告，不能回改原上传响应。多选文件逐个提交，一个失败继续下一个。

**状态转换**

| 当前状态 | 允许进入 | 前提 |
|---|---|---|
| PENDING | PROCESSING、CANCELLED、FAILED | 领取、取消或重启中断 |
| PROCESSING | COMPLETED、CANCELLED、FAILED | 主索引通过检查、取消或失败 |
| COMPLETED、CANCELLED、FAILED | 无 | 重交产生新 ID，旧记录不重新入队 |

stage 依次可为 queued、parse、figures、chunk、embed、index、graph、verify、finished。未启用阶段可跳过。失败保留出错阶段与 error_code，例如 EMPTY_DOCUMENT、PARSER_UNAVAILABLE、INDEX_FAILED、INTERRUPTED。图像、图谱增强失败各自写 warnings。旧文档状态变化与物理删除互斥规则见 DESIGN 第 3 节。

## SP-03　正文、图表和图谱（DM-03～05）

上传时可显式选择 `mineru_api`，由后端使用配置的 MinerU 凭据完成单文件的签名上传、结果查询及正文归一。缺 Token 返回 `MINERU_UNCONFIGURED`。配置失败或等待超时通过任务错误展示。

图谱加工可选择 `graph_scope=pages` 并传 `graph_pages`。页码按 PDF 物理页从 1 起算，支持逗号及页码区间。该字段与章节范围互斥。检索实验可传 `graph_hops=2`，只保留有两个关系且两条边都可回查的路径。

| 生产者 | 产物 | 必须满足 |
|---|---|---|
| 解析器 | raw_text、locator、ordinal | PDF 原始页码可用则保留，缺页码时至少有章节或段落。表头和单位与数值同行回查 |
| 增强与编码 | search_text、dense、learned_sparse、bm25_sparse | 原文可单独查看；三路索引以同一 chunk_id 回查。不同词表或维度不能复用旧索引 |
| VLM API | 图表类型、标题、描述、asset_id | 最多处理配置数量，figure 块的 raw_text 仅含原图注等原始文字，生成说明放入 search_text 并明确标识。详情与来源能打开原图 |
| 三元组抽取 | subject、relation、object、chunk_id、year | 不要求本体，拒收空字段或无法定位原文的边。未启用时无调用，失败不发布残缺图谱 |
| 图谱检索 | path、原文切片 | 每个结果最多两条连续关系，路径中的每条边都在同一个可见库内。跨期查询保留各自年份 |

**离线解析样例**　上传原件仍走单文件接口。下面为本地测试用 `manifest.json` 的逻辑格式，示意哈希需替换为原件实际 SHA-256。blocks 的顺序即阅读顺序，路径相对该原件对应的预处理目录。

```json
{
  "sha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "parser":"mineru",
  "blocks":[
    {"type":"heading","text":"经营情况","page":8,"section":"第三章/经营情况"},
    {"type":"image","text":"图 1 收入构成","page":8,"section":"第三章/经营情况","image_ref":"images/fig1.png"}
  ]
}
```

## SP-04　检索计划与渠道开关（DM-06～08）

| 选项 | fast | smart（默认） | 实验台覆盖 |
|---|---|---|---|
| 原问题 Dense、Sparse、BM25 | 开 | 开 | channels 显式选取 |
| 指代补全 | 开 | 开 | 实验使用独立问题，无会话历史 |
| 改写与扩展 | 不追加列表 | 不同改写独立召回，分析最多 3 个扩展 | 仅在选择 dense 时形成这些向量列表 |
| HyDE | 默认关闭 | 适宜时生成一份 | auto、on、off，on 要求 dense，显式 on 可覆盖 fast |
| Graph | 默认关闭 | 按实体和库配置 | 显式选择后仍需可见边及匹配实体 |
| Web | 默认关闭 | 默认关闭 | 实验时 web=true 和 channels 含 web 必须同时成立 |
| Rerank | 开 | 开 | rerank 默认 true，可关闭 |

**优先顺序**　先按 SP-12 验证身份和资源范围，再应用联网开关、实验开关和模式默认值。矛盾输入直接 422，不能悄悄多开通道。CHAT 直接回答普通闲聊，实验台可为调试强制走检索。FAQ 属 KNOWLEDGE。指代依据来自同用户、同选库最近 3 个完整且仍获授权的轮次，无法消歧时请求澄清。

**HyDE 成功条件**　原问题保留；生成文档有内容，能看到 `dense.hyde` 的召回和耗时，结果 key 均映射真实资料。默认最多 300 个生成 Token，温度 0.3。未启用、生成失败和已生成但无命中须能区分。只有实验结果可展示假设文本，正常聊天不得把它放进证据、引用或历史答案。

**MCP 成功条件**　当轮允许联网时经真实 MCP 客户端调用一次搜索工具。仅发送必要公开查询，不传历史或文档原文。结果最多 5 条，缺标题、缺有效网页链接或缺可读摘要的项不可作为证据。发布日期缺失返回 null。实验结果只临时展示摘要，历史保留引用元数据，不新增知识库文档。

## SP-05　融合、重排序与可重复检查（DM-07、DM-11）

先在同一列表按 key 去重，再连续排名。对每个唯一 key 计算各列表的倒数贡献。下例关闭改写、HyDE、图谱和联网，k=60，三条切片 A、B、C。用此样本做确定性单元测试，不替代真实检索验收。

| 列表 | 第 1 位 | 第 2 位 |
|---|---|---|
| dense.raw | A | B |
| sparse.raw | B | A |
| bm25.raw | A | C |

| 预期排名 | key | 算式 | 近似值 |
|---|---|---|---:|
| 1 | A | 1/61 + 1/62 + 1/61 | 0.048915918 |
| 2 | B | 1/62 + 1/61 | 0.032522475 |
| 3 | C | 1/62 | 0.016129032 |

误差容限为 0.000000001。相同总分先比较最佳名次，再取 key 升序。融合默认保留 20 条。假设重排服务按输入位置 1、2、0 从高到低返回，融合顺序 A、B、C 不变，最终排序为 B、C、A。原始分数不混合，非法位置或重复位置使整次重排降级。关闭或失败时 rerank_rank 和 rerank_score 均为 null，按 fused_rank 取证。

## SP-06　检索实验台（DM-11）

POST `/retrieval/experiments` 返回 200 ExperimentResult，调用到证据构建为止，不新增会话、回答或索引。以下为 Experiment 请求。

```json
{
  "kb_ids":["kb_demo"],
  "question":"基金的流动性风险来自哪些方面？",
  "mode":"smart",
  "channels":["dense","sparse","bm25","graph"],
  "web":false,
  "hyde":"on",
  "rerank":true,
  "top_k":{"dense":15,"sparse":15,"bm25":15,"graph":10,"hyde":10},
  "rrf_k":60
}
```

- understanding 返回主意图、指代补全、改写、实体、过滤年份、扩展、假设文本。lists 分别列出 `dense.raw`、`dense.rewrite`、`dense.expand.N`、`dense.hyde`、`sparse.raw`、`bm25.raw`、`graph.path`、`web.search`。未创建的扩展列表可省略。
- 各列表状态为 ok、empty、skipped、failed。后三者 hits 为空，并给出无结果、未开启、无可用实体、超时或配置问题等 reason。图谱命中带路径，其他路径为空。网页 locator 为空，本地 url 为空。
- ranking 保存融合入选项、每路贡献和重排结果。context 为最终证据，最多 5 个来源 key。合并邻接段落时仍按原始 key 记录明细。node_ms 为节点耗时，执行并行分支时不得将其简单相加当总耗时。
- Rerank 开关对比可在同一次成功实验的 ranking 内对照 fused_rank 与 rerank_rank，保证候选一致。重新执行 HyDE 对比需保留两次 Trace ID，无需维护持久实验库。
- 所有已实际尝试的证据通道都失败且没有成功通道时返回 503 ALL_CHANNELS_FAILED。全部跳过时提示原因，成功执行但零命中可返回 200 空上下文。

## SP-07　会话与记忆（DM-09～10）

| 方法与路径 | 成功 | 行为 |
|---|---|---|
| POST `/conversations` | 201 Conversation | 指定有效库，新会话无上下文，标题先为“新建对话”，首次问题截取作标题 |
| GET `/conversations` | 200 分页 Conversation | 按最近更新时间倒序 |
| GET `/conversations/{conversation_id}/turns` | 200 分页 Turn | 按创建时间倒序获取，前端按时间正序呈现，显示已停止或失败的标记 |
| DELETE `/conversations/{conversation_id}` | 204 | 清理会话及轮次，不删除文档。存在活动生成时 409，先停止 |
| POST `/conversations/{conversation_id}/stream` | 200 text/event-stream | 同时只处理一个前台请求。当前显式 kb_ids 替换本轮范围，web 默认 false，mode 默认 smart |

**记忆规则**　所有会话与轮次操作只对本人开放。按最近连续、已完成、引用有效且库集合相同的问答取最多 3 轮。库集合变化时从零开始。只有本轮重新获取的证据可用于金融回答。来源删除时 available=false 并排除该轮。撤权时按权限设计隐藏依赖该资料的整轮和来源信息，禁止进入记忆。重启前遗留 STREAMING 转 STOPPED。

## SP-08　答案与来源（DM-09）

- 每个关键事实都需有效编号。引用 n 在同轮内唯一，从 1 递增，同一证据可复用。正文 `[n]` 对应同轮 Citation。校验不通过的句段不得作为有据结论发出。引用与正文不依赖模型拼接 URL。
- text 和 table 包含 locator，figure 还要有 asset_id，web 必须具有有效 HTTP(S) url 且 locator 为 null。本地来源 url 为 null。未知日期 published_at 为 null。不存在的原文链接不自动改跳其他文档。
- PDF 使用文档 ID 获取文件并跳到物理页；无页码时显示章节与段落。图表卡片区分原图与模型生成描述。网页以可读标题展示域名及日期。安全渲染 Markdown，禁止内联脚本及任意本地路径。
- 本地 SSE 引用的 locator 包含 knowledge_base_id、start_line 和 end_line。原文切片请求可在 `GET /documents/{document_id}/chunks` 传 chunk_id 和 kb_id，在当前已授权发布范围内定位指定切片。
- 历史接口保留本地引用的平铺定位字段。历史网页引用保留 `n`、`kind=web`、`title`、`url`、`published_at` 与 `available`，`locator` 为 null。网页原文链接取自当轮检索返回的地址。
- 证据不足且检索正常时，直接返回缺失项说明，可正常完成。部分证据只支持部分结论时，回答有据部分并解释缺口。发生冲突时列出来源和报告期，不能自行计算或替代财务口径。无可靠新资料时禁止宣称掌握最新结论。

## SP-09　SSE 与异常终态（DM-09～10）

请求头为 `Content-Type: application/json` 与 `Accept: text/event-stream`，下例为 Ask。前端通过 Fetch POST 发起，无断线自动重放。

```json
{"kb_ids":["kb_demo"],"question":"示例银行在报告中披露了哪些风险？","mode":"smart","web":false}
```

每帧由 event 行、data 行与一个空行组成，UTF-8 编码。data 是完整 EventPayload，内部 event 与外部事件名一致。trace_id、turn_id 全流不变，seq 从 1 递增。接收器处理跨包中文和一次多帧，忽略注释心跳。流式传输采用[标准 SSE 事件格式](https://html.spec.whatwg.org/multipage/server-sent-events.html)，业务载荷遵循以下约定。

| 事件 | data 内层类型 | 次序 |
|---|---|---|
| status | StatusData | 首帧必须发出，后续按实际阶段发送，可标出降级 |
| citation | Citation | 首次引用该证据的正文之前，不能把候选全集作为引用 |
| content | ContentData | delta 按 seq 追加；第一段非空正文决定 TTFT |
| usage | Usage | 结束前最多一次，未知 Token 数为 null，未生成正文时 ttft_ms 为 null |
| error | ErrorData | 仅流内不可恢复错误，随后发送失败终态 |
| done | DoneData | 连接可写时恰好一次，只能是 COMPLETED、FAILED 或 STOPPED |

**正常流样例**　示例中的追踪 ID、引用和耗时仅供前后端契约测试。

```text
event: status
data: {"trace_id":"tr_08","turn_id":"turn_08","seq":1,"event":"status","data":{"stage":"understand","message":"正在理解问题"}}

event: citation
data: {"trace_id":"tr_08","turn_id":"turn_08","seq":2,"event":"citation","data":{"n":1,"kind":"text","title":"示例银行年报","locator":{"document_id":"doc_01","chunk_id":"ch_01","filename":"示例银行年报.pdf","page":8,"section":"风险管理","paragraph":2,"asset_id":null},"url":null,"published_at":null,"available":true}}

event: content
data: {"trace_id":"tr_08","turn_id":"turn_08","seq":3,"event":"content","data":{"delta":"报告列出了流动性风险 [1]。"}}

event: usage
data: {"trace_id":"tr_08","turn_id":"turn_08","seq":4,"event":"usage","data":{"input_tokens":620,"output_tokens":16,"elapsed_ms":1900,"ttft_ms":1350}}

event: done
data: {"trace_id":"tr_08","turn_id":"turn_08","seq":5,"event":"done","data":{"status":"COMPLETED"}}

```

**异常流样例**　请求预检已通过，但在召回时所有通道不可用。

```text
event: status
data: {"trace_id":"tr_12","turn_id":"turn_12","seq":1,"event":"status","data":{"stage":"retrieve","message":"正在检索"}}

event: error
data: {"trace_id":"tr_12","turn_id":"turn_12","seq":2,"event":"error","data":{"code":"ALL_CHANNELS_FAILED","message":"检索服务暂时不可用。"}}

event: done
data: {"trace_id":"tr_12","turn_id":"turn_12","seq":3,"event":"done","data":{"status":"FAILED"}}

```

**并发与断连**　前端停止调用 AbortController，后端结束任务、取消子调用，释放前台名额并保存 STOPPED。物理连接已断开时不等待 done，重读历史确认终态。正常完成先持久化再发 done。已完成时发生迟到取消不得覆盖 COMPLETED。流内失败保留已输出内容并标注不完整，不作为后续记忆。服务端重启后不自动重新生成。

## SP-10　页面联动与观测

| 入口 | 验证重点 |
|---|---|
| `/chat` | 桌面三栏可折叠；Enter 发送，Shift+Enter 换行，输入法组词不误发。切库清空临时证据，点击引用打开指定来源，停止后可重新发起 |
| `/knowledge` | 左侧库列表、右侧逐文件进度。删除前提示不可恢复，未成功清理可再次请求删除。详情并排查看原文、增强文本和图表 |
| `/experiments` | 单次配置不改变正式默认值，可查看每路状态、名次差和节点耗时，复制 Trace ID，不展示密钥或内部文件路径 |

各页在 1366 × 768 下按钮可达，长表格可横向滚动。前端不持久化模型凭据。所有请求记录请求 ID、阶段、耗时、错误码；问答另记录 TTFT、模型用量和中断状态。耗时基于单调时钟；API 返回的时间戳用 UTC。日志不包含完整问题、文件原文或网页正文。

## SP-11　验收追踪与补充测试

下表中的 AT 对应 [PRD 第 7 节](PRD_Demo.md)。单元与契约检查可以使用固定输入，真实服务成功用例必须提供相应调用证据。测试记录至少包含样本 ID、配置摘要、运行时间、Trace ID、期望、实际、结论和截图或脱敏日志。

| 用例 | 需求 | 规格 | 最小通过证据 |
|---|---|---|---|
| AT-01 | DM-01、DM-02、DM-03 | SP-02、SP-03 | 三格式和去重响应；同文件二次提交任务 ID 不变 |
| AT-02 | DM-02、DM-03 | SP-02、SP-03 | 两种解析路径、表格单位、页码和原件对照 |
| AT-03 | DM-04 | SP-03、SP-08 | VLM 实际调用、figure 命中及正确原图 |
| AT-04 | DM-05、DM-07 | SP-03、SP-05、SP-06 | Neo4j 路径及每条边的来源切片 |
| AT-05 | DM-06、DM-11 | SP-04、SP-06 | 同一输入两份实验结果，假设文本无引用，原查询未丢失 |
| AT-06 | DM-07、DM-11 | SP-05、SP-06 | 三路真实结果、RRF 贡献和重排位置映射 |
| AT-07 | DM-08、DM-09 | SP-04、SP-08 | 关闭 0 次、开启 1 次 MCP 搜索，链接有效且入库数量不变 |
| AT-08 | DM-06、DM-09、DM-10 | SP-04、SP-07～09 | 连续两问指代、年度、口径、页码和流事件正确 |
| AT-09 | DM-06、DM-09 | SP-04、SP-08～09 | 两主体有独立出处，缺少年度时不编数字 |
| AT-10 | DM-01、DM-10 | SP-01、SP-02、SP-07 | 切库后候选隔离，删除后图谱和向量均不命中，旧卡片失效 |
| AT-11 | DM-02、DM-09 | SP-02、SP-09 | 失败记录、重启中断、重新提交新 ID 与唯一可见索引 |
| AT-12 | DM-06～11 | SP-04～10 | 单路降级与全部异常有不同输出，追踪标识可定位 |

**额外边界检查**

| 编号 | 条件与动作 | 期望 |
|---|---|---|
| BT-01 | 同库同文件并发两次提交，再向不同库提交 | 同库只有一个任务，跨库独立；失败后重交不被旧占位阻止 |
| BT-02 | 向量写入途中删除，写操作延迟返回 | 不再发布旧文档，删除成功后无对应行与边 |
| BT-03 | 选库为空、指定不存在库，或实验关闭联网却勾选 web | 分别返回 422、404、422，不产生无范围检索或搜索调用 |
| BT-04 | 分包读取中文流，并在第二条正文前停止，随后新开会话 | 无乱码与重复内容，中断状态可查，下次不继承旧问答 |
| BT-05 | 用 SP-05 固定输入、重复 key、非法重排索引运行 | RRF 值在误差内，重复不增票，重排异常回退融合顺序 |
| BT-06 | 同一小样本分别切换托管 API 与自部署 GPU 服务的 Embedding、Reranker | 验证输出顺序与维度；不兼容编码阻止混用；更换重排不重建向量 |
| BT-07 | 共享实体两份文档，删一份并使 Neo4j 清理暂时失败 | 立即读不到被删证据，其他来源仍有效；再次删除可完成清理 |
| BT-08 | HyDE 生成虚构金额，原文没有对应值 | 假设文本只进入检索编码与实验详情，回答不引用或复述该金额 |

**交付判定**　AT-01～12、PT-01～08 必须有实测通过记录，BT-01～08 逐项记录。影响权限、引用真实性或数据完整性的问题阻止发布。模拟响应不能代替真实服务成功。

## SP-12　身份、授权与审计（DM-12～14）

除健康摘要、登录和刷新入口外，所有业务请求先校验有效身份。刷新要求有效刷新凭据。路径仍省略 `/api/v1`。角色为 `user`、`knowledge_admin`、`system_admin`。主体使用 `subject_type`（user 或 group）和 `subject_id`。

| 请求 | 输入及成功响应 | 边界 |
|---|---|---|
| POST `/auth/login` | username、password → 200，访问 JWT 和本人摘要，另发 HttpOnly 刷新 Cookie | 登录失败统一 401。密码使用 Argon2id 哈希，凭据不写日志 |
| POST `/auth/refresh`、`/auth/logout` | 刷新返回 200 并轮换凭据，退出返回 204 并撤销当前会话 | 校验同源请求，失效凭据不可复用 |
| GET `/auth/me`、PUT `/auth/password` | 200 本人摘要；旧密码、新密码 → 204 | 改密后撤销本人全部会话 |
| GET、POST `/users`，PATCH `/users/{user_id}` | 分页用户、创建 201、更新 200。更新仅接受 role、enabled、group_ids | 仅系统管理员，禁用立即撤销会话，最后一个可用系统管理员受保护 |
| PUT `/users/{user_id}/password` | 新密码 → 204 | 系统管理员重置后撤销目标用户全部会话 |
| GET、POST `/groups`，PATCH、DELETE `/groups/{group_id}` | 分页组、创建 201、改名 200、删除 204 | 仅系统管理员。删除后该组不再贡献任何权限 |
| GET、PUT `/knowledge-bases/{kb_id}/grants` | 读取或整体替换授权列表，200。每项为主体及 level（read 或 manage） | 仅系统管理员。禁止重复主体、未知主体，空数组清空显式授权 |
| GET、PUT `/documents/{document_id}/permissions` | 200，mode 和 subjects。inherit 仅接受空列表，restricted 按允许名单执行 | 仅系统管理员，不允许通过文档获得库权限 |
| GET `/audit-events` | 200 分页，按用户、action、时间、trace_id 检索 | 仅系统管理员，倒序、脱敏 |

- 认证只确定当前用户。实际权限由[统一规则](PERMISSIONS.md)计算，列表、任务、召回、图谱每一跳、重排、外部调用与文件输出使用同一范围。权限依赖故障返回 503，禁止切换到不受限路径。
- 响应前发现权限不足按 SP-01 处理。流中失权时停止后续内容和引用，连接可写时发 `error(ACCESS_REVOKED)`、`done(FAILED)`。禁用或撤权后不允许历史和追问恢复证据。
- 前端新增 `/login`、`/admin`、`/profile`。用户管理分配固定角色和组，权限入口放在库和文档详情。路由根据本人能力控制显示，后端对直接请求独立校验。
- 逐项执行 [PT-01～08](PERMISSIONS.md)，对照 HTTP 响应、实际送入检索与模型的样本 ID、审计结果和 Trace ID。

## P9-01　金融资料导入与检索补充

- SP-02 兼容单文件 JSON 和 JSONL。主体、报告年度和类型均可选。管理者对可见 READY 文档使用 `POST /documents/{document_id}/reindex?kb_id=...`，202 返回 IngestTask，重建中、无可复用任务、已有图谱或队列已满返回 409。上传与重建均不改变文档可见范围。
- SP-03 对结构化来源新增 source_path、chunk_type、table_id、parent_chunk_id、row_index、row_count 和 quality。详情显示 index_kind、ticker、aliases 与 metadata_sources。切片序号仅用于排序。新索引以版本与逻辑键生成主键。
- SP-04～06 子问 subquestions 独立于分析扩展，实验结果含逐问候选、入选及父表数量。新版本通过 Milvus 直接返回切片。SP-08 在年份之外按子问核验引用，缺失项明确说明。
