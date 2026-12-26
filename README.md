# Bluemark Agent

一个用 Python 和 LangChain 编写的命令行编码 Agent。
你可以让它在指定仓库里找代码、拆任务、修改文件、运行测试，并在下次启动时记起仓库约定。

## 运行

在 macOS 或 Linux 上使用 Python 3.11 及以上版本，仓库附带 uv 依赖锁。以下命令从项目根目录执行。

```sh
uv sync --locked --python 3.12
uv run bluemark --workspace examples/slug_project
```

启动时默认读取当前目录的 `.env`。在新机器上，先将本项目的 `.env.example` 复制为 `.env`，填写 `ANTHROPIC_API_KEY` 和 `MODEL_ID`，然后运行以上命令。本地 `.env` 已被 Git 忽略。如果使用兼容服务，填写 `ANTHROPIC_BASE_URL`，所选模型须支持 Anthropic Messages 协议和工具调用。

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
| `examples/slug_project/` | 包含待测函数和一个已有测试，可复制后反复演示 |
| `tests/` | 端到端离线重放及权限拒绝、错误回传、轮数上限、计划与记忆状态检查 |

表中 `core/` 至 `memory/` 均位于 `src/bluemark_agent/`。

可按实际完成的工作在简历中描述为「基于 LangChain 实现命令行编码 Agent，手写多轮工具调用循环，集成权限钩子、任务规划、子 Agent 委派、按需技能加载和跨会话记忆，并通过离线集成测试验证从任务执行到记忆召回的完整流程。」
