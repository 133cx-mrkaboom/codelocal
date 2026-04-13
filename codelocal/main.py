"""Main entry point for CodeLocal CLI."""
import json
import sys
from pathlib import Path

# Allow running as `python3 main.py` directly
if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    __package__ = "codelocal"

import click
import ollama as ollama_lib
from rich.console import Console
from rich.markdown import Markdown
from rich.prompt import Prompt

from . import config as cfg_module
from .agent import Agent
from . import ui

console = Console()


def get_models(host: str) -> list[str]:
    try:
        client = ollama_lib.Client(host=host)
        return sorted(m["model"] for m in client.list().get("models", []))
    except Exception:
        return []


def stream_response(agent: Agent, user_input: str, show_tools: bool) -> None:
    """Stream the agent response with live typing output."""
    console.print()
    console.print("[bold green]CodeLocal[/]")

    text_chunks = []
    mid_line = False

    try:
        for event in agent.chat_stream(user_input):
            etype = event["type"]

            if etype == "text":
                chunk = event["content"]
                text_chunks.append(chunk)
                sys.stdout.write(chunk)
                sys.stdout.flush()
                mid_line = not chunk.endswith("\n")

            elif etype == "tool_start":
                if mid_line:
                    sys.stdout.write("\n")
                    sys.stdout.flush()
                    mid_line = False
                if show_tools:
                    ui.print_tool_call(event["name"], event["args"])

            elif etype == "tool_result":
                if show_tools:
                    ui.print_tool_result(event["name"], event["result"])

            elif etype == "error":
                if mid_line:
                    sys.stdout.write("\n")
                    sys.stdout.flush()
                    mid_line = False
                ui.print_error(event["content"])

            elif etype == "done":
                if mid_line:
                    sys.stdout.write("\n")
                    sys.stdout.flush()
                console.print("[dim]─── done ───[/]")

    except KeyboardInterrupt:
        sys.stdout.write("\n")
        sys.stdout.flush()
        console.print("[dim](interrupted)[/]")


def run_plan(agent: Agent, user_input: str) -> bool:
    """
    Generate a plan, save it to agent history, then let the user
    approve, cancel, or revise in a loop. Returns True if approved.
    """
    while True:
        console.print()
        console.print("[bold yellow]Plan Mode[/] [dim]— generating plan...[/]\n")

        mid_line = False
        try:
            for chunk in agent.stream_plan(user_input):
                sys.stdout.write(chunk)
                sys.stdout.flush()
                mid_line = not chunk.endswith("\n")
        except KeyboardInterrupt:
            sys.stdout.write("\n")
            sys.stdout.flush()
            return False

        if mid_line:
            sys.stdout.write("\n")
            sys.stdout.flush()

        console.print()
        try:
            answer = Prompt.ask(
                "[bold yellow]Proceed?[/] [dim]\\[y/n/revise][/]",
                default="y",
            ).strip().lower()
        except (KeyboardInterrupt, EOFError):
            return False

        if answer in ("y", "yes", ""):
            return True
        elif answer in ("n", "no"):
            # Roll back the plan messages so history stays clean
            agent.messages = agent.messages[:-2]
            return False
        else:
            # Treat anything else as revision feedback
            feedback = answer if answer not in ("r", "revise") else Prompt.ask("[dim]What should change?[/]")
            user_input = f"Revise the plan based on this feedback: {feedback}"
            # Remove the last plan exchange before regenerating
            agent.messages = agent.messages[:-2]


