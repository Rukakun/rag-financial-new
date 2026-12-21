# 本机 API

FastAPI 使用当前远程 MongoDB。设置 `RAG_DEMO_ENV_FILE` 指向本地配置文件，或在当前终端设置所需环境变量。所需配置包括 `MONGO_URL`、`MONGO_DB_NAME` 和独立的 `AUTH_JWT_SECRET`。签名密钥应来自随机源，至少 32 字节。首次启动需要 `AUTH_BOOTSTRAP_USERNAME` 和 `AUTH_BOOTSTRAP_PASSWORD`。管理员初始化后可以移除初始化凭据。

`AUTH_ORIGIN` 默认为 `http://127.0.0.1:8000`，调用刷新和退出接口时须提供相同的 `Origin`。使用本机单进程运行。

```powershell
$env:RAG_DEMO_ENV_FILE = 'D:/ai_study/rag-knowledge/.env'
uv run --locked --directory backend uvicorn app.api.main:application --factory --host 127.0.0.1 --port 8000 --workers 1
```

`GET /api/v1/health` 返回服务摘要。认证入口为 `/api/v1/auth/login`、`/refresh`、`/logout`、`/me` 和 `/password`（相对 `/api/v1/auth`）。访问 JWT 放在 `Authorization: Bearer ...`，浏览器通过 HttpOnly Cookie 发送刷新凭据。账号管理入口为 `/api/v1/users`。

账号测试运行 `uv run --locked pytest -q tests/unit/test_auth_api.py`，用独立的内存 MongoDB 替身验证 HTTP 契约和凭据失效。
