# 在本机体验 RadLoop

[返回项目首页](../README.md) · [病例与模型输出](case.md)

以下命令使用 Node.js 24 和 npm。演练前请确认端口空闲，用独立浏览器配置文件打开。

| 想做什么 | 选择 | 还需要 |
| --- | --- | --- |
| 用独立数据库办理一轮 | [真实后端](#真实后端) | Python 3.11、Docker |
| 开发时热更新前端 | [前端开发服务器](#前端开发服务器) | 已启动的隔离后端 |
| 验证真实提取 | [本机 SGLang](#本机-sglang) | 真实后端和本机模型服务 |

三个公开仓库可直接读取。平级克隆后，从 backend 根目录执行所选模式的命令。已有克隆先[核对固定版本](team/README.md#首次联调)。

```bash
git clone https://github.com/RadLoop-Team/backend.git
cd backend
python3.11 -B -m scripts.pins --clone
(cd ../frontend && npm ci)
```

[4.0.1](../CHANGELOG.md) 使用数据库迁移 `0010`。从 4.0.0（`0009`）升级前，请先[在备份副本验证迁移和恢复](database.md)，配套更新服务端、Worker 和前端。API 版本仍为 `1.1.0`。

复现旧版请在[原仓发行页](https://github.com/sailtflores400-web/RadLoop/releases)取对应完整源码。新集成版本以 backend 的提交及其版本清单为准，见[协作流程](team/README.md)。

## 前端开发服务器

先按下文启动隔离后端，再运行：

```bash
(cd ../frontend && npm run dev)
```

打开 [本机入口](http://127.0.0.1:15174/)，用演练脚本给出的虚构账号登录。开发服务器将 `/api` 代理到 `RADLOOP_DEV_API`，默认 `http://127.0.0.1:18182`，与下方演练默认端口一致。若后端改用其他端口，先设置 `RADLOOP_DEV_API` 再启动前端。

## 真实后端

上方已完成平级克隆和 npm ci 后，在 Linux 或 WSL 准备 Python 3.11 和能启动 `postgres:16-alpine` 的 Docker。使用正式构建，默认未配置推理，无需 GPU。

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -e ../inference -r requirements-dev.txt
(cd ../frontend && npm run build)
python -m scripts.demo --port 18182
```

1. 在终端按提示设置 12–64 字符的临时员工口令。为每个身份新开标签页，从[登录页](http://127.0.0.1:18182/)进入。
2. 医生 `doc` 先建虚构档案与随访目标。患者用虚构号码注册，凭医生签发的绑定码关联档案。
3. 医生确认计划、登记任务、分派并发布。护士 `nurse` 签收，管理员 `manager` 查看统计与审计。按 [T1 演练](phase2-acceptance.md)继续上传、补证和结案。

按 **Ctrl+C** 停止，临时数据库随之销毁。[需要保留数据时另建持久化开发环境](development.md#c--单人持久化开发)。

## 本机 SGLang

完成[真实后端](#真实后端)的依赖安装与构建，启动命令换成下方带配置的版本。另需兼容 GPU、单独的 SGLang 环境及权重。已有匹配服务时跳过模型启动。

<details>
<summary>展开本机单卡启动示例</summary>

在独立模型环境中，把 `MODEL_DIR` 设为本地 [DaisyRose-27B-NVFP4](https://huggingface.co/RadixArk/DaisyRose-27B-NVFP4) 权重目录。下列参数来自本项目演练环境，其他设备需自行核对兼容性。

```bash
python -m sglang.launch_server \
  --model-path "$MODEL_DIR" --served-model-name DaisyRose-27B-NVFP4 \
  --host 127.0.0.1 --port 30000 --tp-size 1 \
  --context-length 4096 --max-running-requests 1 --max-total-tokens 8192 \
  --chunked-prefill-size 1024 --mem-fraction-static 0.90 \
  --model-loader-extra-config '{"enable_multithread_load":false}' \
  --kv-cache-dtype fp8_e4m3 --attention-backend flashinfer \
  --fp4-gemm-backend flashinfer_cudnn --disable-flashinfer-autotune \
  --disable-decode-cuda-graph --disable-prefill-cuda-graph \
  --watchdog-timeout 900 --reasoning-parser qwen3 --tool-call-parser qwen3_coder
```

</details>

确认服务清单包含 `DaisyRose-27B-NVFP4`。将[示例 TOML](https://github.com/RadLoop-Team/inference/blob/main/README.md#本机-sglang-适配与验收)保存到仓库外的 `~/radloop-sglang.toml`。在仓库根目录执行以下命令。

```bash
. .venv/bin/activate
curl --fail --max-time 5 http://127.0.0.1:30000/v1/models
python -m scripts.demo --config "$HOME/radloop-sglang.toml" --port 18483
```

打开[模型演练入口](http://127.0.0.1:18483/)，按[实机案例](phase3-final/demo.md)录入原件。管理员可在「AI 推理中心」核对调用与返回统计。模型清单已核实但近五分钟没有完成的推理时，页面显示「待验证」。详见[运行状态说明](development.md#核对人员导入和运行状态)。退出演练不会停止独立模型服务。
