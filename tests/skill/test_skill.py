"""Tests for skill/SKILL.md — validates skill file format and security rules."""

from pathlib import Path


SKILL_PATH = Path(__file__).parent.parent.parent / "src" / "autosweep" / "skill" / "SKILL.md"


class TestSkillFile:
    def test_skill_file_exists(self):
        assert SKILL_PATH.exists(), f"Skill file not found at {SKILL_PATH}"

    def test_has_frontmatter(self):
        content = SKILL_PATH.read_text()
        assert content.startswith("---"), "Missing YAML frontmatter"
        parts = content.split("---", 2)
        assert len(parts) >= 3, "Frontmatter not closed"
        frontmatter = parts[1]
        assert "name:" in frontmatter
        assert "description:" in frontmatter

    def test_name_is_autosweep(self):
        content = SKILL_PATH.read_text()
        frontmatter = content.split("---", 2)[1]
        assert "name: autosweep" in frontmatter

    def test_security_rules_present(self):
        content = SKILL_PATH.read_text()
        assert "NEVER" in content
        assert "--repo /" in content, "Must warn against root path"
        assert "push" in content.lower(), "Must warn about pushing"
        assert "API key" in content or "ANTHROPIC_API_KEY" in content

    def test_no_hardcoded_api_keys(self):
        content = SKILL_PATH.read_text()
        assert "sk-ant-" not in content
        assert "api_key=" not in content

    def test_has_installation_check(self):
        content = SKILL_PATH.read_text()
        assert "pip install -e" in content

    def test_has_language_detection(self):
        content = SKILL_PATH.read_text()
        assert "detect_languages" in content

    def test_has_report_presentation(self):
        content = SKILL_PATH.read_text()
        assert "report" in content.lower()
        assert "autosweep-report" in content
