# 金融智能知识库 · V0.2

本地多账号演示，演示资料限公开金融文档。当前处于文档阶段，尚未生成应用代码。下一步为 [P1-01 离线入库骨架](docs/TASKS.md)。

## 从这里开始

| 想了解 | 入口 |
|---|---|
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

本机可用 `D:\env\python3.11\python.exe`（3.11.18）。首张任务卡只需标准库，命令见[任务清单](docs/TASKS.md)。后续阶段再核实 uv、Node、Compose、数据服务和模型凭据。请把演示原件放在 `data/` 或 `tests/fixtures/local/`，密钥放入被忽略的 `.env`。
