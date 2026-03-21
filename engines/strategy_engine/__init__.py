# ============================================================
# engines/strategy_engine/nodes/__init__.py
#
# Node exports for the IT Company Multi-Agent System.
# ============================================================

from engines.strategy_engine.nodes.coder_node import (
    coder_node,
    frontend_node,
    backend_node,
    mobile_node,
    data_node,
    ml_node,
)

from engines.strategy_engine.nodes.design_node import (
    design_node,
    ux_design_node,
    ui_design_node,
)

from engines.strategy_engine.nodes.qa_node import (
    qa_node,
)

from engines.strategy_engine.nodes.automation_node import (
    automation_node,
    performance_node,
)

from engines.strategy_engine.nodes.devops_node import (
    devops_node,
)

from engines.strategy_engine.nodes.sre_node import (
    sre_node,
    support_node,
)

__all__ = [
    # Coder variants
    "coder_node",
    "frontend_node",
    "backend_node",
    "mobile_node",
    "data_node",
    "ml_node",
    # Design
    "design_node",
    "ux_design_node",
    "ui_design_node",
    # QA
    "qa_node",
    # Automation
    "automation_node",
    "performance_node",
    # DevOps
    "devops_node",
    # SRE
    "sre_node",
    "support_node",
]
