"""Check repository navigation, standalone Skill links, and behavioral regressions."""

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/project-memory"
TOOL = SKILL / "scripts/memory.py"


def run(script, *args):
    print(f"[{script.name}]", *args, flush=True)
    result = subprocess.run([sys.executable, "-I", "-B", str(script), *args], cwd=ROOT)
    if result.returncode:
        sys.exit(result.returncode)


if __name__ == "__main__":
    # These entries belong to this repository. Generated projects select their own.
    run(
        TOOL,
        "audit",
        ".",
        "--index",
        "docs/README.md",
        "--entry",
        "AGENTS.md",
        "--entry",
        "README.md",
        "--strict",
    )
    run(TOOL, "audit", str(SKILL), "--index", "references/tools.md", "--strict")
    run(
        TOOL,
        "audit",
        "skills/work-memory",
        "--index",
        "references/examples.md",
        "--entry",
        "SKILL.md",
        "--strict",
    )
    run(ROOT / "tests/test_project_memory.py", "-v")
    print("文档检查通过")
