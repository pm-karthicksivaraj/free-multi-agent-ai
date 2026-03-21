# meta_orchestrator/security_scan.py
from __future__ import annotations

import json
import subprocess
from typing import Any, Dict

def run_agentshield(output_dir: str) -> Dict[str, Any]:
    """
    Run ECC AgentShield scan on the generated project directory.
    Returns parsed JSON dict; never raises on scan failure.
    """
    try:
        result = subprocess.run(
            ["npx", "ecc-agentshield", "scan", output_dir, "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return {
                "ok": False,
                "error": f"AgentShield exit {result.returncode}",
                "stderr": result.stderr[:500],
            }
        data = json.loads(result.stdout or "{}")
        data["ok"] = True
        return data
    except Exception as e:
        return {
            "ok": False,
            "error": f"AgentShield crashed: {e}",
        }
