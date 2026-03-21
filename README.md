# Free Multi-Agent AI

A local-first multi-agent AI system that orchestrates LLM-backed agents to build
software projects, generate content, run department pipelines, and more — powered
by Ollama / LM Studio on your own hardware.

## Features

- **Strategy Engine** — LangGraph-based pipeline with planner, coder, review, debug nodes
- **Flutter / React / Node / DevOps engines** — domain-specific code generation
- **Department pipelines** — marketing, finance, HR, sales, security agents
- **LLM Queue** — semaphore-protected scheduler (1 LLM at a time, M1-safe)
- **Meta-orchestrator** — task DAG, blackboard memory, ClawVault lessons
- **Skill system** — per-domain SKILL.md guides injected into agent prompts

## Requirements

- Python 3.11+
- [Ollama](https://ollama.ai) or [LM Studio](https://lmstudio.ai)
- macOS / Linux (tested on MacBook Pro M1)

## Setup

```bash
# 1. Clone
git clone https://github.com/YOUR_USERNAME/free-multiagent-ai.git
cd free-multiagent-ai

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your Ollama / LM Studio URLs

# 5. Run
python main.py
```

## Project Structure

```
free-multiagent-ai/
├── main.py                   # Entry point
├── config/                   # YAML config (models, departments, domains)
├── core/                     # Shared utilities, model manager, detectors
├── llm/                      # LLM client wrappers (Ollama, LM Studio)
├── memory/                   # Vector store, ChromaDB, ClawVault
├── meta_orchestrator/        # Task DAG, LLM queue, blackboard, dept sessions
├── engines/                  # Domain-specific build engines
│   ├── strategy_engine/      # Main LangGraph pipeline + all nodes
│   ├── flutter_engine/
│   ├── content_engine/
│   ├── devops_engine/
│   ├── react_engine/
│   ├── node_engine/
│   └── opportunity_engine/
├── company/                  # Company personas and department registry
├── prompts/                  # System prompt markdown files
├── templates/                # Code project templates
├── skills/                   # Per-domain SKILL.md agent guides
├── observability/            # Run tracing, RL logger, event logger
├── tools/                    # CLI tools and healthcheck
├── scripts/                  # One-off utility scripts
├── tests/                    # Test suite
└── api/                      # REST API server
```

## License

MIT
