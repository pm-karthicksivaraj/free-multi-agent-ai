# master_router.py — v4.0
#
# v4.0 Changes (Phase 3):
# 1.  RouterResult.confidence — 0.0–1.0 score added (was missing)
#     Used by main.py to warn users about ambiguous requests
# 2.  RouterResult.needs_clarification — True when confidence < 0.3
#     Caller can prompt user for more info before dispatching
# 3.  _score_domains() — expanded, normalised 0.0–1.0 scores
#     Now covers: flutter, react_native, web, backend, data, ml,
#     writing, devops, mobile, strategy
# 4.  classify_domain() refactored → now calls _classify_with_confidence()
#     Returns (domain, confidence) tuple internally; public API unchanged
# 5.  _announce() — amber warning panel when confidence < 0.3
# 6.  route() — wires confidence + needs_clarification into RouterResult
# 7.  Existing keyword priority order (flutter > writing > ml > data >
#     strategy) preserved — confidence is additive, never overrides it
# ============================================================
from __future__ import annotations

from dataclasses import dataclass, field

from rich.console import Console
from rich.panel   import Panel
from rich.table   import Table
from rich         import box

# ── core/ — only constants and pure helpers ──────────────────
from core.config import (
    DOMAIN_FLUTTER_KEYWORDS,
    DOMAIN_ML_KEYWORDS,
    DOMAIN_DATA_KEYWORDS,
    DOMAIN_STRATEGY_KEYWORDS,
    DOMAIN_WRITING_KEYWORDS,
)
from core.utils import wb_match_any, Timer

# ── root-level modules ────────────────────────────────────────
from model_manager    import unload_all_models, print_ram_status
from core.project_detector import analyze_request, ProjectProfile
from meta_orchestrator.task_router      import select_pipeline
from memory.lessons_manager  import append_lesson, append_failure

console = Console()


# ══════════════════════════════════════════════════════════════
# RESULT DATACLASS
# ══════════════════════════════════════════════════════════════

@dataclass
class RouterResult:
    domain:              str
    complexity:          str
    engine:              str
    pipeline:            str
    project:             ProjectProfile
    done:                bool
    build_status:        str
    quality_score:       int
    iteration:           int
    elapsed_secs:        float
    files_written:       list  = field(default_factory=list)
    errors:              list  = field(default_factory=list)
    marketing_output:    str   = ""
    doc_output:          str   = ""
    review_notes:        str   = ""
    raw_state:           dict  = field(default_factory=dict)
    test_status:         str   = ""      # "pass" | "fail" | ""
    tokens_used:         int   = 0
    model_used:          str   = ""
    cost_estimate:       float = 0.0
    # v4.0 — confidence fields
    confidence:          float = 1.0     # 0.0–1.0 domain classification confidence
    needs_clarification: bool  = False   # True when confidence < LOW_CONF_THRESHOLD


# ══════════════════════════════════════════════════════════════
# MASTER ROUTER
# ══════════════════════════════════════════════════════════════

# Threshold below which the router signals that the request is ambiguous.
# At this confidence level the router still proceeds, but sets
# RouterResult.needs_clarification=True so the caller can choose to prompt
# the user for more detail before the next run.
LOW_CONF_THRESHOLD = 0.3


