# tests/test_routing.py — Routing Accuracy Tests
#
# Covers:
#   - master_router.MasterRouter.classify_domain()
#   - master_router.RouterResult fields (confidence, needs_clarification)
#   - project_detector.detect_project()
#   - project_detector._needs_local_db()
#
# Run:
#   pytest tests/test_routing.py -v
#   pytest tests/test_routing.py -v --tb=short   # compact output
#
# Target: >= 80% routing accuracy (asserted at module level)
# ============================================================
from __future__ import annotations

import sys
import os
import pytest

# ── Ensure project root is on sys.path ───────────────────────
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


# ══════════════════════════════════════════════════════════════
# IMPORTS
# ══════════════════════════════════════════════════════════════

from meta_orchestrator.master_router import MasterRouter, RouterResult        # noqa: E402
from core.project_detector import analyze_request as detect_project, _needs_local_db  # noqa: E402

router = MasterRouter()


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def classify(request: str) -> str:
    """Return just the domain string for a request."""
    return router.classify_domain(request)


def route(request: str) -> RouterResult:
    """Return full RouterResult for a request."""
    return router.route(request)


# ══════════════════════════════════════════════════════════════
# 5.1.1 — MASTER ROUTER: domain classification
# ══════════════════════════════════════════════════════════════

class TestMasterRouterFlutter:
    """Flutter domain detection."""

    def test_flutter_explicit(self):
        assert classify("Build a Flutter app") == "flutter"

    def test_flutter_dart(self):
        assert classify("Write a Dart class for user authentication") == "flutter"

    def test_flutter_mobile_widget(self):
        assert classify("Create a StatefulWidget with bottom navigation bar") == "flutter"

    def test_flutter_pubspec(self):
        assert classify("Fix pubspec.yaml dependencies error") == "flutter"

    def test_flutter_hive(self):
        assert classify("Add Hive local database to Flutter app") == "flutter"

    def test_flutter_riverpod(self):
        assert classify("Implement Riverpod state management in Flutter") == "flutter"


class TestMasterRouterReactNative:
    """React Native domain detection."""

    def test_rn_explicit(self):
        assert classify("Build a React Native app") == "react_native"

    def test_rn_expo(self):
        assert classify("Create Expo app with navigation") == "react_native"

    def test_rn_metro(self):
        assert classify("Fix Metro bundler error in RN project") == "react_native"


class TestMasterRouterBackend:
    """Backend domain detection."""

    def test_backend_fastapi(self):
        assert classify("Build a FastAPI REST API with PostgreSQL") == "backend"

    def test_backend_django(self):
        assert classify("Create Django app with user auth") == "backend"

    def test_backend_nodejs(self):
        assert classify("Build a Node.js Express REST API") == "backend"

    def test_backend_api(self):
        assert classify("Create REST endpoints for user management") == "backend"


class TestMasterRouterData:
    """Data/analytics domain detection."""

    def test_data_pipeline(self):
        assert classify("Build a data pipeline with pandas and ETL") == "data"

    def test_data_spark(self):
        assert classify("Create a PySpark job to process CSV files") == "data"

    def test_data_sql(self):
        assert classify("Write SQL queries for analytics dashboard") == "data"


class TestMasterRouterML:
    """ML domain detection."""

    def test_ml_pytorch(self):
        assert classify("Train a PyTorch image classification model") == "ml"

    def test_ml_sklearn(self):
        assert classify("Build a scikit-learn classification pipeline") == "ml"

    def test_ml_transformer(self):
        assert classify("Fine-tune a transformer for text classification") == "ml"


class TestMasterRouterWriting:
    """Writing/docs domain detection."""

    def test_writing_readme(self):
        assert classify("Write a README for my project") == "writing"

    def test_writing_docs(self):
        assert classify("Generate API documentation for this module") == "writing"

    def test_writing_report(self):
        assert classify("Write a technical report on system architecture") == "writing"


