# 本机 API

FastAPI 使用当前远程 MongoDB。默认读取仓库根目录的 `.env`，见[配置模板](../../../.env.example)。可用 `RAG_DEMO_ENV_FILE` 另选文件，进程变量优先。所需配置包括 `MONGO_URL`、`MONGO_DB_NAME` 和独立的 `AUTH_JWT_SECRET`。签名密钥应来自随机源，至少 32 字节。首次启动需要 `AUTH_BOOTSTRAP_USERNAME` 和 `AUTH_BOOTSTRAP_PASSWORD`。管理员初始化后可以移除初始化凭据。

`AUTH_ORIGIN` 默认为 `http://127.0.0.1:8000`，调用刷新和退出接口时须提供相同的 `Origin`。使用本机单进程运行。

```powershell
uv run --locked --directory backend uvicorn app.api.main:application --factory --host 127.0.0.1 --port 8000 --workers 1
```

`GET /api/v1/health` 返回服务摘要。认证入口为 `/api/v1/auth/login`、`/refresh`、`/logout`、`/me` 和 `/password`（相对 `/api/v1/auth`）。访问 JWT 放在 `Authorization: Bearer ...`，浏览器通过 HttpOnly Cookie 发送刷新凭据。账号管理入口为 `/api/v1/users`。

账号测试运行 `uv run --locked pytest -q tests/unit/test_auth_api.py`，用独立的内存 MongoDB 替身验证 HTTP 契约和凭据失效。

系统管理员可维护 `/api/v1/groups`、`/api/v1/knowledge-bases/{kb_id}/grants` 和 `/api/v1/documents/{document_id}/permissions`。本阶段从 READY TXT 发布记录识别库和文档。文档 ID 跨库重复时，管理接口需显式传入 `kb_id`。范围计算见 `security/access_scope.py`。

## 导出 OpenAPI

从项目根目录离线导出 40 项操作的 OpenAPI 3.1 JSON。命令复用应用的路由装配，无需启动服务，也无需配置数据库、模型或凭据。

```powershell
uv run --locked --offline --directory backend python -m app.cli.export_openapi ../runtime/openapi.json
uv run --locked --offline pytest -q tests/unit/test_openapi.py
```

