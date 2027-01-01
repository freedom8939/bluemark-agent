<h1 align="center">
  <img src="web/public/mark.svg" width="34" alt=""> Bluemark Agent
</h1>

<p align="center"><strong>在自己的代码仓库里提问、审阅改动、运行测试，逐步查看 Agent 做了什么。</strong></p>

<p align="center">
  <a href="#工作台演示">工作台演示</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#运行原理">运行原理</a> ·
  <a href="docs/architecture.md">源码导读</a>
</p>

![Bluemark 工作台，左侧是技能库、MCP 管理和历史任务，中间可引用文件并选择 Ask 或 Agent](docs/images/workbench.png)

Bluemark 是一个本地运行的编码助手。用 **Ask** 读代码、查问题，切到 **Agent** 后审阅它准备写入的内容，再决定是否执行命令。每次工具调用都可以展开查看结果。

Web 工作台和命令行共用一套 Python 实现。**LangChain** 负责对接模型和定义工具，项目自行实现 [Agent 循环](src/bluemark_agent/core/loop.py)、[事件钩子](src/bluemark_agent/hooks/events.py) 和 [权限检查](src/bluemark_agent/permissions/)。前端使用 Vue 3、TypeScript 和 Arco Design，任务和项目记忆保存在 SQLite 中。

## 工作台演示

[演示项目](docs/slug_project/) 里有一个把标题转成网址片段的函数。它能把 `Hello World` 变成 `hello-world`，但原来的测试只检查了这一个输入。下面是三次实际对话，分别演示代码分析、补充测试和 MCP 查询。

### 01　用 Ask 找出测试盲点

> 阅读 @slug.py 和 @test_slug.py，现有测试漏掉了哪些情况？用表格列出三个输入和预期输出。

在输入框键入 `@` 选择文件。展开「读取文件」可以核对模型看到了哪段实现。例如，正则中的 `+` 负责合并连续标点，但只测单个空格，即使误删了这个 `+`，原来的测试依然能通过。

![Ask 模式下查找两个文件，展开读取步骤查看 slugify 的正则表达式](docs/images/ask.png)

### 02　让 Agent 补测试，逐次确认修改和执行

> 给 slugify 补两个边界测试，覆盖连续标点和空字符串。先列计划，用 python-tests 技能，最后运行 python3 -m unittest discover -v。

Bluemark 加载了 [python-tests 技能](src/bluemark_agent/skills/builtin/python-tests/SKILL.md)，读完代码后列出三步计划。点击「允许本次」之前，可以对照原文和替换内容，确认这次编辑只会改动 `test_slug.py`。

![任务计划和编辑审批，新增连续标点与空字符串两个测试](docs/images/edit-approval.png)

<details>
<summary><strong>查看第二次审批 · 允许写文件后，为什么还要确认运行测试？</strong></summary>

写文件和执行 Shell 是两次独立操作。Shell 继承本机用户的权限，可能访问工作区以外的文件。你可以保留已写入的测试，同时拒绝运行命令。

![执行 python3 -m unittest discover -v 前的独立审批](docs/images/shell-approval.png)

</details>

展开「执行命令」可以核对每条用例和退出码。本次运行中，`Hello,,,World` 得到 `hello-world`，空字符串仍返回空字符串。**原有 1 条和新增 2 条用例全部通过，退出码为 0。**

![命令输出显示三个测试通过，任务计划的三项均已完成](docs/images/test-result.png)

### 03　通过 MCP 查询服务状态

> 查询 web 服务当前的模拟部署状态，告诉我版本号。不触发部署。

切到 Ask。Agent 先连接 `deploy`，再调用 `status`。这里的 `running (v1.4.2)` 来自仓库内的[模拟服务](src/bluemark_agent/mcp/servers/deploy/status_tool.py)，整个演示无需部署账号。

![连接 deploy 后查询 web 的模拟状态，工具输出与回答可以直接对照](docs/images/mcp-query.png)

<details>
<summary><strong>查看 MCP 管理界面和更多可试的问题</strong></summary>

「MCP 管理」展示工具定义、参数和审批要求。浏览列表不会执行工具。

![MCP 管理界面，status 免确认，trigger 仅限 Agent 且需确认](docs/images/mcp-tools.png)

| 服务 | 可直接输入的问题 | 调用条件 |
| --- | --- | --- |
| `docs` | 在示例文档中搜索 hooks，再查询 API 版本。 | 本地模拟查询，免确认 |
| `deploy` | 查询 web 的状态，再触发一次模拟部署。 | 查询免确认，触发需 Agent 模式并确认 |
| `amap` | 用高德地图查询北京今天的天气。 | 在 `.env` 设置 `AMAP_MAPS_API_KEY` 并重启，每次调用前确认 |

前两个服务在进程内通信，无需单独启动。高德地图是远程服务，确认前请核对要发送的地址、坐标等参数。Ask 只允许已知的 MCP 查询工具。

</details>

## 快速开始

在仓库根目录执行以下命令。需要 Python 3.11+ 和 uv。Web 工作台还需要 Node.js 22.12+ 和 npm。以下命令用 `npx` 调用 pnpm 10，无需全局安装 pnpm。

### 1. 配置模型

```sh
uv sync --locked --python 3.12
cp -n .env.example .env
```

