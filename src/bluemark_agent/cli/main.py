import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic

from bluemark_agent.core.session import Session
from bluemark_agent.skills import __file__ as skills_file


def confirm(request: str) -> bool:
    try:
        return input(f"\n{request}\n允许？[y/N] ").strip().lower() in {
            "y",
            "yes",
        }
    except EOFError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Bluemark 本地编码 Agent")
    parser.add_argument(
        "--workspace", type=Path, default=Path.cwd(), help="Agent 操作的工作目录"
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path(".env"),
        help="模型配置文件，默认当前目录的 .env",
    )
    parser.add_argument(
        "--skills-dir", type=Path, default=Path(skills_file).parent / "builtin"
    )
    parser.add_argument("-p", "--prompt", help="运行一个任务后退出")
    args = parser.parse_args()
    if not args.workspace.is_dir() or not args.skills_dir.is_dir():
        parser.error("工作目录和技能目录必须存在")
    load_dotenv(args.env_file)
    if not os.getenv("MODEL_ID") or not os.getenv("ANTHROPIC_API_KEY"):
        parser.error(
            "请配置 MODEL_ID 和 ANTHROPIC_API_KEY，或用 --env-file 指定已有配置"
        )
    try:
        model = ChatAnthropic(
            model=os.environ["MODEL_ID"], max_tokens=4096, timeout=60, max_retries=3
        )
        session = Session(
            model,
            args.workspace,
            lambda command: confirm(f"请求执行命令：{command!r}"),
            lambda text: print(text, file=sys.stderr),
            args.skills_dir,
            approve_mcp=lambda name, args: confirm(
                f"请求调用 MCP 工具 {name}\n{json.dumps(args, ensure_ascii=False)}"
            ),
        )
        if args.prompt:
            print(session.ask(args.prompt))
            return 0
        print("Bluemark 智能体已就绪。输入任务，/todo 查看清单，/exit 退出。")
        while True:
            prompt = input("\nbluemark > ").strip()
            if prompt == "/exit":
                break
            if prompt == "/todo":
                print(session.plan.render())
            elif prompt:
                print(session.ask(prompt))
    except EOFError:
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"运行失败 ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
