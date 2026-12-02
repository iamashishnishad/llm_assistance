"""LLM File Assistant: a Cohere-powered agent that uses the tools in fs_tools.py.

The model decides which tools to call (list_files, read_file, search_in_file,
write_file) based on the user's request. This script runs the agent loop:

    user query -> model -> tool calls -> run tools locally -> results -> model -> ... -> answer

Usage:
    python llm_file_assistant.py                          # interactive chat
    python llm_file_assistant.py "Read all resumes in the resumes folder"
    python llm_file_assistant.py --quiet "Find resumes mentioning Python"

Needs COHERE_API_KEY in the environment or in a .env file.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

import cohere
from dotenv import load_dotenv

from fs_tools import TOOL_SCHEMAS, execute_tool

DEFAULT_MODEL = "command-a-03-2025"
MAX_STEPS = 15  # max model round-trips per user query (guards against loops)
MAX_RESULT_CHARS = 30_000  # truncate huge tool results before sending to the model

SYSTEM_PROMPT = """You are a file assistant for a recruiting team. You work with resume files \
on the local disk using these tools: list_files, read_file, search_in_file, write_file.

Workspace root: {root}
All paths are relative to the workspace root. Resumes live in the "resumes" folder.
Summaries and reports you create should go in the "output" folder unless the user names another path.

Guidelines:
- If you don't know the exact file name, call list_files first; never guess paths.
- To find which resumes mention something, list the files and then call search_in_file on each one.
  You may call several tools in parallel in one step.
