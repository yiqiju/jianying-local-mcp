"""Create a managed jianying-local-mcp project from a plan.json (dry run by default).

Run with the repo venv so it uses the same code as the MCP server:
    .venv/bin/python .claude/skills/capcut-draft/scripts/create_project.py <plan.json> [--write]

Equivalent to the create_draft MCP tool, but takes the plan from a file so large
plans don't have to be pasted into a tool call. Projects land in
$JIANYING_MCP_WORKSPACE (default <repo>/projects). Media is copied into the project.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # repo root
from jianying_local_mcp.core import ProjectStore  # noqa: E402

if len(sys.argv) < 2:
    sys.exit(__doc__)
plan = json.loads(Path(sys.argv[1]).expanduser().read_text())
write = "--write" in sys.argv

v1 = sorted((c for c in plan["clips"] if c.get("track") == "V1"), key=lambda c: c["start"])
gaps = [(a["id"], b["id"]) for a, b in zip(v1, v1[1:])
        if abs(b["start"] - a["start"] - a["duration"]) > 1e-6]
if gaps:
    print("warning: V1 has gaps or overlaps (black or clashes in CapCut):", gaps)

result = ProjectStore().create(plan, dry_run=not write)
print(json.dumps({k: v for k, v in result.items() if k != "plan"}, indent=1, ensure_ascii=False))