class TestMasterRouterStrategy:
    """Strategy/fullstack fallback domain."""

    def test_strategy_generic(self):
        result = classify("Build a todo app")
        assert result in ("strategy", "backend", "flutter", "web")

    def test_strategy_web(self):
        result = classify("Create a web application")
        assert result in ("strategy", "web", "backend", "frontend")


# ══════════════════════════════════════════════════════════════
# 5.1.2 — MASTER ROUTER: RouterResult fields
# ══════════════════════════════════════════════════════════════

class TestRouterResult:
    """RouterResult confidence + needs_clarification fields."""

    def test_result_has_domain(self):
        result = route("Build a Flutter app")
        assert hasattr(result, "domain")
        assert result.domain == "flutter"

    def test_result_has_confidence(self):
        result = route("Build a Flutter app")
        assert hasattr(result, "confidence")
        assert 0.0 <= result.confidence <= 1.0

    def test_result_high_confidence_clear_request(self):
        result = route("Build a Flutter app with Riverpod and Hive database")
        assert result.confidence >= 0.5, (
            f"Expected high confidence for clear Flutter request, got {result.confidence}"
        )

    def test_result_has_needs_clarification(self):
        result = route("Build a Flutter app")
        assert hasattr(result, "needs_clarification")
        assert isinstance(result.needs_clarification, bool)

    def test_result_low_confidence_ambiguous(self):
        result = route("Build something nice")
        # Ambiguous request should either have low confidence or needs_clarification
        assert result.confidence < 0.8 or result.needs_clarification

    def test_result_no_clarification_for_clear_request(self):
        result = route("Build a Flutter e-commerce app with BLoC state management")
        assert not result.needs_clarification, (
            f"Clear Flutter request should not need clarification, "
            f"got needs_clarification=True with confidence={result.confidence}"
        )

    def test_result_domain_matches_classify(self):
        request = "Train a PyTorch neural network"
        assert route(request).domain == classify(request)


# ══════════════════════════════════════════════════════════════
# 5.1.3 — PROJECT DETECTOR: detect_project()
# ══════════════════════════════════════════════════════════════

class TestProjectDetectorFlutter:
    """Flutter project detection."""

    def test_flutter_basic(self):
        p = detect_project("Build a Flutter weather app")
        assert p.project_type == "flutter"

    def test_flutter_has_validate_cmd(self):
        p = detect_project("Build a Flutter app")
        assert "flutter" in p.validate_cmd.lower()

    def test_flutter_package_name(self):
        p = detect_project("Build a Flutter app called WeatherPlus")
        assert p.package_name
        assert p.package_name.islower() or "_" in p.package_name

    def test_flutter_no_hive_by_default(self):
        """Hive should NOT be injected unless request asks for local DB."""
        p = detect_project("Build a simple Flutter counter app")
        # Should not force-add hive unless explicitly requested
        checklist_str = " ".join(p.checklist).lower()
        # It's acceptable if hive is absent for a simple app
        assert "hive" not in checklist_str or "database" in "Build a simple Flutter counter app".lower()

    def test_flutter_hive_when_requested(self):
        """Hive SHOULD be added when local storage is explicitly requested."""
        p = detect_project("Build a Flutter app with local database storage")
        checklist_str = " ".join(p.checklist).lower()
        deps_str      = " ".join(p.dependencies).lower()
        assert "hive" in checklist_str or "hive" in deps_str or "sqflite" in deps_str


class TestProjectDetectorPython:
    """Python/FastAPI project detection."""

    def test_python_fastapi(self):
        p = detect_project("Build a FastAPI REST API")
        assert p.project_type in ("python", "fastapi", "backend")

    def test_python_has_run_cmd(self):
        p = detect_project("Build a FastAPI service")
        assert p.validate_cmd or p.install_cmd

    def test_python_framework(self):
        p = detect_project("Create a Django web application")
        assert p.framework in ("django", "fastapi", "python", "flask") or \
               "python" in p.project_type.lower()


class TestProjectDetectorReactNative:
    """React Native project detection."""

    def test_rn_detection(self):
        p = detect_project("Build a React Native iOS app")
        assert p.project_type in ("react_native", "mobile", "react native")

    def test_rn_package_name(self):
        p = detect_project("Build a React Native app called MyStore")
        assert p.package_name


