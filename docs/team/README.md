# RadLoop-Team 协作与联调

三个私有仓库各自使用 main 和任务分支。Developers 团队对三个仓库有写入权。使用本人获授权的 GitHub 账号，不在 URL 或配置文件中保存口令。每次变更经 PR 审查，禁止强推。只用虚构病例。

| 仓库 | 日常开发 | 跨仓接口 |
| --- | --- | --- |
| [frontend](https://github.com/RadLoop-Team/frontend) | 四端页面、认证与 HTTP、Mock、Playwright | 修改 TypeScript 契约并执行 `npm run contract`，提交生成的 OpenAPI |
| [inference](https://github.com/RadLoop-Team/inference) | 文本提取、SGLang 适配、引文与结构验证 | 与后端共审 contract.py 和 schemas，保留对旧版输入的兼容 |
| [backend](https://github.com/RadLoop-Team/backend) | API、数据库、权限、Worker、联调脚本及手册 | 以两个 Git 子模块固定组合，负责完整业务回归 |

## 首次联调

在 Linux 或 WSL 已配置 GitHub 的 HTTPS 凭据后运行。若使用 GitHub CLI，可通过 `gh auth setup-git` 配置 Git。已克隆但目录为空时只需在 backend 根目录执行第三行和第四行。

```bash
git clone --recurse-submodules https://github.com/RadLoop-Team/backend.git
cd backend
git submodule update --init --recursive
git submodule status
```

接着按[快速开始](../quickstart.md)安装 Python 和 Node 依赖。已有干净工作区同步主线时依次执行 `git pull --ff-only` 和 `git submodule update --init --recursive`。更新前检查三个工作区的改动，切勿覆盖本地工作。仅开发前端或推理可直接单独克隆对应仓库。

## 联动修改

1. 后端任务在 backend 根目录开分支。前端或推理任务在相应仓库开分支，子模块默认处于分离头状态，修改前先切到新分支。不要在 backend 提交子模块内的业务文件。
2. 接口变更先约定兼容期，关联三个仓库中相关的 PR。先提交兼容的新契约或提供方，确认其 CI 通过且提交已进入对应 main。必要时分两次集成再去掉旧读取路径。
3. 在干净的 backend 集成分支中，按下例只更新所需模块。将示例中的 SHA 替换为审查过的完整提交号。两个模块需要同时更新时，在同一 PR 暂存两个引用。

```bash
git switch -c integration/update-frontend
git -C frontend fetch origin main
git -C frontend switch --detach <完整提交SHA>
git add frontend
python -m scripts.pins --update
git add .github/workflows/radloop.yml
python -m scripts.pins
git diff --cached --submodule=log
```

4. 依赖变更后重新安装。在干净环境执行 `sh scripts/check.sh full`、`sh scripts/check.sh browser` 和 `python -B -m scripts.handoff --standalone`。提交引用与工作流后向 backend/main 发 PR。恢复旧组合使用回退集成提交的 PR，保留两边的提交历史。数据库变更单独按[数据库手册](../database.md)评估。
5. 发布时记录三个 SHA。GitHub 自动源码包不展开子模块，完整交接使用[本地交接流程](../development.md#交接和独立复现)。只在三仓都干净时打正式包。

## CI 与原项目

frontend、inference 的私有 Actions 对组织内私有仓库共享。backend 使用完整 SHA 加载两个源码导出动作，核对 Git 链接，工作流只读，无需个人令牌或部署密钥。审核子模块更新时同时审查导出动作和工作流。未来增加外部协作者前请重新核对组织内的 Actions 可见范围。

[原仓基线](https://github.com/sailtflores400-web/RadLoop/tree/93176eaca90788ae7c66d5c6ba8351510996028f) 保留完整提交、发布版、分支和历史 PR。拆分后各仓按路径保留历史，提交号会变化。原仓未合并的 PR 继续在那里审阅，后续按需单独移植，避免重复合并。旧阶段分工见[历史说明](https://github.com/sailtflores400-web/RadLoop/blob/93176eaca90788ae7c66d5c6ba8351510996028f/docs/team/README.md)。
