# meta_orchestrator/agent_registry.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from meta_orchestrator.task_model import AgentMeta, Task


@dataclass
class AgentRegistry:
    """In-memory registry of available agents and their capabilities."""
    agents: Dict[str, AgentMeta] = field(default_factory=dict)

    def register(self, agent: AgentMeta) -> None:
        self.agents[agent.name] = agent

    def get(self, name: str) -> Optional[AgentMeta]:
        return self.agents.get(name)

    def all(self) -> List[AgentMeta]:
        return list(self.agents.values())

    def find_candidates(self, task: Task) -> List[AgentMeta]:
        """
        Return agents that match department + role_required and,
        if specified, required_capabilities.
        """
        required_caps = set(task.required_capabilities or [])
        dept = (task.department or "").lower()
        role = (task.role_required or "").lower()

        candidates: List[AgentMeta] = []
        for agent in self.agents.values():
            if dept and agent.department.lower() != dept:
                continue
            if role and agent.role.lower() != role:
                continue
            if required_caps:
                if not required_caps.issubset(
                    set(c.lower() for c in agent.capabilities)
                ):
                    continue
            candidates.append(agent)

        # Simple heuristic: fewer tasks_in_progress first
        candidates.sort(key=lambda a: len(a.tasks_in_progress))
        return candidates

    def assign_task(self, agent_name: str, task_id: str) -> None:
        agent = self.agents.get(agent_name)
        if not agent:
            return
        if task_id not in agent.tasks_in_progress:
            agent.tasks_in_progress.append(task_id)
        agent.total_tasks += 1

    def complete_task(self, agent_name: str, task_id: str, success: bool) -> None:
        agent = self.agents.get(agent_name)
        if not agent:
            return
        if task_id in agent.tasks_in_progress:
            agent.tasks_in_progress.remove(task_id)
        if not success:
            agent.failed_tasks += 1
        if agent.total_tasks > 0:
            agent.success_rate = 1.0 - (agent.failed_tasks / agent.total_tasks)


# ─────────────────────────────────────────────────────────────
# Default registry & bootstrap helpers
# ─────────────────────────────────────────────────────────────

_default_registry: AgentRegistry = AgentRegistry()


def get_registry() -> AgentRegistry:
    return _default_registry


def bootstrap_default_agents() -> None:
    """
    Optional: call this once at startup to register baseline agents.
    You can later load this from a config file instead.
    """
    from meta_orchestrator.task_model import AgentMeta

    agents = [
        # ── Existing baseline agents ──────────────────────────
        AgentMeta(
            name="senior_flutter_dev",
            department="engineering",
            role="senior_flutter_dev",
            model_name="qwen2.5-coder:7b",
            backend="lmstudio",
            capabilities=["flutter_ui", "state_management", "offline_storage"],
        ),
        AgentMeta(
            name="solution_architect",
            department="engineering",
            role="solution_architect",
            model_name="qwen3.5-9b",
            backend="lmstudio",
            capabilities=["architecture", "api_design", "scalability"],
        ),
        AgentMeta(
            name="marketing_strategist",
            department="marketing",
            role="marketing_strategist",
            model_name="phi-4-mini",
            backend="ollama",
            capabilities=["market_research", "positioning", "copywriting"],
        ),

        # ── AWS / Cloud backend agents (new) ──────────────────
        AgentMeta(
            name="aws_sam_architect",
            department="engineering",
            role="aws_sam_architect",
            model_name="qwen2.5-coder:14b",
            backend="lmstudio",
            capabilities=[
                "aws_sam", "cloudformation", "lambda", "api_gateway",
                "serverless", "iac", "aws_cdk", "deployment_pipelines",
            ],
        ),
        AgentMeta(
            name="aurora_pg_engineer",
            department="engineering",
            role="aurora_pg_engineer",
            model_name="qwen2.5-coder:14b",
            backend="lmstudio",
            capabilities=[
                "aurora_postgresql", "rds", "postgresql", "sql",
                "migrations", "connection_pooling", "pgvector",
                "database_design", "query_optimization",
            ],
        ),
        AgentMeta(
            name="nodejs_backend_engineer",
            department="engineering",
            role="nodejs_backend_engineer",
            model_name="qwen2.5-coder:14b",
            backend="lmstudio",
            capabilities=[
                "nodejs", "typescript", "express", "fastify",
                "lambda_handler", "rest_api", "graphql",
                "jest", "aws_sdk_v3", "sequelize", "prisma",
            ],
        ),
        AgentMeta(
            name="aws_devops_engineer",
            department="devops",
            role="aws_devops_engineer",
            model_name="qwen2.5-coder:7b",
            backend="lmstudio",
            capabilities=[
                "aws_sam_deploy", "github_actions", "codepipeline",
                "cloudwatch", "iam_policies", "vpc_networking",
                "secrets_manager", "ssm_parameter_store",
            ],
        ),
    ]

    reg = get_registry()
    for a in agents:
        reg.register(a)