- Use read_file when you need the full content (summaries, comparisons, answering detailed questions).
- When asked to create a file, write well-structured Markdown with write_file, then tell the user the path.
- If a tool returns an error, read it and recover (e.g. list the folder to find the right name).
- Base answers only on what the tools return. Be concise and cite file names."""


# --------------------------------------------------------------------------- #
# Path sandbox: the model may only touch files inside the workspace root.
# --------------------------------------------------------------------------- #
PATH_ARGS = ("filepath", "directory")


def sandbox_arguments(arguments: dict, root: Path) -> dict | str:
    """Resolve path arguments against ``root``; return an error string if one escapes it."""
    safe = dict(arguments)
    for key in PATH_ARGS:
        if key in safe and isinstance(safe[key], str):
            resolved = (root / safe[key]).resolve()
            if resolved != root and root not in resolved.parents:
                return f"path '{safe[key]}' is outside the workspace root; use a relative path"
            safe[key] = str(resolved)
    return safe


def relativise(result: Any, root: Path) -> Any:
    """Show paths relative to the workspace root in tool results (shorter, clearer for the model)."""
    prefix = str(root) + os.sep
    if isinstance(result, dict):
        return {k: relativise(v, root) for k, v in result.items()}
    if isinstance(result, list):
        return [relativise(v, root) for v in result]
    if isinstance(result, str) and result.startswith(prefix):
        return result[len(prefix):]
    return result


def run_tool(name: str, arguments: dict, root: Path) -> Any:
    safe = sandbox_arguments(arguments, root)
    if isinstance(safe, str):
        return {"success": False, "error": safe}
    return relativise(execute_tool(name, safe), root)


# --------------------------------------------------------------------------- #
# Terminal output
# --------------------------------------------------------------------------- #
USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def describe_result(name: str, result: Any) -> str:
    """One-line human summary of a tool result for the trace."""
    if isinstance(result, dict) and result.get("success") is False:
        return f"error: {result['error']}"
    if name == "list_files":
        return f"{len(result)} file(s)"
    if name == "read_file":
        m = result["metadata"]
        return f"{m['word_count']} words from {m['name']}"
    if name == "search_in_file":
        return f"{result['match_count']} match(es) in {result['file']}"
    if name == "write_file":
        return f"wrote {result['bytes_written']} bytes to {result['path']}"
    return "ok"


# --------------------------------------------------------------------------- #
# Agent
# --------------------------------------------------------------------------- #
class FileAssistant:
    """Keeps the conversation and runs the tool-calling loop."""

    def __init__(self, client: cohere.ClientV2, model: str, root: Path, verbose: bool = True,
                 on_event: Callable[[str, dict], None] | None = None):
        self.client = client
        self.model = model
        self.root = root
        self.verbose = verbose
        # Optional callback for UIs: on_event("plan", {"text"}) and
        # on_event("tool", {"name", "arguments", "result", "summary"}).
        self.on_event = on_event
        self.tools = [{"type": "function", "function": schema} for schema in TOOL_SCHEMAS]
        self.messages: list[Any] = [
            {"role": "system", "content": SYSTEM_PROMPT.format(root=root)}
        ]

    def _log(self, text: str) -> None:
        if self.verbose:
            print(text, flush=True)

    def ask(self, query: str) -> str:
        self.messages.append({"role": "user", "content": query})

        for step in range(1, MAX_STEPS + 1):
            response = self.client.chat(
                model=self.model, messages=self.messages, tools=self.tools, temperature=0.2
            )
            message = response.message

            if not message.tool_calls:  # model is done; return its final answer
                answer = "".join(c.text for c in (message.content or []) if c.type == "text")
                self.messages.append({"role": "assistant", "content": answer})
                return answer

            # Keep the assistant's tool-call turn in the history, then answer each call.
            self.messages.append(
                {"role": "assistant", "tool_plan": message.tool_plan, "tool_calls": message.tool_calls}
            )
            if message.tool_plan:
                self._log(_c("2", f"  plan: {message.tool_plan}"))
                if self.on_event:
                    self.on_event("plan", {"text": message.tool_plan})

            for call in message.tool_calls:
                name = call.function.name
                try:
                    arguments = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError as exc:
                    arguments, result = {}, {"success": False, "error": f"invalid JSON arguments: {exc}"}
                else:
                    result = run_tool(name, arguments, self.root)

                args_str = ", ".join(f"{k}={v!r}" for k, v in arguments.items() if k != "content")
                if "content" in arguments:
                    args_str += f", content=<{len(arguments['content'])} chars>"
                summary = describe_result(name, result)
                failed = isinstance(result, dict) and result.get("success") is False
                self._log(_c("36", f"  → {name}({args_str})") + _c("31" if failed else "2", f"  ⟶ {summary}"))
                if self.on_event:
                    self.on_event("tool", {"name": name, "arguments": arguments,
                                           "result": result, "summary": summary})

                payload = json.dumps(result, ensure_ascii=False)
                if len(payload) > MAX_RESULT_CHARS:
                    payload = payload[:MAX_RESULT_CHARS] + "... [truncated]"
                self.messages.append(
                    {"role": "tool", "tool_call_id": call.id,
                     "content": [{"type": "document", "document": {"data": payload}}]}
                )

        return "Stopped: reached the maximum number of tool-calling steps for this request."


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
EXAMPLES = [
    "Read all resumes in the resumes folder",
    "Find resumes mentioning Python experience",
    "Create a summary file for resume_john_doe.pdf",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Chat with an LLM that can read, search and write files.")
    parser.add_argument("query", nargs="*", help="one-off question; omit for interactive mode")
    parser.add_argument("--model", default=os.environ.get("COHERE_MODEL", DEFAULT_MODEL))
    parser.add_argument("--root", default=Path(__file__).parent, type=Path,
                        help="workspace folder the assistant may access (default: this folder)")
    parser.add_argument("--quiet", action="store_true", help="hide the tool-call trace")
    args = parser.parse_args()

    load_dotenv(Path(__file__).parent / ".env")
    api_key = os.environ.get("COHERE_API_KEY") or os.environ.get("CO_API_KEY")
    if not api_key:
        print("Set COHERE_API_KEY (export it or put it in .env). See README.md.", file=sys.stderr)
        return 1

    assistant = FileAssistant(
        cohere.ClientV2(api_key=api_key), args.model, args.root.resolve(), verbose=not args.quiet
    )

    def answer(query: str) -> None:
        try:
            reply = assistant.ask(query)
        except cohere.core.ApiError as exc:
            print(_c("31", f"API error {exc.status_code}: {exc.body}"), file=sys.stderr)
            return
        print(f"\n{_c('1;32', 'Assistant:')} {reply}\n")

    if args.query:
        answer(" ".join(args.query))
        return 0

    print(_c("1", f"LLM File Assistant ({args.model}) — workspace: {assistant.root}"))
    print("Try:\n" + "\n".join(f"  • {e}" for e in EXAMPLES))
    print("Type 'exit' to quit, 'reset' to clear the conversation.\n")
    while True:
        try:
            query = input(_c("1;34", "You: ")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not query:
            continue
        if query.lower() in {"exit", "quit"}:
            return 0
        if query.lower() == "reset":
            assistant.messages = assistant.messages[:1]
            print("Conversation cleared.\n")
            continue
        answer(query)


if __name__ == "__main__":
    sys.exit(main())
