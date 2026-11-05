# 环境配置与复现

## 1. 跨开发者设计

**每个成员可以把仓库 clone 到不同本地位置。** 所有仓库内配置使用相对路径，不在 Git 中保存宿主机绝对路径、用户名、盘符、Docker 数据目录或私人代理地址。

容器内统一工作目录建议 `/workspace`。示例 Compose 挂载：

```yaml
volumes:
  - .:/workspace
```

这是未来配置示例，不代表 `docker-compose.yml` 已存在。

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

- 目标 Python 3.11，须通过实测确认依赖兼容。
- 官方项目：https://github.com/alfworld/alfworld
- 官方快速开始提供文本模式安装和 `alfworld-play-tw`；实际集成时应参考官方 API，并进行自动化 smoke test。
- 只需要 Text-only；不要默认安装视觉模式所需的重型组件。
- 数据和缓存放在被 Git 忽略的位置或项目专用 Docker volume，不要提交下载数据。
- 完成后记录 Python、ALFWorld、TextWorld 的**真实版本**及构建命令。

## 5. 项目级容器配置（由 Agent 完成）

通过 `docs/TASKS/001-ENVIRONMENT-BOOTSTRAP.md` 实施，预期生成：

- `Dockerfile`
- `docker-compose.yml`
- `.dockerignore`
- 适当的依赖文件和版本固定策略
- 环境冒烟测试及其运行说明

**只有真正生成后**才能把下面示意命令改写为可执行指引：

```powershell
docker compose build
docker compose run --rm app python --version
```

`app` 只是建议服务名，最终以实际 Compose 文件为准。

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
| Python | 待验证 | 容器内 `python --version` |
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
