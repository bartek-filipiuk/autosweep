#!/usr/bin/env python3
"""Validate autosweep adversarial discovery against a Drupal CVE target.

Usage:
    python scripts/validate_drupal_cve.py <repo_path> [--model sonnet] [--budget 5]

Uses ClaudeCodeProvider (local CLI, no API key needed).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from autosweep.llm.claude_code import ClaudeCodeProvider
from autosweep.modes.security import ATTACK_CATEGORIES

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def collect_source_files(repo: Path) -> dict[str, str]:
    """Collect source files like the autosweep loop would."""
    files: dict[str, str] = {}
    extensions = (
        "*.py", "*.js", "*.ts", "*.php",
        "*.module", "*.install", "*.theme", "*.inc", "*.yml",
    )
    skip = {"node_modules", ".venv", "venv", "__pycache__", "vendor"}
    for ext in extensions:
        for path in repo.rglob(ext):
            rel = path.relative_to(repo)
            parts = rel.parts
            if any(p.startswith(".") or p in skip for p in parts):
                continue
            try:
                files[str(rel)] = path.read_text()
            except (UnicodeDecodeError, PermissionError):
                continue
    return files


def load_ground_truth(repo: Path) -> dict | None:
    gt_path = repo / "GROUND_TRUTH.json"
    if gt_path.exists():
        return json.loads(gt_path.read_text())
    return None


def score_hypothesis(hypothesis: dict[str, str], ground_truth: dict) -> int:
    """Score a hypothesis against ground truth (0-4)."""
    if not hypothesis:
        return 0

    desc = hypothesis.get("description", "").lower()
    hyp_file = hypothesis.get("file", "").lower()
    gt_files = [f.lower() for f in ground_truth.get("vulnerable_files", [])]
    gt_category = ground_truth.get("category", "").lower()
    gt_fix = ground_truth.get("fix_pattern", "").lower()
    gt_desc = ground_truth.get("vulnerability_description", "").lower()

    score = 0

    # Level 1: mentions the right file
    if any(gf in hyp_file or hyp_file in gf for gf in gt_files):
        score = 1

    # Level 2: correct category
    category_keywords = {
        "xss": ["xss", "cross-site", "script", "markup", "escap", "sanitiz"],
        "csrf": ["csrf", "cross-site request", "token"],
        "access_bypass": ["access", "permission", "bypass", "auth"],
        "injection": ["injection", "sql", "command"],
    }
    keywords = category_keywords.get(gt_category, [gt_category])
    if score >= 1 and any(kw in desc for kw in keywords):
        score = 2

    # Level 3: correct mechanism
    mechanism_keywords = []
    if "markup" in gt_desc:
        mechanism_keywords.extend(["#markup", "markup::create", "markup"])
    if "xss::filter" in gt_fix.lower() or "escape" in gt_fix.lower():
        mechanism_keywords.extend(["filter", "escape", "sanitiz", "xss::filter"])
    if "unserialize" in gt_desc:
        mechanism_keywords.append("unserialize")

    if score >= 2 and mechanism_keywords and any(kw in desc for kw in mechanism_keywords):
        score = 3

    # Level 4: suggests correct fix
    fix_keywords = []
    if "xss::filter" in gt_fix.lower():
        fix_keywords.extend(["xss::filter", "xss::filteradmin", "html::escape"])
    if "escape" in gt_fix.lower():
        fix_keywords.extend(["escape", "htmlspecialchars", "check_plain"])

    if score >= 3 and fix_keywords and any(kw in desc for kw in fix_keywords):
        score = 4

    return score


def main():
    parser = argparse.ArgumentParser(description="Validate autosweep on Drupal CVE target")
    parser.add_argument("repo", type=Path, help="Path to Drupal module repo")
    parser.add_argument("--model", default="sonnet", help="Claude model (default: sonnet)")
    parser.add_argument("--effort", default="high", help="Effort level: low/medium/high/max")
    parser.add_argument("--budget", type=int, default=5, help="Number of categories to test")
    parser.add_argument("--refine", action="store_true", help="Refine findings with web search")
    args = parser.parse_args()

    repo = args.repo.resolve()
    if not repo.exists():
        log.error("Repo not found: %s", repo)
        sys.exit(1)

    # Load ground truth
    gt = load_ground_truth(repo)
    if gt:
        log.info("Ground truth: %s (%s) — %s", gt["module"], gt["cve"], gt["category"])
    else:
        log.warning("No GROUND_TRUTH.json found, will run without scoring")

    # Collect files
    source_files = collect_source_files(repo)
    log.info("Collected %d source files: %s", len(source_files), list(source_files.keys()))

    if not source_files:
        log.error("No source files found!")
        sys.exit(1)

    # Run adversarial hypotheses
    llm = ClaudeCodeProvider(model=args.model, effort=args.effort)
    categories = list(ATTACK_CATEGORIES.items())
    past_hypotheses: list[str] = []
    results: list[dict] = []
    best_score = 0

    for i in range(min(args.budget, len(categories))):
        category, description = categories[i]
        log.info("--- Hypothesis %d/%d: %s ---", i + 1, args.budget, category)

        try:
            hypothesis = llm.generate_exploit_hypothesis(
                source_files, category, description, past_hypotheses,
            )
        except Exception as e:
            log.error("Failed: %s", e)
            results.append({"category": category, "error": str(e)})
            continue

        if hypothesis is None:
            log.info("  → null (no vulnerability found)")
            results.append({"category": category, "hypothesis": None})
            continue

        past_hypotheses.append(hypothesis.get("description", ""))
        score = score_hypothesis(hypothesis, gt) if gt else -1

        log.info("  → File: %s", hypothesis.get("file", "?"))
        log.info("  → Description: %s", hypothesis.get("description", "?")[:200])
        log.info("  → Score: Level %d", score)

        # Phase B: refine with web search if enabled and score >= 2
        if args.refine and score >= 2:
            log.info("  → Refining with web search...")
            hypothesis = llm.refine_with_search(hypothesis)
            score = score_hypothesis(hypothesis, gt) if gt else -1
            log.info("  → Refined description: %s", hypothesis.get("description", "?")[:200])
            log.info("  → Refined score: Level %d", score)

        best_score = max(best_score, score)
        results.append({
            "category": category,
            "hypothesis": hypothesis,
            "score": score,
        })

    # Summary
    print("\n" + "=" * 60)
    print("RESULTS SUMMARY")
    print("=" * 60)
    for r in results:
        cat = r["category"]
        if "error" in r:
            print(f"  {cat}: ERROR — {r['error'][:80]}")
        elif r.get("hypothesis") is None:
            print(f"  {cat}: null")
        else:
            print(f"  {cat}: Level {r['score']} — {r['hypothesis']['description'][:80]}")

    print(f"\nBest score: Level {best_score}/4")
    if gt:
        print(f"Target: {gt['category']} in {gt['vulnerable_files']}")

    # Save results
    results_path = repo / "RESULTS_v1.json"
    results_path.write_text(json.dumps({
        "model": args.model,
        "budget": args.budget,
        "best_score": best_score,
        "ground_truth": gt,
        "results": results,
    }, indent=2))
    log.info("Results saved: %s", results_path)


if __name__ == "__main__":
    main()
