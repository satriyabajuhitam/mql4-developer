import json
import os
import re
import subprocess
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))


class ManifestValidationError(ValueError):
    """Raised when plugin manifest fails Antigravity specification constraints."""
    pass


def validate_manifest(manifest: dict, base_dir: Path) -> None:
    required_keys = ["name", "version", "skills", "agents", "rules"]
    for key in required_keys:
        if key not in manifest:
            raise ManifestValidationError(f"Missing required manifest field: '{key}'")

    name = manifest["name"]
    if not isinstance(name, str) or not re.match(r"^[a-z0-9-]+$", name):
        raise ManifestValidationError(
            f"Field 'name' must be lowercase kebab-case alphanumeric string, got: {name!r}"
        )

    version = manifest["version"]
    if not isinstance(version, str) or not re.match(r"^\d+\.\d+\.\d+", version):
        raise ManifestValidationError(
            f"Field 'version' must be semantic version string, got: {version!r}"
        )

    for list_field in ["skills", "agents", "rules"]:
        val = manifest[list_field]
        if not isinstance(val, list) or len(val) == 0:
            raise ManifestValidationError(f"Field '{list_field}' must be a non-empty list")

    for skill_path in manifest["skills"]:
        if not isinstance(skill_path, str):
            raise ManifestValidationError(f"Skill entry must be string path, got: {skill_path!r}")
        target = (base_dir / skill_path).resolve()
        if not target.is_dir():
            raise ManifestValidationError(f"Referenced skill directory does not exist: {skill_path}")
        if not (target / "SKILL.md").is_file():
            raise ManifestValidationError(f"Skill directory missing SKILL.md: {skill_path}")

    for agent_path in manifest["agents"]:
        if not isinstance(agent_path, str):
            raise ManifestValidationError(f"Agent entry must be string path, got: {agent_path!r}")
        target = (base_dir / agent_path).resolve()
        if not target.is_file():
            raise ManifestValidationError(f"Referenced agent file does not exist: {agent_path}")
        content = target.read_text(encoding="utf-8")
        if not content.startswith("---") or "name:" not in content or "description:" not in content:
            raise ManifestValidationError(f"Agent file missing valid YAML frontmatter: {agent_path}")

    for rule_path in manifest["rules"]:
        if not isinstance(rule_path, str):
            raise ManifestValidationError(f"Rule entry must be string path, got: {rule_path!r}")
        target = (base_dir / rule_path).resolve()
        if not target.is_file():
            raise ManifestValidationError(f"Referenced rule file does not exist: {rule_path}")


