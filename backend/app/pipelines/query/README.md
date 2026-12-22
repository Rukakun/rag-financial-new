# 离线问答骨架

[graph.py](graph.py) 定义 LangGraph 的三条执行路径。[state.py](state.py) 记录每步的输入和产物。

| 路径 | 节点顺序 | 输出 |
|---|---|---|
| 闲聊 | 理解 → 回答 | 模拟问候 |
| 知识问答 | 理解 → 增强 → 召回 → 排序 → 回答 | 模拟回答和来源 |
| 检索实验 | 理解 → 增强 → 召回 → 排序 | 候选、排序和证据 |

首次同步环境后，从项目根目录运行。

```powershell
uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.query.nodes.c_retrieve_candidates
uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.query.graph
uv run --locked --offline pytest -q tests/unit/test_query_skeleton.py
```

单节点预期输出一条属于 `demo-doc` 的样例证据。流程命令依次打印三条路径的节点产物。所有正文来自模块内的虚构样例。范围由调用方用文档标识预设。

## 在线查询计划

[plan.py](plan.py) 声明本轮配置、授权服务与查询理解产物。A 的 understand 一次提取意图、实体、提问年份和改写。B 的 enhance 仅在 smart 且选择 Dense 时追加改写和最多三条分析子查询。HyDE 可单独开启或关闭，生成异常保留原问题。提示词在 prompts/query，模型复用原有 LLM_DEFAULT_MODEL。

用 `uv run --locked --offline pytest -q tests/unit/test_query_plan.py` 检查年份偏移、扩展上限和生成失败。

## 真实 TXT 问答

先用入库命令发布文档，再在项目根目录运行以下命令。

```powershell
uv run --locked --directory backend python -X utf8 -m app.cli.query_txt --kb-id demo --question "工商银行 2024 年归属于母公司股东的净利润是多少？"
```

`repositories/txt_search.py` 只搜索选定库的 READY 发布索引，核对任务、文档及切片键后回读正文。`txt_answer.py` 让模型选择原文行范围，由服务端重建摘录和编号，并校验摘录是否包含问题要求的年份。结果定位到 TXT 切片及其行范围。此命令供本机操作者验收。

多账号通过[受保护 API](../../api/README.md)运行相同的真实 TXT 问答。后端根据当前账号、组及文档限制计算范围，复核通过后才召回、送模型和返回引用。

## 在线执行

[live_graph.py](live_graph.py) 编排同一组节点文件中的在线函数，类型见 [live_state.py](live_state.py)。C 通过 [recall.py](recall.py) 并行调度授权索引、图谱与可选 MCP。D 在 [ranking.py](ranking.py) 计算 RRF、还原重排位置和合并相邻来源。实验在 D 后返回，普通请求经 E 选取原文。调用说明见 [API](../../api/README.md#p5-检索)。

## 会话记忆与指代补全

[memory.py](memory.py) 从本人会话中取最近连续、已完成、引用有效且库集合相同的三轮，状态变化或失权即截断。记忆由 [API](../../api/README.md#p6-会话与记忆) 注入 `history`，A 把历史与原问一起送模型，输出消解指代后的独立问题 `resolved`，并用 `resolved` 提取年份和实体。无历史或模型未给出 `resolved` 时回退原问，实验与无会话请求行为不变。

`resolved` 贯通后续节点：B 的改写与 HyDE、C 的 Dense/BM25/联网召回、D 的重排和 E 的选证均基于补全后的问题。`adapters/query_model.py` 只送历史问题和截断到 600 字的答案。

## 回答类型与引用校验

[answer_text.py](answer_text.py) 集中闲聊、澄清、拒答文案与缺口说明。[txt_answer.py](txt_answer.py) 逐条校验模型返回的引用编号与行号：无效项记 warning 跳过且不写原文，整体结构非法按服务异常处理；摘录至少覆盖一个所问年份才成段，无年份的摘录可凭明确报告期匹配，摘录若有其他年份则不能套用报告期。E 据此产出 `EVIDENCE`、`PARTIAL`、`NO_EVIDENCE`、`CLARIFY` 或 `CHAT`，`PARTIAL` 与拒答同时列出未覆盖年份。

摘录始终由服务端按原文行重建，模型不产出正文。冲突来源按编号并列原文与出处，不做数值比对、口径替代或推算。假设文本只进入检索编码与实验详情，不进入回答、引用与选证请求。记忆只取 `EVIDENCE` 与 `PARTIAL` 轮次。

从根目录运行 `uv run --locked --offline pytest -q tests/unit/test_query_retrieval.py tests/unit/test_protected_txt_api.py tests/unit/test_conversations_api.py tests/unit/test_answer_kinds.py tests/unit/test_txt_answer.py` 检查模拟召回、排序、权限边界、会话记忆和回答类型。

## P9-01 逐问检索

[questions.py](questions.py) 保留原问并对并列口径拆问。每问在已选通道独立召回和重排，优先表格、按来源去重，保留冲突与不同文档。多文档场景额外查询主体集合并提高精确命中的权重。实验台的 coverage 记录候选数、入选数与表格数，仅表示召回覆盖。问答继续校验逐项引用，缺证据的子问最多补检一次，不足则返回 PARTIAL 或 NO_EVIDENCE。计数只采用通过版本、表头、行数和口径核验的原表。
