"""V2 action definitions — what Autosweep can do with V2 findings."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class V2Action:
    """A recommended action based on a V2 finding."""

    finding_id: str
    action_type: str  # "run_checker", "generate_test", "autoresearch_target", "manual_review"
    description: str
    module: str  # checker name or "adversarial"
    priority: int  # 1=highest (CRITICAL), 4=lowest (LOW)
    auto_fixable: bool = False


@dataclass
class V2ActionPlan:
    """Complete action plan for V2 findings."""

    actions: list[V2Action] = field(default_factory=list)
    new_modules_needed: list[str] = field(default_factory=list)
    estimated_budget: int = 0

    @property
    def checker_actions(self) -> list[V2Action]:
        return [a for a in self.actions if a.action_type == "run_checker"]

    @property
    def test_actions(self) -> list[V2Action]:
        return [a for a in self.actions if a.action_type == "generate_test"]

    @property
    def fix_actions(self) -> list[V2Action]:
        return [a for a in self.actions if a.action_type == "autoresearch_target"]

    @property
    def manual_actions(self) -> list[V2Action]:
        return [a for a in self.actions if a.action_type == "manual_review"]
