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

单节点预期输出一条属于 `demo-doc` 的样例证据。流程命令依次打印三条路径的节点产物。所有正文来自模块内的虚构样例。范围由调用方用文档标识预设，真实权限校验安排在 P3。
