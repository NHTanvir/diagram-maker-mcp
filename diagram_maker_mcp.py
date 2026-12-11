"""Diagram MCP server."""

import ast
import inspect
import json
import re
import sys
from pathlib import Path

VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
TYPES = {"string": str, "integer": int}
TOOLS = {}


def tool(description, **arguments):
    """Register a function as a tool; arguments maps names to descriptions."""

    def decorator(func):
        parameters = inspect.signature(func).parameters
        properties = {
            name: {"type": "integer" if param.annotation is int else "string",
                   "description": arguments[name]}
            for name, param in parameters.items()
        }
        required = [name for name, param in parameters.items()
                    if param.default is param.empty]
        TOOLS[func.__name__] = {
            "func": func,
            "info": {
                "name": func.__name__,
                "description": description,
                "inputSchema": {"type": "object", "properties": properties,
                                "required": required},
                "annotations": {"readOnlyHint": True},
            },
        }
        return func

    return decorator


def check_arguments(schema, arguments):
    for name in schema["required"]:
        if name not in arguments:
            raise ValueError(f"Missing argument: {name}")
    for name, value in arguments.items():
        if name not in schema["properties"]:
            raise ValueError(f"Unknown argument: {name}")
        kind = schema["properties"][name]["type"]
        if isinstance(value, bool) or not isinstance(value, TYPES[kind]):
            raise ValueError(f"Argument {name} must be of type {kind}")


def call_tool(params):
    entry = TOOLS[params["name"]]
    arguments = params.get("arguments") or {}
    try:
        check_arguments(entry["info"]["inputSchema"], arguments)
        text, failed = json.dumps(entry["func"](**arguments), indent=2), False
    except Exception as exc:  # a failing tool must not stop the server
        text, failed = f"{type(exc).__name__}: {exc}", True
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}


def handle(message):
    """Return the reply to a message, or None for notifications."""
    if not isinstance(message, dict):
        return error(None, -32600, "Invalid request")
    if "id" not in message:
        return None
    request_id, method = message["id"], message.get("method")
    params = message.get("params")
    params = params if isinstance(params, dict) else {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        result = {
            "protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "diagram-maker-mcp", "version": "0.1.0"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [entry["info"] for entry in TOOLS.values()]}
    elif method == "tools/call":
        if params.get("name") not in TOOLS:
            return error(request_id, -32602, f"Unknown tool: {params.get('name')}")
        result = call_tool(params)
    else:
        return error(request_id, -32601, f"Method not found: {method}")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist"}
TABLE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([^\s(]+)\s*\((.*?)\)[^();]*;",
                   re.I | re.S)
REFERENCE = re.compile(r"\bREFERENCES\s+([^\s(,]+)", re.I)
NOT_COLUMNS = {"PRIMARY", "FOREIGN", "UNIQUE", "CONSTRAINT", "CHECK", "KEY", "INDEX"}


def folder(path):
    base = Path(path).expanduser().resolve()
    if not base.is_dir():
        raise ValueError(f"Not a directory: {path}")
    return base


def clean(name):
    """Make a name safe to use as a Mermaid identifier."""
    return re.sub(r"\W", "_", re.sub(r"[`\"\[\]]", "", name)) or "_"


def split_columns(body):
    """Split on commas that are not inside parentheses."""
    parts, depth = [""], 0
    for char in body:
        depth += (char == "(") - (char == ")")
        if char == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += char
    return [part.split() for part in parts if part.strip()]


@tool("Draw a Mermaid class diagram of the Python classes in a folder.",
      path="Folder with Python files")
def class_diagram(path: str):
    base, lines = folder(path), ["classDiagram"]
    for file in sorted(base.rglob("*.py")):
        if SKIP.intersection(file.relative_to(base).parts) or not file.is_file():
            continue
        try:
            tree = ast.parse(file.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            lines.append(f"    class {node.name}")
            for parent in node.bases:
                name = getattr(parent, "id", getattr(parent, "attr", None))
                if name:
                    lines.append(f"    {name} <|-- {node.name}")
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not item.name.startswith("_"):
                        lines.append(f"    {node.name} : {item.name}()")
    return "\n".join(lines)


@tool("Draw a Mermaid ER diagram from the CREATE TABLE statements in a SQL file.",
      file="Path to the SQL file")
def table_diagram(file: str):
    sql = Path(file).expanduser().read_text(encoding="utf-8", errors="replace")
    sql = re.sub(r"--[^\n]*|/\*[\s\S]*?\*/", "", sql)
    lines, links = ["erDiagram"], []
    for name, body in TABLE.findall(sql):
        lines.append(f"    {clean(name)} {{")
        for words in split_columns(body):
            if words[0].upper() not in NOT_COLUMNS and len(words) > 1:
                lines.append(f"        {clean(words[1].split('(')[0])} {clean(words[0])}")
            for target in REFERENCE.findall(" ".join(words)):
                links.append(f"    {clean(target)} ||--o{{ {clean(name)} : has")
        lines.append("    }")
    return "\n".join(lines + links)


@tool("Draw a Mermaid diagram of a folder structure.",
      path="Folder to draw", depth="How many levels to show")
def folder_diagram(path: str, depth: int = 2):
    base, lines = folder(path), ["graph LR"]

    def visit(current, key, level):
        label = current.name.replace('"', "'")
        lines.append(f'    {key}["{label}"]')
        if level >= depth or not current.is_dir() or current.is_symlink():
            return
        children = [c for c in sorted(current.iterdir())
                    if c.name not in SKIP and not c.name.startswith(".")]
        for number, child in enumerate(children[:50]):
            visit(child, f"{key}_{number}", level + 1)
            lines.append(f"    {key} --> {key}_{number}")

    visit(base, "n", 0)
    return "\n".join(lines)


def serve(stdin, stdout):
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = error(None, -32700, "Parse error")
        else:
            reply = handle(message)
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()


def main():
    serve(sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
