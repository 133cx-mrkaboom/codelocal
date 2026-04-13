"""Tool implementations for CodeLocal agent."""
import os
import subprocess
import glob as glob_module
import re
from pathlib import Path
from typing import Any

# Tool schemas for Ollama function calling
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file. Use for viewing source code, configs, or any text file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to read"},
                    "start_line": {"type": "integer", "description": "Start line (1-indexed, optional)"},
                    "end_line": {"type": "integer", "description": "End line (1-indexed, optional)"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file. Creates the file if it doesn't exist, overwrites if it does.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to write"},
                    "content": {"type": "string", "description": "Content to write"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace a specific string in a file with new content. More precise than full rewrites.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to edit"},
                    "old_string": {"type": "string", "description": "Exact text to find and replace"},
                    "new_string": {"type": "string", "description": "Text to replace it with"},
                },
                "required": ["path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Execute a shell command. Use for running tests, building, installing deps, git operations, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run"},
                    "cwd": {"type": "string", "description": "Working directory (optional, defaults to current)"},
                    "timeout": {"type": "integer", "description": "Timeout in seconds (default 30)"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and directories. Shows file sizes and types.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path (defaults to current dir)"},
                    "pattern": {"type": "string", "description": "Glob pattern like '**/*.py' (optional)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a pattern in files using regex. Returns matching lines with file and line number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Regex pattern to search for"},
                    "path": {"type": "string", "description": "Directory or file to search in (defaults to .)"},
                    "file_pattern": {"type": "string", "description": "Filter files by glob, e.g. '*.py'"},
                    "case_sensitive": {"type": "boolean", "description": "Case sensitive search (default true)"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_files",
            "description": "Find files by name pattern or glob. Use to locate files in the project.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Glob pattern, e.g. '**/*.ts' or '**/config*'"},
                    "path": {"type": "string", "description": "Root directory to search in (defaults to .)"},
                },
                "required": ["pattern"],
            },
        },
    },
]


def read_file(path: str, start_line: int = None, end_line: int = None) -> str:
    try:
        p = Path(path).expanduser()
        if not p.exists():
            return f"Error: File not found: {path}"
        if not p.is_file():
            return f"Error: Not a file: {path}"
        if p.stat().st_size > 1_000_000:
            return f"Error: File too large ({p.stat().st_size} bytes). Use start_line/end_line to read sections."

        lines = p.read_text(errors="replace").splitlines()
        total = len(lines)

        if start_line or end_line:
            s = max(1, start_line or 1) - 1
            e = min(total, end_line or total)
            lines = lines[s:e]
            header = f"[Lines {s+1}-{e} of {total}]\n"
        else:
            header = f"[{total} lines]\n"

        numbered = "\n".join(f"{i+1+(start_line-1 if start_line else 0):4d}  {l}" for i, l in enumerate(lines))
        return header + numbered
    except Exception as ex:
        return f"Error reading file: {ex}"


def write_file(path: str, content: str) -> str:
    try:
        p = Path(path).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        existed = p.exists()
        p.write_text(content)
        return f"{'Overwrote' if existed else 'Created'} {path} ({len(content)} bytes, {content.count(chr(10))+1} lines)"
    except Exception as ex:
        return f"Error writing file: {ex}"


def edit_file(path: str, old_string: str, new_string: str) -> str:
    try:
        p = Path(path).expanduser()
        if not p.exists():
            return f"Error: File not found: {path}"
        content = p.read_text(errors="replace")
        count = content.count(old_string)
        if count == 0:
            return f"Error: Text not found in {path}. Ensure it matches exactly (including whitespace)."
        if count > 1:
            return f"Error: Found {count} occurrences of the text. Provide more context to make it unique."
        p.write_text(content.replace(old_string, new_string, 1))
        return f"Edited {path} successfully."
    except Exception as ex:
        return f"Error editing file: {ex}"


