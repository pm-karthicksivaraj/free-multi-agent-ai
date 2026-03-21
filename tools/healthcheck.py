from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]  # repo root

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

NODES_DIR = ROOT / "engines" / "strategy_engine" / "nodes"

ORCHESTRATION_NODES = {
    "router_node", "intake_node", "task_scheduler_node",
    "post_coder_hook_node", "human_review_node", "autogen_node",
    "automation_node", "debug_node", "coder_node",
    "self_eval_node", "validation_node",
}

def _iter_node_files() -> List[Path]:
    if not NODES_DIR.is_dir():
        return []
    return sorted(
        p for p in NODES_DIR.glob("*_node.py")
        if p.name != "__init__.py"
    )


def _file_uses_persona_manager(path: Path) -> bool:
    try:
        src = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return False
    return "select_department_persona" in src


def main() -> None:
    print("=== Department Persona / ClawVault Healthcheck ===\n")

    # 1) Department persona integration (file-level)
    node_files = _iter_node_files()
    print(f"Found {len(node_files)} node files under engines/strategy_engine/nodes:\n")

    dept_nodes: Dict[str, bool] = {}
    for path in node_files:
        name = path.stem  # e.g. marketing_node
        uses_persona = _file_uses_persona_manager(path)
        dept_nodes[name] = uses_persona
        if name in ORCHESTRATION_NODES:
            status = "SKIP (orchestration)"
        elif uses_persona:
            status = "OK"
        else:
            status = "MISSING"
        print(f"  - {name:25} {status}")

    missing = [
        n for n, ok in dept_nodes.items()
        if not ok and n not in ORCHESTRATION_NODES
    ]
    print("\nDept persona summary:")
    if missing:
        print("  Nodes WITHOUT select_department_persona:")
        for n in missing:
            print(f"    • {n}")
    else:
        print("  All nodes use select_department_persona ✅")

    # 2) ClawVault presence
    print("\nClawVault status:")
    try:
        from memory.clawvault import VAULT_FOLDERS  # type: ignore
        print(f"  memory.clawvault import: OK, folders={VAULT_FOLDERS}")
    except Exception as e:
        print(f"  memory.clawvault import: FAILED ({e})")

    vault_path = ROOT / "vault"
    if vault_path.exists():
        print(f"  vault/ directory exists at: {vault_path}")
        decisions = list((vault_path / "decisions").glob("*.md"))
        lessons   = list((vault_path / "lessons").glob("*.md"))
        print(f"  decisions/: {len(decisions)} file(s)")
        print(f"  lessons/  : {len(lessons)} file(s)")
    else:
        print("  vault/ directory missing")

    print("\nRun a build, then re-run this healthcheck to see counts increase.")


if __name__ == "__main__":
    main()
