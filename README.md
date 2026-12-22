# 金融智能知识库 · V0.2

本地多账号演示，演示资料限公开金融文档。支持多格式入库、引用回查、检索实验和按账号授权读取。见[现场排练与交接](docs/HANDOVER.md)。

## 冷启动真实应用

准备 Python 3.11、uv、Node 20.20.2 和 npm 10。以下两个 PowerShell 窗口均从仓库根目录开始。先确认远程依赖可用，首次安装需要联网。

首次使用时在根目录执行 `Copy-Item .env.example .env`（已有文件请跳过），按[模板](.env.example)填写。使用前端时保留 `AUTH_ORIGIN=http://127.0.0.1:5173`。

后端和命令行默认读取仓库根目录的 `.env`，与工作目录无关。可用命令行 `--env-file` 或进程变量 `RAG_DEMO_ENV_FILE` 另选文件，前者优先。另选文件不会合并默认文件。默认文件缺失时仍可使用进程变量，显式文件缺失会报错。

`OPENAI_API_BASE` 是兼容 API 的基础地址，`LLM_DEFAULT_MODEL` 是模型名，`OPENAI_API_KEY_ALI` 是密钥。旧版 Dense 的 Embedding 共用地址和密钥，模型由 `EMBEDDING_MODEL` 指定。进程变量优先，修改配置后重启后端。不要提交环境文件。

按下方「真实服务回归」配置编码与重排。设置 `MONGO_URL`、独立演示库 `MONGO_DB_NAME`、`MILVUS_URL` 及[相关依赖](backend/app/api/README.md)。在本地文件或后端进程中提供随机生成且固定的 `AUTH_JWT_SECRET`（至少 32 字节）。空库首次启动还需 `AUTH_BOOTSTRAP_USERNAME`、`AUTH_BOOTSTRAP_PASSWORD`（12～128 字符），确认管理员可登录后移除这两项。

后端窗口先执行探测，检查输出中每项状态。

```powershell
uv sync --locked
uv run --locked --directory backend python -X utf8 -m app.cli.check_dependencies
uv run --locked --directory backend uvicorn app.api.main:application --factory --host 127.0.0.1 --port 8000 --workers 1
```

前端窗口确认健康检查成功后启动页面。

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
npm --prefix frontend ci
npm --prefix frontend run dev
```

打开 [登录页](http://127.0.0.1:5173/login)，登录后刷新确认会话有效。根路径提供模拟预览。结束时在两个窗口分别按 Ctrl+C。

## 从这里开始

| 想了解 | 入口 |
|---|---|
| 如何启动前端、预览模拟年报和运行测试 | [前端运行说明](frontend/README.md) |
| 如何从年报走到有引用的回答 | [一页架构](ARCHITECTURE.md) |
| 这次做哪些功能 | [Demo 需求](docs/PRD_Demo.md) · [完整产品蓝图](docs/PRD.md) |
| 谁可以看到哪些资料 | [权限设计](docs/PERMISSIONS.md) |
| 接口和错误如何约定 | [功能与接口规格](docs/SPECS.md) |
| 下一步开发什么、如何验收 | [任务卡](docs/TASKS.md) · [验收记录](docs/ACCEPTANCE.md) |
| AI 每轮如何改代码和提交 | [协作规则](AGENTS.md) |

## 每轮查看改动

本地分支 `main`。每轮验证通过后保留单独提交。提交后工作区可能为空，直接用 `git show HEAD` 看最近一轮的内容。

```powershell
# 最近 10 轮的提交号和摘要
git log -10 --oneline

# 最近一轮改动的文件和完整差异
git show --stat HEAD
git diff HEAD~1 HEAD

# 仅看某份文件
git diff HEAD~1 HEAD -- docs/SPECS.md

