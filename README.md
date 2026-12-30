# Bluemark Agent

本地编码助手，使用 Python 和 LangChain 实现，Web 工作台和命令行共用同一个 Agent 循环。可以在指定仓库查找代码、拆分任务、修改文件、运行测试，并跨会话记住仓库约定。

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

### 面试演示

1. 点击「理解项目」，在只读 Ask 模式下用 `@` 选中 `src/bluemark_agent/core/loop.py`，询问一次请求怎样变成多轮工具调用。快捷入口只填入提示词，按 Enter 发送。
2. 切换到 Agent 模式，输入 `/` 选择 python-tests 技能，要求先列计划，再为文件路径越界补充一个测试。展开步骤查看工具结果，检查写入内容和命令后逐次决定是否允许。审批等待 5 分钟后自动拒绝。
3. 从「最近任务」打开已完成的任务并追问。可以在对话中明确说明长期项目约定，之后查看「项目记忆」中实际提取的内容。

服务只监听本机回环地址，适合单用户使用。每个服务进程一次运行一个任务，前端轮询执行进度，最终回答在模型返回后展示。停止请求会在当前调用结束后生效，不回滚已执行的操作。已结束的任务和上下文保存在工作区 `.bluemark/tasks.sqlite3` 中，删除任务不会清除单独保存的项目记忆。

任务、相关记忆与工具结果会发送到配置的模型服务。仅使用可信工作区，避免输入敏感信息。Web 文件工具限制工作区边界并排除 `.env*`、`.git`、`.bluemark` 等路径。Ask 禁止写文件和执行 Shell，仍可保存对话与记忆。Shell 以本机用户身份运行，可能访问工作区以外的内容，务必检查命令。

### 命令行

```sh
uv run bluemark --workspace .
```

交互中输入 `/todo` 可查看当前清单，`/exit` 退出。一次性任务可用 `-p "请列出此项目的测试文件"`。基础文件工具限定在 `--workspace` 内，其中的写入会直接落盘。Shell 以当前用户身份运行，每条命令会显示给用户确认，工作目录本身不提供操作系统级隔离。


## 目录与职责

| 位置 | 职责 |
| --- | --- |
| `src/bluemark_agent/cli/` | 读取配置、选择工作区、接收问题、询问 Shell 权限 |
| `core/session.py` | 组装工具与钩子，维护主会话，将记忆召回和提取接在每次问答两端 |
| `core/loop.py` | 调模型、分发一批工具调用、回填结果、检查结束条件与轮数上限 |
| `tools/`  | 文件读取、查找、写入、局部编辑和限时 Shell |
| `permissions/` | 文件路径校验、命令拒绝规则、人工确认 |
| `hooks/`  | 提交问题、工具执行前后、准备结束四类事件，按注册顺序执行回调 |
| `planning/` | 校验并替换会话待办清单。连续三轮调用工具未更新清单时，主循环会提醒模型 |
| `subagents/` | 创建独立消息上下文，只向子 Agent 开放基础工作区工具 |
| `skills/`  | 读取技能目录，在调用 `load_skill` 时加载正文。内置示例位于 `builtin/python-tests/SKILL.md` |
| `memory/`  | 选择相关主题、提取长期事实、按主题更新及正文去重，事务写入 `.bluemark/memory.sqlite3` |
| `web.py` | 本地 HTTP 接口、任务线程、操作审批和 SQLite 会话持久化 |
| `web/` | Vite、Vue 3、TypeScript、Arco Design Vue 工作台 |
| `tests/test_web.py` | 离线验证 HTTP 接口、审批、只读权限、子任务、停止和历史恢复 |

表中 `core/` 至 `web.py` 均位于 `src/bluemark_agent/`。

运行 `uv run python -m unittest discover -s tests -v` 执行离线测试。测试使用临时工作区和预设模型响应，不需要 API 密钥。
