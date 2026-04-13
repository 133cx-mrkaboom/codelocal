"""Terminal UI components using Rich."""
import json
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from rich.text import Text
from rich import box

console = Console()


def print_welcome(model: str, version: str = "0.1.0") -> None:
    console.print(Panel(
        f"[bold cyan]CodeLocal[/] [dim]v{version}[/]\n"
        f"[dim]Model:[/] [green]{model}[/]  [dim]|[/]  "
        f"[dim]Type[/] [yellow]/help[/] [dim]for commands,[/] [yellow]/quit[/] [dim]to exit[/]",
        border_style="cyan",
        expand=False,
    ))


def print_help() -> None:
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("Command", style="yellow")
    table.add_column("Description", style="dim")

    commands = [
        ("/help", "Show this help"),
        ("/model", "Switch model"),
        ("/models", "List available Ollama models"),
        ("/clear", "Clear conversation history"),
        ("/info", "Show current config"),
        ("/temp <0-1>", "Set temperature (0=precise, 1=creative)"),
        ("/plan", "Toggle plan mode (preview steps before executing)"),
        ("/tools", "Toggle showing tool calls"),
        ("/save <file>", "Save conversation to file"),
        ("/load <file>", "Load conversation from file"),
        ("/quit", "Exit CodeLocal"),
    ]
    for cmd, desc in commands:
        table.add_row(cmd, desc)

    console.print(Panel(table, title="[bold]Commands[/]", border_style="dim", expand=False))


def print_error(msg: str) -> None:
    console.print(f"[bold red]Error:[/] {msg}")


def print_info(msg: str) -> None:
    console.print(f"[dim]{msg}[/]")


def print_success(msg: str) -> None:
    console.print(f"[bold green]✓[/] {msg}")


def print_tool_call(name: str, args: dict) -> None:
    args_str = ", ".join(f"{k}={repr(v)[:60]}" for k, v in args.items())
    console.print(f"  [dim cyan]⚙ {name}[/][dim]({args_str})[/]")


def print_tool_result(name: str, result: str, show_full: bool = False) -> None:
    lines = result.splitlines()
    preview_lines = 3
    if len(lines) <= preview_lines or show_full:
        console.print(f"  [dim]→ {result.strip()}[/]")
    else:
        preview = "\n    ".join(lines[:preview_lines])
        console.print(f"  [dim]→ {preview}\n    [italic]... ({len(lines)} lines)[/][/]")


def stream_markdown(text_parts: list[str]) -> None:
    """Render accumulated text as markdown."""
    full = "".join(text_parts)
    console.print(Markdown(full))


def select_model(models: list[str], current: str = None) -> str | None:
    """Interactive model selection."""
    if not models:
        print_error("No models found. Run: ollama pull <model>")
        return None

    console.print("\n[bold]Available models:[/]")
    for i, m in enumerate(models, 1):
        marker = " [green]●[/]" if m == current else ""
        console.print(f"  [yellow]{i}[/]. {m}{marker}")
    console.print()

    while True:
        choice = Prompt.ask("Select model (number or name, Enter to cancel)", default="")
        if not choice:
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(models):
                return models[idx]
            print_error(f"Invalid number. Choose 1-{len(models)}")
        elif choice in models:
            return choice
        else:
            # Fuzzy match
            matches = [m for m in models if choice.lower() in m.lower()]
            if len(matches) == 1:
                return matches[0]
            elif len(matches) > 1:
                print_error(f"Ambiguous: {', '.join(matches)}")
            else:
                print_error(f"Model '{choice}' not found")


def print_config(cfg: dict, model: str) -> None:
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("Key", style="cyan")
    table.add_column("Value", style="white")

    table.add_row("model", model)
    table.add_row("ollama_host", cfg.get("ollama_host", ""))
    table.add_row("temperature", str(cfg.get("temperature", 0.0)))
    table.add_row("context_limit", f"{cfg.get('context_limit', 8000)} tokens")
    table.add_row("max_iterations", str(cfg.get("max_iterations", 20)))
    table.add_row("show_tool_calls", str(cfg.get("show_tool_calls", True)))

    console.print(Panel(table, title="[bold]Config[/]", border_style="dim", expand=False))
