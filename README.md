# Bluemark Agent

本地编码助手，使用 Python 和 LangChain 实现，Web 工作台和命令行共用同一个 Agent 循环。可以在指定仓库查找代码、拆分任务、修改文件、运行测试，跨会话记住仓库约定，也可以通过 MCP 按需调用外部工具。

## 运行

需要 Python 3.11+ 和 uv。Windows 执行 Shell 时还需要 Git for Windows，确保 `git` 在 PATH 中。Web 前端使用 Node.js 22.12+ 和 pnpm 10。以下命令从项目根目录执行。

### Web 工作台

```sh
uv sync --locked --python 3.12
pnpm --dir web install --frozen-lockfile
pnpm --dir web build
uv run python -m bluemark_agent.web --workspace .
```

在浏览器打开 [本地工作台](http://127.0.0.1:8765/)。后端直接提供 `web/dist` 中的静态文件。后续启动只需最后一条命令。修改前端时可在另一个终端运行 `pnpm --dir web dev`，访问 http://127.0.0.1:5173/ ，Vite 将 API 转发至 8765 端口。

首次使用时将 `.env.example` 复制为 `.env`，填写 `ANTHROPIC_API_KEY` 和 `MODEL_ID`，如使用兼容服务再填写 `ANTHROPIC_BASE_URL`。所选模型须支持 Anthropic Messages 协议和工具调用。后端默认从启动目录读取配置，也可以用 `--env-file` 指定。缺少模型配置时可以浏览界面，配置完成后重启服务才能发送任务。

### 命令行

```sh
uv run bluemark --workspace .
```

交互中输入 `/todo` 可查看当前清单，`/exit` 退出。一次性任务可用 `-p "请列出此项目的测试文件"`。基础文件工具限定在 `--workspace` 内，其中的写入会直接落盘。Shell 以当前用户身份运行，每条命令会显示给用户确认，工作目录本身不提供操作系统级隔离。


### MCP 工具

运行 `uv sync --locked` 安装 MCP SDK。两个本地示例通过内存通信，无需另开进程。使用高德地图时，在后端 `.env` 中填写 `AMAP_MAPS_API_KEY` 并重启后端。没有高德密钥仍可使用其他工具。

| 服务 | 能力 | 可直接输入的问题 |
| --- | --- | --- |
| `docs` | 模拟文档检索和版本查询 | 在示例文档中搜索 hooks，再查询 API 版本。 |
| `deploy` | 模拟状态查询和部署，不会发布真实服务 | 查询 web 服务的模拟部署状态，再触发一次模拟部署。 |
| `amap` | 通过高德地图查询天气、地点、距离和路线 | 用高德地图查北京今天的天气。 |

文档查询和部署状态查询可直接执行。触发模拟部署和调用高德工具都要逐次确认。网页的 Ask 模式禁止触发部署，仅允许已知的查询工具。确认前请检查参数，尤其是发给高德的地址或坐标。

## 目录与职责

| 位置 | 职责 |
| --- | --- |
| `src/bluemark_agent/cli/` | 读取配置、选择工作区、接收问题、询问 Shell 权限 |
| `core/session.py` | 组装工具与钩子，维护主会话，将记忆召回和提取接在每次问答两端 |
| `core/loop.py` | 调模型、分发一批工具调用、回填结果、检查结束条件与轮数上限 |
| `tools/` | 每个工作区工具独立实现，由 `workspace.py` 统一组装 |
| `mcp/servers/` | 注册本地示例和高德服务，本地工具按服务分目录、每个工具独立一个文件 |
| `mcp/client.py` | 管理 MCP 会话、分页发现工具、调用工具和处理超时 |
| `mcp/adapter.py`、`mcp/registry.py` | 将工具定义转换成 LangChain 工具，按会话注册并避免重复连接 |
| `permissions/` | 文件路径校验、命令拒绝规则、MCP 调用策略和人工确认 |
| `hooks/`  | 提交问题、工具执行前后、准备结束四类事件，按注册顺序执行回调 |
| `planning/` | 校验并替换会话待办清单。连续三轮调用工具未更新清单时，主循环会提醒模型 |
| `subagents/` | 创建独立消息上下文，只向子 Agent 开放基础工作区工具 |
| `skills/`  | 读取技能目录，在调用 `load_skill` 时加载正文。内置示例位于 `builtin/python-tests/SKILL.md` |
| `memory/`  | 选择相关主题、提取长期事实、按主题更新及正文去重，事务写入 `.bluemark/memory.sqlite3` |
| `web.py` | 本地 HTTP 接口、任务线程、操作审批和 SQLite 会话持久化 |
| `web/` | Vite、Vue 3、TypeScript、Arco Design Vue 工作台 |
| `tests/` | 离线验证 MCP 发现与调用、HTTP 接口、审批、只读权限、子任务、停止和历史恢复 |

表中 `core/` 至 `web.py` 均位于 `src/bluemark_agent/`。

运行 `uv run python -m unittest discover -s tests -v` 执行离线测试。测试使用临时工作区和预设模型响应，不需要 API 密钥。

## 实现原理

一次任务从用户提问开始。模型根据对话历史决定下一步，程序负责检查权限、执行工具，再把结果交给模型，直到得到最终回答或达到轮数上限。

- **主循环（Agent Loop）**　每轮将系统提示和消息历史交给模型。如果模型请求调用工具，就依次执行并收齐结果后再进入下一轮。主 Agent 每次提问最多运行 30 轮。
- **工具调用（Tool Use）**　通过 LangChain 的 `bind_tools` 向模型提供工具名称、用途和参数定义。程序按名称找到对应函数，将执行结果或错误封装为 `ToolMessage`，通过调用 ID 与原请求配对。
- **MCP 接入**　`connect_mcp` 的描述和可选服务名由 `SERVERS` 动态生成。模型根据描述选择服务，客户端通过 `tools/list` 发现工具，下一轮以 `mcp__服务名__工具名` 绑定给模型。权限检查通过后，客户端通过 `tools/call` 发送原始工具名和参数。
- **权限控制（Permission）**　文件工具先解析符号链接，再检查实际路径是否位于工作区内。Shell 命令命中拒绝规则时直接拦截，其余命令需用户确认。Web 的 Ask 模式禁止写文件和执行命令。
- **事件钩子（Hooks）**　在提交问题、工具执行前、工具执行后和准备结束时，按注册顺序调用回调。例如，前置钩子可以拒绝执行，后置钩子负责记录结果并更新页面进度。
- **任务清单（`todo_write`）**　模型每次提交完整清单，校验通过后才替换旧计划，同一时刻最多一项进行中。连续三轮使用工具却未更新清单时，主循环会提醒模型检查进度。
- **子智能体（Subagent）**　主 Agent 通过 `delegate` 委派子任务。子 Agent 使用独立的消息历史，共享工作区和权限规则，只能调用基础文件与 Shell 工具，最后将摘要返回给主 Agent。
- **技能加载（Skill Loading）**　启动时只读取各个 `SKILL.md` 的名称和描述，生成技能目录。模型选中技能并调用 `load_skill` 后，程序才读取完整正文，减少无关内容占用的上下文。
- **记忆（Memory）**　会话内通过消息历史保留上下文。每次提问前，程序按主题从 SQLite 召回最多五条相关记忆。回答后，模型提取长期偏好和项目约定，程序核对用户原文证据、过滤临时要求，再去重保存。
