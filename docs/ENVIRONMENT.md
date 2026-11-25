# 环境配置与复现

## 1. 跨开发者设计

**每个成员可以把仓库 clone 到不同本地位置。** 所有仓库内配置使用相对路径，不在 Git 中保存宿主机绝对路径、用户名、盘符、Docker 数据目录或私人代理地址。

在仓库根目录运行 Compose。`app` 服务以 `.:/workspace` 挂载当前仓库。容器内的 `ALFWORLD_DATA=/workspace/data/alfworld` 对应宿主机仓库下的 `data/alfworld/`，数据可在容器退出后复用，Git 忽略其内容。

## 2. 宿主机软件责任

- 使用者自行安装和管理 WSL2、Docker Desktop（Windows）；不能让 Coding Agent 自动安装、卸载或清理系统软件。
- Docker Desktop 程序和数据的存放位置属于**各成员个人设置**，不应进入共享仓库。
- 安装前应查看 Docker 官方 Windows 文档：https://docs.docker.com/desktop/setup/install/windows-install/
- 禁止手动移动 Docker/WSL 虚拟磁盘来“整理目录”。

## 3. 宿主机只读检查

Windows PowerShell 中可以运行：

```powershell
wsl --version
wsl -l -v
docker --version
docker compose version
docker info --format '{{.OSType}}'
git status
```

`docker info` 需要 Docker Engine 正在运行；Linux Containers 模式下 OS 类型应为 `linux`。若命令报错，记录实际原因，不要擅自安装系统组件。

## 4. Python 与 ALFWorld

