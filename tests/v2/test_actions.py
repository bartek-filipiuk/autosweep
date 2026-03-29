"""Tests for v2/actions.py — V2Action and V2ActionPlan dataclasses."""

from __future__ import annotations

from autosweep.v2.actions import V2Action, V2ActionPlan


def _make_action(action_type: str, **kwargs) -> V2Action:
    defaults = {
        "finding_id": "F1",
        "description": "test action",
        "module": "test",
        "priority": 2,
    }
    defaults.update(kwargs)
    return V2Action(action_type=action_type, **defaults)


class TestV2Action:
    def test_creation(self):
        action = V2Action(
            finding_id="F1",
            action_type="run_checker",
            description="Run checker for SQL injection",
            module="security_headers",
            priority=1,
        )
        assert action.finding_id == "F1"
        assert action.action_type == "run_checker"
        assert action.module == "security_headers"
        assert action.priority == 1
        assert action.auto_fixable is False

    def test_auto_fixable_default(self):
        action = _make_action("run_checker")
        assert action.auto_fixable is False

    def test_auto_fixable_explicit(self):
        action = _make_action("autoresearch_target", auto_fixable=True)
        assert action.auto_fixable is True


class TestV2ActionPlan:
    def test_empty_plan(self):
        plan = V2ActionPlan()
        assert plan.actions == []
        assert plan.new_modules_needed == []
        assert plan.estimated_budget == 0

    def test_checker_actions_property(self):
        plan = V2ActionPlan(actions=[
            _make_action("run_checker", finding_id="F1"),
            _make_action("generate_test", finding_id="F2"),
            _make_action("run_checker", finding_id="F3"),
        ])
        result = plan.checker_actions
        assert len(result) == 2
        assert all(a.action_type == "run_checker" for a in result)

    def test_test_actions_property(self):
        plan = V2ActionPlan(actions=[
            _make_action("generate_test", finding_id="F1"),
            _make_action("run_checker", finding_id="F2"),
            _make_action("generate_test", finding_id="F3"),
        ])
        result = plan.test_actions
        assert len(result) == 2
        assert all(a.action_type == "generate_test" for a in result)

    def test_fix_actions_property(self):
        plan = V2ActionPlan(actions=[
            _make_action("autoresearch_target", finding_id="F1"),
            _make_action("run_checker", finding_id="F2"),
        ])
        result = plan.fix_actions
        assert len(result) == 1
        assert result[0].action_type == "autoresearch_target"

    def test_manual_actions_property(self):
        plan = V2ActionPlan(actions=[
            _make_action("manual_review", finding_id="F1"),
            _make_action("manual_review", finding_id="F2"),
            _make_action("run_checker", finding_id="F3"),
        ])
        result = plan.manual_actions
        assert len(result) == 2
        assert all(a.action_type == "manual_review" for a in result)

    def test_all_properties_disjoint(self):
        plan = V2ActionPlan(actions=[
            _make_action("run_checker", finding_id="F1"),
            _make_action("generate_test", finding_id="F2"),
            _make_action("autoresearch_target", finding_id="F3"),
            _make_action("manual_review", finding_id="F4"),
        ])
        total = (
            len(plan.checker_actions)
            + len(plan.test_actions)
            + len(plan.fix_actions)
            + len(plan.manual_actions)
        )
        assert total == len(plan.actions)

    def test_new_modules_needed(self):
        plan = V2ActionPlan(new_modules_needed=["rate-limit", "config"])
        assert plan.new_modules_needed == ["rate-limit", "config"]

    def test_estimated_budget(self):
        plan = V2ActionPlan(estimated_budget=15)
        assert plan.estimated_budget == 15
