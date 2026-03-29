"""Module recommender — suggest Autosweep actions based on V2 findings."""

from __future__ import annotations

import logging

from autosweep.checkers.registry import get_checkers_for_category
from autosweep.v2.actions import V2Action, V2ActionPlan
from autosweep.v2.mapper import identify_gaps
from autosweep.v2.parser import V2Finding

log = logging.getLogger(__name__)

_SEVERITY_PRIORITY = {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 4}


class ModuleRecommender:
    """Recommend Autosweep modules and actions based on V2 findings."""

    def recommend(self, findings: list[V2Finding]) -> V2ActionPlan:
        """Generate an action plan for the given V2 findings.

        For each finding:
        1. If a checker covers its category -> run_checker
        2. If finding has file:line + recommendation -> autoresearch_target (if auto_fix)
        3. If finding has exploit steps -> generate_test
        4. Otherwise -> manual_review

        Actions are sorted by priority (severity).
        """
        actions: list[V2Action] = []
        budget = 0

        for finding in findings:
            priority = _SEVERITY_PRIORITY.get(finding.severity.upper(), 4)

            # Check if we have a checker for this category
            checkers = get_checkers_for_category(finding.category)
            if checkers:
                for checker in checkers:
                    actions.append(
                        V2Action(
                            finding_id=finding.id,
                            action_type="run_checker",
                            description=f"Run {checker.name} checker for: {finding.title}",
                            module=checker.name,
                            priority=priority,
                            auto_fixable=checker.can_auto_fix(),
                        )
                    )

            # If we have file + line + recommendation -> can target autoresearch
            if finding.file and finding.line and finding.recommendation:
                actions.append(
                    V2Action(
                        finding_id=finding.id,
                        action_type="autoresearch_target",
                        description=f"Auto-fix: {finding.title} at {finding.file}:{finding.line}",
                        module="autoresearch",
                        priority=priority,
                        auto_fixable=True,
                    )
                )
                budget += 3  # estimate 3 experiments per targeted fix

            # If we have exploit steps -> generate test
            if finding.exploit_steps:
                actions.append(
                    V2Action(
                        finding_id=finding.id,
                        action_type="generate_test",
                        description=f"Generate exploit test for: {finding.title}",
                        module="adversarial",
                        priority=priority,
                    )
                )
                budget += 1

            # If nothing else matched
            if not checkers and not finding.exploit_steps and not (finding.file and finding.line):
                actions.append(
                    V2Action(
                        finding_id=finding.id,
                        action_type="manual_review",
                        description=f"Manual review needed: {finding.title}",
                        module="none",
                        priority=priority,
                    )
                )

        # Sort by priority (lower = higher priority)
        actions.sort(key=lambda a: (a.priority, a.action_type))

        gaps = identify_gaps(findings)

        return V2ActionPlan(
            actions=actions,
            new_modules_needed=gaps,
            estimated_budget=max(budget, len(findings)),
        )
