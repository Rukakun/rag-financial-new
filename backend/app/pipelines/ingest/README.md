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

上面的离线命令在内存中处理虚构文本，便于检查节点之间的数据传递。

## A 节点校验本地 TXT

从项目根目录执行真实文件校验。使用绝对路径，避免 `--directory backend` 改变相对路径的起点。

```powershell
uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.ingest.nodes.a_validate_document --file "$PWD/runtime/p2-01/icbc-2024-p13.txt"
```

接收 PDF、TXT、Markdown、JSON 与 JSONL，文本文件，后缀大小写均可，编码为 UTF-8（可带 BOM），大小上限为 50 MiB。文件需包含非空且无 NUL 字符的正文。通过后设置 `validated`，并在 `validated_text` 保留解码后的正文供下一阶段解析。命令只输出校验结果。下方真实入库命令会把校验通过的正文继续交给 B 节点。

## 真实 TXT 入库

在项目根目录运行。示例复用已部署的服务，沿用环境文件里的模型和数据库配置。

```powershell
uv run --locked --offline --directory backend python -X utf8 -m app.cli.ingest_txt `
  --file "$PWD/runtime/p2-01/icbc-2024-p13.txt" `
  --kb-id p203-acceptance --document-id icbc-2024-p13 --verify-only
```

`--verify-only` 会回读 READY 后撤销该记录，并清理本次数据。去掉这个参数会保留发布。同一知识库和文档 ID 只能有一份 READY 记录。若发布写入结果不确定，日志保留 Trace ID，暂存留待核对。

- A～F 处理 UTF-8 TXT，按空白行分段，同页同章节内合并不足 500 字符的短段，递归切分上限 1000 字符，重叠上限 100 字符。段落、TXT 行号和字符偏移用于回查原文。TXT 图注仍可检索，原图说明由后续 VLM 任务实现。
- G～H 使用本机 BGE-M3 计算双向量，内置 BM25 从 search_text 建索引。版本和原文存 MongoDB，主体与切片写入两张共享 Milvus 集合。
- I 默认跳过，指定 `--extract-relations` 时使用配置的语言模型并把可定位的关系暂存到 Neo4j。
- J 回读切片、向量和可选的图谱关系，通过后才写入 READY。后续查询只应读取其权限范围内由 READY 指向的数据。

## JSON 与表格

财报支持 `source + pages[].{page,text_blocks,tables}`，表格识别 header、rows、caption_guess、quality 和 table_id。通用对象、对象数组和 JSONL 按记录隔离，路径或行号用于回查。默认拒绝带问题、答案、预测和标签的评测资料。确需导入普通问答对时手填文档类型 FAQ，评测字段仍拒绝。JSON 未提供的页不补造。

表格按父表、数据行独立切分，检索文本注入题注、表头、列值、前文和主体。长表父切片仅展示开头，完整行保存在 MongoDB。跨行跨列、错位、空行或低质量表不用于自动计数。PDF 优先参考原有书签和版面，MinerU HTML 及规则网格可转为结构化表。