# 工作区中尚未提交的修改，以及未跟踪的文件
git status --short
git diff HEAD
```

`cf2b582` 保存四份原文。`155459b` 将它们原样移到 `docs/` 并加入 Git 规则。可用 `git diff 155459b HEAD -- docs/PRD_Demo.md` 检查从原版累积到当前的需求变化。`git diff HEAD` 不含未跟踪文件，新增文件先看 `git status --short`。

## 本地开发

项目使用 Python 3.11。按[官方指南](https://docs.astral.sh/uv/getting-started/installation/)安装 uv 后，在项目根目录执行。第一次同步需要下载依赖，后续检查可离线运行。

```powershell
uv sync --locked
uv run --locked --offline pytest -q
uv run --locked --offline ruff check backend tests
```

uv 根据 `.python-version` 选择 Python，并按 `uv.lock` 同步项目的 `.venv`。本机可用 `uv sync --locked --python 'D:\env\python3.11\python.exe'` 指定已安装的 Python 3.11.18。IDE 的 Python 解释器可选择 `.venv/Scripts/python.exe`。

命令行冒烟见[入库流程](backend/app/pipelines/ingest/README.md)。请把演示原件放在 `data/` 或 `tests/fixtures/local/`，密钥放入被忽略的 `.env`。

## 远程依赖探测

远程服务已部署时可直接复用环境文件。以下命令从仓库根目录运行。进程环境覆盖显式传入的环境文件，探测日志使用服务名、配置变量名、状态、耗时和 Trace ID。

```powershell
uv run --locked --offline --directory backend python -X utf8 -m app.cli.check_dependencies
```

LLM 和 Embedding 使用合成提示做 API 调用。数据库、MinerU、MinIO 和 MCP 当前检查 TCP 连通性，服务认证与读写在对应任务验证。退出码 0 表示各项探测均达到各自目标，1 表示至少一项未配置或未达到目标，2 表示配置文件无法加载。Neo4j 地址通过 `NEO4J_URI` 提供。

首份真实样本、页码与标准答案见[样本记录](docs/DEMO_SAMPLES.md)。真实 TXT 的 A～J 运行命令见[入库流程](backend/app/pipelines/ingest/README.md#真实-txt-入库)。

远程数据库读写探测会写入合成数据并清理临时资源，从仓库根目录运行。

```powershell
uv run --locked --offline --directory backend python -X utf8 -m app.cli.check_database_io
```

MongoDB 读取 `MONGO_URL` 和 `MONGO_DB_NAME`，Milvus 读取 `MILVUS_URL` 和可选的 `MILVUS_TOKEN`，Neo4j 读取 `NEO4J_URI`、`NEO4J_USER`、`NEO4J_PASSWORD` 和可选的 `NEO4J_DATABASE`。裸 Neo4j 地址按 Bolt 直连。三项写入、验证和清理全部通过时返回 0，任一失败返回 1，配置文件加载失败返回 2。清理失败可通过日志的 `probe_id` 定位对应临时资源。

## 真实服务回归

先运行依赖探测，再按[本机 API](backend/app/api/README.md)和[前端运行说明](frontend/README.md)启动。新建索引需配置本机 BGE-M3。创建独立模型环境或复用含 FlagEmbedding 和相应 PyTorch 的现有环境，设置 `BGE_M3_PATH` 指向含 tokenizer、主权重与 `sparse_linear.pt` 的目录。用 `BGE_PYTHON` 指定解释器，留空时检查 Windows 基础环境和当前 Python。默认 `BGE_DEVICE=cuda:0`、`BGE_FP16=true`、`BGE_BATCH_SIZE=4`。CUDA 不可用或显存不足时同模型转 CPU。编码失败终止新任务，旧 Dense 仍按原模型读取。重排用 `RERANK_PROVIDER=api`，`RERANK_PYTHON` 可显式指定已安装 dashscope 的解释器。

用 `uv run --locked --offline --directory backend python -X utf8 -m app.pipelines.ingest.nodes.g_generate_embeddings --env-file ../.env` 检查真实本机编码。通过时输出 1024 维，稀疏权重同时校验。新导入支持 JSON、JSONL，建议先用单份财报验证。旧文档可在文档详情展开“校正资料信息与重建索引”，核对信息后提交。切换权重或分词器时更换 `BGE_MODEL_ID` 并重建。


按 [SP-11](docs/SPECS.md#sp-11验收追踪与补充测试) 使用独立的测试库与公开样本，保留 Trace ID、页码、任务终态及删除回查结果。P8-01 的实测与待补用例见[验收记录](docs/ACCEPTANCE.md#p8-01-回归)。

按[权限用例](docs/PERMISSIONS.md#5-权限验收)准备临时用户、知识库管理员和系统管理员。先由系统管理员确认目标文档在三路检索均排第一且参与两跳路径，再用受限账号复查候选、模型输入和历史。生成中撤权时同时检查 SSE 终态和旧链接。同一浏览器退出后切换账号，复查会话列表与草稿。

[P8-02 实测](docs/ACCEPTANCE.md#p8-02-权限回归)在隔离测试应用中临时接入百炼 `text-embedding-v4` 的 `dense&sparse` 输出。复测三路时需为入库和查询提供同一版本的双向量编码器并建立独立索引。旧 Dense 索引只能覆盖其中一路。不要将不同模型的向量混用。

Windows 默认临时目录不可写时，可从仓库根目录为本次运行单独指定临时目录。

```powershell
$testTemp = 'runtime/pytest-' + [guid]::NewGuid().ToString('N')
uv run --locked --offline pytest -q --basetemp $testTemp
uv run --locked --offline ruff check backend tests
npm --prefix frontend test
npm --prefix frontend run build
```
