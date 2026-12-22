# RadLoop-Team 协作与联调

四个人按任务自由选仓，可以一起改同一仓，也可以跨仓协作。旧任务书和阶段记录里的编号只说明当时分工。三个仓库都可以公开读取，写入沿用已有权限。

日常从所选仓库最新的 `main` 开任务分支，向该仓 `main` 提 PR，说明改动和验证结果。审查差异，等现有 CI 全绿再合并。仅改独立仓的文档无需更新联调版本。保留他人改动和历史，不强推。只提交虚构案例，不上传凭据、本机配置或真实病历。

| 仓库 | 日常开发 | 跨仓接口 |
| --- | --- | --- |
| [frontend](https://github.com/RadLoop-Team/frontend) | 四端页面、认证与 HTTP、Mock、Playwright | 修改 TypeScript 契约并执行 `npm run contract`，提交生成的 OpenAPI |
| [inference](https://github.com/RadLoop-Team/inference) | 文本提取、SGLang 适配、引文与结构验证 | 与后端共审 contract.py 和 schemas，保留对旧版输入的兼容 |
| [backend](https://github.com/RadLoop-Team/backend) | API、数据库、权限、Worker、联调脚本及手册 | 以两个 Git 子模块固定组合，负责完整业务回归 |

## 首次联调

按 [backend 快速开始](../../README.md#快速开始)递归克隆、安装依赖并启动。backend 记录了两个子模块各自的完整提交号。单独克隆的 frontend 或 inference 及其 `main` 后续变化都不会自动进入这套联调环境。

已有克隆先确认主仓与两个子模块中没有待保存的工作。在 backend 的 `main` 上同步，或在新目录重新递归克隆。

```bash
git pull --ff-only
git submodule update --init --recursive
git submodule status
python3.11 -B -m scripts.pins
```

`git submodule status` 中 `-` 表示尚未初始化，`+` 表示与记录的版本不同，`U` 表示有冲突。先核对本地改动。`scripts.pins` 检查 Git 暂存区里的两个引用与工作流所用 SHA 是否一致。复现指定组合时，在干净副本中切到对应的 backend 提交，再执行上面后三行。

## 联动修改

1. 后端任务在 backend 根目录开分支。前端或推理任务在相应仓库开分支，子模块默认处于分离头状态，修改前先切到新分支。不要在 backend 提交子模块内的业务文件。
2. 接口变更先约定兼容期，关联三个仓库中相关的 PR。先提交兼容的新契约或提供方，确认其 CI 通过且提交已进入对应 main。必要时分两次集成再去掉旧读取路径。
3. 在干净的 backend 集成分支中，按下例只更新所需模块。输入已审查且已合入 frontend 主线的完整提交号。更新推理时把命令中的 frontend 换为 inference。两个模块需要同时更新时，在同一 PR 暂存两个引用。

```bash
git switch -c integration/update-frontend
git -C frontend fetch origin main
read -r -p "frontend 提交 SHA " revision
git -C frontend switch --detach "$revision"
git add frontend
python -m scripts.pins --update
git add .github/workflows/radloop.yml
python -m scripts.pins
git diff --cached --submodule=log
```

4. 依赖变更后重新安装。在干净环境执行 `sh scripts/check.sh full`、`sh scripts/check.sh browser` 和 `python -B -m scripts.handoff --standalone`。提交引用与工作流后向 backend/main 发 PR。恢复旧组合使用回退集成提交的 PR，保留两边的提交历史。数据库变更单独按[数据库手册](../database.md)评估。
5. 发布时记录三个 SHA。GitHub 自动源码包不展开子模块，完整交接使用[本地交接流程](../development.md#交接和独立复现)。只在三仓都干净时打正式包。

## CI 与原项目

[frontend](https://github.com/RadLoop-Team/frontend/actions) 检查契约、构建与页面流程，[inference](https://github.com/RadLoop-Team/inference/actions) 检查离线样例与 Schema。[backend](../../.github/workflows/radloop.yml) 按完整 SHA 加载两个仓库的源码导出动作，验证版本、交接、数据库、API、Worker 和四端流程。更新固定版本时一并审查导出动作与工作流。

[原仓基线](https://github.com/sailtflores400-web/RadLoop/tree/93176eaca90788ae7c66d5c6ba8351510996028f) 保留完整提交、发布版、分支和历史 PR。拆分后各仓按路径保留历史，提交号会变化。原仓未合并的 PR 继续在那里审阅，后续按需单独移植，避免重复合并。旧阶段分工见[历史说明](https://github.com/sailtflores400-web/RadLoop/blob/93176eaca90788ae7c66d5c6ba8351510996028f/docs/team/README.md)。
