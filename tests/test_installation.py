import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))
INSTALL_SCRIPT = PLUGIN_ROOT / "install.sh"


class TestInstallation(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.host_project = Path(self.temp_dir.name) / "host-project"
        self.host_project.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_scenario_PKG_03_installation_and_host_workspace_integration_copy_mode(self):
        """[PKG-03] Copy installation enables Antigravity discovery and include/ access."""
        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--copy",
            "--project",
            str(self.host_project),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(
            result.returncode,
            0,
            f"install.sh failed with exit code {result.returncode}:\nstdout: {result.stdout}\nstderr: {result.stderr}",
        )

        installed_plugin_dir = self.host_project / ".agents" / "plugins" / "mql4-developer"
        self.assertTrue(installed_plugin_dir.is_dir(), f"Expected directory at {installed_plugin_dir}")

        manifest_path = installed_plugin_dir / "plugin.json"
        self.assertTrue(manifest_path.is_file(), "plugin.json missing in installed plugin")

        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        self.assertEqual(manifest["name"], "mql4-developer")
        self.assertIn("version", manifest)

        for skill_rel in manifest.get("skills", []):
            skill_dir = (installed_plugin_dir / skill_rel).resolve()
            self.assertTrue(skill_dir.is_dir(), f"Skill directory missing: {skill_dir}")
            self.assertTrue((skill_dir / "SKILL.md").is_file(), f"SKILL.md missing in {skill_dir}")

        for agent_rel in manifest.get("agents", []):
            agent_file = (installed_plugin_dir / agent_rel).resolve()
            self.assertTrue(agent_file.is_file(), f"Agent file missing: {agent_file}")

        for rule_rel in manifest.get("rules", []):
            rule_file = (installed_plugin_dir / rule_rel).resolve()
            self.assertTrue(rule_file.is_file(), f"Rule file missing: {rule_file}")

        include_dir = installed_plugin_dir / "include" / "MqlDeveloper"
        self.assertTrue(include_dir.is_dir(), f"Include directory missing: {include_dir}")

        expected_headers = ["CMql4Trade.mqh", "JAson.mqh", "CChartDashboard.mqh"]
        for header in expected_headers:
            header_path = include_dir / header
            self.assertTrue(header_path.is_file(), f"MQL header missing: {header_path}")
            content = header_path.read_text(encoding="utf-8")
            self.assertIn("#property strict", content)

    def test_scenario_PKG_03_installation_and_host_workspace_integration_symlink_mode(self):
        """[PKG-03] Symlink installation links plugin and preserves structure."""
        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--symlink",
            "--project",
            str(self.host_project),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(
            result.returncode,
            0,
            f"install.sh failed with exit code {result.returncode}:\nstdout: {result.stdout}\nstderr: {result.stderr}",
        )

        installed_plugin_dir = self.host_project / ".agents" / "plugins" / "mql4-developer"
        self.assertTrue(installed_plugin_dir.is_symlink(), f"Expected symlink at {installed_plugin_dir}")
        self.assertTrue(installed_plugin_dir.exists(), "Symlink destination does not exist")

        manifest_path = installed_plugin_dir / "plugin.json"
        self.assertTrue(manifest_path.is_file(), "plugin.json missing via symlink")

        skill_doc = installed_plugin_dir / "skills" / "mql4-developer" / "SKILL.md"
        self.assertTrue(skill_doc.is_file(), "SKILL.md missing via symlink")

        include_header = installed_plugin_dir / "include" / "MqlDeveloper" / "CMql4Trade.mqh"
        self.assertTrue(include_header.is_file(), "CMql4Trade.mqh missing via symlink")

    def test_scenario_PKG_03_executable_permissions_preserved_in_copy_mode(self):
        """[PKG-03] Copy mode ensures script verification tools retain execution bit."""
        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--copy",
            "--project",
            str(self.host_project),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)

        installed_plugin_dir = self.host_project / ".agents" / "plugins" / "mql4-developer"
        harness = installed_plugin_dir / "scripts" / "verify-mql.sh"
        self.assertTrue(harness.is_file())
        self.assertTrue(os.access(harness, os.X_OK), "verify-mql.sh must have executable bit")

    def test_scenario_PKG_03_dot_agent_singular_precedence(self):
        """[PKG-03] Respects .agent singular directory convention when present in host."""
        singular_host = Path(self.temp_dir.name) / "singular-project"
        (singular_host / ".agent" / "plugins").mkdir(parents=True, exist_ok=True)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--copy",
            "--project",
            str(singular_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)

        target_dir = singular_host / ".agent" / "plugins" / "mql4-developer"
        self.assertTrue(target_dir.is_dir(), f"Plugin should install to singular .agent/plugins: {target_dir}")

    def test_scenario_ERR_PKG_01_manifest_validation_rejects_missing_keys(self):
        """[ERR-PKG-01] Manifest validation rejects manifests missing required keys."""
        fake_plugin = Path(self.temp_dir.name) / "bad-plugin"
        fake_plugin.mkdir(parents=True, exist_ok=True)

        bad_manifest = {
            "version": "0.1.0",
        }
        with open(fake_plugin / "plugin.json", "w", encoding="utf-8") as f:
            json.dump(bad_manifest, f)

        target_host = Path(self.temp_dir.name) / "target-host"
        target_host.mkdir(parents=True, exist_ok=True)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--source",
            str(fake_plugin),
            "--project",
            str(target_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0, "install.sh must exit non-zero on invalid manifest")
        output = result.stderr + result.stdout
        self.assertIn("validation failed", output.lower())
        self.assertIn("name", output.lower())

        installed_plugin_dir = target_host / ".agents" / "plugins" / "mql4-developer"
        self.assertFalse(
            installed_plugin_dir.exists(),
            "Destination directory must not be created on validation failure",
        )

    def test_scenario_ERR_PKG_01_manifest_validation_rejects_missing_files(self):
        """[ERR-PKG-01] Manifest validation rejects manifests referencing non-existent files."""
        fake_plugin = Path(self.temp_dir.name) / "broken-refs-plugin"
        fake_plugin.mkdir(parents=True, exist_ok=True)

        bad_manifest = {
            "name": "mql4-developer",
            "version": "0.1.0",
            "skills": ["./skills/nonexistent"],
            "agents": ["./agents/nonexistent.md"],
            "rules": ["./rules/nonexistent.md"],
        }
        with open(fake_plugin / "plugin.json", "w", encoding="utf-8") as f:
            json.dump(bad_manifest, f)

        target_host = Path(self.temp_dir.name) / "target-host-2"
        target_host.mkdir(parents=True, exist_ok=True)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--source",
            str(fake_plugin),
            "--project",
            str(target_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0, "install.sh must exit non-zero on broken file references")
        output = result.stderr + result.stdout
        self.assertIn("validation failed", output.lower())

        installed_plugin_dir = target_host / ".agents" / "plugins" / "mql4-developer"
        self.assertFalse(
            installed_plugin_dir.exists(),
            "Destination directory must not be created when files are missing",
        )

    def test_scenario_ERR_PKG_01_manifest_root_not_object(self):
        """[ERR-PKG-01] Manifest validation rejects non-dictionary JSON root without python tracebacks."""
        fake_plugin = Path(self.temp_dir.name) / "non-dict-plugin"
        fake_plugin.mkdir(parents=True, exist_ok=True)

        (fake_plugin / "plugin.json").write_text("[1, 2, 3]", encoding="utf-8")

        target_host = Path(self.temp_dir.name) / "target-host-3"
        target_host.mkdir(parents=True, exist_ok=True)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--source",
            str(fake_plugin),
            "--project",
            str(target_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("validation failed", result.stderr.lower())
        self.assertNotIn("traceback", result.stderr.lower())

    def test_scenario_ERR_PKG_01_manifest_validation_rejects_absolute_or_escaping_path(self):
        """[ERR-PKG-01] File references must not use absolute paths or escape plugin root boundary."""
        fake_plugin = Path(self.temp_dir.name) / "escaping-plugin"
        fake_plugin.mkdir(parents=True, exist_ok=True)

        bad_manifest = {
            "name": "mql4-developer",
            "version": "0.1.0",
            "skills": ["/tmp"],
        }
        with open(fake_plugin / "plugin.json", "w", encoding="utf-8") as f:
            json.dump(bad_manifest, f)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--source",
            str(fake_plugin),
            "--dry-run",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("validation failed", result.stderr.lower())

    def test_scenario_ERR_PKG_01_manifest_validation_rejects_missing_include_directory(self):
        """[ERR-PKG-01] Validates required include/MqlDeveloper directory exists before install."""
        fake_plugin = Path(self.temp_dir.name) / "missing-include-plugin"
        fake_plugin.mkdir(parents=True, exist_ok=True)
        (fake_plugin / "skills" / "mql4-developer").mkdir(parents=True, exist_ok=True)
        (fake_plugin / "skills" / "mql4-developer" / "SKILL.md").write_text("# Skill", encoding="utf-8")
        (fake_plugin / "scripts").mkdir(parents=True, exist_ok=True)
        (fake_plugin / "scripts" / "verify-mql.sh").write_text("#!/bin/bash\n", encoding="utf-8")

        manifest = {
            "name": "mql4-developer",
            "version": "0.1.0",
            "skills": ["./skills/mql4-developer"],
        }
        with open(fake_plugin / "plugin.json", "w", encoding="utf-8") as f:
            json.dump(manifest, f)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--source",
            str(fake_plugin),
            "--dry-run",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("include/mqldeveloper", result.stderr.lower())

    def test_scenario_EDGE_PKG_02_destination_directory_collision_aborts_without_force(self):
        """[EDGE-PKG-02] Destination collision aborts safely without corrupting existing configurations."""
        target_plugin = self.host_project / ".agents" / "plugins" / "mql4-developer"
        target_plugin.mkdir(parents=True, exist_ok=True)
        custom_config = target_plugin / "user_settings.json"
        custom_config.write_text('{"preset": "safe"}', encoding="utf-8")

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--project",
            str(self.host_project),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0, "Must exit non-zero on destination collision")
        self.assertIn("collision", result.stderr.lower())
        self.assertTrue(custom_config.is_file(), "Existing user files must remain uncorrupted")
        self.assertEqual(custom_config.read_text(encoding="utf-8"), '{"preset": "safe"}')

    def test_scenario_EDGE_PKG_02_destination_directory_collision_overwrites_with_force(self):
        """[EDGE-PKG-02] Destination collision with --force safely replaces existing directory."""
        target_plugin = self.host_project / ".agents" / "plugins" / "mql4-developer"
        target_plugin.mkdir(parents=True, exist_ok=True)
        stale_file = target_plugin / "old_stale.txt"
        stale_file.write_text("old", encoding="utf-8")

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--force",
            "--copy",
            "--project",
            str(self.host_project),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertEqual(result.returncode, 0, f"Must exit 0 with --force:\n{result.stderr}\n{result.stdout}")
        self.assertFalse(stale_file.exists())
        self.assertTrue((target_plugin / "plugin.json").is_file())

    def test_scenario_EDGE_PKG_02_destination_identical_to_source_aborts(self):
        """[EDGE-PKG-02] Aborts safely when destination resolves to source to prevent self-deletion."""
        fake_host = Path(self.temp_dir.name) / "self-dest-project"
        plugin_src = fake_host / ".agents" / "plugins" / "mql4-developer"
        plugin_src.mkdir(parents=True, exist_ok=True)
        (plugin_src / "plugin.json").write_text('{"name": "mql4-developer", "version": "1.0.0", "skills": ["./skills/mql4-developer"]}', encoding="utf-8")
        (plugin_src / "skills" / "mql4-developer").mkdir(parents=True, exist_ok=True)
        (plugin_src / "skills" / "mql4-developer" / "SKILL.md").write_text("---\nname: mql4-developer\n---\n", encoding="utf-8")
        (plugin_src / "include" / "MqlDeveloper").mkdir(parents=True, exist_ok=True)
        (plugin_src / "scripts").mkdir(parents=True, exist_ok=True)
        (plugin_src / "scripts" / "verify-mql.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        os.chmod(str(plugin_src / "scripts" / "verify-mql.sh"), 0o755)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--source",
            str(plugin_src),
            "--project",
            str(fake_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("identical to source directory", result.stderr.lower())

    def test_scenario_EDGE_PKG_02_restricted_permissions_aborts_cleanly(self):
        """[EDGE-PKG-02] Restricted filesystem permissions are detected before writing."""
        ro_host = Path(self.temp_dir.name) / "ro-host"
        ro_host.mkdir(parents=True, exist_ok=True)
        os.chmod(ro_host, 0o555)

        try:
            cmd = [
                "bash",
                str(INSTALL_SCRIPT),
                "--project",
                str(ro_host),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("permission denied", result.stderr.lower())
        finally:
            os.chmod(ro_host, 0o755)

    def test_scenario_EDGE_PKG_02_path_component_not_directory_aborts(self):
        """[EDGE-PKG-02] Destination path component existing as regular file aborts safely."""
        fake_host = Path(self.temp_dir.name) / "file-collision-project"
        fake_host.mkdir(parents=True, exist_ok=True)
        agents_file = fake_host / ".agents"
        agents_file.write_text("collision-blocker", encoding="utf-8")

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--project",
            str(fake_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0)
        output = result.stderr + result.stdout
        self.assertTrue(
            "collision" in output.lower() or "not a directory" in output.lower(),
            f"Expected collision or not-a-directory diagnostic, got: {output}",
        )
        self.assertEqual(agents_file.read_text(encoding="utf-8"), "collision-blocker")

    def test_scenario_EDGE_PKG_02_source_inside_destination_aborts(self):
        """[EDGE-PKG-02] Destination containing the source directory aborts to prevent self-deletion."""
        fake_host = Path(self.temp_dir.name) / "nested-dest-project"
        plugin_src = fake_host / ".agents" / "plugins" / "mql4-developer" / "nested-src"
        plugin_src.mkdir(parents=True, exist_ok=True)
        (plugin_src / "plugin.json").write_text('{"name": "mql4-developer", "version": "1.0.0", "skills": ["./skills/mql4-developer"]}', encoding="utf-8")
        (plugin_src / "skills" / "mql4-developer").mkdir(parents=True, exist_ok=True)
        (plugin_src / "skills" / "mql4-developer" / "SKILL.md").write_text("---\nname: mql4-developer\n---\n", encoding="utf-8")
        (plugin_src / "include" / "MqlDeveloper").mkdir(parents=True, exist_ok=True)
        (plugin_src / "scripts").mkdir(parents=True, exist_ok=True)
        (plugin_src / "scripts" / "verify-mql.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        os.chmod(str(plugin_src / "scripts" / "verify-mql.sh"), 0o755)

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--source",
            str(plugin_src),
            "--project",
            str(fake_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        output = result.stderr + result.stdout
        self.assertIn("source directory is inside destination directory", output.lower())

    def test_scenario_EDGE_PKG_02_parent_path_broken_symlink_aborts(self):
        """[EDGE-PKG-02] Destination path component existing as broken symlink aborts safely."""
        fake_host = Path(self.temp_dir.name) / "broken-symlink-project"
        fake_host.mkdir(parents=True, exist_ok=True)
        broken_link = fake_host / ".agents"
        os.symlink("/nonexistent/dangling/path", str(broken_link))

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--project",
            str(fake_host),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        output = result.stderr + result.stdout
        self.assertTrue(
            "collision" in output.lower() or "not a directory" in output.lower(),
            f"Expected collision or not-a-directory diagnostic, got: {output}",
        )

    def test_scenario_EDGE_PKG_02_foreign_readonly_symlink_collision(self):
        """[EDGE-PKG-02] Symlink pointing to read-only file aborts without force and replaces with force."""
        dest_parent = self.host_project / ".agents" / "plugins"
        dest_parent.mkdir(parents=True, exist_ok=True)
        dest_link = dest_parent / "mql4-developer"
        os.symlink("/etc/os-release", str(dest_link))

        cmd_no_force = [
            "bash",
            str(INSTALL_SCRIPT),
            "--symlink",
            "--project",
            str(self.host_project),
        ]
        res_no_force = subprocess.run(cmd_no_force, capture_output=True, text=True)
        self.assertNotEqual(res_no_force.returncode, 0)
        self.assertIn("collision", res_no_force.stderr.lower())
        self.assertIn("pointing to", res_no_force.stderr.lower())

        cmd_force = [
            "bash",
            str(INSTALL_SCRIPT),
            "--symlink",
            "--force",
            "--project",
            str(self.host_project),
        ]
        res_force = subprocess.run(cmd_force, capture_output=True, text=True)
        self.assertEqual(res_force.returncode, 0)
        self.assertTrue(dest_link.is_symlink())
        self.assertEqual(os.path.realpath(str(dest_link)), str(PLUGIN_ROOT.resolve()))

    def test_scenario_EDGE_PKG_02_unsearchable_parent_aborts_cleanly(self):
        """[EDGE-PKG-02] Target parent with unsearchable 000 permissions aborts cleanly without crash."""
        unsearchable_host = Path(self.temp_dir.name) / "unsearchable-project"
        target_parent = unsearchable_host / ".agents" / "plugins"
        target_parent.mkdir(parents=True, exist_ok=True)
        os.chmod(str(target_parent), 0o000)

        try:
            cmd = [
                "bash",
                str(INSTALL_SCRIPT),
                "--project",
                str(unsearchable_host),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("permission denied", result.stderr.lower())
        finally:
            os.chmod(str(target_parent), 0o755)

    def test_scenario_EDGE_PKG_02_foreign_symlink_collision_aborts(self):
        """[EDGE-PKG-02] Existing symlink pointing to an unrelated destination aborts without force."""
        foreign_target = Path(self.temp_dir.name) / "unrelated-dir"
        foreign_target.mkdir(parents=True, exist_ok=True)

        plugin_dest_parent = self.host_project / ".agents" / "plugins"
        plugin_dest_parent.mkdir(parents=True, exist_ok=True)
        plugin_dest = plugin_dest_parent / "mql4-developer"
        os.symlink(str(foreign_target), str(plugin_dest))

        cmd = [
            "bash",
            str(INSTALL_SCRIPT),
            "--project",
            str(self.host_project),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("collision", result.stderr.lower())
        self.assertTrue(plugin_dest.is_symlink())
        self.assertEqual(os.readlink(str(plugin_dest)), str(foreign_target))

    def test_scenario_EDGE_PKG_02_idempotent_symlink_reinstall_succeeds(self):
        """[EDGE-PKG-02] Existing symlink pointing to source succeeds idempotently in symlink mode."""
        cmd1 = [
            "bash",
            str(INSTALL_SCRIPT),
            "--symlink",
            "--project",
            str(self.host_project),
        ]
        res1 = subprocess.run(cmd1, capture_output=True, text=True)
        self.assertEqual(res1.returncode, 0)

        cmd2 = [
            "bash",
            str(INSTALL_SCRIPT),
            "--symlink",
            "--project",
            str(self.host_project),
        ]
        res2 = subprocess.run(cmd2, capture_output=True, text=True)
        self.assertEqual(res2.returncode, 0)
        self.assertIn("already up to date", res2.stdout.lower())

    def test_scenario_EDGE_PKG_02_install_test_collision_flag(self):
        """[EDGE-PKG-02] Deterministic verification check: bash install.sh --test-collision exits 0."""
        cmd = ["bash", str(INSTALL_SCRIPT), "--test-collision"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(
            result.returncode,
            0,
            f"install.sh --test-collision failed with code {result.returncode}:\n{result.stderr}\n{result.stdout}",
        )
        self.assertIn("collision", result.stdout.lower())

    def test_install_dry_run(self):
        """Deterministic verification check: bash install.sh --dry-run exits 0."""
        cmd = ["bash", str(INSTALL_SCRIPT), "--dry-run"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(
            result.returncode,
            0,
            f"install.sh --dry-run failed with code {result.returncode}:\n{result.stderr}\n{result.stdout}",
        )
        self.assertIn("Dry run", result.stdout)

    def test_install_cli_help(self):
        cmd = ["bash", str(INSTALL_SCRIPT), "--help"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Usage:", result.stdout)


if __name__ == "__main__":
    unittest.main()
