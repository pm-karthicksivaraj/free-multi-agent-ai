# ============================================================
# templates/data_science.py — Data Science Templates v2 "TURBO"
# Covers: PyTorch, TensorFlow, YOLO, OCR, NLP, scikit-learn
#
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (2 levels up), not implicit
#     FIX: v1 had no sys.path setup — cross-module imports failed
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v1 hard imports crashed if modules unavailable
# 3.  All f"""...""" triple-quote blocks replaced with
#     parenthesised string concatenation — eliminates \n corruption
#     FIX: v1 raw multiline f-strings had invisible whitespace bugs
# 4.  All methods typed -> str
#     FIX: v1 had no return type annotations
# 5.  _platform_context() + _build_pipeline() injected into all methods
#     FIX: v1 used only p.label/p.framework — lost language/pkg context
# 6.  research() rebuilt — 9 sections (was 7), adds:
#     §8 Reproducibility strategy
#     §9 Deployment / export considerations
# 7.  plan() rebuilt — 8 sections (was 7), adds:
#     §8 Reproducibility + experiment tracking plan
#     config.yaml block now framework-aware (torch vs tf vs sklearn)
# 8.  code() rebuilt — 10 steps (was 9), adds:
#     Stagnation guard (step 9), mode-awareness (new vs fix)
#     ML_ARCH_RULES block injected — central rule set
# 9.  debug() rebuilt — 8 steps (was 6), adds:
#     Stagnation guard + 14 ML bug patterns (was 8)
#     Framework-specific patterns: TF, sklearn, YOLO, NLP
# 10. review() rebuilt — 7-criteria scoring rubric (was 1 block)
#     mirrors base.py review() structure for consistency
# 11. test() rebuilt — 8 steps (was 7), adds:
#     Config validation tests, reproducibility tests, coverage target
# 12. document() rebuilt — 13 sections (was 10), adds:
#     §11 Contributing, §12 Citation, §13 License
#     install_cmd/test_cmd cleaned via _clean_cmd() (not brittle replace)
# 13. security() added — NEW dedicated ML security audit method
#     Covers: model poisoning, data leakage, pickle exploits
# 14. marketing() added — NEW ML project marketing method
#     Targets: arXiv, Papers With Code, HuggingFace, GitHub, LinkedIn
# 15. _ml_arch_rules() added — central ML code quality rules
#     injected into code() + debug() + review()
# 16. _clean_cmd() helper inherited from BaseTemplates pattern
#     FIX: v1 used brittle .replace() chains on install_cmd/test_cmd
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/data_science.py
# Root is 2 levels up (templates/ → project root)
_TEMPLATES_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT  = os.path.abspath(os.path.join(_TEMPLATES_DIR, ".."))
_META_DIR      = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# FIX: v1 hard imports crashed if modules unavailable
try:
    from templates.base import BaseTemplates
except ImportError:
    from base import BaseTemplates   # relative fallback

try:
    from project_detector import ProjectProfile
except ImportError:
    class ProjectProfile:                               # noqa: E302
        """Minimal fallback when project_detector is unavailable."""
        label:           str  = "ML Project"
        framework:       str  = "PyTorch"
        language:        str  = "Python"
        package_name:    str  = "ml_project"
        platform:        str  = "Linux / macOS / Windows"
        target_audience: str  = "ML engineers / researchers"
        output_dir:      str  = ""
        checklist:       list = []
        required_files:  list = []
        dependencies:    list = []
        api_contract:    str  = ""
        install_cmd:     str  = "pip install -r requirements.txt"
        validate_cmd:    str  = "python train.py --config config.yaml --dry-run"
        zero_condition:  str  = "training runs 2 epochs without crash, loss is not NaN"
        test_cmd:        str  = "pytest tests/ -v"
        lint_cmd:        str  = "ruff check . && mypy ."


# ══════════════════════════════════════════════════════════════
# DATA SCIENCE TEMPLATES
# ══════════════════════════════════════════════════════════════

