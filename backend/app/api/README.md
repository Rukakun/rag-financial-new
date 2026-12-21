# 本机 API

FastAPI 使用当前远程 MongoDB。设置 `RAG_DEMO_ENV_FILE` 指向本地配置文件，或在当前终端设置所需环境变量。所需配置包括 `MONGO_URL`、`MONGO_DB_NAME` 和独立的 `AUTH_JWT_SECRET`。签名密钥应来自随机源，至少 32 字节。首次启动需要 `AUTH_BOOTSTRAP_USERNAME` 和 `AUTH_BOOTSTRAP_PASSWORD`。管理员初始化后可以移除初始化凭据。

`AUTH_ORIGIN` 默认为 `http://127.0.0.1:8000`，调用刷新和退出接口时须提供相同的 `Origin`。使用本机单进程运行。

```powershell
$env:RAG_DEMO_ENV_FILE = 'D:/ai_study/rag-knowledge/.env'
uv run --locked --directory backend uvicorn app.api.main:application --factory --host 127.0.0.1 --port 8000 --workers 1
```

`GET /api/v1/health` 返回服务摘要。认证入口为 `/api/v1/auth/login`、`/refresh`、`/logout`、`/me` 和 `/password`（相对 `/api/v1/auth`）。访问 JWT 放在 `Authorization: Bearer ...`，浏览器通过 HttpOnly Cookie 发送刷新凭据。账号管理入口为 `/api/v1/users`。

账号测试运行 `uv run --locked pytest -q tests/unit/test_auth_api.py`，用独立的内存 MongoDB 替身验证 HTTP 契约和凭据失效。

系统管理员可维护 `/api/v1/groups`、`/api/v1/knowledge-bases/{kb_id}/grants` 和 `/api/v1/documents/{document_id}/permissions`。本阶段从 READY TXT 发布记录识别库和文档。文档 ID 跨库重复时，管理接口需显式传入 `kb_id`。范围计算见 `security/access_scope.py`。

## 读取与问答

- `GET /api/v1/knowledge-bases` 返回可读库 ID 和管理能力。
- `GET /api/v1/knowledge-bases/{kb_id}/documents`、`GET /api/v1/documents/{document_id}`、`GET /api/v1/documents/{document_id}/chunks` 读取 READY 文档和切片原文。
- `POST /api/v1/query/txt` 接受 `kb_ids` 和 `question`，返回 JSON 答案、引用及 Trace ID。模型与向量服务沿用 TXT 入库的配置。生成期间失权返回 `ACCESS_REVOKED`，答案和引用不交付。
- `GET /api/v1/audit-events` 仅系统管理员可读，支持 `user_id`、`action`、`trace_id`、`since`、`until` 和分页。

本机 CLI 属于持有环境凭据的操作者入口。多账号使用 HTTP API。原件与图表、任务、实验、会话历史及 SSE 随后续功能卡提供并接入相同授权规则。

## ?????

??????????????? `POST /api/v1/knowledge-bases` ??????? `POST /api/v1/knowledge-bases/{kb_id}/documents` ???? multipart `file`???????????????? `runtime/uploads/`??? `GET /api/v1/tasks/{task_id}` ????? `POST /api/v1/tasks/{task_id}/cancel` ???????????? `FAILED / INTERRUPTED`???????
