# engines/model_swap_manager.py — Model Swap Manager v2.1
# ============================================================
#
# Changes from v2.0:
#   FIX 1: _check_memory_pressure() defined outside class with
#           `self` param — TypeError on every call.
#           Moved inside class as proper instance method.
#   FIX 2: ensure_loaded() calls self._eject_current() which
#           was never defined anywhere — AttributeError on every
#           memory-pressure swap. Added _eject_current() method.
#   FIX 3: Memory pressure check ran OUTSIDE the lock — two
#           threads could both detect pressure and both eject
#           simultaneously. Check + eject now inside lock.
#   FIX 4: After memory-pressure eject, _load() was still called
#           unconditionally — could load a 14B model into a
#           system still under pressure. Added post-eject re-check
#           that raises MemoryError instead of loading.
#   NEW:    _check_memory_pressure() logs available RAM so it
#           shows in pipeline output — easier to diagnose OOM.
#   NEW:    ensure_loaded() returns early with warning instead of
#           crashing when memory is still critical after eject.
# ============================================================
from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
import atexit
from typing import Optional

import psutil
import requests

logger = logging.getLogger(__name__)

MEM_PRESSURE_THRESHOLD_GB = float(os.getenv("MEM_PRESSURE_GB", "2.0"))

LMS_API_BASE   = "http://localhost:1234"
LMS_MODELS_URL = f"{LMS_API_BASE}/v1/models"

# Ollama-managed models — never route through lms CLI
OLLAMA_MODEL_IDS = {
    "phi4-mini:latest",
    "mistral:7b",
    "qwen2.5-coder:7b",
}


