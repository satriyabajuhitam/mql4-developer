"""
Automated behavior tests for include synchronization tooling:
- [SYNC-LINK-DEST]: Deterministic symlink or copy via install.sh --link-includes <DEST>
- [ERR-SYNC-COLLISION]: Aborting when destination collision or invalid non-directory path is specified
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))
INSTALL_SCRIPT = PLUGIN_ROOT / "install.sh"
SYNC_SCRIPT = PLUGIN_ROOT / "scripts" / "sync-includes.sh"
SOURCE_INCLUDE_DIR = PLUGIN_ROOT / "include" / "MqlDeveloper"


class TestSync(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.test_root = Path(self.temp_dir.name)
        self.consumer_workspace = self.test_root / "consumer-workspace"
        self.consumer_workspace.mkdir(parents=True, exist_ok=True)

    def test_scenario_SYNC_LINK_DEST(self) -> None:
        """[SYNC-LINK-DEST] install.sh --link-includes links or copies include/MqlDeveloper into target."""
        # Case 1: Default symlink mode with <DEST> (parent directory created if missing)
        dest_1 = self.consumer_workspace / "nested" / "Include"
        cmd_1 = ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_1)]
        res_1 = subprocess.run(cmd_1, capture_output=True, text=True)
        self.assertEqual(
            res_1.returncode,
            0,
            f"install.sh --link-includes failed:\nstdout: {res_1.stdout}\nstderr: {res_1.stderr}",
        )
        target_dir_1 = dest_1 / "MqlDeveloper"
        self.assertTrue(target_dir_1.exists(), f"Target directory {target_dir_1} does not exist")
        self.assertTrue(target_dir_1.is_symlink(), f"Expected {target_dir_1} to be a symlink")
        self.assertEqual(target_dir_1.resolve(), SOURCE_INCLUDE_DIR.resolve())

        # Verify all deployed headers declare #property strict and are readable
        headers_1 = list(target_dir_1.glob("*.mqh"))
        self.assertGreater(len(headers_1), 0, "No .mqh headers found in target directory")
        for h in headers_1:
            content = h.read_text(encoding="utf-8")
            self.assertIn("#property strict", content, f"Header {h.name} missing #property strict")

        # Case 2: Destination path already terminating in MqlDeveloper
        dest_2 = self.consumer_workspace / "direct" / "MqlDeveloper"
        cmd_2 = ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_2)]
        res_2 = subprocess.run(cmd_2, capture_output=True, text=True)
        self.assertEqual(
            res_2.returncode,
            0,
            f"install.sh with terminating MqlDeveloper failed:\nstdout: {res_2.stdout}\nstderr: {res_2.stderr}",
        )
        self.assertTrue(dest_2.exists(), f"Target directory {dest_2} does not exist")
        self.assertTrue(dest_2.is_symlink(), f"Expected {dest_2} to be a symlink")
        self.assertEqual(dest_2.resolve(), SOURCE_INCLUDE_DIR.resolve())

        # Case 3: Copy mode (--copy)
        dest_3 = self.consumer_workspace / "copy-target" / "Include"
        cmd_3 = ["bash", str(INSTALL_SCRIPT), "--copy", "--link-includes", str(dest_3)]
        res_3 = subprocess.run(cmd_3, capture_output=True, text=True)
        self.assertEqual(
            res_3.returncode,
            0,
            f"install.sh --copy --link-includes failed:\nstdout: {res_3.stdout}\nstderr: {res_3.stderr}",
        )
        target_dir_3 = dest_3 / "MqlDeveloper"
        self.assertTrue(target_dir_3.is_dir(), f"Expected directory at {target_dir_3}")
        self.assertFalse(target_dir_3.is_symlink(), f"Expected physical copy, not symlink at {target_dir_3}")
        headers_3 = list(target_dir_3.glob("*.mqh"))
        self.assertGreater(len(headers_3), 0, "No .mqh headers found in copied directory")
        for h in headers_3:
            content = h.read_text(encoding="utf-8")
            self.assertIn("#property strict", content, f"Copied header {h.name} missing #property strict")

        # Case 4: MQL include compilation check if compiler is viable
        check_compiler = subprocess.run(
            ["bash", str(PLUGIN_ROOT / "scripts" / "verify-mql.sh"), "--check-compiler"],
            capture_output=True,
            text=True,
        )
        if check_compiler.returncode == 0:
            # Verify compilation of deployed header directly
            header_compile = subprocess.run(
                ["bash", str(PLUGIN_ROOT / "scripts" / "verify-mql.sh"), "--file", str(target_dir_1 / "CMql4Trade.mqh")],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                header_compile.returncode,
                0,
                f"Deployed header compilation failed:\nstdout: {header_compile.stdout}\nstderr: {header_compile.stderr}",
            )

            # Verify consumer MQL compilation referencing the include in physical copy mode
            test_expert = dest_3 / "test_consumer.mq4"
            test_expert.write_text(
                '#property strict\n#include "MqlDeveloper/CMql4Trade.mqh"\nint OnInit() { return(INIT_SUCCEEDED); }\n',
                encoding="utf-8",
            )
            compile_res = subprocess.run(
                ["bash", str(PLUGIN_ROOT / "scripts" / "verify-mql.sh"), "--file", str(test_expert)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                compile_res.returncode,
                0,
                f"Consumer MQL compilation failed:\nstdout: {compile_res.stdout}\nstderr: {compile_res.stderr}",
            )

    def test_scenario_ERR_SYNC_COLLISION(self) -> None:
        """[ERR-SYNC-COLLISION] Destination collision or non-directory path aborts cleanly without corruption."""
        # Sub-case 1: Target exists as regular file
        dest_dir = self.consumer_workspace / "collide-file"
        dest_dir.mkdir(parents=True, exist_ok=True)
        collision_file = dest_dir / "MqlDeveloper"
        collision_file.write_text("existing file content", encoding="utf-8")

        cmd = ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_dir)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, "Expected exit code 1 on regular file collision")
        self.assertIn("collision", result.stderr.lower())
        self.assertEqual(collision_file.read_text(encoding="utf-8"), "existing file content")

        # Sub-case 2: Target exists as non-empty incompatible directory without --force
        dest_dir_2 = self.consumer_workspace / "collide-dir"
        target_dir_2 = dest_dir_2 / "MqlDeveloper"
        target_dir_2.mkdir(parents=True, exist_ok=True)
        custom_file = target_dir_2 / "user_data.txt"
        custom_file.write_text("precious user data", encoding="utf-8")

        cmd_2 = ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_dir_2)]
        result_2 = subprocess.run(cmd_2, capture_output=True, text=True)
        self.assertEqual(result_2.returncode, 1, "Expected exit code 1 on non-empty directory collision")
        self.assertIn("collision", result_2.stderr.lower())
        self.assertTrue(custom_file.is_file(), "Existing file must not be deleted or modified")
        self.assertEqual(custom_file.read_text(encoding="utf-8"), "precious user data")

        # Sub-case 3: Target path component is a regular file
        dest_file_path = self.consumer_workspace / "file_as_dir"
        dest_file_path.write_text("i am a file", encoding="utf-8")

        cmd_3 = ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_file_path)]
        result_3 = subprocess.run(cmd_3, capture_output=True, text=True)
        self.assertEqual(result_3.returncode, 1, "Expected exit code 1 when destination component is a file")
        self.assertIn("collision", result_3.stderr.lower())

        # Sub-case 4: Overwriting with --force succeeds
        cmd_4 = ["bash", str(INSTALL_SCRIPT), "--force", "--link-includes", str(dest_dir)]
        result_4 = subprocess.run(cmd_4, capture_output=True, text=True)
        self.assertEqual(result_4.returncode, 0, f"Expected success with --force:\n{result_4.stderr}")
        self.assertTrue(collision_file.is_symlink() or collision_file.is_dir())

        # Sub-case 5: scripts/sync-includes.sh collisions
        res_sync_coll = subprocess.run(
            ["bash", str(SYNC_SCRIPT), "--dest", str(dest_dir_2)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_sync_coll.returncode, 1, "Expected exit code 1 for sync-includes directory collision")
        self.assertIn("collision", res_sync_coll.stderr.lower())

        res_sync_force = subprocess.run(
            ["bash", str(SYNC_SCRIPT), "--force", "--dest", str(dest_dir_2)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_sync_force.returncode, 0, f"Expected force success for sync-includes:\n{res_sync_force.stderr}")

    def test_scenario_SYNC_STANDALONE(self) -> None:
        """[SYNC-STANDALONE] scripts/sync-includes.sh auto-detects MT4 / workspace paths in hierarchical order."""
        # 1. Positional argument $1
        dest_pos = self.consumer_workspace / "pos-arg" / "Include"
        res_pos = subprocess.run(
            ["bash", str(SYNC_SCRIPT), str(dest_pos)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_pos.returncode, 0, f"Positional invocation failed: {res_pos.stderr}")
        self.assertIn("source:", res_pos.stdout.lower())
        self.assertIn("destination:", res_pos.stdout.lower())
        self.assertIn("resolution method:", res_pos.stdout.lower())
        self.assertIn("cli argument", res_pos.stdout.lower())
        self.assertTrue((dest_pos / "MqlDeveloper").is_symlink())
        self.assertEqual((dest_pos / "MqlDeveloper").resolve(), SOURCE_INCLUDE_DIR.resolve())

        # 2. --dest flag
        dest_flag = self.consumer_workspace / "dest-flag" / "Include"
        res_flag = subprocess.run(
            ["bash", str(SYNC_SCRIPT), "--dest", str(dest_flag)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_flag.returncode, 0, f"--dest invocation failed: {res_flag.stderr}")
        self.assertIn("cli argument", res_flag.stdout.lower())
        self.assertTrue((dest_flag / "MqlDeveloper").is_symlink())

        # 3. Environment variable: MT4_INCLUDE_PATH
        dest_env_inc = self.consumer_workspace / "env-inc" / "Include"
        dest_env_inc.mkdir(parents=True, exist_ok=True)
        env_inc = os.environ.copy()
        env_inc["MT4_INCLUDE_PATH"] = str(dest_env_inc)
        res_env_inc = subprocess.run(
            ["bash", str(SYNC_SCRIPT)],
            capture_output=True,
            text=True,
            env=env_inc,
        )
        self.assertEqual(res_env_inc.returncode, 0, f"MT4_INCLUDE_PATH invocation failed: {res_env_inc.stderr}")
        self.assertIn("mt4_include_path", res_env_inc.stdout.lower())
        self.assertTrue((dest_env_inc / "MqlDeveloper").is_symlink())

        # 4. Environment variable: MT4_DATA_DIR
        dest_data_dir = self.consumer_workspace / "terminal-data"
        dest_data_dir.mkdir(parents=True, exist_ok=True)
        env_data = os.environ.copy()
        env_data.pop("MT4_INCLUDE_PATH", None)
        env_data["MT4_DATA_DIR"] = str(dest_data_dir)
        res_data = subprocess.run(
            ["bash", str(SYNC_SCRIPT)],
            capture_output=True,
            text=True,
            env=env_data,
        )
        self.assertEqual(res_data.returncode, 0, f"MT4_DATA_DIR invocation failed: {res_data.stderr}")
        self.assertIn("mt4_data_dir", res_data.stdout.lower())
        self.assertTrue((dest_data_dir / "MQL4" / "Include" / "MqlDeveloper").is_symlink())

        # 5. Environment variable: WORKSPACE_INCLUDE_DIR
        dest_ws_inc = self.consumer_workspace / "workspace-env" / "Include"
        dest_ws_inc.mkdir(parents=True, exist_ok=True)
        env_ws = os.environ.copy()
        env_ws.pop("MT4_INCLUDE_PATH", None)
        env_ws.pop("MT4_DATA_DIR", None)
        env_ws["WORKSPACE_INCLUDE_DIR"] = str(dest_ws_inc)
        res_ws = subprocess.run(
            ["bash", str(SYNC_SCRIPT)],
            capture_output=True,
            text=True,
            env=env_ws,
        )
        self.assertEqual(res_ws.returncode, 0, f"WORKSPACE_INCLUDE_DIR invocation failed: {res_ws.stderr}")
        self.assertIn("workspace_include_dir", res_ws.stdout.lower())
        self.assertTrue((dest_ws_inc / "MqlDeveloper").is_symlink())

        # 6. Windows/WSL MetaTrader AppData path (probed via mock search dir)
        dest_appdata = self.consumer_workspace / "mock-appdata" / "Terminal" / "ABCDEF" / "MQL4" / "Include"
        dest_appdata.mkdir(parents=True, exist_ok=True)
        env_appdata = os.environ.copy()
        env_appdata.pop("MT4_INCLUDE_PATH", None)
        env_appdata.pop("MT4_DATA_DIR", None)
        env_appdata.pop("WORKSPACE_INCLUDE_DIR", None)
        env_appdata["MT4_APPDATA_SEARCH_DIR"] = str(dest_appdata)
        res_appdata = subprocess.run(
            ["bash", str(SYNC_SCRIPT)],
            capture_output=True,
            text=True,
            env=env_appdata,
        )
        self.assertEqual(res_appdata.returncode, 0, f"AppData invocation failed: {res_appdata.stderr}")
        self.assertIn("appdata", res_appdata.stdout.lower())
        self.assertTrue((dest_appdata / "MqlDeveloper").is_symlink())

        # 7. Workspace shared/Include
        dest_shared_parent = self.consumer_workspace / "shared-ws"
        dest_shared = dest_shared_parent / "shared" / "Include"
        dest_shared.mkdir(parents=True, exist_ok=True)
        env_shared = os.environ.copy()
        env_shared.pop("MT4_INCLUDE_PATH", None)
        env_shared.pop("MT4_DATA_DIR", None)
        env_shared.pop("WORKSPACE_INCLUDE_DIR", None)
        env_shared.pop("MT4_APPDATA_SEARCH_DIR", None)
        env_shared["MT4_SKIP_WSL_SEARCH"] = "true"
        res_shared = subprocess.run(
            ["bash", str(SYNC_SCRIPT)],
            capture_output=True,
            text=True,
            cwd=str(dest_shared_parent),
            env=env_shared,
        )
        self.assertEqual(res_shared.returncode, 0, f"shared/Include invocation failed: {res_shared.stderr}")
        self.assertIn("shared/include", res_shared.stdout.lower())
        self.assertTrue((dest_shared / "MqlDeveloper").is_symlink())

        # 8. Priority ordering: CLI arg beats MT4_INCLUDE_PATH, MT4_INCLUDE_PATH beats MT4_DATA_DIR
        env_prio = os.environ.copy()
        env_prio["MT4_INCLUDE_PATH"] = str(dest_env_inc)
        env_prio["MT4_DATA_DIR"] = str(dest_data_dir)
        res_prio_cli = subprocess.run(
            ["bash", str(SYNC_SCRIPT), "--dest", str(dest_flag)],
            capture_output=True,
            text=True,
            env=env_prio,
        )
        self.assertEqual(res_prio_cli.returncode, 0)
        self.assertIn("cli argument", res_prio_cli.stdout.lower())

        res_prio_inc = subprocess.run(
            ["bash", str(SYNC_SCRIPT)],
            capture_output=True,
            text=True,
            env=env_prio,
        )
        self.assertEqual(res_prio_inc.returncode, 0)
        self.assertIn("mt4_include_path", res_prio_inc.stdout.lower())

        # 9. No candidate detected -> abort with exit code 1
        empty_dir = self.consumer_workspace / "empty-ws"
        empty_dir.mkdir(parents=True, exist_ok=True)
        env_empty = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "MQL_PLUGIN_ROOT": str(PLUGIN_ROOT),
            "MT4_SKIP_WSL_SEARCH": "true",
        }
        res_empty = subprocess.run(
            ["bash", str(SYNC_SCRIPT)],
            capture_output=True,
            text=True,
            cwd=str(empty_dir),
            env=env_empty,
        )
        self.assertEqual(res_empty.returncode, 1, f"Expected exit code 1 when no target detected: {res_empty.stdout}")
        self.assertIn("unable to auto-detect", res_empty.stderr.lower())

    def test_scenario_EDGE_SYNC_IDEMPOTENT(self) -> None:
        """[EDGE-SYNC-IDEMPOTENT] Idempotent re-synchronization and broken symlink healing."""
        dest_dir = self.consumer_workspace / "idempotent-test" / "Include"
        dest_dir.mkdir(parents=True, exist_ok=True)

        # 1. First run creates symlink
        res_1 = subprocess.run(
            ["bash", str(SYNC_SCRIPT), "--dest", str(dest_dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_1.returncode, 0, f"Initial sync failed: {res_1.stderr}")
        target_link = dest_dir / "MqlDeveloper"
        self.assertTrue(target_link.is_symlink())
        self.assertEqual(target_link.resolve(), SOURCE_INCLUDE_DIR.resolve())

        # 2. Re-execution reports no-op and exits 0
        res_2 = subprocess.run(
            ["bash", str(SYNC_SCRIPT), "--dest", str(dest_dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_2.returncode, 0, f"Idempotent re-sync failed: {res_2.stderr}")
        self.assertIn("already up to date", res_2.stdout.lower())
        self.assertTrue(target_link.is_symlink())
        self.assertEqual(target_link.resolve(), SOURCE_INCLUDE_DIR.resolve())

        # 3. Broken symlink healing in scripts/sync-includes.sh
        target_link.unlink()
        target_link.symlink_to(Path("/nonexistent/relocated/path/MqlDeveloper"))
        self.assertTrue(target_link.is_symlink())
        self.assertFalse(target_link.exists())  # Broken symlink

        res_heal = subprocess.run(
            ["bash", str(SYNC_SCRIPT), "--dest", str(dest_dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_heal.returncode, 0, f"Broken symlink healing failed: {res_heal.stderr}")
        self.assertTrue(target_link.is_symlink())
        self.assertTrue(target_link.exists())
        self.assertEqual(target_link.resolve(), SOURCE_INCLUDE_DIR.resolve())
        self.assertIn("healed", res_heal.stdout.lower())

        # 4. Broken symlink healing in install.sh --link-includes
        dest_dir_install = self.consumer_workspace / "install-heal" / "Include"
        dest_dir_install.mkdir(parents=True, exist_ok=True)
        target_link_install = dest_dir_install / "MqlDeveloper"
        target_link_install.symlink_to(Path("/nonexistent/relocated/path/MqlDeveloper"))
        self.assertTrue(target_link_install.is_symlink())
        self.assertFalse(target_link_install.exists())

        res_heal_install = subprocess.run(
            ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_dir_install)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_heal_install.returncode, 0, f"install.sh broken link healing failed: {res_heal_install.stderr}")
        self.assertTrue(target_link_install.is_symlink())
        self.assertTrue(target_link_install.exists())
        self.assertEqual(target_link_install.resolve(), SOURCE_INCLUDE_DIR.resolve())

    def test_scenario_ERR_SYNC_PERMISSION(self) -> None:
        """[ERR-SYNC-PERMISSION] Permission denied when writing to destination directory."""
        # 1. scripts/sync-includes.sh with unwritable parent path
        ro_parent = self.consumer_workspace / "ro_sync_parent"
        ro_parent.mkdir(parents=True, exist_ok=True)
        dest_sync = ro_parent / "nested" / "Include"
        os.chmod(ro_parent, 0o555)
        try:
            res_sync = subprocess.run(
                ["bash", str(SYNC_SCRIPT), "--dest", str(dest_sync)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_sync.returncode, 1, f"Expected exit 1: {res_sync.stderr}")
            self.assertIn("permission", res_sync.stderr.lower())
            self.assertIn(str(dest_sync), res_sync.stderr)
            self.assertFalse(dest_sync.exists(), f"Destination {dest_sync} must not be created")
        finally:
            os.chmod(ro_parent, 0o755)

        # 2. install.sh --link-includes with unwritable parent path
        ro_parent_install = self.consumer_workspace / "ro_install_parent"
        ro_parent_install.mkdir(parents=True, exist_ok=True)
        dest_install = ro_parent_install / "nested" / "Include"
        os.chmod(ro_parent_install, 0o555)
        try:
            res_inst = subprocess.run(
                ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_install)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_inst.returncode, 1, f"Expected exit 1: {res_inst.stderr}")
            self.assertIn("permission", res_inst.stderr.lower())
            self.assertIn(str(dest_install), res_inst.stderr)
            self.assertFalse(dest_install.exists(), f"Destination {dest_install} must not be created")
        finally:
            os.chmod(ro_parent_install, 0o755)

        # 3. Direct unwritable target directory
        ro_target = self.consumer_workspace / "ro_target" / "MqlDeveloper"
        ro_target.mkdir(parents=True, exist_ok=True)
        preserve_file = ro_target / "preserve.txt"
        preserve_file.write_text("protected content", encoding="utf-8")
        os.chmod(ro_target, 0o555)
        try:
            res_target_sync = subprocess.run(
                ["bash", str(SYNC_SCRIPT), "--dest", str(ro_target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_target_sync.returncode, 1)
            self.assertIn("permission", res_target_sync.stderr.lower())
            self.assertIn(str(ro_target), res_target_sync.stderr)
            self.assertEqual(preserve_file.read_text(encoding="utf-8"), "protected content")

            res_target_inst = subprocess.run(
                ["bash", str(INSTALL_SCRIPT), "--link-includes", str(ro_target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_target_inst.returncode, 1)
            self.assertIn("permission", res_target_inst.stderr.lower())
            self.assertIn(str(ro_target), res_target_inst.stderr)
            self.assertEqual(preserve_file.read_text(encoding="utf-8"), "protected content")
        finally:
            os.chmod(ro_target, 0o755)

        # 4. Target path under restricted/unsearchable directory
        unsearchable = self.consumer_workspace / "unsearchable_parent"
        unsearchable.mkdir(parents=True, exist_ok=True)
        dest_unsearch = unsearchable / "deep" / "Include"
        os.chmod(unsearchable, 0o000)
        try:
            res_unsearch = subprocess.run(
                ["bash", str(SYNC_SCRIPT), "--dest", str(dest_unsearch)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_unsearch.returncode, 1)
            self.assertIn("permission", res_unsearch.stderr.lower())
            self.assertIn(str(dest_unsearch), res_unsearch.stderr)
            self.assertFalse(dest_unsearch.exists())

            res_unsearch_inst = subprocess.run(
                ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_unsearch)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_unsearch_inst.returncode, 1)
            self.assertIn("permission", res_unsearch_inst.stderr.lower())
            self.assertIn(str(dest_unsearch), res_unsearch_inst.stderr)
            self.assertFalse(dest_unsearch.exists())
        finally:
            os.chmod(unsearchable, 0o755)

        # 5. Privileged system directory check if running unprivileged
        if not os.access("/root", os.W_OK):
            root_dest = Path("/root/mql_forbidden_sync/Include")
            res_root = subprocess.run(
                ["bash", str(SYNC_SCRIPT), "--dest", str(root_dest)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_root.returncode, 1)
            self.assertIn("permission", res_root.stderr.lower())
            self.assertIn(str(root_dest), res_root.stderr)
            self.assertFalse(root_dest.exists())

            res_root_inst = subprocess.run(
                ["bash", str(INSTALL_SCRIPT), "--link-includes", str(root_dest)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_root_inst.returncode, 1)
            self.assertIn("permission", res_root_inst.stderr.lower())
            self.assertIn(str(root_dest), res_root_inst.stderr)
            self.assertFalse(root_dest.exists())

        # 6. Deep non-existent hierarchy under read-only parent: zero partial directory creation
        ro_deep_parent = self.consumer_workspace / "ro_deep_parent"
        ro_deep_parent.mkdir(parents=True, exist_ok=True)
        dest_deep = ro_deep_parent / "lvl1" / "lvl2" / "Include"
        os.chmod(ro_deep_parent, 0o555)
        try:
            res_deep_sync = subprocess.run(
                ["bash", str(SYNC_SCRIPT), "--dest", str(dest_deep)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_deep_sync.returncode, 1)
            self.assertIn("permission", res_deep_sync.stderr.lower())
            self.assertFalse((ro_deep_parent / "lvl1").exists(), "Intermediate level 1 must not be created")

            res_deep_inst = subprocess.run(
                ["bash", str(INSTALL_SCRIPT), "--link-includes", str(dest_deep)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_deep_inst.returncode, 1)
            self.assertIn("permission", res_deep_inst.stderr.lower())
            self.assertFalse((ro_deep_parent / "lvl1").exists(), "Intermediate level 1 must not be created")
        finally:
            os.chmod(ro_deep_parent, 0o755)


if __name__ == "__main__":
    unittest.main()

