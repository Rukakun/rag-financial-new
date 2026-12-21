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

## 真实 TXT 问答

先用入库命令发布文档，再在项目根目录运行以下命令。

```powershell
uv run --locked --directory backend python -X utf8 -m app.cli.query_txt --env-file D:/ai_study/rag-knowledge/.env --kb-id demo --question "工商银行 2024 年归属于母公司股东的净利润是多少？"
```

`repositories/txt_search.py` 只搜索选定库的 READY 发布索引，核对任务、文档及切片键后回读正文。`txt_answer.py` 让模型选择原文行范围，由服务端重建摘录和编号，并校验摘录是否包含问题要求的年份。结果定位到 TXT 切片及其行范围。此命令供本机操作者验收。

多账号通过[受保护 API](../../api/README.md)运行相同的真实 TXT 问答。后端根据当前账号、组及文档限制计算范围，复核通过后才召回、送模型和返回引用。