class TestScaffolding(unittest.TestCase):
    def test_scenario_PKG_01_manifest_declaration_and_directory_layout(self):
        manifest_path = PLUGIN_ROOT / "plugin.json"
        self.assertTrue(manifest_path.is_file(), f"Expected manifest file at {manifest_path}")

        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        validate_manifest(manifest, PLUGIN_ROOT)
        self.assertEqual(manifest["name"], "mql4-developer")

        required_structure = [
            PLUGIN_ROOT / "agents" / "mql-reviewer.md",
            PLUGIN_ROOT / "rules" / "mql4-rules.md",
            PLUGIN_ROOT / "rules" / "AGENTS.md",
            PLUGIN_ROOT / "scripts" / "verify-mql.sh",
            PLUGIN_ROOT / "skills" / "mql4-developer" / "SKILL.md",
            PLUGIN_ROOT / "include" / "MqlDeveloper",
            PLUGIN_ROOT / "include" / "MqlDeveloper" / "CMql4Trade.mqh",
            PLUGIN_ROOT / "include" / "MqlDeveloper" / "JAson.mqh",
            PLUGIN_ROOT / "include" / "MqlDeveloper" / "CChartDashboard.mqh",
        ]

        for item in required_structure:
            self.assertTrue(item.exists(), f"Required plugin component missing: {item}")

    def test_scenario_PKG_02_standalone_repository_portability_and_git_structure(self):
        self.assertTrue((PLUGIN_ROOT / ".git").is_dir())
        self.assertTrue((PLUGIN_ROOT / ".gitignore").is_file())
        self.assertTrue((PLUGIN_ROOT / "README.md").is_file())
        self.assertTrue((PLUGIN_ROOT / "LICENSE").is_file())

        for root, dirs, files in os.walk(PLUGIN_ROOT):
            if ".git" in dirs:
                dirs.remove(".git")
            if ".scratch" in dirs:
                dirs.remove(".scratch")
            for name in files + dirs:
                full_path = Path(root) / name
                if full_path.is_symlink():
                    self.assertTrue(full_path.resolve().exists(), f"Broken symlink found: {full_path}")

        forbidden_prefixes = [
            "/srv" + "/agy-workspaces/",
            "/mnt" + "/d/profit-system",
            "/home" + "/agyuser",
        ]

        for root, dirs, files in os.walk(PLUGIN_ROOT):
            if ".git" in dirs:
                dirs.remove(".git")
            if ".scratch" in dirs:
                dirs.remove(".scratch")
            for name in files:
                target_file = Path(root) / name
                if target_file.name in ["test_scaffolding.py"]:
                    continue
                try:
                    content = target_file.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                for prefix in forbidden_prefixes:
                    self.assertNotIn(
                        prefix,
                        content,
                        f"Hardcoded absolute machine path {prefix} found in {target_file}",
                    )

    def test_scenario_ERR_PKG_01_manifest_validation_failures(self):
        base_manifest = {
            "name": "mql4-developer",
            "version": "0.1.0",
            "skills": ["./skills/mql4-developer"],
            "agents": ["./agents/mql-reviewer.md"],
            "rules": ["./rules/mql4-rules.md"],
        }

        for required in ["name", "version", "skills", "agents", "rules"]:
            broken = dict(base_manifest)
            del broken[required]
            with self.assertRaises(ManifestValidationError):
                validate_manifest(broken, PLUGIN_ROOT)

        for invalid_name in ["", "MQL_DEVELOPER", "mql developer", "mql@dev"]:
            broken = dict(base_manifest, name=invalid_name)
            with self.assertRaises(ManifestValidationError):
                validate_manifest(broken, PLUGIN_ROOT)

        for invalid_version in ["", "beta", "v1"]:
            broken = dict(base_manifest, version=invalid_version)
            with self.assertRaises(ManifestValidationError):
                validate_manifest(broken, PLUGIN_ROOT)

        broken_agent = dict(base_manifest, agents=["./agents/nonexistent.md"])
        with self.assertRaises(ManifestValidationError):
            validate_manifest(broken_agent, PLUGIN_ROOT)

        broken_rule = dict(base_manifest, rules=["./rules/nonexistent.md"])
        with self.assertRaises(ManifestValidationError):
            validate_manifest(broken_rule, PLUGIN_ROOT)

        broken_skill = dict(base_manifest, skills=["./skills/nonexistent"])
        with self.assertRaises(ManifestValidationError):
            validate_manifest(broken_skill, PLUGIN_ROOT)

    def test_public_interface_contracts(self):
        harness = PLUGIN_ROOT / "scripts" / "verify-mql.sh"
        self.assertTrue(os.access(harness, os.X_OK), "verify-mql.sh must be executable")

        help_run = subprocess.run([str(harness), "--help"], capture_output=True, text=True)
        self.assertEqual(help_run.returncode, 0)
        self.assertIn("Usage:", help_run.stdout)

        check_run = subprocess.run([str(harness), "--check-compiler"], capture_output=True, text=True)
        self.assertIn(check_run.returncode, [0, 2])

        dry_run_no_file = subprocess.run([str(harness), "--dry-run"], capture_output=True, text=True)
        self.assertEqual(dry_run_no_file.returncode, 2)

        dry_run_missing_file = subprocess.run(
            [str(harness), "--dry-run", "--file", "/nonexistent/test.mq4"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(dry_run_missing_file.returncode, 1)

        mql_headers = [
            PLUGIN_ROOT / "include" / "MqlDeveloper" / "CMql4Trade.mqh",
            PLUGIN_ROOT / "include" / "MqlDeveloper" / "JAson.mqh",
            PLUGIN_ROOT / "include" / "MqlDeveloper" / "CChartDashboard.mqh",
        ]
        for header in mql_headers:
            content = header.read_text(encoding="utf-8")
            self.assertIn("#property strict", content, f"Strict mode missing in {header}")


if __name__ == "__main__":
    unittest.main()
