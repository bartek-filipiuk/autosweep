"""Tests for v2/recommender.py — ModuleRecommender."""

from __future__ import annotations

from autosweep.v2.parser import V2Finding
from autosweep.v2.recommender import ModuleRecommender


def _make_finding(
    category: str = "auth",
    severity: str = "HIGH",
    exploit_steps: list[str] | None = None,
    file: str = "app.py",
    line: int | None = None,
    recommendation: str = "",
    **kwargs,
) -> V2Finding:
    defaults = {
        "id": "F1",
        "title": "Test finding",
    }
    defaults.update(kwargs)
    return V2Finding(
        category=category,
        severity=severity,
        file=file,
        line=line,
        recommendation=recommendation,
        exploit_steps=exploit_steps or [],
        **defaults,
    )


class TestModuleRecommender:
    def test_finding_with_checker_produces_run_checker(self):
        """Finding with category 'config' has a checker (security_headers)."""
        finding = _make_finding(category="config", id="F1")
        recommender = ModuleRecommender()
        plan = recommender.recommend([finding])

        checker_actions = plan.checker_actions
        assert len(checker_actions) >= 1
        assert any(a.module == "security_headers" for a in checker_actions)

    def test_finding_with_file_line_recommendation_produces_fix(self):
        """Finding with file + line + recommendation -> autoresearch_target."""
        finding = _make_finding(
            category="auth", file="auth.py", line=42,
            recommendation="Use secure comparison", id="F1",
        )
        recommender = ModuleRecommender()
        plan = recommender.recommend([finding])

        fix_actions = plan.fix_actions
        assert len(fix_actions) == 1
        assert fix_actions[0].action_type == "autoresearch_target"
        assert fix_actions[0].auto_fixable is True

    def test_finding_with_exploit_steps_produces_test(self):
        """Finding with exploit steps -> generate_test."""
        finding = _make_finding(
            category="auth",
            exploit_steps=["step 1", "step 2"],
            id="F1",
        )
        recommender = ModuleRecommender()
        plan = recommender.recommend([finding])

        test_actions = plan.test_actions
        assert len(test_actions) == 1
        assert test_actions[0].action_type == "generate_test"
        assert test_actions[0].module == "adversarial"

    def test_finding_with_nothing_produces_manual_review(self):
        """Finding with no checker, no exploit steps, no file:line -> manual_review."""
        finding = _make_finding(
            category="dependency",  # no checker for dependency
            file="requirements.txt",
            id="F1",
        )
        recommender = ModuleRecommender()
        plan = recommender.recommend([finding])

        manual_actions = plan.manual_actions
        assert len(manual_actions) == 1
        assert manual_actions[0].action_type == "manual_review"

    def test_actions_sorted_by_priority_critical_first(self):
        """CRITICAL findings should come before LOW findings."""
        findings = [
            _make_finding(severity="LOW", id="F1", category="dependency", file="req.txt"),
            _make_finding(severity="CRITICAL", id="F2", category="dependency", file="req2.txt"),
            _make_finding(severity="MEDIUM", id="F3", category="dependency", file="req3.txt"),
        ]
        recommender = ModuleRecommender()
        plan = recommender.recommend(findings)

        priorities = [a.priority for a in plan.actions]
        assert priorities == sorted(priorities)

    def test_gaps_included_in_plan(self):
        """Findings in categories without checkers should show up as gaps."""
        findings = [
            _make_finding(category="rate-limit", id="F1"),
            _make_finding(category="config", id="F2"),
        ]
        recommender = ModuleRecommender()
        plan = recommender.recommend(findings)

        assert "rate-limit" in plan.new_modules_needed

    def test_budget_estimation_with_fix_and_test(self):
        """Budget should account for fix (3) and test (1) actions."""
        finding = _make_finding(
            category="auth",
            file="auth.py",
            line=10,
            recommendation="fix it",
            exploit_steps=["step 1"],
            id="F1",
        )
        recommender = ModuleRecommender()
        plan = recommender.recommend([finding])

        # 3 for fix + 1 for test = 4, max(4, 1) = 4
        assert plan.estimated_budget >= 4

    def test_budget_at_least_finding_count(self):
        """Estimated budget should be at least len(findings)."""
        findings = [
            _make_finding(category="dependency", id="F1", file="a.txt"),
            _make_finding(category="dependency", id="F2", file="b.txt"),
            _make_finding(category="dependency", id="F3", file="c.txt"),
        ]
        recommender = ModuleRecommender()
        plan = recommender.recommend(findings)

        assert plan.estimated_budget >= len(findings)

    def test_multiple_checkers_for_category(self):
        """If multiple checkers cover a category, all should be included."""
        # rate-limit has rate_limiting checker
        finding = _make_finding(category="rate-limit", id="F1")
        recommender = ModuleRecommender()
        plan = recommender.recommend([finding])

        checker_actions = plan.checker_actions
        checker_modules = {a.module for a in checker_actions}
        assert "rate_limiting" in checker_modules

    def test_empty_findings(self):
        """Empty findings should produce empty plan."""
        recommender = ModuleRecommender()
        plan = recommender.recommend([])

        assert plan.actions == []
        assert plan.new_modules_needed == []
        assert plan.estimated_budget == 0

    def test_finding_with_all_features(self):
        """Finding with checker + file:line + exploit steps gets multiple actions."""
        finding = _make_finding(
            category="config",  # has security_headers checker
            file="settings.py",
            line=10,
            recommendation="add HSTS",
            exploit_steps=["step 1"],
            id="F1",
        )
        recommender = ModuleRecommender()
        plan = recommender.recommend([finding])

        action_types = {a.action_type for a in plan.actions}
        assert "run_checker" in action_types
        assert "autoresearch_target" in action_types
        assert "generate_test" in action_types
        assert "manual_review" not in action_types
