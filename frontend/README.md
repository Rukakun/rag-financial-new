# 金融知识库前端

P7-01 使用 Vue 3、TypeScript、Vite、Element Plus、Pinia 和 Vue Router。已在 Node 20.20.2、npm 10.8.2 下验证。使用支持 AbortSignal.any 和 ReadableStream 的现代浏览器。

## 本机运行

在项目根目录打开 PowerShell，首次安装需要访问 npm 仓库。

```powershell
cd frontend
npm ci
npm run build
npm test
npm run dev
```

打开 [模拟预览](http://127.0.0.1:5173/)，无需后端。三组年报指标全部虚构。选择营业收入，核对第 36 页原文和高亮行。收起原文后点击引用重新打开。重播时停止应显示未完成，再切换会话检查旧回答不再追加。1366 × 768 下检查三栏，390 × 844 下检查两侧抽屉。

## 与本机 API 联调

Vite 只监听 127.0.0.1:5173，保留浏览器 Origin，将 /api/v1 代理至 127.0.0.1:8000。另开 PowerShell，在项目根目录按[后端说明](../backend/app/api/README.md)配置依赖和本机凭据，启动前设置当前终端的来源。

```powershell
$env:AUTH_ORIGIN = 'http://127.0.0.1:5173'
uv run --locked --directory backend uvicorn app.api.main:application --factory --host 127.0.0.1 --port 8000 --workers 1
```

请使用上述 IP 打开页面。浏览器地址须与 AUTH_ORIGIN 完全一致。生产构建产物位于 dist，部署时需配置同源 API 转发和历史路由回退。

- /login 为公开入口。/chat、/knowledge、/experiments、/admin、/profile 仅提供受保护的页面骨架。真实登录、管理和问答操作分属 P7-02～05。
- stores/session 在内存保存访问令牌和用户摘要。直达受保护路由时尝试通过 HttpOnly Cookie 恢复身份。刷新失败会清空状态并回到登录入口。角色控制导航，资源权限由后端判定。
- api/http 的 json 接受省略 /api/v1 的路径和可选 signal。204 返回 undefined，错误携带追踪标识。并发 401 合并刷新，每次请求最多重试一次。
- ask 接收会话 ID、Ask、AbortSignal、事件回调。api/sse 校验事件名、序号、追踪和轮次。已建立的流不重放。页面切库调用 select，切换身份调用 reset。调用方停止时使用 AbortController.abort()，收到 AbortError 后不得推断服务端已保存 STOPPED。
- tests 使用 Vitest 和模拟 Fetch 流，不访问数据库或模型。真实断连后回读历史、撤权后的业务视图清理和完整问答联调在后续卡验证。
