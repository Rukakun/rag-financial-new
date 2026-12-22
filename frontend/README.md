# 金融知识库前端

前端使用 Vue 3、TypeScript、Vite、Element Plus、Pinia 和 Vue Router。已在 Node 20.20.2、npm 10.8.2 下验证。使用支持 AbortSignal.any 和 ReadableStream 的现代浏览器。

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

- `/login` 登录后进入 `/chat`。`/profile` 查看账号与角色、修改密码或退出。
- 在 `/chat` 选库、提问及继续本人会话。Enter 发送，Shift+Enter 换行。首次发送时创建新会话，后续提问在当前会话中进行。点击引用编号打开来源栏。PDF 用物理页码定位，文本显示对应切片，图表可查看原图。失效来源有单独标记。
- 点击停止生成后，页面重读历史确认终态。若确认超时，使用刷新历史重新核对。显示的用量和首段正文耗时来自当轮 SSE。切库会停止在途请求并关闭来源，选库变化后的记忆由后端重新校验。
- `/admin` 仅系统管理员可见。账号页支持创建、编辑角色与组、启停和密码重置。用户组页支持创建、改名和删除。审计页按人员、操作、时间及 Trace ID 查询，时间按浏览器本地时区显示。
- 在 `/admin` 的授权页或 `/knowledge` 选择知识库。系统管理员可编辑个人及用户组授权，也可打开已发布文档详情配置继承或允许名单。确认页列出新增、修改和移除，提交前会重新读取规则以识别已察觉的并发变更。后端接口按整份规则保存，读取与保存之间的并发写入仍可能相互覆盖。
- 在 `/knowledge` 建库后选择上传。可多选 PDF、Markdown 和 TXT，每份文件单独提交并显示接收、重复或失败。PDF 可选择 PyMuPDF、MinerU 离线或 MinerU API。启用图谱后可按全文、章节或 PDF 页码指定抽取范围。
- 打开文档详情查看任务阶段、耗时、错误和加工告警。排队或加工中的任务每秒刷新一次，可手动取消。已发布文档可分页核对切片和章节，按物理页码预览 PDF，查看图表原图或下载原件。普通用户仅浏览获准访问的已发布资料。删除库或文档需确认。
- stores/session 在内存保存访问令牌和用户摘要。直达受保护路由时尝试通过 HttpOnly Cookie 恢复身份。刷新失败会清空状态并回到登录入口。角色控制导航，资源权限由后端判定。
- api/http 的 json 接受省略 /api/v1 的路径和可选 signal。204 返回 undefined，错误携带追踪标识。并发 401 合并刷新，每次请求最多重试一次。
- ask 接收会话 ID、Ask、AbortSignal、事件回调。api/sse 校验事件名、序号、追踪和轮次。已建立的流不重放。页面切库调用 select，切换身份调用 reset。调用方停止时使用 AbortController.abort()，收到 AbortError 后不得推断服务端已保存 STOPPED。
- Vitest 使用模拟 Fetch。P7-02 使用 Chrome、真实 FastAPI 路由和内存 MongoDB 替身做管理员与员工双账号冒烟。远程服务上的权限回归在 P8 记录。
- P7-03 浏览器冒烟使用真实 FastAPI 路由、内存 MongoDB 和虚构资料，覆盖建库、编辑、多文件提交、去重、取消、删除、切片分页、PDF 翻页与下载、图表和只读权限。真实解析、VLM 和 Neo4j 的联动验收见 [验收记录](../docs/ACCEPTANCE.md)。
- 知识库管理员和系统管理员可在 `/experiments` 选择可管理的库。单次实验可配置通道、HyDE、Rerank、TopK 和 RRF k。展开通道可核对原文、图谱边和失败原因。融合表并列显示同一候选集的两个名次，展开融合分可查看逐路贡献。
- 对比 HyDE 开关会用相同问题和配置运行两次。结果页显示各次 Trace ID、最终来源的交集及各自独有的来源数。可从问答输入进入实验台，也可将实验问题带回问答输入框。实验模式、选库和联网开关均保留在实验页面内。
