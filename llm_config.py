# llm_config.py — shim for backward compatibility v2.0
# Real code lives in llm/config.py
# NOTE: MODEL_PROFILES → now AGENT_LLMS in llm/config.py
#       AGENT_MODEL_MAP → now AGENT_LLMS in llm/config.py
from llm.config import *  # noqa: F401, F403

# Backward-compat aliases for any file still importing old names
from llm.config import AGENT_LLMS as MODEL_PROFILES       # noqa: F401
from llm.config import AGENT_LLMS as AGENT_MODEL_MAP      # noqa: F401
from llm.config import get_llm_for_role as get_llm        # noqa: F401
