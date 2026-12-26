# 本地开发与沙箱环境

本文记录 SmartTodo 的本地开发目录约定、环境变量和常用命令，主要面向 DSH
`workspace-write` 沙箱。部署方式仍以 [README.md](README.md) 为准。

## 目录约定

运行时文件统一放在项目根目录，`backend/` 只保留源码、测试和虚拟环境：

- `config/`：`default.json` 是纳入版本库的公开默认配置；本机的 `config.json`、
  `role/`、`secert.txt` 不纳入版本库。`config.json` 存在时优先于
  `default.json`。
- `data/`：SQLite 数据库、日志和上传/下载文件。
- `.cache/`：工具链缓存、临时文件和隔离的测试运行时，可整体删除重建。
- `.env`：可选的本地环境变量覆盖文件，不纳入版本库；格式见
  [.env.example](.env.example)。

`backend/app/runtime.py` 是路径的唯一来源。运行时根目录优先级为
`SMARTTODO_BASE_DIR` > `.env` 中的同名变量 > 默认值（源码检出为项目根目录，
Docker 镜像为 `/app`）。相对路径按项目根目录解析。跨目录运行时不再依赖当前
工作目录。

如果运行时根目录下没有 `config.json` 和 `default.json`，启动时会把项目根目录的
公开模板 `config/default.json` 复制过去；已有配置永不被覆盖。角色配置和密钥
不会复制到隔离目录。

## 环境变量

| 变量 | 用途 |
|---|---|
| `SMARTTODO_CACHE_DIR` | 缓存根目录，默认 `<项目>/.cache` |
| `PIP_CACHE_DIR` | pip 缓存，位于缓存根目录下 |
| `PYTHONPYCACHEPREFIX` | Python 字节码缓存，位于缓存根目录下 |
| `npm_config_cache` | npm 缓存，位于缓存根目录下 |
| `XDG_CACHE_HOME` | 部分 CLI 的缓存，位于缓存根目录下 |
| `TMPDIR` | 工具临时文件，位于缓存根目录下 |
| `SMARTTODO_BASE_DIR` | 运行时根目录，包含 `config/` 和 `data/` |
| `ENV` | 只有精确值 `PROD` 才启用生产环境的付费 LLM 定时任务 |

工具链变量由 `scripts/env.sh` 统一导出，Makefile 的每条工具链命令都会先执行它。
该脚本从自身位置推导项目根目录，可在任意工作目录 `source`。它不设置 Go/Cargo
等本会话不使用的变量，也不关闭依赖完整性校验。

`ENV` 未设置时按非生产环境处理。开发或测试时不要设置为 `PROD`，也不要调用
真实的 LLM 服务。

## 常用命令

在项目根目录执行：

```bash
make help
make env-check
make setup            # 安装后端与前端依赖
make dev              # 终端 1：Flask，localhost:4231
make web              # 终端 2：Vite
make test             # 后端测试，使用隔离运行时
make coverage         # 后端测试并生成终端摘要与 HTML 覆盖率报告
make lint
make type-check
make build
make verify           # 依次执行 env-check/test/lint/type-check/build
make clean            # 清理生成物，不删除 config/ 或 data/
make clean-cache      # 只删除 .cache/
```

启动后端时也可以使用 `backend/start_with_debug.sh`，它会加载同一份环境脚本并
使用 `backend/venv` 中的 Python。`backend/do_test.sh` 现在只是 `make test` 的
入口，不再移动真实 `data/`。

## 测试隔离

`make test` 在 `.cache/smarttodo-test.*` 中临时创建运行时根目录，强制
`ENV=test` 和 `SMARTTODO_BASE_DIR=<临时目录>`，测试结束（包括失败退出）时自动
清理。数据库、日志和上传文件都写入该临时目录，不会读取真实 `config/` 或
`data/`。运行单个测试文件：

```bash
make test PYTEST_ARGS="app/tests/services/item_test.py"
```

`make coverage` 复用同样的隔离运行时，并在终端输出未覆盖行，同时把 HTML
报告写入 `backend/htmlcov/index.html`。报告文件已被忽略，`make clean` 会清理。

## 沙箱限制

- 当前工作区策略一般禁止写入 `$HOME`；使用上述环境脚本，不要用 `sudo` 或修改
  `$HOME` 权限绕过。
- 沙箱内 `ps` 通常不可用，查端口可用
  `lsof -nP -iTCP:4231 -sTCP:LISTEN`。
- 沙箱内可能无法启动 Chrome/无头浏览器；依赖真实浏览器的界面验证由用户手工完成。
  代码侧只做构建、类型检查、测试以及用户手动启动服务后的 `curl`/API 验证。
- `.cache/` 可以删除后再用 `make setup` 重新下载依赖；虚拟环境在
  `backend/venv/`，前端依赖在 `web/node_modules/`。

## Docker 与 CI

Docker 镜像继续使用 `/app/config`、`/app/data` 两个卷，并在镜像中设置
`SMARTTODO_BASE_DIR=/app`。镜像只包含公开的 `config/default.json`，真实配置和
数据仍由卷或挂载提供。

CI 通过 `make setup-backend` 和 `make test` 运行；隔离机制与本地相同。

## 验证记录

2026-12-25 的基础适配和后续功能开发通过以下检查：

- `make env-check`：缓存和临时目录均在项目 `.cache/` 下。
- 隔离运行时冒烟检查：`SMARTTODO_BASE_DIR` 生效，默认配置可按需补齐，非生产
  环境默认关闭付费任务。
- `make test`：89 项测试通过，无告警；测试前后真实 `config/`、`data/` 文件哈希一致。
- `make lint`、`make type-check`、`make build`：通过。
- `make type-check-backend`：Pyright 检查通过，无错误。
- `ruff check --fix` 未发现需要修复的问题；新增后端文件已用 `ruff format` 格式化。

当时 `make build` 会报告主 JS chunk 超过 500 kB 的 Vite 提示；该提示已在后续的
路由拆包处理中消除。Docker 构建、真实 LLM 调用和浏览器界面验收未执行，界面交互
仍需人工验收。

2026-12-26 的覆盖率入口、运动记录页面和节律时钟视觉调整通过以下检查：

- `make coverage`：96 项测试通过，总覆盖率 87%，HTML 报告写入
  `backend/htmlcov/index.html`；本次运行出现 3 条 SQLite `ResourceWarning`，退出码为 0。
- `make verify`：环境检查、96 项测试、Ruff、Pyright、前端类型检查和生产构建均通过。
- 新增 API 测试覆盖运动状态、开始/结束、分页、最近类型、用户隔离和助理共享数据。
- 运动页面与节律时钟页面只完成代码侧检查和构建，真实浏览器中的布局、交互和
  视觉效果尚未验证，需要按人工验收步骤确认。

2026-12-26 后续完成了页面按路由拆包和运动相关测试补强：

- 非首页路由改为懒加载后，`make build` 的主 JS chunk 为 273.00 kB（gzip 90.70 kB），
  Chart.js 异步 chunk 为 217.82 kB（gzip 74.39 kB），不再出现 500 kB 提示。
- `make test`：115 项测试通过。
- `make coverage`：在忽略规则保持不变的前提下，总覆盖率 91%；`assistant_tool.py`
  96%，`exercise_manager.py` 98%。覆盖率运行仍有若干 SQLite `ResourceWarning`，退出码为 0。
- `make verify`：环境检查、测试、Ruff、Pyright、前端类型检查和生产构建均通过。
- 真实浏览器中的路由跳转、异步 chunk 加载和页面交互尚未验证。