ALFWorld 上游列出 Python 3.9+，基础安装面向文本模式。TextWorld 的 Linux 支持范围包括 Python 3.11。本项目已在 Python 3.11.18 上用 `AlfredTWEnv` 加载并完成一个训练关卡。[ALFWorld 安装说明](https://github.com/alfworld/alfworld#quickstart) · [TextWorld 安装说明](https://github.com/microsoft/TextWorld#installation)

## 5. 构建并验证项目容器

首次构建需要访问 Docker Hub、Debian Bookworm 软件仓库和 PyPI。`Dockerfile` 通过摘要固定官方 Python 基础镜像。构建阶段使用 CMake、G++ 和 Make 编译原生依赖，运行阶段从生成的 wheel 安装。`requirements.txt` 固定主要包，`constraints.txt` 固定此次实测的传递依赖。`.dockerignore` 只放行构建文件和依赖清单。

```powershell
docker compose config --quiet
docker compose build
docker compose run --rm app python --version
docker compose run --rm app python -m pip check
```

在已验证的 Linux x86_64 环境中，Python 输出 `Python 3.11.18`，依赖检查输出 `No broken requirements found.`。

## 6. 准备一个官方训练关卡

从镜像构建到运行都不需要 API Key 或 GPU。准备脚本读取 GitHub 的官方发布包，按 HTTP Range 取出同一训练关卡的两个 ZIP 成员，核对解压后文件的 SHA-256 再写入磁盘。训练关卡标识、字节范围和校验值见 [冒烟配置](../configs/alfworld-smoke.yaml)。

| 文件 | 官方来源 | 下载的压缩字节 | 本地文件字节 |
|---|---|---:|---:|
| `game.tw-pddl`（文本游戏和演示动作） | [ALFWorld 0.4.2](https://github.com/alfworld/alfworld/releases/tag/0.4.2)，`json_2.1.3_tw-pddl.zip` | 7,560 | 65,971 |
| `traj_data.json`（关卡元数据） | [ALFWorld 0.2.2](https://github.com/alfworld/alfworld/releases/tag/0.2.2)，`json_2.1.1_json.zip` | 5,961 | 92,595 |

```sh
docker compose run --rm app python scripts/fetch_alfworld_smoke.py
docker compose run --rm app python -m unittest discover -s tests -v
```

文件持久化在 `data/alfworld/smoke/json_2.1.1/train/` 下。相同命令再次运行会校验并复用已有文件。遇到不支持分段读取的代理时，准备脚本会报错退出。可在支持 HTTP Range 的网络中重试。完整 `alfworld-download` 还会下载视觉检测器，本验收只需表中的两个文件。[上游下载脚本](https://github.com/alfworld/alfworld/blob/0.4.2/scripts/alfworld-download)

冒烟测试只打开配置指定的训练关卡。它验证初始观察、每一步的合法动作和文本反馈，并分别断言 `done`（回合结束）与 `won`（任务成功）。回放关卡自带的四步演示，把闹钟放到桌上，最后得到 `score=1, done=True, won=True`。将同一关卡的步数上限设为 1，走到边桌时回合结束，得到 `score=0, done=True, won=False`。配置中的 `dqn` 供上游选择步数限制和包装器，运行命令只调用环境接口。

## 7. S4 离线运行与真实模型验收

已有镜像及第 6 节训练样本时，从仓库根目录运行以下命令。离线覆盖文件将容器网络设为 `none`，`--pull never` 仅使用本地镜像。默认 Mock 无需密钥。

```sh
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m skillevo.baseline
docker compose -f docker-compose.yml -f docker-compose.offline.yml run --rm --pull never -T app python -m skillevo.runlog read logs/s4
```

日志保存于 `logs/s4/<run_id>/run.jsonl`，退出摘要给出 `log_file`。正常结束或达到限步时进程退出码为 0，任务是否成功看 `result.success`。模型、环境或清理出错时返回非零，已知错误写入同一份轨迹。离线测试与单关卡运行只使用 `train`。

### 负责人授权后的 DeepSeek 单关卡验收

1. 在本地创建已被 Git 忽略的 `.env`，参考 `.env.example`。已有文件时只编辑需要的字段。填入 `DEEPSEEK_API_KEY` 与 `DEEPSEEK_MODEL`。模型 ID 以账户可用且已批准的官方 ID 为准。可选 `DEEPSEEK_BASE_URL` 默认为 `https://api.deepseek.com`，也支持官方 `/v1` 路径。[官方模型说明](https://api-docs.deepseek.com/) · [Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)
2. 按负责人已批准的阶段范围执行。2026-11-06 已授权 S4 必要的真实 API 调用，无需逐次请示。共享示例运行现有 1 个训练关卡，最多 2 次请求，每次最多 128 个输出 Token，禁用思考模式，温度 0，HTTP 超时 30 秒。客户端不重试。输入提示及历史也计费用，256 仅是两次请求合计的输出 Token 上限。补充调试可在本地副本调整步数，并保留实际配置和用量。
3. **仅在密钥已配置、付费调用已单独获批后**，在 PowerShell 运行以下命令。Compose 显式把本地变量传入该容器。输出与 Mock 分目录保存。

```powershell
docker compose run --rm --pull never -T --env-from-file .env app python -m skillevo.baseline --config configs/s4-deepseek.example.yaml --allow-paid-api --output-dir logs/s4-live --code-revision (git rev-parse HEAD)
```

4. 根据输出的 `log_file` 打开 JSONL。核对 `task.dataset_split=train`、`execution.mode=no_skill`、`model.provider=deepseek` 和 `model.requested_model_id`。确认每个已执行的 `steps[].action` 在当步的 `admissible_actions` 中，核对 `response_model_id`、`observation_after`、`done/won`、服务返回的 `usage` 及最终 `termination_reason`。模型自主执行了合法动作并收到环境反馈，即可提供该项证据；限步与未取胜均按实记录。若鉴权、超时或输出失败，保留原始运行 ID 和结构化错误，根据具体原因在授权范围内决定重试。

仅填入密钥不会激活默认 Mock。真实请求需同时选择 DeepSeek 配置并显式启用 `--allow-paid-api`。项目中只提交无密钥的示例配置。

## 8. 实际版本记录（2026-11-05，2026-11-23/2026-11-25 复核）

| 组件 | 实际版本 / 状态 | 验证命令 / 证据 |
|---|---|---|
| WSL2 | 2.5.10.0（内核 6.6.87.2-1），`docker-desktop` 运行于 WSL 2 | `wsl --version`、`wsl -l -v` |
| Docker Desktop | 4.99.0 (245822)，WSL2 后端、Linux 容器 | `docker version` 的 Server Platform |
| Docker Compose | v5.7.0 | `docker compose version` |
| Docker Engine / CLI | 29.9.3，Linux x86_64 | `docker version`、`docker info` |
| Python / PyYAML | 3.11.18 / 6.0.3 | 容器内 `python --version`、`import yaml` |
| ALFWorld / TextWorld | 0.4.2 / 1.7.0 | `AlfredTWEnv` 初始化、`reset`、`step` 与取胜 |
| Fast Downward for TextWorld / Jericho | 20.6.4 / 3.3.1 | 在容器构建阶段编译并安装 |

历史记录（2026-11-05）：WSL2 2.6.1.0；Docker Desktop 4.98.0 (245422)；Docker Compose v5.6.1；Docker Engine / CLI 29.9.2。2026-11-23 复核更新为上表值。

2026-11-23 复核：`docker compose build` 成功，`python -m pip check` 返回 `No broken requirements found.`；离线 compose（`network_mode: none`）全量 **262 项通过、0 失败/跳过**。2026-11-25 提交 PR 前复跑（加入校准工具测试）：**272 项通过、0 失败/跳过，27.588s**；`pip check` 仍无损坏依赖。Docker Desktop 程序和数据盘的存放位置属于各成员个人设置，不记录绝对路径。

## 9. 已观察到的上游警告

`unittest` 会报告 TextWorld 1.7.0 在 `textworld/envs/pddl/pddl.py` 中读取游戏文件时产生的 `ResourceWarning: unclosed file`。测试保留此警告并显式关闭环境。两个用例均通过。[TextWorld PDDL 加载实现](https://github.com/microsoft/TextWorld/blob/1.7.0/textworld/envs/pddl/pddl.py)
