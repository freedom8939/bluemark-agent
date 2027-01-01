[← 返回 Bluemark Agent](../README.md)

# 跟踪一次工具调用

以 [补测试的演示](../README.md#工作台演示) 为例。模型提出执行 `python3 -m unittest discover -v`，浏览器显示审批卡片。点击「允许本次」或「拒绝」后，程序怎样把结果交还给模型？

## 1. 从两个入口进入同一个 Session

[命令行](../src/bluemark_agent/cli/main.py) 在交互期间复用一个 `Session`。[Web 后端](../src/bluemark_agent/web.py) 为每轮提问启动工作线程，在 `Run.execute` 中创建会话，恢复历史消息、计划和已连接的 MCP 服务。一个工作区服务同时只运行一个任务。

两种入口都调用 [Session.ask](../src/bluemark_agent/core/session.py)。它触发提交事件、召回项目记忆，将用户问题追加到历史，随后进入 [AgentLoop.run](../src/bluemark_agent/core/loop.py)。模型通过 LangChain 的 `bind_tools` 获取工具定义。主 Agent 每次提问最多进行 30 轮模型调用。

## 2. 钩子在哪里注册？

[Session.__init__](../src/bluemark_agent/core/session.py) 创建 `Hooks` 实例，用 `on` 把回调注册到事件名下。以 `submit` 为例，下面两行分别来自初始化和提问阶段。

```python
# Session.__init__ 注册一个接收事件的函数
self.hooks.on("submit", lambda event: report(f"[工作区] {root}"))

# Session.ask 将本次提问传给已注册的函数
self.hooks.emit("submit", Event("主 Agent", detail=query))
```

[`emit`](../src/bluemark_agent/hooks/events.py) 按事件名找到回调列表，再依次传入同一个 `Event`。`report` 只是其中一个输出函数。CLI 用它向终端打印进度，Web 则通过 `Run.before` 和 `Run.after` 维护页面上的执行步骤。

| 事件 | 触发位置 | 本次任务中的作用 |
| --- | --- | --- |
| `submit` | `Session.ask` | CLI 输出当前工作区 |
| `before_tool` | `AgentLoop.dispatch` 调用工具前 | 记录请求，检查模式、路径和权限，按需等待用户确认 |
| `after_tool` | 得到工具结果或错误后 | 更新步骤状态、输出和任务计划 |
| `stop` | 模型给出最终回答或达到轮数上限时 | 检查任务是否已取消。在正常结束前，回调还可以返回补充指令让循环继续 |

## 3. 拒绝执行后，模型收到什么？

```mermaid
sequenceDiagram
    participant M as 模型
    participant L as AgentLoop
    participant H as 权限钩子
    participant W as Web 工作台
    M->>L: 请求 shell，携带调用 ID
    L->>H: before_tool
    H->>W: 展示命令并等待确认
    alt 允许本次
        W-->>H: 允许
        H-->>L: 检查通过
        L->>L: 执行命令，收集退出码和输出
    else 拒绝或审批超时
        W-->>H: 未获许可
        H-->>L: PermissionError
    end
    L->>H: after_tool 更新步骤
    L->>M: 下一轮带上同一 ID 的 ToolMessage
```

[权限钩子](../src/bluemark_agent/permissions/policy.py) 先拦截命中拒绝规则的命令。其余命令交给 `Run.confirm`，由工作线程等待最多 300 秒。HTTP 线程仍可响应页面轮询、批准、拒绝和停止请求。每张审批卡都有独立 ID，过期的批准无法用于下一次操作。

- **允许**　[Shell 工具](../src/bluemark_agent/tools/shell_tool.py) 在工作区启动进程，返回退出码和合并输出。命令超时限制为 30 秒。即使工具成功返回，仍需检查命令退出码才能判断测试是否通过。
- **拒绝**　分发器捕获 `PermissionError`，将失败原因写入 `status="error"` 的工具消息。命令不会启动，模型也能获知未验证的原因。
- **停止任务**　后端设置取消标记，并唤醒正在等待审批的线程。已经开始的调用可能需要等到返回，之前写入的文件会保留。

一次模型回复可能包含多个工具请求。循环逐个分发，为每个请求构造同 ID 的 `ToolMessage`，全部回填后才再次请求模型。可以在 [test_reject_shell](../tests/test_web.py) 中查看拒绝分支的离线测试。

## 4. 其他能力怎样接入循环？

| 机制 | 实现细节 |
| --- | --- |
| [工作区工具](../src/bluemark_agent/tools/workspace.py) | 组装查找、读取、写入、编辑和 Shell。文件路径先解析符号链接，再检查真实路径是否仍在工作区内。Web 额外限制文件工具对 `.env`、`.git`、`.bluemark` 等路径的访问。 |
| [任务计划](../src/bluemark_agent/planning/todos.py) | `todo_write` 每次提交完整计划，校验通过后整体替换。最多 20 项，同时最多一项进行中。连续三轮使用工具却未成功更新计划，下一轮会提示模型检查进度。 |
| [子 Agent](../src/bluemark_agent/subagents/delegate.py) | `delegate` 为每次委派创建独立消息历史。子 Agent 共享工作区与权限钩子，只能调用基础工具，最多运行 12 轮。主 Agent 收到最终摘要。 |
| [技能目录](../src/bluemark_agent/skills/catalog.py) | 初始化时读取各个 `SKILL.md` 的名称和描述。模型调用 `load_skill` 时才读取所选技能的完整正文。 |
| [前端对话](../web/src/Conversation.vue) | [App.vue](../web/src/App.vue) 轮询任务快照。对话组件按步骤呈现执行者、工具、输出、任务计划和当前审批，用户可以展开查看。 |

### MCP 工具何时对模型可见？

以 `deploy` 为例，初始工具集提供 `connect_mcp`。连接后，[客户端](../src/bluemark_agent/mcp/client.py) 通过 `tools/list` 分页读取工具定义，[适配器](../src/bluemark_agent/mcp/adapter.py) 将 `status` 转为 LangChain 工具 `mcp__deploy__status`。

[注册表](../src/bluemark_agent/mcp/registry.py) 将新工具加入主循环。循环清空已绑定的模型缓存，在下一轮重新执行 `bind_tools`。调用时先执行[宿主权限策略](../src/bluemark_agent/permissions/mcp.py)，再通过 `tools/call` 把原始名称 `status` 和参数交给服务。工具列表和实际调用可分别在 [MCP 管理](../web/src/McpManager.vue) 与对话页查看。

### 换一条对话，还记得什么？

| 工作区内的数据 | 作用 |
| --- | --- |
| `.bluemark/tasks.sqlite3` | Web 保存任务、对话历史、步骤和计划。重新打开历史任务后可以继续追问。 |
| `.bluemark/memory.sqlite3` | Web 和 CLI 共享项目记忆。新任务可以召回与当前问题相关的长期约定。 |

[记忆服务](../src/bluemark_agent/memory/service.py) 在提问时按主题最多召回五条记忆。回答后，模型提取有用户原文支持的长期事实。[存储层](../src/bluemark_agent/memory/store.py) 校验证据、过滤临时要求、按主题更新并对正文去重。记忆提取失败时，已经生成的回答仍会返回。

可以提出一条长期约定，例如「这个项目统一使用标准库 unittest，测试文件按 test_模块名.py 命名」。在「项目记忆」中核对是否保存，再新建任务试着提问。

> 给新模块补测试时应该用什么框架，文件怎么命名？