def run_session(agent: Agent, cfg: dict) -> None:
    """Main interactive REPL loop."""
    show_tools = cfg.get("show_tool_calls", True)
    plan_mode = cfg.get("plan_mode", False)

    while True:
        # Show plan mode indicator in prompt
        prompt_label = "[bold cyan]You[/] [yellow](plan)[/]" if plan_mode else "[bold cyan]You[/]"
        try:
            user_input = Prompt.ask(f"\n{prompt_label}")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Use /quit to exit[/]")
            continue

        if not user_input.strip():
            continue

        # Handle slash commands
        if user_input.startswith("/"):
            parts = user_input.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""

            if cmd in ("/quit", "/exit", "/q"):
                console.print("[dim]Goodbye![/]")
                sys.exit(0)

            elif cmd == "/help":
                ui.print_help()

            elif cmd == "/clear":
                agent.reset()
                ui.print_success("Conversation cleared.")

            elif cmd == "/info":
                ui.print_config(cfg, agent.model)

            elif cmd == "/models":
                models = get_models(cfg.get("ollama_host", "http://localhost:11434"))
                if models:
                    console.print("[bold]Available models:[/]")
                    for m in models:
                        marker = " [green]●[/]" if m == agent.model else ""
                        console.print(f"  {m}{marker}")
                else:
                    ui.print_error("Could not fetch models. Is Ollama running?")

            elif cmd == "/model":
                models = get_models(cfg.get("ollama_host", "http://localhost:11434"))
                if arg and arg in models:
                    agent.model = arg
                    agent._supports_tools = None
                    cfg["model"] = arg
                    cfg_module.save(cfg)
                    ui.print_success(f"Switched to {arg}")
                elif arg:
                    ui.print_error(f"Model '{arg}' not found. Use /models to list available.")
                else:
                    new_model = ui.select_model(models, current=agent.model)
                    if new_model:
                        agent.model = new_model
                        agent._supports_tools = None
                        cfg["model"] = new_model
                        cfg_module.save(cfg)
                        ui.print_success(f"Switched to {new_model}")

            elif cmd == "/plan":
                plan_mode = not plan_mode
                cfg["plan_mode"] = plan_mode
                cfg_module.save(cfg)
                state = "ON" if plan_mode else "OFF"
                color = "yellow" if plan_mode else "dim"
                console.print(f"[{color}]Plan mode {state}[/]")

            elif cmd == "/temp":
                try:
                    t = float(arg)
                    if 0.0 <= t <= 1.0:
                        cfg["temperature"] = t
                        cfg_module.save(cfg)
                        ui.print_success(f"Temperature set to {t}")
                    else:
                        ui.print_error("Temperature must be between 0.0 and 1.0")
                except ValueError:
                    ui.print_error("Usage: /temp 0.0 (0=precise, 1=creative)")

            elif cmd == "/tools":
                cfg["show_tool_calls"] = not cfg.get("show_tool_calls", True)
                show_tools = cfg["show_tool_calls"]
                cfg_module.save(cfg)
                state = "shown" if show_tools else "hidden"
                ui.print_success(f"Tool calls {state}")

            elif cmd == "/save":
                if not arg:
                    ui.print_error("Usage: /save <filename>")
                else:
                    try:
                        Path(arg).write_text(json.dumps(agent.messages, indent=2))
                        ui.print_success(f"Saved to {arg}")
                    except Exception as ex:
                        ui.print_error(str(ex))

            elif cmd == "/load":
                if not arg:
                    ui.print_error("Usage: /load <filename>")
                else:
                    try:
                        agent.messages = json.loads(Path(arg).read_text())
                        ui.print_success(f"Loaded {len(agent.messages)} messages from {arg}")
                    except Exception as ex:
                        ui.print_error(str(ex))

            else:
                ui.print_error(f"Unknown command: {cmd}. Type /help for commands.")

            continue

        # Plan mode — generate plan, let user approve/revise, then execute
        if plan_mode:
            if not run_plan(agent, user_input):
                console.print("[dim]Cancelled.[/]")
                continue
            # Plan is now in agent.messages — just tell it to execute
            stream_response(agent, "Execute the plan above step by step.", show_tools)
        else:
            stream_response(agent, user_input, show_tools)


@click.command()
@click.option("--model", "-m", default=None, help="Model to use (e.g. llama3.2, qwen2.5-coder)")
@click.option("--host", default=None, help="Ollama host (default: http://localhost:11434)")
@click.option("--no-tools", is_flag=True, help="Disable tool/function calling")
@click.option("--temp", "-t", default=None, type=float, help="Temperature 0.0-1.0 (default 0.0)")
@click.option("--plan", is_flag=True, help="Start with plan mode enabled")
@click.version_option("0.1.0", prog_name="codelocal")
def main(model, host, no_tools, temp, plan):
    """CodeLocal — local AI coding agent powered by Ollama."""
    cfg = cfg_module.load()
    if host:
        cfg["ollama_host"] = host
    if temp is not None:
        cfg["temperature"] = temp
    if plan:
        cfg["plan_mode"] = True

    ollama_host = cfg.get("ollama_host", "http://localhost:11434")

    models = get_models(ollama_host)
    if not models:
        ui.print_error(
            f"Cannot connect to Ollama at {ollama_host}\n"
            "  Start it with: [bold]ollama serve[/]\n"
            "  Then pull a model: [bold]ollama pull qwen2.5-coder[/]"
        )
        sys.exit(1)

    if model:
        if model not in models:
            matches = [m for m in models if m.startswith(model)]
            if len(matches) == 1:
                model = matches[0]
            else:
                ui.print_error(f"Model '{model}' not found. Available: {', '.join(models)}")
                sys.exit(1)
    elif cfg.get("model") and cfg["model"] in models:
        model = cfg["model"]
    else:
        console.print("[bold cyan]CodeLocal[/] — Select a model to get started\n")
        model = ui.select_model(models)
        if not model:
            sys.exit(0)

    cfg["model"] = model
    cfg_module.save(cfg)

    agent = Agent(model=model, config=cfg)
    if no_tools:
        agent._supports_tools = False

    ui.print_welcome(model)

    run_session(agent, cfg)


if __name__ == "__main__":
    main()