def run_command(command: str, cwd: str = None, timeout: int = 30) -> str:
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            cwd=cwd or os.getcwd(),
            timeout=timeout,
        )
        out = result.stdout.strip()
        err = result.stderr.strip()
        parts = []
        if out:
            parts.append(out)
        if err:
            parts.append(f"[stderr]\n{err}")
        if not parts:
            parts.append(f"[exit code {result.returncode}]")
        elif result.returncode != 0:
            parts.append(f"[exit code {result.returncode}]")
        return "\n".join(parts)
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout}s"
    except Exception as ex:
        return f"Error running command: {ex}"


def list_files(path: str = ".", pattern: str = None) -> str:
    try:
        p = Path(path).expanduser()
        if not p.exists():
            return f"Error: Path not found: {path}"

        if pattern:
            matches = sorted(p.glob(pattern))
            if not matches:
                return f"No files matching '{pattern}' in {path}"
            lines = []
            for m in matches[:200]:
                rel = m.relative_to(p)
                size = m.stat().st_size if m.is_file() else 0
                tag = "/" if m.is_dir() else f" ({size:,}b)"
                lines.append(f"{rel}{tag}")
            result = "\n".join(lines)
            if len(matches) > 200:
                result += f"\n... and {len(matches)-200} more"
            return result

        entries = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name))
        lines = []
        for e in entries[:100]:
            if e.is_dir():
                lines.append(f"{e.name}/")
            else:
                lines.append(f"{e.name}  ({e.stat().st_size:,}b)")
        return "\n".join(lines) if lines else "(empty directory)"
    except Exception as ex:
        return f"Error listing files: {ex}"


def search_files(pattern: str, path: str = ".", file_pattern: str = None, case_sensitive: bool = True) -> str:
    try:
        flags = 0 if case_sensitive else re.IGNORECASE
        regex = re.compile(pattern, flags)
        root = Path(path).expanduser()

        if root.is_file():
            files = [root]
        else:
            glob_pat = file_pattern or "*"
            files = [f for f in root.rglob(glob_pat) if f.is_file() and not any(
                part.startswith(".") or part in ("node_modules", "__pycache__", ".git", "dist", "build")
                for part in f.parts
            )]

        results = []
        total_matches = 0
        for f in files:
            try:
                if f.stat().st_size > 500_000:
                    continue
                for i, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                    if regex.search(line):
                        rel = f.relative_to(root) if root.is_dir() else f
                        results.append(f"{rel}:{i}: {line.strip()}")
                        total_matches += 1
                        if total_matches >= 100:
                            break
            except Exception:
                continue
            if total_matches >= 100:
                break

        if not results:
            return f"No matches for '{pattern}'"
        out = "\n".join(results)
        if total_matches >= 100:
            out += "\n[... truncated at 100 matches]"
        return out
    except re.error as ex:
        return f"Invalid regex: {ex}"
    except Exception as ex:
        return f"Error searching: {ex}"


def find_files(pattern: str, path: str = ".") -> str:
    try:
        root = Path(path).expanduser()
        matches = [
            f for f in root.glob(pattern)
            if not any(
                part.startswith(".") or part in ("node_modules", "__pycache__", "dist", "build")
                for part in f.relative_to(root).parts
            )
        ]
        matches.sort()
        if not matches:
            return f"No files matching '{pattern}' in {path}"
        lines = []
        for m in matches[:200]:
            rel = m.relative_to(root)
            tag = "/" if m.is_dir() else f"  ({m.stat().st_size:,}b)"
            lines.append(f"{rel}{tag}")
        result = "\n".join(lines)
        if len(matches) > 200:
            result += f"\n... and {len(matches)-200} more"
        return result
    except Exception as ex:
        return f"Error finding files: {ex}"


TOOL_HANDLERS: dict[str, Any] = {
    "read_file": read_file,
    "write_file": write_file,
    "edit_file": edit_file,
    "run_command": run_command,
    "list_files": list_files,
    "search_files": search_files,
    "find_files": find_files,
}


def execute_tool(name: str, args: dict) -> str:
    handler = TOOL_HANDLERS.get(name)
    if not handler:
        return f"Unknown tool: {name}"
    try:
        return handler(**args)
    except TypeError as ex:
        return f"Tool argument error: {ex}"
