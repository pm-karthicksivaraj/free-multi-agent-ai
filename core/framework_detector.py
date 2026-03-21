# core/framework_detector.py
from __future__ import annotations

_REACT_KEYWORDS   = {"react", "jsx", "tsx", "vite", "next", "nextjs", "remix", "cra"}
_NODE_KEYWORDS    = {"express", "fastify", "nodejs", "node.js", "prisma", "sequelize", "nestjs"}
_DEVOPS_KEYWORDS  = {"docker", "kubernetes", "k8s", "terraform", "ci/cd", "cicd",
                     "github actions", "helm", "ansible", "pipeline", "nginx", "caddy"}
_FLUTTER_KEYWORDS = {"flutter", "dart", "hive", "provider", "riverpod", "getx", "bloc"}
_PYTHON_KEYWORDS  = {"fastapi", "django", "flask", "pytest", "python", "uvicorn", "sqlalchemy"}


def detect_framework(request: str) -> str:
    """
    Returns one of: 'flutter' | 'react' | 'node' | 'devops' | 'python' | 'general'
    """
    lower = request.lower()

    if any(k in lower for k in _FLUTTER_KEYWORDS):
        return "flutter"
    if any(k in lower for k in _DEVOPS_KEYWORDS):
        return "devops"
    if any(k in lower for k in _REACT_KEYWORDS):
        return "react"
    if any(k in lower for k in _NODE_KEYWORDS):
        return "node"
    if any(k in lower for k in _PYTHON_KEYWORDS):
        return "python"
    return "general"


def detect_language(framework: str) -> str:
    return {
        "flutter":  "dart",
        "react":    "typescript",
        "node":     "typescript",
        "devops":   "yaml/bash",
        "python":   "python",
        "general":  "unknown",
    }.get(framework, "unknown")


def detect_engine(framework: str) -> str:
    """Maps framework → engine name used in router_node."""
    return {
        "flutter": "flutter_engine",
        "react":   "react_engine",
        "node":    "node_engine",
        "devops":  "devops_engine",
        "python":  "python_engine",
    }.get(framework, "general_engine")
