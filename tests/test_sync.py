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
SOURCE_INCLUDE_DIR = PLUGIN_ROOT / "include" / "MqlDeveloper"


class TestSync(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.test_root = Path(self.temp_dir.name)
        self.consumer_workspace = self.test_root / "consumer-workspace"
        self.consumer_workspace.mkdir(parents=True, exist_ok=True)

    def test_scenario_SYNC_LINK_DEST(self):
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

    def test_scenario_ERR_SYNC_COLLISION(self):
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


if __name__ == "__main__":
    unittest.main()