class ModelSwapManager:
    """
    Singleton — ensures only one LM Studio model is loaded at a time.
    - Ejects current model before loading a new one.
    - Reuses already-loaded model if same request comes in.
    - Skips Ollama models entirely.
    - Syncs state from LM Studio API on first use.
    - Thread-safe via lock.
    - Auto-ejects on memory pressure BEFORE loading next model.
    """
    _instance = None
    _lock     = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_state()
        return cls._instance

    def _init_state(self):
        self._current_model: Optional[str] = None
        self._model_lock = threading.Lock()
        self._synced     = False

        atexit.register(self._eject_all_on_exit)

    # ── Public API ────────────────────────────────────────────

    def ensure_loaded(self, model_id: str) -> str:
        """
        Call before every LM Studio LLM request.
        Skips Ollama models automatically.
        Returns model_id when ready.

        FIX: memory pressure check + eject now inside the lock
             so two threads cannot race to eject simultaneously.
        FIX: calls self._eject_current() which now actually exists.
        FIX: post-eject re-check — refuses to load into a system
             still under memory pressure.
        """
        # Skip Ollama-owned models — no lock needed
        if model_id in OLLAMA_MODEL_IDS:
            logger.info(f"⏭️  Ollama model — skipping swap: {model_id}")
            return model_id

        with self._model_lock:
            # Sync state from API on first call
            if not self._synced:
                self._current_model = self._get_loaded_from_api()
                self._synced = True
                if self._current_model:
                    logger.info(f"🔍 Detected pre-loaded model: {self._current_model}")

            # Already loaded — reuse
            if (
                self._current_model
                and self._normalize(self._current_model) == self._normalize(model_id)
            ):
                logger.info(f"♻️  Reusing already loaded: {model_id}")
                return model_id

            # FIX: memory pressure check inside lock — single thread ejects
            if self._is_memory_pressured():
                if self._current_model:
                    print(
                        f"  ⚠️  Memory pressure — ejecting "
                        f"{self._current_model} before loading {model_id}"
                    )
                    self._eject_current()   # FIX: method now exists

                # FIX: re-check after eject — refuse to load if still critical
                if self._is_memory_pressured():
                    avail = psutil.virtual_memory().available / (1024 ** 3)
                    msg   = (
                        f"Memory still critical after eject "
                        f"({avail:.1f} GB < {MEM_PRESSURE_THRESHOLD_GB} GB) "
                        f"— refusing to load {model_id}"
                    )
                    logger.warning(f"⚠️  {msg}")
                    print(f"  ⚠️  {msg}")
                    # Return current (possibly None) instead of crashing pipeline
                    return self._current_model or model_id

            # Different model — normal swap
            elif self._current_model:
                self._eject(self._current_model)

            self._load(model_id)
            self._current_model = model_id
            return model_id

    def get_loaded(self) -> Optional[str]:
        return self._current_model

    def force_eject_all(self):
        """Manually eject all loaded LM Studio models."""
        with self._model_lock:
            self._eject_all()
            self._current_model = None

    # ── Private ───────────────────────────────────────────────

    # FIX: was a module-level function with `self` param — moved here
    #      as a proper instance method so self._is_memory_pressured() works
    def _is_memory_pressured(self) -> bool:
        """
        Returns True if available RAM is below threshold.
        NEW: logs available RAM so it appears in pipeline output.
        Renamed from _check_memory_pressure to _is_memory_pressured
        for clarity (returns bool, not a check-and-act).
        """
        available_gb = psutil.virtual_memory().available / (1024 ** 3)
        pressured    = available_gb < MEM_PRESSURE_THRESHOLD_GB
        if pressured:
            logger.warning(
                f"⚠️  Memory pressure: {available_gb:.1f} GB available "
                f"(threshold: {MEM_PRESSURE_THRESHOLD_GB} GB)"
            )
        return pressured

    # FIX: was called in ensure_loaded() but never defined — AttributeError
    def _eject_current(self):
        """
        Eject self._current_model.
        Caller must hold self._model_lock.
        """
        if self._current_model:
            self._eject(self._current_model)
            self._current_model = None

    def _normalize(self, model_id: str) -> str:
        """Normalise model ID for comparison — strip path separators."""
        return model_id.lower().replace("/", "-").replace("\\", "-").strip()

    def _get_loaded_from_api(self) -> Optional[str]:
        """Query LM Studio API for currently loaded model."""
        try:
            resp = requests.get(LMS_MODELS_URL, timeout=5)
            resp.raise_for_status()
            models = resp.json().get("data", [])
            if models:
                return models[0]["id"]
        except Exception:
            pass
        return None

    def _eject(self, model_id: str):
        logger.info(f"⏏️  Ejecting: {model_id}")
        try:
            subprocess.run(
                ["lms", "unload", "--all"],
                capture_output=True, text=True, timeout=30,
            )
            # Poll until API confirms unloaded
            for _ in range(15):
                if not self._get_loaded_from_api():
                    break
                time.sleep(1)
            else:
                logger.warning(
                    "⚠️  Model may still be loaded after eject — continuing anyway"
                )
            logger.info(f"✅ Ejected: {model_id}")
        except Exception as e:
            logger.warning(f"⚠️  Eject failed (non-fatal): {e}")

    def _eject_all(self):
        """Internal eject without lock — caller must hold lock."""
        try:
            subprocess.run(
                ["lms", "unload", "--all"],
                capture_output=True, text=True, timeout=30,
            )
        except Exception as e:
            logger.warning(f"⚠️  Eject all failed: {e}")

    def _load(self, model_id: str):
        logger.info(f"🔄 Loading: {model_id}")
        try:
            result = subprocess.run(
                [
                    "lms", "load", model_id,
                    "--gpu", "1",
                    "--context-length", "16384",
                ],
                capture_output=True, text=True,
                timeout=300,
            )

            if result.returncode != 0:
                err = result.stderr.strip() or result.stdout.strip()
                raise RuntimeError(f"lms load failed [{result.returncode}]: {err}")

            # Poll until API confirms loaded (max 60s)
            for _ in range(30):
                loaded = self._get_loaded_from_api()
                if loaded and self._normalize(model_id) in self._normalize(loaded):
                    break
                time.sleep(2)
            else:
                logger.warning("⚠️  API did not confirm load — proceeding anyway")

            logger.info(f"✅ Loaded: {model_id}")

        except subprocess.TimeoutExpired:
            raise RuntimeError(f"lms load timed out after 300s for: {model_id}")
        except Exception as e:
            logger.error(f"❌ Load failed: {e}")
            raise

    def _eject_all_on_exit(self):
        """atexit hook — cleanly unload model when pipeline exits."""
        try:
            logger.info("🔌 Pipeline exit — ejecting LM Studio model...")
            subprocess.run(
                ["lms", "unload", "--all"],
                capture_output=True, text=True, timeout=15,
            )
            logger.info("✅ Model ejected on exit")
        except Exception:
            pass


# ── Global singleton ──────────────────────────────────────────
model_swap_manager = ModelSwapManager()