class MasterRouter:

    # ── Complexity signals ────────────────────────────────────
    _COMPLEX_KEYWORDS = {
        "full stack", "fullstack", "microservice", "real-time",
        "payment", "stripe", "oauth", "production", "deploy", "docker",
        # Long structured business documents
        "q1 through q4", "q1 to q4", "comprehensive", "actionable",
        "executive summary", "budget allocation", "kpi",
        "general trade", "modern trade", "go-to-market",
    }
    _SIMPLE_KEYWORDS = {
        "simple", "basic", "quick", "small", "demo",
        "prototype", "starter",
    }

    # ── React Native signals ──────────────────────────────────
    _RN_KEYWORDS = {
        "react native", "react-native", "react_native",
        "expo", "rn app", "rn project", "rn ",
        "metro bundler", "metro bundle",
    }

    # ── Writing / business document override ─────────────────
    _WRITING_FORCE_KEYWORDS = {
        # Intent signals
        "act as", "act as a", "you are a", "as a consultant",
        "create a plan", "create a comprehensive", "write a plan",
        "draft a", "format as", "format the", "format the entire",
        "structured table", "copy into excel", "copied into excel",
        "paste into", "columns", "three columns",
        # Document types
        "marketing plan", "marketing strategy", "go-to-market",
        "business plan", "business strategy", "business case",
        "strategic plan", "annual plan", "quarterly plan",
        # Business/consulting domain
        "consultant", "consulting", "fmcg", "cpg", "consumer goods",
        "general trade", "modern trade", "traditional retail",
        "modern retail", "supermarket", "hypermarket", "kiosk",
        "below the line", "above the line", "btl", "atl",
        "distribution strategy", "trade strategy",
        "value proposition", "target audience", "segmentation",
        "pricing strategy", "product strategy", "promotion strategy",
        # Reporting
        "executive summary", "budget allocation", "kpi",
        "key performance indicator", "q1", "q2", "q3", "q4",
        "quarter", "quarterly",
        # Industries
        "coffee", "beverage", "fmcg brand", "retail brand",
        "robusta", "arabica", "roasted", "ground coffee",
        # ── NEW: documentation / spec writing ─────────────────────
        "api documentation",        # "Generate API documentation for..."
        "api docs",                  # "Generate API docs for..."
        "technical spec",            # "Write a technical spec document"
        "spec document",             # "Create a spec document for..."
        "generate documentation",    # "Generate documentation for..."
        "write documentation",       # "Write documentation for..."
    }

    # ── Domain scoring weights ────────────────────────────────
    # Each entry: keyword → (domain, weight)
    # Weights are summed per domain, then divided by max possible → 0-1.
    # Designed so 3+ strong hits = 1.0, 1 hit ≈ 0.3, 0 hits = 0.0.
    _DOMAIN_SIGNALS: dict[str, list[tuple[str, float]]] = {
        "flutter": [
            ("flutter", 0.5), ("dart", 0.5), ("widget", 0.3),
            ("mobile app", 0.3), ("ios", 0.2), ("android", 0.2),
            ("pubspec", 0.4), ("bloc", 0.3), ("riverpod", 0.3),
            ("app store", 0.2), ("play store", 0.2),
        ],
        "react_native": [
            ("react native", 0.6), ("react-native", 0.6),
            ("expo", 0.5), ("rn app", 0.5),
        ],
        "web": [
            ("react", 0.3), ("vue", 0.3), ("angular", 0.3),
            ("next.js", 0.4), ("nuxt", 0.4), ("svelte", 0.4),
            ("typescript", 0.2), ("css", 0.2), ("html", 0.2),
            ("frontend", 0.3), ("web app", 0.3), ("spa", 0.3),
            ("tailwind", 0.3), ("vite", 0.3), ("webpack", 0.2),
        ],
        "backend": [
            ("api", 0.3), ("fastapi", 0.5), ("django", 0.5),
            ("flask", 0.5), ("express", 0.4), ("node.js", 0.4),
            ("laravel", 0.5), ("spring", 0.4), ("rest api", 0.4),
            ("graphql", 0.4), ("grpc", 0.4), ("endpoint", 0.3),
            ("authentication", 0.3), ("oauth", 0.4), ("jwt", 0.4),
            ("microservice", 0.4), ("server", 0.2),
        ],
        "data": [
            ("sql", 0.3), ("pandas", 0.4), ("analytics", 0.3),
            ("data pipeline", 0.5), ("etl", 0.5), ("elt", 0.5),
            ("snowflake", 0.5), ("airflow", 0.5), ("spark", 0.5),
            ("dbt", 0.5), ("bigquery", 0.4), ("databricks", 0.5),
            ("data warehouse", 0.4), ("data lake", 0.4),
        ],
        "ml": [
            ("pytorch", 0.6), ("tensorflow", 0.6), ("scikit", 0.5),
            ("yolo", 0.6), ("model train", 0.5), ("dataset", 0.3),
            ("ocr", 0.5), ("nlp", 0.5), ("machine learning", 0.5),
            ("deep learning", 0.5), ("neural network", 0.5),
            ("predict", 0.3), ("classify", 0.3), ("regression", 0.4),
        ],
        "writing": [
            ("marketing plan", 0.6), ("consultant", 0.4),
            ("business plan", 0.6), ("campaign", 0.4),
            ("strategy document", 0.5), ("report", 0.3),
            ("proposal", 0.4), ("executive summary", 0.5),
            ("fmcg", 0.6), ("content calendar", 0.5),
        ],
        "devops": [
            ("kubernetes", 0.6), ("docker", 0.4), ("terraform", 0.6),
            ("ci/cd", 0.6), ("cicd", 0.6), ("github actions", 0.6),
            ("deployment pipeline", 0.5), ("helm", 0.5),
            ("monitoring", 0.3), ("prometheus", 0.5), ("grafana", 0.4),
        ],
        "strategy": [
            ("cli", 0.3), ("script", 0.2), ("automate", 0.2),
            ("library", 0.2), ("utility", 0.2),
        ],
    }

    # Max possible score per domain (sum of all weights for that domain)
    _DOMAIN_MAX: dict[str, float] = {}

    def __init__(self) -> None:
        for domain, signals in self._DOMAIN_SIGNALS.items():
            self._DOMAIN_MAX[domain] = sum(w for _, w in signals)

    # ── Domain detection ──────────────────────────────────────

    def _is_writing_request(self, request: str) -> bool:
        text = request.lower()
        if any(kw in text for kw in self._WRITING_FORCE_KEYWORDS):
            return True
        if wb_match_any(DOMAIN_WRITING_KEYWORDS, text):
            # Don't misclassify "write SQL / write a function / write a script"
            # as the writing domain — these are technical requests.
            _TECH_OVERRIDE = {
                "sql", "query", "queries", "code", "function", "script",
                "algorithm", "pipeline", "etl", "pandas", "dataframe",
                "endpoint", "api", "server", "database", "schema",
                "class", "module", "test", "spec",
            }
            if any(t in text for t in _TECH_OVERRIDE):
                return False
            return True
        return False

    def _score_domains(self, request: str) -> dict[str, float]:
        """
        Score all domains 0.0–1.0.

        Scores are normalised by each domain's maximum possible score so
        a request with 3+ strong signals scores ≈ 1.0, 1 signal ≈ 0.3.
        """
        r = request.lower()
        scores: dict[str, float] = {}
        for domain, signals in self._DOMAIN_SIGNALS.items():
            raw = sum(w for kw, w in signals if kw in r)
            max_score = self._DOMAIN_MAX.get(domain, 1.0)
            scores[domain] = min(raw / max_score, 1.0) if max_score > 0 else 0.0
        return scores

    def _classify_with_confidence(self, request: str) -> tuple[str, float]:
        """
        Classify request into (domain, confidence).

        Priority order (do NOT reorder):
          1. React Native — explicit mobile framework
          2. Flutter      — explicit mobile framework
          3. Writing/Docs — business docs BEFORE data check
          4. ML           — model training / CV / NLP
          5. Data         — SQL / analytics / pipeline
          6. Strategy     — everything else (API, backend, CLI)

        Confidence:
          - Explicit keyword matches that triggered the rule return a
            confidence derived from the scoring of the winning domain.
          - Tie-break via scores; score ≥ LOW_CONF_THRESHOLD considered
            confident, below it sets needs_clarification flag.
        """
        r = request.lower()
        scores = self._score_domains(request)

        # 1. React Native
        if wb_match_any(self._RN_KEYWORDS, r):
            return "react_native", min(scores.get("react_native", 0.0) + 0.5, 1.0)

        # 2. Flutter
        if wb_match_any(DOMAIN_FLUTTER_KEYWORDS, r):
            return "flutter", min(scores.get("flutter", 0.0) + 0.4, 1.0)

        # 3. Writing
        if self._is_writing_request(request):
            return "writing", min(scores.get("writing", 0.0) + 0.4, 1.0)

        # 4. ML
        if wb_match_any(DOMAIN_ML_KEYWORDS, r):
            return "ml", min(scores.get("ml", 0.0) + 0.4, 1.0)

        # 5. Data
        if wb_match_any(DOMAIN_DATA_KEYWORDS, r):
            return "data", min(scores.get("data", 0.0) + 0.3, 1.0)

        # 5b. Backend — explicit check via score so it fires without DOMAIN_STRATEGY_KEYWORDS
        backend_raw = sum(w for kw, w in self._DOMAIN_SIGNALS["backend"] if kw in r)
        if backend_raw >= 0.3:
            return "backend", min(backend_raw / 2.0, 0.95)

        # 6. Strategy — tie-break by scores
        if wb_match_any(DOMAIN_STRATEGY_KEYWORDS, r):
            # Check if a more specific domain has a strong score
            specific_domains = ["backend", "web", "devops", "data", "ml", "writing"]
            best_specific = max(specific_domains, key=lambda d: scores.get(d, 0.0))
            best_score    = scores.get(best_specific, 0.0)
            if best_score >= 0.35:
                domain_map = {
                    "writing": "writing",
                    "ml":      "ml",
                    "data":    "data",
                    "devops":  "strategy",    # devops → strategy engine for now
                    "backend": "backend",
                    "web":     "strategy",
                }
                mapped = domain_map.get(best_specific, "strategy")
                return mapped, best_score

            return "strategy", max(scores.get("strategy", 0.0), 0.2)

        # Pure tie-break: no keywords matched at all
        best_domain = max(scores, key=scores.get)
        best_score  = scores[best_domain]
        if best_score >= LOW_CONF_THRESHOLD:
            return best_domain, best_score

        # Nothing matched confidently → strategy fallback, low confidence
        return "strategy", max(best_score, 0.05)

    def classify_domain(self, request: str) -> str:
        """Public wrapper — returns domain only (backward compatible)."""
        domain, _ = self._classify_with_confidence(request)
        return domain

    # ── Complexity detection ──────────────────────────────────

    def detect_complexity(self, request: str) -> str:
        r = request.lower()
        if len(request) > 300 and any(
            kw in r for kw in (
                "section", "q1", "q2", "q3", "q4", "strategy",
                "comprehensive", "plan", "executive", "kpi",
            )
        ):
            return "complex"
        if wb_match_any(self._COMPLEX_KEYWORDS, r):
            return "complex"
        if wb_match_any(self._SIMPLE_KEYWORDS, r):
            return "simple"
        return "moderate"

    # ── Engine mapping ────────────────────────────────────────

    def _select_engine(self, domain: str) -> str:
        return {
            "flutter":      "crewai_turbo",
            "react_native": "crewai_turbo",
            "ml":           "langgraph_mini",
            "data":         "langgraph_mini",
            "writing":      "writing_v1",
            "strategy":     "langgraph_strategic",
        }.get(domain, "langgraph_strategic")

    # ── Console banner ────────────────────────────────────────

    def _announce(
        self,
        domain:          str,
        complexity:      str,
        engine:          str,
        pipeline:        str,
        profile:         ProjectProfile,
        confidence:      float = 1.0,
        writing_forced:  bool  = False,
    ) -> None:
        conf_pct = f"{confidence * 100:.0f}%"
        # Colour confidence: green ≥ 60%, yellow 30-59%, red < 30%
        if confidence >= 0.6:
            conf_str = f"[green]{conf_pct}[/green]"
        elif confidence >= LOW_CONF_THRESHOLD:
            conf_str = f"[yellow]{conf_pct}[/yellow]"
        else:
            conf_str = f"[red]{conf_pct} ⚠ low confidence[/red]"

        t = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        t.add_column(style="bold cyan", width=18)
        t.add_column(style="white")
        t.add_row("Domain",     domain + (" [dim](writing override)[/dim]"
                                          if writing_forced else ""))
        t.add_row("Confidence", conf_str)
        t.add_row("Complexity", complexity)
        t.add_row("Engine",     engine)
        t.add_row("Pipeline",   pipeline)
        t.add_row("Project",    profile.label)
        t.add_row("Language",   profile.language or "—")
        t.add_row("Framework",  profile.framework or "None detected")
        t.add_row("Database",   profile.database  or "None")

        border = "bright_magenta" if confidence >= LOW_CONF_THRESHOLD else "yellow"
        console.print(
            Panel(t, title="Master Router", border_style=border)
        )

        if confidence < LOW_CONF_THRESHOLD:
            console.print(
                "[yellow]⚠  Low-confidence routing — consider adding more detail "
                "to your request (framework, language, goal).[/yellow]"
            )

        print_ram_status()

    # ── Main entry ────────────────────────────────────────────

    def route(
        self,
        request:    str,
        mode:       str = "new",
        output_dir: str = "",
    ) -> RouterResult:

        domain, confidence   = self._classify_with_confidence(request)
        complexity           = self.detect_complexity(request)
        engine               = self._select_engine(domain)
        pipeline             = select_pipeline(domain, complexity, mode)
        profile              = analyze_request(request)
        profile.output_dir   = output_dir
        writing_forced       = domain == "writing"
        needs_clarification  = confidence < LOW_CONF_THRESHOLD

        self._announce(
            domain, complexity, engine, pipeline, profile,
            confidence=confidence,
            writing_forced=writing_forced,
        )

        console.print("[dim]Unloading models...[/dim]")
        freed = unload_all_models()
        if freed:
            console.print(f"[dim]  → {freed:.1f} GB freed[/dim]")

        print_ram_status()

        # ── Engine dispatch ───────────────────────────────────
        raw: dict = {}
        with Timer() as t:
            try:

                if domain in {"flutter", "react_native"}:
                    from engines.flutter_engine.entry import run_flutter_engine
                    raw = run_flutter_engine(
                        request    = request,
                        mode       = mode,
                        complexity = complexity,
                        pipeline   = pipeline,
                        output_dir = output_dir,
                        profile    = profile,
                    )

                elif domain in {"data", "ml"}:
                    from engines.data_engine.entry import run_data_engine
                    raw = run_data_engine(
                        request    = request,
                        mode       = mode,
                        output_dir = output_dir,
                        profile    = profile,
                        engine     = engine,
                    )

                elif domain == "writing":
                    console.print(
                        "[dim]Writing/document request → strategy engine[/dim]"
                    )
                    from engines.strategy_engine.entry import run_strategy_engine
                    raw = run_strategy_engine(
                        request    = request,
                        mode       = mode,
                        output_dir = output_dir,
                        profile    = profile,
                        engine     = engine,
                    )

                else:
                    # strategy, backend, web, CLI, fullstack, docs
                    from engines.strategy_engine.entry import run_strategy_engine
                    raw = run_strategy_engine(
                        request    = request,
                        mode       = mode,
                        output_dir = output_dir,
                        profile    = profile,
                        engine     = engine,
                    )

            except KeyboardInterrupt:
                console.print("\n[yellow]Pipeline interrupted by user.[/yellow]")
                raw = {
                    "done":          False,
                    "build_status":  "interrupted",
                    "quality_score": 0,
                    "iteration":     0,
                    "files_written": [],
                    "errors":        ["Pipeline stopped by user (KeyboardInterrupt)"],
                }

            except Exception as e:
                append_failure(
                    domain       = domain,
                    errors       = [str(e)],
                    reason       = f"{type(e).__name__}: {str(e)[:200]}",
                    iteration    = 0,
                    project_path = output_dir,
                )
                raise RuntimeError(
                    f"[{engine}] Pipeline failed on domain='{domain}' "
                    f"mode='{mode}'\nOriginal error: {e}"
                ) from e

        # ── Save success lesson ───────────────────────────────
        if raw.get("done") and raw.get("files_written"):
            append_lesson(
                domain       = domain,
                errors       = raw.get("errors", []),
                fixed_files  = raw.get("files_written", []),
                iteration    = raw.get("iteration", 0),
                project_path = output_dir,
            )

        # ── Build result ──────────────────────────────────────
        return RouterResult(
            domain               = domain,
            complexity           = complexity,
            engine               = raw.get("engine",          engine),
            pipeline             = pipeline,
            project              = profile,
            done                 = raw.get("done",            False),
            build_status         = raw.get("build_status",    ""),
            quality_score        = raw.get("quality_score",   0),
            iteration            = raw.get("iteration",       0),
            elapsed_secs         = t.elapsed,
            files_written        = raw.get("files_written",   []),
            errors               = raw.get("errors",          []),
            marketing_output     = raw.get("marketing_output",""),
            doc_output           = raw.get("doc_output",      ""),
            review_notes         = raw.get("review_notes",    ""),
            raw_state            = raw,
            test_status          = raw.get("test_status",     ""),
            tokens_used          = raw.get("tokens_used",     0),
            model_used           = raw.get("model_used",      ""),
            cost_estimate        = raw.get("cost_estimate",   0.0),
            # v4.0
            confidence           = confidence,
            needs_clarification  = needs_clarification,
        )