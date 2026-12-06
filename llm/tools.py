import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: dict
    handler: Callable[..., str]

    def to_openai_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def schemas(self) -> list[dict]:
        return [t.to_openai_schema() for t in self._tools.values()]

    def execute(self, name: str, arguments: str | dict) -> str:
        if name not in self._tools:
            return json.dumps({"error": f"Unknown tool: {name}"})
        args = json.loads(arguments) if isinstance(arguments, str) else (arguments or {})
        try:
            return str(self._tools[name].handler(**args))
        except Exception as exc:
            return json.dumps({"error": str(exc)})


def build_default_tool_registry(repo_root: str, command_runner=None) -> ToolRegistry:
    root = Path(repo_root).resolve()
    reg = ToolRegistry()

    def _safe_path(rel_path: str) -> Path:
        p = (root / rel_path).resolve()
        if root not in p.parents and p != root:
            raise ValueError(f"Path escapes repository root: {rel_path}")
        return p

    def read_file(path: str, start_line: int = 1, end_line: int = 200) -> str:
        lines = _safe_path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(
            f"{i+start_line}: {l}" for i, l in enumerate(lines[start_line - 1:end_line])
        )

    def list_files(subdir: str = ".") -> str:
        base = _safe_path(subdir)
        items = [str(p.relative_to(root)) for p in sorted(base.rglob("*")) if p.is_file()]
        return "\n".join(items)[:8000]

    def write_file(path: str, content: str) -> str:
        target = _safe_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} chars to {path}"

    def run_command(command: str) -> str:
        if command_runner is None:
            return "No sandbox runner attached."
        res = command_runner(command)
        return f"exit={res.returncode}\n{res.stdout}\n{res.stderr}"

    reg.register(ToolDefinition("read_file", "Read lines of a repo file", {
        "type": "object",
        "properties": {"path": {"type": "string"}, "start_line": {"type": "integer"},
                       "end_line": {"type": "integer"}},
        "required": ["path"],
    }, read_file))
    reg.register(ToolDefinition("list_files", "List files inside the repo", {
        "type": "object", "properties": {"subdir": {"type": "string"}},
    }, list_files))
    reg.register(ToolDefinition("write_file", "Write updated file content", {
        "type": "object",
        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
        "required": ["path", "content"],
    }, write_file))
    reg.register(ToolDefinition("run_command", "Execute command in sandbox", {
        "type": "object", "properties": {"command": {"type": "string"}},
        "required": ["command"],
    }, run_command))
    return reg