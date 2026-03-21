# meta_orchestrator/task_model.py
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

TaskStatus = Literal[
    "backlog", "blocked", "ready", "in_progress",
    "review", "done", "failed", "cancelled"
]
TaskCategory = Literal[
    "feature", "bugfix", "refactor", "research",
    "documentation", "testing", "deployment", "marketing", "strategy"
]

@dataclass
class Task:
    """Atomic unit of work in the AI Company OS."""
    id: str = field(default_factory=lambda: f"TASK-{uuid.uuid4().hex[:6].upper()}")
    parent_project_id: str = ""          # FK to Project.id
    title: str = ""
    description: str = ""
    department: str = ""                 # "engineering", "marketing", "qa", "design"
    role_required: str = ""              # "senior_flutter_dev", "marketing_strategist"
    category: TaskCategory = "feature"
    tags: List[str] = field(default_factory=list)
    required_capabilities: List[str] = field(default_factory=list)
    # Scheduling
    status: TaskStatus = "backlog"
    priority: int = 3                    # 1 = highest, 5 = lowest
    sprint: int = 1
    estimate_hours: float = 2.0
    depends_on: List[str] = field(default_factory=list)  # Task ids
    deadline_ts: Optional[float] = None
    # Execution
    assigned_agent_id: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    timeout_seconds: int = 180
    # Failure handling
    retry_count: int = 0
    max_retries: int = 3
    last_error: Optional[str] = None
    # Outputs
    artifact_paths: List[str] = field(default_factory=list)
    # metadata["acceptance_criteria"] → planner passes to coder/QA
    metadata: Dict[str, Any] = field(default_factory=dict)
    # Audit
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    created_by_agent_id: Optional[str] = None
    last_updated_by: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()
                if not k.startswith("_")}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        known = {k: v for k, v in data.items()
                 if k in cls.__dataclass_fields__}
        return cls(**known)


@dataclass
class Project:
    """Top-level container for a client request or opportunity."""
    id: str = field(default_factory=lambda: f"PROJ-{uuid.uuid4().hex[:6].upper()}")
    name: str = ""
    client_name: str = ""
    description: str = ""
    origin: Literal["client", "opportunity", "internal"] = "client"
    status: Literal["intake","planning","active","review","done","cancelled"] = "intake"
    created_at: float = field(default_factory=time.time)
    deadline_ts: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in self.__dict__.items()
                if not k.startswith("_")}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {k: v for k, v in data.items()
                 if k in cls.__dataclass_fields__}
        return cls(**known)


@dataclass
class AgentMeta:
    """Metadata for an agent instance / role."""
    name: str = ""                       # "senior_flutter_dev"
    department: str = ""
    role: str = ""
    model_name: str = ""                 # "qwen2.5-coder:7b"
    backend: str = ""                    # "lmstudio" | "ollama" | "openai"
    capabilities: List[str] = field(default_factory=list)
    is_available: bool = True
    tasks_in_progress: List[str] = field(default_factory=list)
    success_rate: float = 1.0
    total_tasks: int = 0
    failed_tasks: int = 0
