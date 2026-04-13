"""Configuration management for CodeLocal."""
import json
import os
from pathlib import Path

CONFIG_DIR = Path.home() / ".codelocal"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULTS = {
    "model": None,          # None = prompt on startup
    "ollama_host": "http://localhost:11434",
    "max_iterations": 20,   # max tool call loops per turn
    "context_limit": 8000,  # approx token budget for history
    "stream": True,
    "show_tool_calls": True,
    "temperature": 0.0,     # 0 = deterministic, good for coding
}


def load() -> dict:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text())
            return {**DEFAULTS, **data}
        except Exception:
            pass
    return dict(DEFAULTS)


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    # Only persist non-default values
    to_save = {k: v for k, v in cfg.items() if k in DEFAULTS}
    CONFIG_FILE.write_text(json.dumps(to_save, indent=2))


def get_history_file(session_name: str = "default") -> Path:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    return CONFIG_DIR / f"history_{session_name}.json"
