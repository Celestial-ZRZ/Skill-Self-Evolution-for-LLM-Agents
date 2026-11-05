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

ALFWorld 上游列出 Python 3.9+，基础安装面向文本模式。TextWorld 的 Linux 支持范围包括 Python 3.11。本项目先固定 Python 镜像，再用真实文本任务验收兼容性。[ALFWorld 安装说明](https://github.com/alfworld/alfworld#quickstart) · [TextWorld 安装说明](https://github.com/microsoft/TextWorld#installation)

## 5. 构建并验证项目容器

首次构建需要访问 Docker Hub 和 PyPI。`Dockerfile` 通过摘要固定官方 Python 3.11 slim-bookworm 基础镜像，`requirements.txt` 固定 Python 依赖。`.dockerignore` 只放行构建文件和依赖清单。运行环境使用 Compose 工作区挂载。

```powershell
docker compose config --quiet
docker compose build
docker compose run --rm app python --version
docker compose run --rm app python -m pip check
```

在已验证的 Linux x86_64 环境中，Python 输出 `Python 3.11.18`，依赖检查输出 `No broken requirements found.`。

## 6. DeepSeek API

- 仓库仅提交 `.env.example`，密钥保存在本地 `.env`（已忽略）。
- 模型名不要写死；接入时核对官方可用模型和能力：https://api-docs.deepseek.com/ 。
- 环境初始化阶段不必调用付费 API。

## 7. 实际版本记录（2026-11-05）

| 组件 | 实际版本 / 状态 | 验证命令 / 证据 |
|---|---|---|
| WSL2 | 2.6.1.0，`docker-desktop` 运行于 WSL 2 | `wsl --version`、`wsl -l -v` |
| Docker Desktop | 4.98.0 (245422) | `docker version` 的 Server Platform |
| Docker Compose | v5.6.1 | `docker compose version` |
| Docker Engine / CLI | 29.9.2，Linux x86_64 | `docker version`、`docker info`、离线运行本机 `hello-world` |
| Python / PyYAML | 3.11.18 / 6.0.3 | 容器内 `python --version`、`import yaml` |
| ALFWorld | 待验证 | 实际导入与文本任务测试 |
| TextWorld | 待验证 | 实际安装和运行结果 |

## 8. 故障处理记录模板

```text
故障现象：
完整命令及错误：
涉及版本：
原因：
修复操作：
验证结果：
是否影响其他成员：
```