# ══════════════════════════════════════════════════════════════
# 5.1.4 — PROJECT DETECTOR: _needs_local_db()
# ══════════════════════════════════════════════════════════════

class TestNeedsLocalDb:
    """_needs_local_db() keyword matching."""

    def test_local_db_sqlite(self):
        assert _needs_local_db("Build an app with SQLite storage")

    def test_local_db_hive(self):
        assert _needs_local_db("Use Hive for offline data persistence")

    def test_local_db_offline(self):
        assert _needs_local_db("App works offline and syncs when online")

    def test_local_db_cache(self):
        assert _needs_local_db("Cache user data locally on device")

    def test_local_db_persist(self):
        assert _needs_local_db("Persist user preferences between sessions")

    def test_local_db_no_match_simple(self):
        assert not _needs_local_db("Build a simple counter app")

    def test_local_db_no_match_api_only(self):
        assert not _needs_local_db("Fetch data from REST API and display in list")

    def test_local_db_no_match_empty(self):
        assert not _needs_local_db("")


# ══════════════════════════════════════════════════════════════
# 5.1.5 — ACCURACY SUMMARY
# Collects all classification cases and computes overall accuracy.
# Runs at collection time — prints a summary regardless of pass/fail.
# ══════════════════════════════════════════════════════════════

# Ground-truth dataset: (request, expected_domain)
CLASSIFICATION_CASES: list[tuple[str, str]] = [
    # Flutter
    ("Build a Flutter weather app",                               "flutter"),
    ("Create a StatefulWidget with tab bar",                      "flutter"),
    ("Fix pubspec.yaml dependency conflict",                      "flutter"),
    ("Implement BLoC in Flutter",                                 "flutter"),
    ("Flutter app with Riverpod state management",                "flutter"),
    ("Write a Dart data class",                                   "flutter"),
    # React Native
    ("Build a React Native app",                                  "react_native"),
    ("Create an Expo app with navigation",                        "react_native"),
    # Backend
    ("Build a FastAPI REST API with auth",                        "backend"),
    ("Create Django app with PostgreSQL",                         "backend"),
    ("Node.js Express server with JWT",                           "backend"),
    ("Build REST endpoints for CRUD operations",                  "backend"),
    # Data
    ("Build a data pipeline with pandas",                         "data"),
    ("PySpark ETL job for CSV files",                             "data"),
    ("Create a data warehouse schema",                            "data"),
    # ML
    ("Train a PyTorch image classifier",                          "ml"),
    ("Build scikit-learn classification pipeline",                "ml"),
    ("Fine-tune transformer for NLP",                             "ml"),
    # Writing
    ("Write a README for the project",                            "writing"),
    ("Generate API documentation",                                "writing"),
    ("Write a technical spec document",                           "writing"),
]

TARGET_ACCURACY = 0.80


def test_overall_classification_accuracy():
    """Assert that domain classification accuracy meets the 80% target."""
    correct = 0
    failures = []

    for request, expected in CLASSIFICATION_CASES:
        got = classify(request)
        if got == expected:
            correct += 1
        else:
            failures.append((request, expected, got))

    total    = len(CLASSIFICATION_CASES)
    accuracy = correct / total

    # Print report regardless of outcome
    print(f"\n{'─'*60}")
    print(f"  Classification accuracy: {correct}/{total} = {accuracy:.0%}")
    print(f"  Target:                  {TARGET_ACCURACY:.0%}")
    if failures:
        print(f"\n  Failures ({len(failures)}):")
        for req, exp, got in failures:
            print(f"    ✗  expected={exp:<15} got={got:<15}  request={req[:50]!r}")
    else:
        print("  All cases passed ✅")
    print(f"{'─'*60}\n")

    assert accuracy >= TARGET_ACCURACY, (
        f"Classification accuracy {accuracy:.0%} is below target {TARGET_ACCURACY:.0%}. "
        f"Failures: {failures}"
    )