class DataScienceTemplates(BaseTemplates):
    """
    Prompt templates for ML/AI projects:
    PyTorch, TensorFlow, YOLO, OCR, NLP, scikit-learn.

    Inherits shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition()

    Adds ML-specific helpers:
      _ml_arch_rules()       — central ML code quality rules
      _clean_cmd()           — strips execute_python_code: prefix
      _framework_seeds()     — framework-specific random seed block
      _framework_device()    — framework-specific device detection
    """

    # ══════════════════════════════════════════════════════════
    # ML-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _ml_arch_rules(self, p: ProjectProfile) -> str:
        """
        Central ML architecture rules — injected into
        code(), debug(), review().
        Framework-aware: PyTorch / TensorFlow / sklearn / YOLO.
        """
        framework = getattr(p, "framework", "PyTorch") or "PyTorch"
        fw_lower  = framework.lower()

        if "torch" in fw_lower or "yolo" in fw_lower:
            device_block = (
                "DEVICE     : device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')\n"
                "             model.to(device) — tensors.to(device) — ALWAYS explicit\n"
                "             NEVER mix CPU and CUDA tensors\n"
            )
            mode_block = (
                "MODES      : model.train() before training loop\n"
                "             model.eval() + torch.no_grad() before val/inference\n"
                "             BatchNorm and Dropout respect these modes\n"
            )
            grad_block = (
                "GRADIENTS  : optimizer.zero_grad() at START of each batch\n"
                "             loss must be scalar before .backward()\n"
                "             torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)\n"
            )
        elif "tensorflow" in fw_lower or "keras" in fw_lower:
            device_block = (
                "DEVICE     : tf.config.list_physical_devices('GPU') to check GPU\n"
                "             mixed_precision.set_global_policy('mixed_float16') for speed\n"
            )
            mode_block = (
                "MODES      : training=True/False in model(x, training=...)\n"
                "             Dropout/BatchNorm respect this flag\n"
            )
            grad_block = (
                "GRADIENTS  : tf.GradientTape for custom training loops\n"
                "             optimizer.apply_gradients(zip(grads, model.trainable_vars))\n"
            )
        else:
            device_block = "DEVICE     : Use GPU acceleration where available\n"
            mode_block   = "MODES      : Separate fit() / predict() / evaluate() calls\n"
            grad_block   = "GRADIENTS  : N/A for sklearn — check convergence warnings\n"

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"ML ARCHITECTURE RULES — MANDATORY ({framework})\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CONFIG     : ALL hyperparameters in config.yaml — ZERO magic numbers\n"
            "             batch_size, lr, epochs, img_size, num_classes → config only\n"
            "SEEDS      : Set BEFORE any data loading or model init:\n"
            "             random.seed(42), np.random.seed(42)\n"
            f"{device_block}"
            f"{mode_block}"
            f"{grad_block}"
            "DATALOADER : NEVER load entire dataset into RAM\n"
            "             Use DataLoader / tf.data with num_workers / prefetch\n"
            "             Validation data: NO augmentation, only normalisation\n"
            "CHECKPOINTS: Save best model by validation metric (not just last)\n"
            "             Save: model state + optimizer state + epoch + best_metric\n"
            "LOGGING    : Python logging or loguru — NEVER bare print() in loops\n"
            "             tqdm for training progress bars\n"
            "             MLflow / W&B for experiment tracking (optional but recommended)\n"
            "NaN GUARD  : Check loss for NaN after first batch\n"
            "             if torch.isnan(loss): raise ValueError with diagnostics\n"
            "MEMORY     : del tensors + torch.cuda.empty_cache() between runs\n"
            "             Use torch.cuda.max_memory_allocated() to profile\n"
            "INFERENCE  : Wrap in torch.no_grad() / model.eval()\n"
            "             Export to ONNX for production deployment\n"
            "SECURITY   : NEVER load untrusted .pkl/.pt files with pickle\n"
            "             Use torch.load(..., weights_only=True) in PyTorch 2.x\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _clean_cmd(self, cmd: str) -> str:
        """
        Strip internal prefixes that leak into user-visible output.
        FIX v1: brittle .replace() chains left 'execute_python_code:' in README.
        """
        prefixes = [
            "execute_python_code: ",
            "execute_python_code:",
            "run_pytest_tests",
        ]
        for prefix in prefixes:
            cmd = cmd.replace(prefix, "").strip()
        if cmd == "run_pytest_tests":
            cmd = "pytest tests/ -v"
        return cmd.strip()

    def _ml_platform_context(self, p: ProjectProfile) -> str:
        """ML-specific context block extending _platform_context()."""
        base      = self._platform_context(p)
        label     = getattr(p, "label",     "ML Project") or "ML Project"
        framework = getattr(p, "framework", "PyTorch")    or "PyTorch"
        return (
            f"{base}"
            f"ML type     : {label}\n"
            f"Framework   : {framework}\n"
        )

    def _config_yaml_template(self, p: ProjectProfile) -> str:
        """Return a framework-aware config.yaml template block."""
        framework = getattr(p, "framework", "PyTorch") or "PyTorch"
        fw_lower  = framework.lower()

        if "torch" in fw_lower or "yolo" in fw_lower:
            return (
                "model:\n"
                "  architecture: resnet50       # model class name\n"
                "  pretrained: true\n"
                "  num_classes: 10\n"
                "  dropout: 0.3\n\n"
                "training:\n"
                "  epochs: 50\n"
                "  batch_size: 32\n"
                "  lr: 0.001\n"
                "  optimizer: adamw             # adam | sgd | adamw\n"
                "  scheduler: cosine            # step | cosine | plateau\n"
                "  grad_clip: 1.0\n"
                "  early_stop_patience: 10\n"
                "  seed: 42\n\n"
                "data:\n"
                "  train_path: data/train/\n"
                "  val_path:   data/val/\n"
                "  test_path:  data/test/\n"
                "  img_size: 224\n"
                "  num_workers: 4\n"
                "  augmentations: [flip, rotate, colorjitter]\n\n"
                "output:\n"
                "  checkpoint_dir: checkpoints/\n"
                "  log_dir:        logs/\n"
                "  export_format:  onnx         # onnx | torchscript\n"
            )
        elif "tensorflow" in fw_lower or "keras" in fw_lower:
            return (
                "model:\n"
                "  backbone: EfficientNetB0\n"
                "  pretrained: imagenet\n"
                "  num_classes: 10\n"
                "  dropout: 0.3\n\n"
                "training:\n"
                "  epochs: 50\n"
                "  batch_size: 32\n"
                "  lr: 0.001\n"
                "  optimizer: adam\n"
                "  mixed_precision: true\n"
                "  early_stop_patience: 10\n"
                "  seed: 42\n\n"
                "data:\n"
                "  train_path: data/train/\n"
                "  val_path:   data/val/\n"
                "  test_path:  data/test/\n"
                "  img_size: 224\n"
                "  augmentations: [flip, rotate, zoom]\n\n"
                "output:\n"
                "  checkpoint_dir: checkpoints/\n"
                "  log_dir:        logs/\n"
                "  export_format:  savedmodel\n"
            )
        else:
            return (
                "model:\n"
                "  algorithm: RandomForestClassifier\n"
                "  n_estimators: 100\n"
                "  max_depth: null\n"
                "  seed: 42\n\n"
                "data:\n"
                "  train_path: data/train.csv\n"
                "  test_path:  data/test.csv\n"
                "  target_col: label\n"
                "  test_size: 0.2\n\n"
                "output:\n"
                "  model_path:  models/model.pkl\n"
                "  report_path: reports/metrics.json\n"
            )

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief for ML/AI projects.
        9 sections — consumed by planner_node.
        """
        ctx       = self._ml_platform_context(p)
        framework = getattr(p, "framework", "PyTorch") or "PyTorch"
        label     = getattr(p, "label",     "ML Project") or "ML Project"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Produce a technical research brief covering ALL 9 sections.\n"
            "Real package names + real version constraints — no generic advice.\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            f"  Exact pip versions for {framework} + all supporting libraries.\n"
            "  Include CUDA version if GPU required.\n"
            "  CPU-only install alternative.\n"
            "  Separate: runtime deps vs dev/test deps.\n\n"
            "SECTION 2 — MODEL ARCHITECTURE\n"
            "  Recommended architecture for this exact task.\n"
            "  Justify: why this architecture over alternatives.\n"
            "  Pre-trained weights available: HuggingFace / YOLO hub / torchvision.\n"
            "  Input/output shapes at each stage.\n\n"
            "SECTION 3 — DATASET REQUIREMENTS\n"
            "  Expected format: CSV / ImageFolder / COCO / HuggingFace Dataset.\n"
            "  Minimum dataset size for acceptable performance.\n"
            "  Augmentation strategy: which transforms, parameters.\n"
            "  Class imbalance handling if applicable.\n\n"
            "SECTION 4 — TRAINING STRATEGY\n"
            "  Loss function with justification for this task.\n"
            "  Optimizer + scheduler choice with justification.\n"
            "  Learning rate range and warmup strategy.\n"
            "  Batch size recommendations (GPU memory vs convergence).\n\n"
            "SECTION 5 — EVALUATION METRICS\n"
            "  Primary metric for this task type.\n"
            "  Secondary metrics.\n"
            "  How to compute each correctly on held-out test set.\n"
            "  Baseline to beat (random, rule-based, SOTA).\n\n"
            "SECTION 6 — KNOWN PITFALLS\n"
            "  Data leakage: how it happens here + how to prevent.\n"
            "  Overfitting: detection signals + regularisation choices.\n"
            "  Class imbalance: detection + handling strategy.\n"
            "  NaN loss: causes + prevention.\n"
            "  CUDA OOM: batch size tuning + gradient accumulation.\n\n"
            "SECTION 7 — INFERENCE OPTIMISATION\n"
            "  ONNX export steps.\n"
            "  INT8 quantisation feasibility.\n"
            "  Optimal batch size for inference.\n"
            "  Latency target (ms/sample) and how to measure.\n\n"
            "SECTION 8 — REPRODUCIBILITY\n"
            "  Random seed strategy: torch / numpy / random / cuda.\n"
            "  Deterministic algorithms: torch.use_deterministic_algorithms(True).\n"
            "  Experiment tracking: MLflow / W&B / CSV log.\n"
            "  Environment capture: requirements.txt + CUDA + Python version.\n\n"
            "SECTION 9 — DEPLOYMENT / EXPORT\n"
            "  Target runtime: ONNX / TorchScript / TF SavedModel / GGUF.\n"
            "  Container strategy: Docker image size, base image.\n"
            "  Serving framework: FastAPI / TorchServe / TF Serving.\n"
            "  Hardware requirements for production inference.\n\n"
            "RULES:\n"
            "  - All 9 sections complete — no placeholder text\n"
            "  - Max 700 words total\n"
            "  - Specific to this task and framework\n\n"
            "✅ DONE WHEN: All 9 sections complete with real package versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for ML projects — 8 sections.
        Consumed by coder_node.
        """
        header    = self._project_header(p)
        ctx       = self._ml_platform_context(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        pipeline  = self._build_pipeline(p)
        label     = getattr(p, "label",     "ML Project") or "ML Project"
        framework = getattr(p, "framework", "PyTorch")    or "PyTorch"
        contract  = (getattr(p, "api_contract", "") or "")[:1000]
        cfg_tmpl  = self._config_yaml_template(p)
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Produce a COMPLETE development plan covering ALL 8 sections:\n\n"
            "SECTION 1 — REQUIREMENTS.TXT\n"
            f"  Full requirements.txt for {framework} project.\n"
            "  Separate GPU install line (--index-url) if CUDA needed.\n"
            "  CPU-only alternative install.\n"
            "  Dev deps: pytest, ruff, mypy, coverage.\n\n"
            "SECTION 2 — CONFIG.YAML\n"
            "  ALL hyperparameters as config — ZERO magic numbers in .py files:\n"
            f"{cfg_tmpl}\n"
            "SECTION 3 — COMPLETE FILE TREE\n"
            f"  Every file to create:\n        {required}\n\n"
            "  Standard ML structure:\n"
            "    train.py              — training entry point\n"
            "    evaluate.py           — evaluation entry point\n"
            "    predict.py            — inference entry point\n"
            "    config.yaml           — all hyperparameters\n"
            "    src/dataset.py        — Dataset class + DataLoader factory\n"
            "    src/model.py          — model architecture definition\n"
            "    src/trainer.py        — training loop logic\n"
            "    src/evaluator.py      — metric computation\n"
            "    src/transforms.py     — augmentation pipeline\n"
            "    src/utils.py          — seed, logging, checkpoint helpers\n"
            "    src/config_loader.py  — YAML config parsing\n"
            "    data/sample/          — minimal sample data for tests\n"
            "    checkpoints/          — saved model weights\n"
            "    logs/                 — training logs\n"
            "    tests/test_data_pipeline.py\n"
            "    tests/test_model.py\n"
            "    tests/test_inference.py\n"
            "    tests/test_config.py\n"
            "    requirements.txt\n"
            "    README.md\n\n"
            "SECTION 4 — DATA PIPELINE DESIGN\n"
            "  Dataset class: __init__, __len__, __getitem__ signatures.\n"
            "  DataLoader config: batch_size, num_workers, pin_memory, shuffle.\n"
            "  Preprocessing: normalise, resize, tokenise — with exact parameters.\n"
            "  Augmentation: every transform listed with parameters.\n"
            "  Train/val/test split strategy and ratios.\n"
            "  Validation data: NO augmentation — only normalisation.\n\n"
            "SECTION 5 — MODEL ARCHITECTURE\n"
            "  Layer-by-layer description with input/output shapes.\n"
            "  Loss function with justification.\n"
            "  Optimizer + scheduler with justification.\n"
            + (f"\n  API CONTRACT:\n{contract}\n" if contract else "") +
            "\nSECTION 6 — TRAINING LOOP DESIGN\n"
            "  Forward pass → loss → backward → clip → step.\n"
            "  Validation loop: model.eval() + torch.no_grad().\n"
            "  Checkpoint saving: best val metric + every N epochs.\n"
            "  Early stopping: patience, delta, restore best weights.\n"
            "  NaN loss guard: check after batch 1.\n\n"
            "SECTION 7 — EVALUATION AND INFERENCE\n"
            "  Metrics computed on held-out test set only.\n"
            "  Inference script: input format → output format.\n"
            "  Export: ONNX / TorchScript / SavedModel steps.\n\n"
            "SECTION 8 — REPRODUCIBILITY + EXPERIMENT TRACKING\n"
            "  Seed strategy: random / numpy / framework / CUDA.\n"
            "  Experiment log: epoch, lr, train_loss, val_loss, val_metric.\n"
            "  MLflow / W&B integration (optional but documented).\n\n"
            f"BUILD PIPELINE:\n  {pipeline}\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "RULES:\n"
            "  - All 8 sections complete — no ambiguity\n"
            "  - config.yaml must have EVERY tunable parameter\n"
            "  - Every file in SECTION 3 must have class/method signatures\n\n"
            "✅ DONE WHEN: All 8 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt for ML projects — 10 steps.
        Consumed by coder_node.
        """
        header       = self._project_header(p)
        ctx          = self._ml_platform_context(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        arch         = self._ml_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        label        = getattr(p, "label", "ML Project") or "ML Project"
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  "pip install -r requirements.txt"))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python train.py --dry-run"))
        mode_note    = (
            "MODE: FIX — do NOT recreate project. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            "MODE: NEW — build complete ML project from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every class, method, and file before writing.\n\n"
            "STEP 2 — WRITE DEPENDENCY + CONFIG FILES\n"
            "  write_code_to_file → requirements.txt\n"
            "  write_code_to_file → config.yaml (ALL hyperparameters)\n"
            "  write_code_to_file → .env.example (API keys if needed)\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix version conflicts before proceeding.\n\n"
            "STEP 4 — CREATE SAMPLE DATA\n"
            "  write_code_to_file → data/sample/ (minimal sample data)\n"
            "  Must be enough for train.py to run 1 epoch without real dataset.\n\n"
            "STEP 5 — WRITE ALL SOURCE FILES IN BUILD ORDER\n"
            f"  Files to write:\n        {required}\n\n"
            "  Build order: config_loader → utils → transforms →\n"
            "               dataset → model → trainer → evaluator →\n"
            "               train.py → evaluate.py → predict.py\n\n"
            "  For EACH file:\n"
            "    a. Write COMPLETE file — ZERO TODOs, ZERO placeholders\n"
            "    b. Full type annotations on every public function\n"
            "    c. All hyperparameters read from config — no magic numbers\n"
            "    d. Logging, not print statements\n\n"
            "STEP 6 — DRY-RUN VALIDATION\n"
            f"  Run: {validate_cmd}\n"
            "  Verify: 1 training epoch + 1 validation epoch complete.\n"
            "  Verify: checkpoint saved to checkpoints/.\n"
            "  Verify: loss is not NaN after batch 1.\n\n"
            "STEP 7 — FIX ALL ERRORS\n"
            "  Read EVERY error line — never skip.\n"
            "  Common ML errors and fixes:\n"
            "    CUDA OOM         → reduce batch_size in config.yaml\n"
            "    Shape mismatch   → check model input/output dims explicitly\n"
            "    NaN loss         → check lr, data normalisation, weight init\n"
            "    DataLoader error → check file paths, format, num_workers=0 to debug\n"
            "    Import error     → check package name + version in requirements.txt\n"
            "    Pickle error     → use weights_only=True in torch.load()\n\n"
            "STEP 8 — SECURITY CHECK\n"
            "  • No hardcoded API keys or dataset credentials\n"
            "  • torch.load(..., weights_only=True) — never bare pickle\n"
            "  • No eval(), exec() in any file\n"
            "  • Validation data has NO augmentation applied\n\n"
            "STEP 9 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code again\n\n"
            "STEP 10 — FINAL VALIDATION\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: stubs, TODOs, magic numbers, bare print() in loops,\n"
            "             eval(), untrusted pickle.load(), augmenting val data\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for ML projects — 8 steps.
        Consumed by debug_node.
        """
        header       = self._project_header(p)
        ctx          = self._ml_platform_context(p)
        arch         = self._ml_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist    = self._checklist_str(p)
        label        = getattr(p, "label", "ML Project") or "ML Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python train.py --dry-run"))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            "  Read requirements.txt → verify all deps installed.\n"
            "  Read config.yaml → check all paths exist.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            "  Run with sample data from data/sample/.\n"
            "  Capture EVERY error, warning, and traceback line.\n\n"
            "STEP 3 — FOR EACH ERROR:\n"
            "  a. read_code_file → ROOT CAUSE (not symptom)\n"
            "  b. Check against ML ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → complete fix (full file)\n"
            f"  d. {validate_cmd} → verify this error is resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            "STEP 4 — ML BUG PATTERN CHECKLIST (verify each):\n\n"
            "  PyTorch / YOLO:\n"
            "    □ Wrong tensor device — CPU tensor passed to CUDA model\n"
            "    □ num_workers > 0 crash on Windows → set to 0 to debug\n"
            "    □ model.eval() missing before validation → wrong BN/Dropout\n"
            "    □ optimizer.zero_grad() not called → gradients accumulate\n"
            "    □ loss not scalar before .backward() → shape error\n"
            "    □ model.train() not set before training loop\n"
            "    □ torch.load() without weights_only=True → pickle warning\n"
            "    □ Labels starting from 1 instead of 0 → off-by-one\n\n"
            "  TensorFlow / Keras:\n"
            "    □ training=True/False not passed to model → wrong Dropout\n"
            "    □ model.compile() called after model.fit() starts → ignored\n"
            "    □ Mixed precision: outputs not cast back to float32\n\n"
            "  Data pipeline:\n"
            "    □ Validation data accidentally augmented\n"
            "    □ Data leakage: preprocessing fit on full dataset before split\n"
            "    □ DataLoader returns wrong shapes — check Dataset.__getitem__\n\n"
            "  Config / import:\n"
            "    □ Magic numbers in code (not in config.yaml)\n"
            "    □ Config key missing → KeyError — add default value\n"
            "    □ Import error → check exact package name and version\n\n"
            "STEP 5 — NaN LOSS DIAGNOSIS\n"
            "  If loss is NaN:\n"
            "    1. Print min/max of first batch inputs\n"
            "    2. Check learning rate (try 10x smaller)\n"
            "    3. Check data normalisation (mean/std correct?)\n"
            "    4. Check weight initialisation\n"
            "    5. Add gradient clipping: clip_grad_norm_(params, 1.0)\n\n"
            "STEP 6 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 fix iterations:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 7 — 2-EPOCH VERIFICATION\n"
            "  Run full training for 2 epochs with sample data.\n"
            "  Verify: train_loss decreases from epoch 1 → epoch 2.\n"
            "  Verify: checkpoint saved to checkpoints/.\n"
            "  Verify: predict.py runs on single sample input.\n\n"
            "STEP 8 — FINAL CONFIRM\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, augmenting val data\n"
            "⛔ FORBIDDEN: magic numbers, bare print() in loops, untrusted pickle\n"
            f"✅ DONE WHEN: {zero} AND 2-epoch run completes. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review prompt for ML projects — 7-criteria rubric.
        Mirrors base.py review() structure for consistency.
        """
        ctx          = self._ml_platform_context(p)
        arch         = self._ml_arch_rules(p)
        checklist    = self._checklist_str(p)
        zero         = self._zero_condition(p)
        label        = getattr(p, "label", "ML Project") or "ML Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python train.py --dry-run"))
        lint_cmd     = self._clean_cmd(getattr(p, "lint_cmd",     "ruff check . && mypy ."))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            f"  Every component in: \"{request}\" is implemented.\n"
            "  No stubs, no TODOs, no placeholder models.\n\n"
            "CRITERION 2 — ML Correctness (2 pts)\n"
            "  No magic numbers — all in config.yaml.\n"
            "  Random seeds set before data loading and model init.\n"
            "  No data leakage: val/test not seen during training.\n"
            "  Correct loss function for this task type.\n"
            "  Validation data has NO augmentation.\n\n"
            "CRITERION 3 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Full type annotations on all public functions.\n"
            "  Python logging, not bare print() in training loops.\n"
            "  No dead code or commented-out experiments.\n\n"
            "CRITERION 4 — Training Robustness (2 pts)\n"
            "  NaN loss guard after batch 1.\n"
            "  Gradient clipping applied.\n"
            "  Checkpoint saves best model + optimizer state.\n"
            "  Early stopping implemented.\n"
            "  model.train() / model.eval() correct in all loops.\n\n"
            "CRITERION 5 — Inference Readiness (1 pt)\n"
            "  predict.py runs on single sample input.\n"
            "  Model loads correctly from saved checkpoint.\n"
            "  ONNX or equivalent export works.\n\n"
            "CRITERION 6 — Security (0.5 pts)\n"
            "  torch.load(..., weights_only=True) — no bare pickle.\n"
            "  No eval(), exec() in any file.\n"
            "  No hardcoded credentials or API keys.\n\n"
            "CRITERION 7 — Reproducibility (0.5 pts)\n"
            "  Seeds set: random / numpy / framework / CUDA.\n"
            "  config.yaml captures all experiment settings.\n"
            "  Training log records epoch, loss, metric per epoch.\n\n"
            "FOR EVERY ISSUE FOUND:\n"
            "  1. read_code_file → confirm the issue\n"
            "  2. write_code_to_file → fix it\n"
            f"  3. {validate_cmd} → verify resolved\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "OUTPUT FORMAT:\n"
            "  Score: X/10\n"
            "  Issues fixed: [list]\n"
            "  Issues remaining: [list or 'None']\n"
            "  Recommendation: SHIP / DEBUG / REDESIGN\n\n"
            f"✅ DONE WHEN: Score >= 8/10 AND {zero}."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        """
        Testing prompt for ML projects — 8 steps.
        Covers data pipeline, model, inference, config, reproducibility.
        """
        header    = self._project_header(p)
        ctx       = self._ml_platform_context(p)
        zero      = self._zero_condition(p)
        label     = getattr(p, "label", "ML Project") or "ML Project"
        test_cmd  = self._clean_cmd(getattr(p, "test_cmd", "pytest tests/ -v"))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Use data/sample/ for ALL tests — no real dataset required.\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  read_multiple_files → read ALL source files.\n"
            "  Identify: every dataset class, model class, utility function.\n\n"
            "STEP 2 — WRITE DATA PIPELINE TESTS (tests/test_data_pipeline.py)\n"
            "  - Dataset loads from data/sample/ without error\n"
            "  - Single sample has correct shape and dtype\n"
            "  - Batch from DataLoader has correct shape (B, C, H, W) or (B, seq_len)\n"
            "  - Labels are in range [0, num_classes-1]\n"
            "  - Augmentations do NOT change label values\n"
            "  - Validation dataset has NO augmentation transforms\n"
            "  - DataLoader iterates full sample epoch without crash\n\n"
            "STEP 3 — WRITE MODEL TESTS (tests/test_model.py)\n"
            "  - Forward pass: output shape matches expected for given input\n"
            "  - Loss is a scalar (not NaN) on valid sample batch\n"
            "  - Backward pass completes without error\n"
            "  - Model save → load → forward: output matches original\n"
            "  - model.eval() mode: output is deterministic\n"
            "  - Model parameter count is non-zero\n\n"
            "STEP 4 — WRITE INFERENCE TESTS (tests/test_inference.py)\n"
            "  - predict.py runs on single sample input\n"
            "  - Output is valid: correct type, shape, value range\n"
            "  - Model is in eval mode during inference\n"
            "  - torch.no_grad() context used (no grad computation)\n"
            "  - ONNX export completes without error (if applicable)\n\n"
            "STEP 5 — WRITE CONFIG TESTS (tests/test_config.py)\n"
            "  - config.yaml loads without error\n"
            "  - All required keys present (model, training, data, output)\n"
            "  - All paths in config are valid or creatable\n"
            "  - Numeric values are in valid ranges (lr > 0, epochs > 0)\n\n"
            "STEP 6 — WRITE REPRODUCIBILITY TESTS\n"
            "  - Two runs with same seed produce identical loss at epoch 1\n"
            "  - Different seeds produce different results\n\n"
            "STEP 7 — RUN ALL TESTS\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 8 — COVERAGE CHECK\n"
            "  Run: pytest tests/ --cov=src --cov-report=term-missing\n"
            "  Target: >= 75% line coverage on src/ modules.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation prompt for ML projects — 13-section README.
        FIX v1: brittle string replace replaced with _clean_cmd().
        """
        ctx         = self._ml_platform_context(p)
        pipeline    = self._build_pipeline(p)
        label       = getattr(p, "label",        "ML Project") or "ML Project"
        pkg_name    = getattr(p, "package_name", "ml-project") or "ml-project"
        framework   = getattr(p, "framework",    "PyTorch")    or "PyTorch"
        install_cmd = self._clean_cmd(getattr(p, "install_cmd", "pip install -r requirements.txt"))
        test_cmd    = self._clean_cmd(getattr(p, "test_cmd",    "pytest tests/ -v"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — DOCUMENTATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "DOCUMENTATION STEPS:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → list all files.\n\n"
            "STEP 2 — READ SOURCE\n"
            "  read_multiple_files → train.py, src/model.py, config.yaml.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 13 sections:\n\n"
            f"  §1  Project Overview — what ML task this solves, for whom\n"
            "  §2  Features — bulleted list matching the original request\n"
            f"  §3  Requirements\n"
            "       - Python 3.10+\n"
            f"       - {framework}\n"
            "       - CUDA 11.8+ (optional, for GPU training)\n"
            "  §4  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            f"       {install_cmd}\n"
            "       # GPU: pip install torch --index-url https://download.pytorch.org/whl/cu118\n"
            "  §5  Dataset Setup\n"
            "       Where to download, expected folder structure, format.\n"
            "  §6  Configuration\n"
            "       How to edit config.yaml — key parameters to tune.\n"
            "  §7  Training\n"
            "       python train.py --config config.yaml\n"
            "       Expected output: loss curve, checkpoint saved.\n"
            "  §8  Evaluation\n"
            "       python evaluate.py --checkpoint checkpoints/best.pth\n"
            "       Expected output: metrics table.\n"
            "  §9  Inference\n"
            "       python predict.py --input sample.jpg --checkpoint checkpoints/best.pth\n"
            "  §10 Testing\n"
            f"       {test_cmd}\n"
            "  §11 Project Structure — full file tree with one-line descriptions\n"
            "  §12 Results — expected metrics on benchmark if known\n"
            "  §13 Troubleshooting — CUDA OOM, NaN loss, slow training: top 5 with fixes\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — WRITE docs/TRAINING_GUIDE.md\n"
            "  Hyperparameter tuning guide.\n"
            "  How to add a new dataset class.\n"
            "  How to swap the model backbone.\n"
            "  How to export to ONNX.\n\n"
            f"STEP 6 — BUILD PIPELINE REFERENCE\n"
            f"  {pipeline}\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/TRAINING_GUIDE.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit for ML projects — NEW in v2.
        ML-specific: model poisoning, data leakage, pickle exploits.
        """
        ctx          = self._ml_platform_context(p)
        label        = getattr(p, "label", "ML Project") or "ML Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python train.py --dry-run"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "ML SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — PICKLE / SERIALISATION EXPLOITS\n"
            "  Grep all .py files for: torch.load( without weights_only=True → CRITICAL\n"
            "  Grep for: pickle.load(), joblib.load() on user-supplied files → CRITICAL\n"
            "  Fix: torch.load(..., weights_only=True)\n\n"
            "STEP 2 — SECRET SCAN\n"
            "  Grep for: api_key, password, secret, token, HF_TOKEN → CRITICAL\n"
            "  All credentials must be in .env only — loaded via python-dotenv.\n\n"
            "STEP 3 — DATA LEAKAGE CHECK\n"
            "  Verify: StandardScaler / normalisation fit on training set ONLY.\n"
            "  Verify: val/test data not used in any part of training pipeline.\n"
            "  Verify: data augmentation applied to train only — not val/test.\n\n"
            "STEP 4 — CODE INJECTION\n"
            "  Grep for: eval(), exec() → CRITICAL\n"
            "  Grep for: subprocess with shell=True → CRITICAL\n"
            "  Grep for: yaml.load() without Loader=yaml.SafeLoader → HIGH\n"
            "  Fix: yaml.safe_load() or yaml.load(f, Loader=yaml.SafeLoader)\n\n"
            "STEP 5 — DATASET PATH VALIDATION\n"
            "  All user-supplied dataset paths sanitised (no path traversal).\n"
            "  path = Path(user_input).resolve() — verify within expected base dir.\n\n"
            "STEP 6 — DEPENDENCY AUDIT\n"
            "  Run: pip-audit (pip install pip-audit)\n"
            "  Check for known CVEs in all pinned packages.\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): bare pickle.load(), eval(), hardcoded secrets, shell=True\n"
            "  HIGH (-2): yaml.load() without SafeLoader, data leakage, path traversal\n"
            "  MEDIUM (-1): missing input validation, missing weights_only=True\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            f"Run: {validate_cmd} → confirm training still works after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for ML projects — NEW in v2.
        Research/practitioner-targeted: arXiv, Papers With Code,
        HuggingFace, GitHub, LinkedIn.
        """
        ctx       = self._ml_platform_context(p)
        label     = getattr(p, "label",        "ML Project") or "ML Project"
        pkg_name  = getattr(p, "package_name", "ml-project") or "ml-project"
        framework = getattr(p, "framework",    "PyTorch")    or "PyTorch"
        audience  = getattr(p, "target_audience", "ML engineers / researchers") or "ML engineers"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ML/AI — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n\n"
            "Generate a complete research/practitioner launch content pack.\n\n"
            "PLATFORM 1 — GitHub README HERO\n"
            "  One-line description (< 15 words)\n"
            "  3-line value proposition block\n"
            "  Badges: PyPI, Python, License, arXiv, HuggingFace\n"
            f"  Quick install one-liner for {framework}\n\n"
            "PLATFORM 2 — Papers With Code / arXiv Submission\n"
            "  Abstract (150 words): problem → method → results → impact\n"
            "  Method section highlight (50 words)\n"
            "  Benchmark table template\n\n"
            "PLATFORM 3 — HuggingFace Model Card\n"
            "  Model description\n"
            "  Intended uses and limitations\n"
            "  Training data summary\n"
            "  Evaluation results\n"
            "  Quick inference code snippet\n\n"
            "PLATFORM 4 — X (Twitter) ML Community Thread\n"
            "  Thread (6 tweets): problem → architecture → results → code → demo → CTA\n"
            "  3 standalone posts for ML practitioners\n"
            "  Relevant hashtags for ML community\n\n"
            "PLATFORM 5 — LinkedIn Practitioner Post\n"
            "  2 posts: one technical (results + method), one applied (use case)\n"
            "  Key metrics highlighted prominently\n\n"
            "CONTENT RULES:\n"
            f"  - Real project name ({pkg_name}) throughout\n"
            f"  - Real framework ({framework}) and real metrics\n"
            "  - Show actual benchmark numbers — no vague 'state-of-the-art'\n"
            "  - Practitioner tone — no corporate buzzwords\n"
            "  - Include pip install / usage snippet in every platform\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
