# 金融智能知识库 · V0.2 架构

为本机演示的客服和投研人员提供有出处的金融问答。管理员能复核资料如何被加工、召回和引用。

**当前阶段**　P4 的多格式入库、图表回查、三路索引与范围化图谱已接入 [本机 API](backend/app/api/README.md)。P5 在 [live_graph.py](backend/app/pipelines/query/live_graph.py) 编排在线问答与实验。P6-01 已接入本人会话、轮次来源依赖和三轮记忆，见 [memory.py](backend/app/pipelines/query/memory.py)。P6-02 已接入五类回答与逐条引用校验，见 [answer_text.py](backend/app/pipelines/query/answer_text.py)。原 graph.py 运行离线样例。三路召回与线上重排已实测。P9-01 的新入库与对应查询使用本机常驻 BGE-M3，重排和选证继续调用 API。环境初始化见 [README](README.md)。

## 从一份年报到一次回答

本地 TXT 可经 A～J 发布。演示入口另提供离线样例，运行命令见[入库流程](backend/app/pipelines/ingest/README.md)。

1. 管理员提交文件 → 校验与去重 → 单消费者加工 → 核验后发布。
2. 用户选库提问 → 验证身份与范围 → 理解 → 增强 → 召回 → 融合与重排 → 有据回答和引用。
3. 实验台复用问答前四个节点与证据构建，跳过回答。闲聊从理解直接到回答。

## 当前代码目录

```text
backend/app/pipelines/ingest/
├── graph.py     # Python 顺序编排
├── state.py     # IngestState 字段、类型及含义
├── base.py      # 节点调用和错误上下文
├── nodes/       # a_validate_document.py 至 j_verify_and_publish.py
└── README.md    # 固定输入、预期输出、运行命令
backend/app/pipelines/query/  # 问答状态、五个节点、条件分支与 SSE 帧编码
backend/app/cli/               # 本地依赖探测与离线 OpenAPI 导出
backend/app/api/               # API 契约、身份、上传、任务与删除路由
backend/app/security/          # 凭据签发、实时会话核验、访问范围和轮次可见性
backend/app/adapters/          # 模型接口、数据库 SDK 与远程读写探测
backend/app/repositories/      # 切片、向量、图谱、发布记录和会话轮次的读写
backend/app/config.py         # YAML 默认值与凭据来源
backend/app/logging_setup.py  # 命令日志与 Trace ID
configs/demo.yaml             # 可提交的探测默认值
frontend/src/router/          # 六个页面入口和角色守卫
frontend/src/stores/          # Pinia 内存会话、选库与取消信号
frontend/src/api/             # JSON、单文件表单、鉴权二进制读取、凭据刷新和 POST SSE 解析
frontend/src/views/           # 模拟年报预览、登录、个人中心、知识库、智能问答与检索实验台
frontend/src/views/admin/     # 账号、用户组、授权和操作审计页面
frontend/src/components/     # 库与文档授权、分页和模拟来源预览组件
frontend/src/components/knowledge/  # 建库、上传、任务轮询、切片和来源预览
frontend/src/components/chat/  # 会话记录、提问、流式状态与正文渲染
frontend/src/components/experiments/  # 检索配置、通道详情、排名与 HyDE 对照
frontend/tests/               # Vitest 离线路由、会话和事件流测试
tests/unit/      # 离线运行顺序与状态测试
```

从项目根目录用 `uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.ingest.graph` 运行整条流程。单节点命令和预期结果见[入库流程](backend/app/pipelines/ingest/README.md)。

## 状态由谁负责

| 所有者 | 输入与产物 | 最终去向 |
|---|---|---|
| 入库 IngestState | 文件与任务标识 → 内容块、图表、切片、索引和发布结果 | 原件与图片存本地，任务、切片原文与发布状态存 MongoDB，切片正文同时存 Milvus，关系证据存 Neo4j |
| 权限 AccessScope | 当前身份、操作、选库 → 允许的库与文档 | 账号、组、授权及审计存 MongoDB，范围仅在请求内有效 |
| 问答 QueryState | 问题、本人最近 3 轮、范围 → 查询计划、候选、排名、证据、回答 | 本人会话及来源依赖存 MongoDB，正文与引用用 SSE 返回，实验结果仅返回本次请求 |

## 运行边界与交接

P7 已接入账号管理、知识库、问答与检索实验页面。P8 的启动步骤见 [README](README.md)，演示路径与已知限制见[交接说明](docs/HANDOVER.md)。本机 Vite 将 /api/v1 转发给单进程 FastAPI，模型凭据只在后端加载。

Python 3.11 模块化单体。FastAPI 只处理请求、鉴权入口与响应。入库由单进程队列驱动，问答使用 LangGraph。权限计算独立于业务节点。配置、提示词、外部 SDK、数据库读写分开放置。Vue 3 页面负责组合，Pinia 管理跨页状态。

本期不做多租户、自定义角色、资料分级外发审批、审核与版本、自动恢复、额外队列中间件或自动评测。完整范围见 [Demo PRD](docs/PRD_Demo.md)。

上传队列由 `backend/app/pipelines/ingest/worker.py` 单消费者驱动。任务状态与同库内容去重由 `backend/app/repositories/ingest_tasks.py` 持久化。

知识库页面通过 [SP-02 接口](docs/SPECS.md) 读取服务端可管理能力和任务状态。文档详情经鉴权加载切片、PDF 单页和图表原图。PDF 由后端按物理页码渲染，切换页面或关闭详情时释放浏览器预览资源。

智能问答页面用本人会话 API 加载历史，用 SSE 维护当前轮次的进度、正文和引用。断流后重新读取轮次确认终态。来源核对复用鉴权后的 PDF、图表和切片请求，引用使用库、文档与切片标识定位。

检索实验台调用与问答共用的检索流程，在证据构建处结束。实验参数和结果保留在页面内存中，两次 HyDE 运行各自保留参数与 Trace ID。问答与实验台经当前身份的内存状态一次性交接问题。

## 金融文档的版本与召回

[结构化解析](backend/app/pipelines/ingest/json_source.py) 和 [切片](backend/app/pipelines/ingest/chunking.py) 保留物理页、标题、段落偏移及 JSON 路径。[本地模型](backend/app/adapters/bge_m3.py) 通过单进程管道分批编码。[共享集合](backend/app/repositories/financial_index.py) 为主体及内容各建 Dense、Sparse 和 BM25，按模型版本隔离。MongoDB 保存原始结构、切片、版本清单和发布指针。读路径取实时权限与 READY 交集，按库、文档、版本三元组预过滤，Milvus 随命中直返原文。只有扩展邻接、父表、核验计数、预览等操作需要回读 MongoDB 原文。

[重建](backend/app/repositories/reindex.py) 沿用文档 ID 和权限，生成独立任务及文件副本。核验与复权通过后按预期旧版本条件更新发布记录。历史版本保留供回退及旧引用查看。主动删除文档清理各版本，禁止删除共享集合。[逐项选证](backend/app/pipelines/query/coverage.py) 负责补检、核算与缺证说明。
