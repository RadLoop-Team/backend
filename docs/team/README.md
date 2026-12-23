# RadLoop-Team 协作与联调

四个人按任务自由选仓，可以一起改同一仓，也可以跨仓协作。旧任务书和阶段记录里的编号只说明当时分工。三个仓库都可以公开读取，写入沿用已有权限。

日常从所选仓库最新的 `main` 开任务分支，向该仓 `main` 提 PR，说明改动和验证结果。审查差异，等现有 CI 全绿再合并。仅改独立仓的文档无需更新联调版本。保留他人改动和历史，不强推。只提交虚构案例，不上传凭据、本机配置或真实病历。

| 仓库 | 日常开发 | 跨仓接口 |
| --- | --- | --- |
| [frontend](https://github.com/RadLoop-Team/frontend) | 四端页面、认证与 HTTP、Mock、Playwright | 修改 TypeScript 契约并执行 `npm run contract`，提交生成的 OpenAPI |
| [inference](https://github.com/RadLoop-Team/inference) | 文本提取、SGLang 适配、引文与结构验证 | 与后端共审 contract.py 和 schemas，保留对旧版输入的兼容 |
| [backend](https://github.com/RadLoop-Team/backend) | API、数据库、权限、Worker、联调脚本及手册 | 以 integration.lock.json 固定三仓组合，负责完整业务回归 |

## 首次联调

按 [backend 快速开始](../../README.md#快速开始)准备三个平级目录。在 backend 根目录执行以下命令。需要 Python 3.11 和 Git。

```bash
python -B -m scripts.pins --clone
python -m pip install -e ../inference -r requirements-dev.txt
python -m pip check
```

`--clone` 仅创建缺少的仓库，按 [版本清单](../../integration.lock.json) 检出完整 SHA。已有仓库只核对 HEAD，不切换分支、不覆盖改动。复现历史组合请在新工作空间检出目标 backend 版本后执行以上命令。新克隆的平级仓库处于分离头状态，开发前从对应 main 开任务分支。

从旧版迁移时，先保留原工作树和未提交改动。若 backend 内已经检出了 frontend 或 inference，请在新工作空间平级克隆，避免旧目录遮蔽已安装的推理包。

本地调试可以使用未锁定的工作分支。重启 API 和 Worker 后加载可编辑安装的推理实现。前端契约从 ../frontend/contracts 读取，界面改动需重新构建 ../frontend/dist。切换工作空间后请重新安装对应的推理包，或使用独立环境。

## 联动修改

1. 在各仓独立开分支。接口变更先约定兼容期，关联相关 PR。先合入兼容的新契约或提供方，必要时分两次集成再去掉旧读取路径。
2. 在 backend 集成分支中记录已审查并进入对应 main 的平级仓库 HEAD。下例更新前端，更新推理时将 frontend 换成 inference。若采用 squash 合并，请使用合并后的 SHA。

```bash
git switch -c integration/update-frontend
git -C ../frontend status -sb
git -C ../frontend log -1 --oneline
python -m scripts.pins --update frontend
python -m scripts.pins
git diff -- integration.lock.json
git add integration.lock.json
```

3. 依赖变更后重新安装。在干净环境执行 `sh scripts/check.sh full`、`sh scripts/check.sh browser` 和 `python -B -m scripts.handoff --standalone`。提交清单后向 backend/main 发 PR。恢复旧组合使用回退集成提交的 PR，保留两边的提交历史。数据库变更单独按[数据库手册](../database.md)评估。
4. 发布时记录三个 SHA。GitHub 自动源码包仅包含单仓，完整交接使用[本地交接流程](../development.md#交接和独立复现)。只在三仓都干净时打正式包。

## CI 与原项目

[frontend](https://github.com/RadLoop-Team/frontend/actions) 检查契约、构建与页面流程，[inference](https://github.com/RadLoop-Team/inference/actions) 检查离线样例与 Schema。[backend](../../.github/workflows/radloop.yml) 按清单中的完整 SHA 检出平级仓库，验证版本、交接、数据库、API、Worker 和四端流程。更新固定版本时核对上游提交及清单差异。

[原仓基线](https://github.com/sailtflores400-web/RadLoop/tree/93176eaca90788ae7c66d5c6ba8351510996028f) 保留完整提交、发布版、分支和历史 PR。拆分后各仓按路径保留历史，提交号会变化。原仓未合并的 PR 继续在那里审阅，后续按需单独移植，避免重复合并。旧阶段分工见[历史说明](https://github.com/sailtflores400-web/RadLoop/blob/93176eaca90788ae7c66d5c6ba8351510996028f/docs/team/README.md)。