打开根目录的 `.env`，填写 `ANTHROPIC_API_KEY` 和 `MODEL_ID`。模型需支持 Anthropic Messages 协议和工具调用。使用兼容服务时再设置 `ANTHROPIC_BASE_URL`。已有配置可通过 `--env-file` 指定。缺少密钥时仍能浏览 Web 界面，配置后需重启服务。

### 2. 构建并启动工作台

```sh
npx --yes pnpm@10 --dir web install --frozen-lockfile
npx --yes pnpm@10 --dir web build
uv run python -m bluemark_agent.web --workspace docs/slug_project
```

打开 [http://127.0.0.1:8765](http://127.0.0.1:8765/)，在输入框左下角切换模式，试试上面的三个问题。键入 `/` 可选择技能。模型每次给出的步骤和措辞可能不同。

**`--workspace` 指向要开发的项目。** 上面的命令打开随仓库附带的示例。批准编辑会修改示例文件。要操作自己的项目，换成已有项目的路径即可。配置默认仍从启动目录的 `.env` 读取。

```sh
uv run python -m bluemark_agent.web --workspace /path/to/your-project
```

<details>
<summary><strong>日常启动、前端开发和常见问题</strong></summary>

- **再次启动**　后端直接提供 `web/dist`。构建完成后，日常只需执行一条启动命令。若首页报 404，检查前端构建是否成功。
- **停止服务**　在启动终端按 `Ctrl+C`。macOS 或 Linux 下 `Ctrl+Z` 会挂起进程并保留端口。可用 `jobs` 查看任务，`fg` 恢复对应任务后按 `Ctrl+C`，也可以用 `--port 8766` 指定其他端口。
- **前端开发**　保持后端运行在 8765，另开终端执行 `npx --yes pnpm@10 --dir web dev`，访问 [Vite 开发服务](http://127.0.0.1:5173/)。修改完成后重新构建即可更新后端提供的页面。
- **Windows**　用 PowerShell 时可手动复制 [配置模板](.env.example) 为 `.env`。使用 Shell 工具需安装 Git for Windows，并确保 `git` 在 PATH 中。

</details>

### 3. 也可以只用命令行

配置模型后可跳过整个前端构建步骤。交互模式中输入 `/todo` 查看计划，`/exit` 退出。传入 `-p` 可执行单次任务。

```sh
uv run bluemark --workspace docs/slug_project
uv run bluemark --workspace docs/slug_project -p "请列出已有的测试用例"
```

| 操作 | Web · Ask | Web · Agent | 命令行 |
| --- | --- | --- | --- |
| 查找和读取项目代码 | 允许 | 允许 | 允许 |
| 写入和编辑文件 | 禁止 | 逐次确认 | 直接写入 |
| 执行 Shell 命令 | 禁止 | 逐次确认 | 逐次确认 |

**使用边界**　文件工具会检查工作区路径。Shell 按本机用户权限运行，工作区不提供系统级隔离。对话和工具返回的代码片段可能发送给配置的模型服务，请避免在任务中包含密钥。停止任务会保留已经完成的文件修改。

## 运行原理

当模型提出一次工具调用时，程序如何决定能否执行？如果用户点了「拒绝」，下一轮模型会收到什么？

```mermaid
flowchart LR
    A["Web / CLI"] --> B["Session · 召回记忆"]
    B --> C["AgentLoop · 调用模型"]
    C -->|请求工具| D{"权限检查"}
    D -->|通过| E["执行工具"]
    D -->|拒绝| F["ToolMessage"]
    E -->|结果或错误| F
    F -->|按调用 ID 回填| C
    C -->|回答完成| G["返回回答并提取记忆"]
```

每次工具请求都有一个调用 ID。即使审批被拒绝，循环也会把拒绝原因封装成带有相同 ID 的 `ToolMessage`。这样模型能区分「测试失败」和「测试没有获准运行」，并据此调整后续回答。

| 设计问题 | 实现入口 |
| --- | --- |
| 一次回复请求多个工具，怎样保证结果一一对应？ | [主循环与工具分发](src/bluemark_agent/core/loop.py) |
| Web 和 CLI 怎样复用同一套执行逻辑？ | [会话组装](src/bluemark_agent/core/session.py) · [事件钩子](src/bluemark_agent/hooks/events.py) |
| 任务计划如何更新，如何让子 Agent 独立调查？ | [计划校验](src/bluemark_agent/planning/todos.py) · [子任务委派](src/bluemark_agent/subagents/delegate.py) |
| 如何按需加载技能和发现 MCP 工具？ | [技能目录](src/bluemark_agent/skills/catalog.py) · [MCP 注册](src/bluemark_agent/mcp/registry.py) |
| 如何让项目约定跨会话生效？ | [记忆召回与提取](src/bluemark_agent/memory/service.py) · [SQLite 存储](src/bluemark_agent/memory/store.py) |

[继续阅读源码导读，跟踪一次工具调用从注册到返回的全过程 →](docs/architecture.md)

### 运行离线测试

```sh
uv run python -m unittest discover -s tests -v
```

[测试套件](tests/) 使用临时工作区和预设模型响应，无需模型密钥。覆盖只读限制、审批与停止、历史恢复、子任务和 MCP 工具发现等行为。
