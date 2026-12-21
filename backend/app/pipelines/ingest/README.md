# 离线入库骨架

[graph.py](graph.py) 按顺序调用十个节点，每个节点的 `process(state)` 返回更新后的状态。[state.py](state.py) 声明输入、各节点产物和固定的虚构年报样例。[base.py](base.py) 统一记录任务和节点标识，失败时保留原始异常链。

| 节点 | 产物 |
|---|---|
| [a 校验](nodes/a_validate_document.py) | 输入通过校验 |
| [b 解析](nodes/b_parse_document.py) | 按非空行组织的段落 |
| [c 清洗](nodes/c_clean_content.py) | 去除段落首尾空白的内容块 |
| [d 说明](nodes/d_describe_figures.py) | 带段落位置的模拟图表说明 |
| [e 切片](nodes/e_split_chunks.py) | 带稳定标识及段落位置的切片 |
| [f 增强](nodes/f_enrich_metadata.py) | 加入位置及图表说明的检索文本 |
| [g 编码](nodes/g_generate_embeddings.py) | 以字符数和行数构造的占位向量 |
| [h 索引](nodes/h_store_indexes.py) | 模拟登记的切片标识 |
| [i 关系](nodes/i_extract_relations.py) | 由固定样例句生成的关系及来源 |
| [j 核验](nodes/j_verify_and_publish.py) | 切片与关系的模拟发布摘要 |

## 运行

按[本地开发说明](../../../../README.md#本地开发)同步环境后，在项目根目录执行。

```powershell
uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.ingest.nodes.e_split_chunks
uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.ingest.graph
uv run --locked --offline pytest -q tests/unit/test_ingest_skeleton.py
```

每个节点模块自带固定输入，替换上面的模块名即可单独运行。也可在 `backend/` 下直接用 Python 3.11 执行 `python -m app.pipelines.ingest.graph`。

独立运行 e 节点会输出一个来源为第 1 段的切片 `demo-doc-1`。整条流程打印 a 到 j 的执行记录及 `SimulatedResult(indexed_chunk_count=2, relation_count=1, simulated=True)`。

整条流程只在内存中处理虚构文本。索引和发布仅用来检查节点间的数据传递。

## A 节点校验本地 TXT

从项目根目录执行真实文件校验。使用绝对路径，避免 `--directory backend` 改变相对路径的起点。

```powershell
uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.ingest.nodes.a_validate_document --file "$PWD/runtime/p2-01/icbc-2024-p13.txt"
```

当前只接收 `.txt`，后缀大小写均可，编码为 UTF-8（可带 BOM），大小上限为 50 MiB。文件需包含非空且无 NUL 字符的正文。通过后设置 `validated`，并在 `validated_text` 保留解码后的正文供下一阶段解析。命令只输出校验结果。真实解析尚未接入，整条模拟流程只接受内存样例。
