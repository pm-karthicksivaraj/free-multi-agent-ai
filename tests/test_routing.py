import pytest
from unittest.mock import patch
from meta_orchestrator.langgraph_engine import (
    N, RetryPolicy,
    route_after_router, route_after_analyze, route_after_debugger,
    route_after_self_eval, route_after_planner, route_after_human_review,
)

FULL_ACTIVE = {n.value for n in N}

# ── helpers ──────────────────────────────────────────────────
def state(**kwargs):
    return {"active_nodes": sorted(FULL_ACTIVE), **kwargs}

# ── route_after_router ───────────────────────────────────────
class TestRouteAfterRouter:
    def test_content_pipeline_goes_to_doc(self):
        s = state(pipeline="content_engine")
        assert route_after_router(s, FULL_ACTIVE) == N.DOC

    def test_hitl_goes_to_human_review(self):
        s = state(high_stakes_hitl=True, hitl_approved=False)
        assert route_after_router(s, FULL_ACTIVE) == N.HUMAN_REVIEW

    def test_marketing_category(self):
        s = state(request_category="marketing")
        assert route_after_router(s, FULL_ACTIVE) == N.MARKETING

    def test_new_mode_goes_to_product(self):
        s = state(mode="new", request_category="general", request="build a flutter app")
        assert route_after_router(s, FULL_ACTIVE) == N.PRODUCT

    def test_fix_mode_goes_to_planner(self):
        s = state(mode="fix", request_category="general", request="fix bug")
        assert route_after_router(s, FULL_ACTIVE) == N.PLANNER

    def test_fix_mode_no_planner_goes_to_debugger(self):
        active = FULL_ACTIVE - {N.PLANNER}
        s = state(mode="fix", request_category="general", request="fix bug")
        assert route_after_router(s, active) == N.DEBUGGER

    def test_retry_selects_node_coder_for_node_engine(self):
        s = state(engine="node_engine")
        with patch("meta_orchestrator.langgraph_engine._real_route_after_self_eval",
                   return_value="self_eval_retry"):
            assert route_after_self_eval(s, FULL_ACTIVE) == N.NODE_CODER

    def test_retry_selects_devops_coder_for_devops_engine(self):
        s = state(engine="devops_engine")
        with patch("meta_orchestrator.langgraph_engine._real_route_after_self_eval",
                   return_value="self_eval_retry"):
            assert route_after_self_eval(s, FULL_ACTIVE) == N.DEVOPS_CODER


    @pytest.mark.parametrize("cat,expected", [
        ("sales",    N.SALES),
        ("finance",  N.FINANCE),
        ("hr",       N.HR),
        ("devops",   N.DEVOPS),
        ("qa_testing", N.QA),
    ])
    def test_category_map(self, cat, expected):
        s = state(request_category=cat)
        assert route_after_router(s, FULL_ACTIVE) == expected


# ── route_after_analyze ──────────────────────────────────────
class TestRouteAfterAnalyze:
    def test_no_errors_goes_to_review(self):
        s = state(errors=[], quality_score=9.0)
        assert route_after_analyze(s, FULL_ACTIVE) == N.REVIEW

    def test_no_errors_no_review_goes_to_doc(self):
        active = FULL_ACTIVE - {N.REVIEW, N.SECURITY}
        s = state(errors=[])
        assert route_after_analyze(s, active) == N.DOC

    def test_exhausted_goes_to_failed(self):
        s = state(errors=["e1"], iteration=5, max_iterations=5)
        assert route_after_analyze(s, FULL_ACTIVE) == N.FAILED

    def test_stagnated_goes_to_autogen(self):
        s = state(errors=["e1"], iteration=2, max_iterations=5,
                  error_hash="abc", prev_error_hash="abc")
        assert route_after_analyze(s, FULL_ACTIVE) == N.AUTOGEN

    def test_with_errors_goes_to_debugger(self):
        s = state(errors=["e1"], iteration=1, max_iterations=5,
                  error_hash="xyz", prev_error_hash="other")
        assert route_after_analyze(s, FULL_ACTIVE) == N.DEBUGGER


# ── route_after_debugger ─────────────────────────────────────
class TestRouteAfterDebugger:
    def test_exhausted_goes_to_failed(self):
        s = state(iteration=5, max_iterations=5)
        assert route_after_debugger(s, FULL_ACTIVE) == N.FAILED

    def test_debug_stuck_goes_to_autogen(self):
        s = state(iteration=2, max_iterations=5, build_status="debug_stuck")
        assert route_after_debugger(s, FULL_ACTIVE) == N.AUTOGEN

    def test_stagnated_goes_to_analyze(self):
        s = state(iteration=2, max_iterations=5, build_status="stagnated")
        assert route_after_debugger(s, FULL_ACTIVE) == N.ANALYZE

    def test_normal_goes_to_post_coder_hook(self):
        s = state(iteration=1, max_iterations=5, build_status="running")
        assert route_after_debugger(s, FULL_ACTIVE) == N.POST_CODER_HOOK


# ── route_after_self_eval ────────────────────────────────────
class TestRouteAfterSelfEval:
    def test_pass_high_quality_goes_to_qa(self):
        s = state(build_status="validated", errors=[], quality_mode="high")
        with patch("meta_orchestrator.langgraph_engine._real_route_after_self_eval",
                   return_value="self_eval_pass"):
            assert route_after_self_eval(s, FULL_ACTIVE) == N.QA

    def test_pass_standard_goes_to_analyze(self):
        s = state(build_status="validated", errors=[], quality_mode="standard")
        with patch("meta_orchestrator.langgraph_engine._real_route_after_self_eval",
                   return_value="self_eval_pass"):
            assert route_after_self_eval(s, FULL_ACTIVE) == N.ANALYZE

    def test_retry_selects_coder(self):
        s = state(engine="react_engine")
        with patch("meta_orchestrator.langgraph_engine._real_route_after_self_eval",
                   return_value="self_eval_retry"):
            assert route_after_self_eval(s, FULL_ACTIVE) == N.REACT_CODER


# ── RetryPolicy ──────────────────────────────────────────────
class TestRetryPolicy:
    def test_not_exhausted(self):
        p = RetryPolicy(max_iterations=5)
        assert p.can_retry({"iteration": 3}) is True

    def test_exhausted(self):
        p = RetryPolicy(max_iterations=5)
        assert p.exhausted({"iteration": 5}) is True

    def test_stagnated_same_hash(self):
        p = RetryPolicy()
        s = {"error_hash": "abc", "prev_error_hash": "abc"}
        assert p.is_stagnated(s) is True

    def test_not_stagnated_different_hash(self):
        p = RetryPolicy()
        s = {"error_hash": "abc", "prev_error_hash": "xyz"}
        assert p.is_stagnated(s) is False