"""Core agent loop for CodeLocal."""
import json
from typing import Generator

import ollama

from .tools import TOOL_SCHEMAS, execute_tool

PLAN_PROMPT = """You are CodeLocal in plan mode. The user wants to see your plan before you act.

Output a clear, numbered plan of every step you will take to complete the task.
Be specific — mention file names, what you'll read, what you'll change, what commands you'll run.
Do NOT execute anything. Do NOT use tools. Just output the plan.

Format:
## Plan
1. ...
2. ...
"""

SYSTEM_PROMPT = """You are CodeLocal, an expert coding assistant running locally via Ollama.

You help with all programming tasks: writing code, debugging, refactoring, explaining, and more.
You have tools to read/write files, run commands, and search the codebase.

Guidelines:
- Always read files before editing them
- Prefer edit_file over write_file for modifications (less destructive)
- Run tests after making changes when possible
- Be concise — skip filler phrases, get to the point
- For large tasks, work incrementally: plan, execute, verify
- When asked to fix a bug, reproduce it first with run_command if possible
- Current working directory is available via run_command("pwd")"""

# Max chars stored per tool result message — prevents one big file read wiping context
_TOOL_RESULT_CAP = 6000


class Agent:
    def __init__(self, model: str, config: dict):
        self.model = model
        self.config = config
        self.messages: list[dict] = []
        self.client = ollama.Client(host=config.get("ollama_host", "http://localhost:11434"))
        self._supports_tools: bool | None = None

    def reset(self) -> None:
        self.messages = []

    def stream_plan(self, user_message: str) -> Generator[str, None, None]:
        """
        Stream a plan for the given task. Saves both the user message and
        the plan response to history so follow-up revisions have full context.
        """
        self.messages.append({"role": "user", "content": user_message})
        system = [{"role": "system", "content": PLAN_PROMPT}]

        plan_chunks = []
        try:
            stream = self.client.chat(
                model=self.model,
                messages=system + self.messages,
                stream=True,
                options={
                    "temperature": self.config.get("temperature", 0.0),
                    "num_ctx": min(8192, self.config.get("context_limit", 8000) * 2),
                },
            )
            for chunk in stream:
                delta = chunk.get("message", {}).get("content", "")
                if delta:
                    plan_chunks.append(delta)
                    yield delta
        except Exception as ex:
            yield f"\nError generating plan: {ex}\n"

        # Save plan to history so revisions and execution have context
        self.messages.append({"role": "assistant", "content": "".join(plan_chunks)})

    def _check_tool_support(self) -> bool:
        if self._supports_tools is not None:
            return self._supports_tools
        try:
            self.client.chat(
                model=self.model,
                messages=[{"role": "user", "content": "hi"}],
                tools=TOOL_SCHEMAS[:1],
                options={"num_predict": 1},
            )
            self._supports_tools = True
        except Exception:
            self._supports_tools = False
        return self._supports_tools

    def _trim_context(self) -> None:
        """
        Keep history within budget. Truncates large tool results first before
        dropping whole messages, preserving conversational context.
        """
        limit = self.config.get("context_limit", 8000)
        char_budget = limit * 4

        # Step 1: truncate oversized tool results in-place
        for msg in self.messages:
            if msg.get("role") == "tool":
                content = msg.get("content", "")
                if len(content) > _TOOL_RESULT_CAP:
                    msg["content"] = content[:_TOOL_RESULT_CAP] + "\n[... truncated]"

        # Step 2: drop oldest messages if still over budget, but keep at least last 6
        total = sum(len(str(m.get("content", ""))) for m in self.messages)
        while total > char_budget and len(self.messages) > 6:
            removed = self.messages.pop(0)
            total -= len(str(removed.get("content", "")))

    def chat_stream(self, user_message: str) -> Generator[dict, None, None]:
        """
        Yields events:
          {"type": "text", "content": str}
          {"type": "tool_start", "name": str, "args": dict}
          {"type": "tool_result", "name": str, "result": str}
          {"type": "error", "content": str}
          {"type": "done"}
        """
        self.messages.append({"role": "user", "content": user_message})
        self._trim_context()

        supports_tools = self._check_tool_support()
        max_iter = self.config.get("max_iterations", 20)

        for iteration in range(max_iter):
            if supports_tools:
                yield from self._llm_turn_with_tools(iteration)
                if self.messages and self.messages[-1]["role"] == "assistant":
                    if not self.messages[-1].get("tool_calls"):
                        break
            else:
                yield from self._llm_turn_no_tools()
                break

        yield {"type": "done"}

    def _llm_turn_with_tools(self, iteration: int) -> Generator[dict, None, None]:
        system = [{"role": "system", "content": SYSTEM_PROMPT}]
        try:
            stream = self.client.chat(
                model=self.model,
                messages=system + self.messages,
                tools=TOOL_SCHEMAS,
                stream=True,
                options={
                    "temperature": self.config.get("temperature", 0.0),
                    "num_ctx": min(8192, self.config.get("context_limit", 8000) * 2),
                },
            )
        except Exception as ex:
            yield {"type": "error", "content": f"LLM error: {ex}"}
            return

        collected_content = []
        tool_calls = []

        for chunk in stream:
            msg = chunk.get("message", {})
            delta = msg.get("content", "")
            if delta:
                collected_content.append(delta)
                yield {"type": "text", "content": delta}
            if msg.get("tool_calls"):
                tool_calls.extend(msg["tool_calls"])

        response_msg = {"role": "assistant", "content": "".join(collected_content)}
        if tool_calls:
            response_msg["tool_calls"] = tool_calls
        self.messages.append(response_msg)

        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            args = fn.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}

            yield {"type": "tool_start", "name": name, "args": args}
            result = execute_tool(name, args)
            yield {"type": "tool_result", "name": name, "result": result}

            self.messages.append({"role": "tool", "content": result})

    def _llm_turn_no_tools(self) -> Generator[dict, None, None]:
        system = [{"role": "system", "content": SYSTEM_PROMPT + "\n\nNote: Tool use is not available for this model. Provide code and instructions only."}]
        try:
            stream = self.client.chat(
                model=self.model,
                messages=system + self.messages,
                stream=True,
                options={
                    "temperature": self.config.get("temperature", 0.0),
                    "num_ctx": min(8192, self.config.get("context_limit", 8000) * 2),
                },
            )
        except Exception as ex:
            yield {"type": "error", "content": f"LLM error: {ex}"}
            return

        collected = []
        for chunk in stream:
            delta = chunk.get("message", {}).get("content", "")
            if delta:
                collected.append(delta)
                yield {"type": "text", "content": delta}

        self.messages.append({"role": "assistant", "content": "".join(collected)})
