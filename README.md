# CodeLocal

A local AI coding agent powered by Ollama — like Gemini CLI but runs entirely on your machine.

## Features

- **Any Ollama model** — pick from whatever you have installed, switch mid-session
- **Agentic tool use** — reads/writes files, runs commands, searches code
- **Streaming responses** — see output as it generates
- **Auto tool detection** — uses native function calling when supported, plain text fallback otherwise
- **Context management** — trims history automatically to stay within model limits
- **Persistent config** — remembers your model choice, temperature, etc.

## Install

> **Prerequisites:** [Ollama](https://ollama.com) must be installed and running with at least one model pulled. Python 3.10+ is required.

### Linux

```bash
pip install pipx && pipx ensurepath && pipx install git+https://github.com/KADEN-JS/codelocal.git
```

Restart your terminal, then run `cl`.

### macOS

```bash
brew install pipx && pipx ensurepath && pipx install git+https://github.com/KADEN-JS/codelocal.git
```

Restart your terminal, then run `cl`.

### Windows (PowerShell)

```powershell
pip install pipx; pipx ensurepath; pipx install git+https://github.com/KADEN-JS/codelocal.git
```

Restart your terminal, then run `cl`.

## Usage

```bash
codelocal          # start (prompts for model on first run)
codelocal -m qwen2.5-coder  # use a specific model
cl                 # short alias
```

## Commands

| Command | Description |
|---------|-------------|
| `/model` | Switch model interactively |
| `/models` | List available models |
| `/temp 0.2` | Set temperature (0=precise, 1=creative) |
| `/tools` | Toggle showing tool call details |
| `/clear` | Clear conversation history |
| `/save <file>` | Save conversation to JSON |
| `/load <file>` | Load conversation from JSON |
| `/info` | Show current config |
| `/quit` | Exit |

## Tools the agent can use

- `read_file` — view file contents with line numbers
- `write_file` — create or overwrite files
- `edit_file` — precise string replacement (preferred for edits)
- `run_command` — execute shell commands (tests, builds, git, etc.)
- `list_files` — list directory contents or glob patterns
- `search_files` — regex search across files
- `find_files` — find files by glob pattern

## Recommended models

| Model | Best for |
|-------|----------|
| `qwen2.5-coder:7b` | Fast coding, tool use |
| `qwen2.5-coder:32b` | Best local coding |
| `deepseek-coder-v2` | Strong coding + reasoning |
| `llama3.2:3b` | Very fast, light |
| `gemma4:26b` | General + coding |

## Config

Stored at `~/.codelocal/config.json`. Set defaults:

```json
{
  "model": "qwen2.5-coder:7b",
  "ollama_host": "http://localhost:11434",
  "temperature": 0.0,
  "context_limit": 8000,
  "show_tool_calls": true
}
```
