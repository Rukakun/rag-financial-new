# V0.2 演示交接

按 [README](../README.md#冷启动真实应用) 启动。准备独立测试库、系统管理员、知识库管理员和两个普通账号。只用公开资料，初始关闭联网。每步记录账号角色、库、Trace ID 和终态，避免保存凭据及正文。

## 五步排练

| 操作 | 现场核对 | 自动化覆盖（tests/unit） |
|---|---|---|
| 在 /knowledge 上传[工行年报](DEMO_SAMPLES.md)，等待发布 | 打开切片与表格，核对印刷页 13 对应 PDF 第 14 页，另选含图页查看原图 | test_parse_sources.py、test_ingest_tasks.py |
| 在 /chat 只选样本库，问工行 2024 年归母净利润，追问上一年，再问 2025 年 | 2024 年为 365,863 百万元，点引用核对列和单位。追问应定位 2023 年，缺少 2025 年证据时不报数 | test_answer_kinds.py、test_conversations_api.py |
| 将同题带入实验台，固定选库和候选数，分别切换 HyDE 和重排 | 比较两次 Trace ID、候选与次序。三路环境再对照单路、混合及关系路径。单独打开联网核对网页来源后关闭 | test_query_retrieval.py |
| 客服与投研账号同题对照，撤销其中一人的样本访问权 | 复查旧链接、历史、追问及 /admin 审计。确认个人和组授权均已排除，另一账号仍可访问 | test_access_scope.py、test_protected_txt_api.py |
| 用隔离测试模拟重排失败、全部通道失败 | 前者检查融合结果，后者检查 ALL_CHANNELS_FAILED 和失败终态。现场可展示[AT-12 实测](ACCEPTANCE.md#p8-01-回归)，勿停共享服务 | test_query_retrieval.py、test_ask_stream.py |

结束后退出账号，清理本次临时授权及测试文档，复查删除结果和联网开关。保留独立演示库前先确认后续用途。

## 复测与限制

从 0d410ef 的已有虚拟环境运行 README 末尾的测试，后端 122 项及 15 个子测试通过（1 条警告），Ruff、排序节点、入库与问答离线流程通过，前端 39 项测试及生产构建通过。本机 uv 未加入 PATH，后端改用以下等价入口。

```powershell
$env:PYTHONPATH = "$PWD/backend"
.venv/Scripts/python.exe -X utf8 -m pytest -q --basetemp ('runtime/pytest-' + [guid]::NewGuid().ToString('N'))
.venv/Scripts/ruff.exe check backend tests
foreach ($module in 'query.nodes.d_rank_evidence','ingest.graph','query.graph') {
    .venv/Scripts/python.exe -X utf8 -m "app.pipelines.$module"
}
```

本轮按组件自动化排练，真实服务覆盖依赖探测和 API 工厂冷启动。未从空机安装或在浏览器连跑五步。完整业务证据见 [P8-01 与 P8-02](ACCEPTANCE.md#p8-01-回归)。

- 若刷新后掉线，检查浏览器使用 127.0.0.1、端口与 AUTH_ORIGIN 一致，重启时签名密钥保持不变。
- P9-01 新任务默认本机 BGE-M3 双向量与 Milvus 内置 BM25。旧 Dense 文档需在详情中重建后才可使用三路。模型版本不匹配时重新入库。GPU 切换对照 BT-06 待部署。
- MinerU 曾在隔离样本解析失败。失败时查看任务与 Trace ID，核对无发布后再重交。SSE 中断后先重读历史确认终态。