契约包含 Bearer、刷新 Cookie、各操作的状态码、媒体类型及 `X-Trace-ID`。SSE 的业务帧格式见 [SP-09](../../../docs/SPECS.md#sp-09sse-与异常终态dm-0910)。运行中的应用关闭公开 OpenAPI 路由。

## 读取与问答

- `GET /api/v1/knowledge-bases` 返回可读库 ID 和管理能力。
- `GET /api/v1/knowledge-bases/{kb_id}/documents`、`GET /api/v1/documents/{document_id}`、`GET /api/v1/documents/{document_id}/chunks` 读取 READY 文档和切片原文。
- `POST /api/v1/query/txt` 接受 `kb_ids` 和 `question`，返回 JSON 答案、引用及 Trace ID。模型与向量服务沿用 TXT 入库的配置。生成期间失权返回 `ACCESS_REVOKED`，答案和引用不交付。
- `GET /api/v1/audit-events` 仅系统管理员可读，支持 `user_id`、`action`、`trace_id`、`since`、`until` 和分页。

本机 CLI 属于持有环境凭据的操作者入口。多账号使用 HTTP API。实验、会话历史和 SSE 问答均由后端复核授权。

## 上传与加工

知识库管理员或系统管理员可创建库，再向 `POST /api/v1/knowledge-bases/{kb_id}/documents` 发送单个 multipart `file`。支持 TXT、Markdown、PDF、JSON 和 JSONL。原件保存在 `runtime/uploads/`，可通过 `GET /api/v1/tasks/{task_id}` 轮询，或调用同路径的 `/cancel` 取消。任务响应含提交、领取、结束时间和加工耗时。重启遗留任务标记为 `FAILED / INTERRUPTED`，可重新上传。

PDF 默认使用 PyMuPDF。指定 `parser=mineru` 时从 `MINERU_OFFLINE_ROOT/<文件 SHA-256>/manifest.json` 读取结果，指定 `parser=mineru_api` 时使用配置中的 `MINERU_API_TOKEN`。选用远程解析会把该原件提交给 MinerU。优先使用 MinerU 结果中的图片，普通 PDF 可处理符合尺寸条件的嵌入图片。默认每份最多五张，可用 `INGEST_MAX_FIGURES` 调整，使用 `VL_MODEL` 生成检索说明。图表说明失败记录告警，原有正文继续加工。

已发布文档的原件、PDF 页面与图表分别通过 `/documents/{document_id}/file`、`/documents/{document_id}/file/pages/{page}` 和 `/documents/{document_id}/assets/{asset_id}` 回查，均按当前文档权限校验。PDF 页面使用从 1 起算的物理页码，返回 PNG 和 `X-PDF-Pages` 总页数。

新任务要求本机 BGE-M3，启动 API 前设置 `BGE_PYTHON` 为该环境的 Python 路径，并通过 `BGE_M3_PATH` 指向本地模型目录。该解释器需要安装 FlagEmbedding。`BGE_DEVICE`、`BGE_FP16` 跟随模型环境。切换权重或词表时使用新的 `BGE_MODEL_ID` 并重新导入。启用后新任务构建 BGE-M3 Dense、Sparse 和 Milvus BM25 索引。现有 Dense 索引仍按旧编码模型读取。

上传可选填 `company`、`year`、`document_type`。按结构字段、来源文件名、文件名及封面补全，无法确定的留空。PDF 使用可用的书签章节与物理页，表格保留可提取的单元格文本，消除重复页边文字时保留正文。 [PyMuPDF 表格接口](https://pymupdf.readthedocs.io/en/latest/classes/page/tables.html)

库启用 `graph_enabled` 后，可在上传表单指定 `graph_scope=document`、`sections` 或 `pages`。`sections` 搭配换行分隔的完整章节路径 `graph_sections`，`pages` 搭配 PDF 物理页码 `graph_pages`，例如 `1,3-5`。未匹配的范围不会退回全文抽取。

管理者可删除有权管理的文档与库。删除先阻断读取，等在途写入退出后清除原件、图表、MongoDB 切片、Milvus 和 Neo4j 产物。清理暂时失败返回 503，可用同一删除请求继续。查看知识库文档时，管理者可看到失败任务和已发布切片的增强文本。清单结构见 [SP-03](../../../docs/SPECS.md#sp-03正文图表和图谱dm-0305)。

## P5 检索

登录后向 `POST /api/v1/retrieval/experiments` 发送 [SP-06 的 JSON](../../../docs/SPECS.md#sp-06检索实验台dm-11)。需对全部选库拥有管理权限。实验返回 understanding、lists、ranking、rerank_status、context、node_ms 和 trace_id。开启联网须同时传 web=true 并在 channels 中选择 web。图谱可传 graph_hops=2 限制为两跳。

`POST /api/v1/query/txt` 增加 mode=fast 或 smart，使用多路检索和原文选证。真实服务省略 mode 时使用 fast。实验与问答共享单进程前台名额。

BGE_PYTHON 指向已安装 FlagEmbedding 的 Python。MCP_PYTHON 和 RERANK_PYTHON 默认复用它，分别需要 mcp 和 dashscope。联网读取 MCP_DASHSCOPE_BASE_URL 和 OPENAI_API_KEY_ALI。线上重排使用百炼 `OPENAI_API_KEY_ALI`，本 Demo 验证的配置为 `TEXT_RERANK_MODEL=qwen3.7-text-rerank`。设置 RERANK_PROVIDER=local 时改用本地 BGE_RERANKER_LARGE 权重目录。

## P6 会话与记忆

会话与轮次存入 `rag_demo_conversations` 和 `rag_demo_turns`，全部接口按 `user_id + conversation_id` 联合查询，非本人一律返回 404。

- `POST /api/v1/conversations` 传入 `kb_ids` 创建会话，要求全部选库可读，重复库标识返回 422。
- `GET /api/v1/conversations` 按最近更新时间倒序分页返回本人会话。
- `GET /api/v1/conversations/{conversation_id}/turns` 先按当前权限隐藏失权轮次再分页，`total` 为过滤后的数量。
- `DELETE /api/v1/conversations/{conversation_id}` 删除会话及全部轮次，该会话正在生成回答时返回 409。
- `POST /api/v1/conversations/{conversation_id}/stream` 接收 `question`、可选的 `kb_ids`、`mode` 和 `web`，返回 `text/event-stream`。客户端可用 Fetch POST 加 `Accept: text/event-stream`，停止时中止请求，再读取历史确认轮次终态。

流的首帧是 `status`。选证模型返回原文行号后，服务端校验引用，先发送首次使用的 `citation`，再分段发送 `content`。逐帧复核权限，保存完成状态后发送 `done`。流中失权返回 `error` 和失败终态。断连会中断模型 HTTP 等待和模型子进程，Milvus 等同步 SDK 调用须等当前调用返回或超时，才释放前台名额。

`POST /api/v1/query/txt` 增加可选 `conversation_id`，仅与 `mode=fast` 或 `mode=smart` 同时使用，省略 mode 时返回 422。带会话提问会先取本人最近连续三轮作为记忆注入理解节点，补全后的独立问题同时驱动召回、重排与选证；每轮落库记录实际送入模型的本地来源和记忆依赖。

响应与轮次都带回答类型 `kind`：`EVIDENCE` 有据、`PARTIAL` 只答有据部分并附缺口说明、`NO_EVIDENCE` 明确未找到依据、`CLARIFY` 请求澄清、`CHAT` 闲聊。摘录由服务端按原文行重建，模型不产出正文；摘录至少覆盖一个所问年份才成段，未覆盖年份写入缺口说明。只有 `EVIDENCE` 与 `PARTIAL` 轮次可进入记忆。

读历史时按当前权限复核：来源文档已删除时该引用 `available` 为 false，轮次保留；来源或记忆依赖失权时整轮隐藏，依赖它的后续轮次一并隐藏，会话标题回退为“新建对话”。生成期间失权返回 `ACCESS_REVOKED`，该轮记为 `FAILED`。测试运行 `uv run --locked pytest -q tests/unit/test_conversations_api.py tests/unit/test_answer_kinds.py tests/unit/test_txt_answer.py`。

## 资料校正

管理者向 `POST /api/v1/documents/{document_id}/reindex?kb_id=...` 提交 JSON。可覆盖 company、year、document_type、ticker 和 aliases，空值恢复自动识别。202 返回新任务，仍通过 tasks 轮询。PDF 复用既有解析与原图，重建不调用图谱。已有关系或图谱的文档不进入本轮重建。失败、取消或撤权保留旧版。避免在相同数据库上并行启动多个服务实例，进程启动会将中断的任务标记为失败并清理暂存。
