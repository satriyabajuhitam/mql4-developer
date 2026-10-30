import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"


class TestCompilerResolution(unittest.TestCase):
    """
    Automated behavior tests for MQL compiler discovery hierarchy:
    - [HARN-02]: Compiler resolution fallback hierarchy across env vars, WSL interop, and Wine.
    - [ERR-HARN-01]: Actionable diagnostic emitted to stderr on unresolvable compiler with exit code 2.
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.work_dir = Path(self.temp_dir.name)

    def _create_mock_executable(self, name: str) -> Path:
        exe_path = self.work_dir / name
        exe_path.write_text("#!/usr/bin/env bash\necho 'Mock compiler executed'\nexit 0\n", encoding="utf-8")
        exe_path.chmod(exe_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return exe_path

    def test_scenario_HARN_02_mt4_compiler_path_env_override(self):
        mock_compiler = self._create_mock_executable("metaeditor.exe")
        env = os.environ.copy()
        env["MT4_COMPILER_PATH"] = str(mock_compiler)
        env.pop("MQL_COMPILER_PATH", None)

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"Expected exit 0 with MT4_COMPILER_PATH, got {proc.returncode}")
        self.assertIn(f"Compiler resolved: {mock_compiler}", proc.stdout)

    def test_scenario_HARN_02_mql_compiler_path_fallback(self):
        mock_compiler = self._create_mock_executable("metaeditor64.exe")
        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env["MQL_COMPILER_PATH"] = str(mock_compiler)

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"Expected exit 0 with MQL_COMPILER_PATH, got {proc.returncode}")
        self.assertIn(f"Compiler resolved: {mock_compiler}", proc.stdout)

    def test_scenario_HARN_02_mt4_precedence_over_mql_path(self):
        mt4_mock = self._create_mock_executable("mt4_compiler.exe")
        mql_mock = self._create_mock_executable("mql_compiler.exe")
        env = os.environ.copy()
        env["MT4_COMPILER_PATH"] = str(mt4_mock)
        env["MQL_COMPILER_PATH"] = str(mql_mock)

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(f"Compiler resolved: {mt4_mock}", proc.stdout)
        self.assertNotIn(str(mql_mock), proc.stdout)

    def test_scenario_HARN_02_invalid_env_falls_through_to_valid_fallback(self):
        mql_mock = self._create_mock_executable("mql_valid.exe")
        env = os.environ.copy()
        env["MT4_COMPILER_PATH"] = "/nonexistent/invalid/compiler.exe"
        env["MQL_COMPILER_PATH"] = str(mql_mock)

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(f"Compiler resolved: {mql_mock}", proc.stdout)

    def test_scenario_HARN_02_wine_fallback_resolution(self):
        bin_dir = self.work_dir / "bin"
        bin_dir.mkdir()
        mock_wine = bin_dir / "wine"
        mock_wine.write_text(
            "#!/usr/bin/env bash\n"
            "if [[ \"$*\" == *\"metaeditor.exe\"* ]]; then\n"
            "    exit 0\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        mock_wine.chmod(mock_wine.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_DISABLE_WSL"] = "1"
        clean_path = os.pathsep.join(
            p for p in env.get("PATH", "").split(os.pathsep) if "Windows" not in p and "win" not in p.lower()
        )
        env["PATH"] = f"{bin_dir}{os.pathsep}{clean_path}"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"Expected exit 0 with Wine fallback, got {proc.returncode}")
        self.assertIn("Compiler resolved: wine:metaeditor.exe", proc.stdout)

    def test_scenario_HARN_02_wineprefix_standard_directory_resolution(self):
        wine_prefix = self.work_dir / "custom_wineprefix"
        mt4_dir = wine_prefix / "drive_c" / "Program Files (x86)" / "MetaTrader 4"
        mt4_dir.mkdir(parents=True)
        wine_compiler = mt4_dir / "metaeditor.exe"
        wine_compiler.write_text("mock binary", encoding="utf-8")

        bin_dir = self.work_dir / "bin_wine_prefix"
        bin_dir.mkdir()
        mock_wine = bin_dir / "wine"
        mock_wine.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        mock_wine.chmod(mock_wine.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_DISABLE_WSL"] = "1"
        env["WINEPREFIX"] = str(wine_prefix)
        env["PATH"] = f"{bin_dir}:/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(f"Compiler resolved: wine:{wine_compiler}", proc.stdout)

    def test_scenario_HARN_02_cmd_where_interop_resolution(self):
        mock_compiler = self._create_mock_executable("metaeditor.exe")
        bin_dir = self.work_dir / "bin_cmd"
        bin_dir.mkdir()
        mock_cmd = bin_dir / "cmd.exe"
        mock_cmd.write_text(
            "#!/usr/bin/env bash\n"
            f"echo '{mock_compiler}'\n"
            "exit 0\n",
            encoding="utf-8",
        )
        mock_cmd.chmod(mock_cmd.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["PATH"] = f"{bin_dir}:/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"Expected exit 0 with cmd.exe interop, got {proc.returncode}")
        self.assertIn(f"Compiler resolved: {mock_compiler}", proc.stdout)

    def test_scenario_HARN_02_cmd_where_windows_drive_path_conversion(self):
        mock_compiler = self._create_mock_executable("metaeditor_wsl.exe")
        bin_dir = self.work_dir / "bin_wslpath"
        bin_dir.mkdir()

        mock_cmd = bin_dir / "cmd.exe"
        mock_cmd.write_text(
            "#!/usr/bin/env bash\n"
            "echo 'C:\\Program Files (x86)\\MetaTrader 4\\metaeditor.exe'\n"
            "exit 0\n",
            encoding="utf-8",
        )
        mock_cmd.chmod(mock_cmd.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        mock_wslpath = bin_dir / "wslpath"
        mock_wslpath.write_text(
            f"#!/usr/bin/env bash\n"
            f"echo '{mock_compiler}'\n"
            f"exit 0\n",
            encoding="utf-8",
        )
        mock_wslpath.chmod(mock_wslpath.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["PATH"] = f"{bin_dir}:/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(f"Compiler resolved: {mock_compiler}", proc.stdout)

    def test_scenario_HARN_02_windows_path_in_env_variable_converted(self):
        mock_c = self.work_dir / "mock_c"
        mock_metaeditor = mock_c / "Program Files (x86)" / "MetaTrader 4" / "metaeditor.exe"
        mock_metaeditor.parent.mkdir(parents=True)
        mock_metaeditor.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        mock_metaeditor.chmod(mock_metaeditor.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env["MQL_WSL_DRIVE_C"] = str(mock_c)
        env["MT4_COMPILER_PATH"] = r"C:\Program Files (x86)\MetaTrader 4\metaeditor.exe"
        env.pop("MQL_COMPILER_PATH", None)

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(f"Compiler resolved: {mock_metaeditor}", proc.stdout)

    def test_scenario_HARN_02_non_executable_text_file_rejected(self):
        text_file = self.work_dir / "not_a_compiler.txt"
        text_file.write_text("plain text configuration", encoding="utf-8")
        text_file.chmod(stat.S_IRUSR | stat.S_IWUSR)

        env = os.environ.copy()
        env["MT4_COMPILER_PATH"] = str(text_file)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_DISABLE_WSL"] = "1"
        env["PATH"] = "/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 2, f"Expected rejection of non-executable text file, got {proc.returncode}")
        self.assertIn("Error: No viable MetaEditor compiler executable found.", proc.stderr)

    def test_scenario_HARN_02_wsl_standard_directory_resolution_without_cmd_exe(self):
        mock_c = self.work_dir / "mock_c_wsl"
        mt4_dir = mock_c / "Program Files (x86)" / "MetaTrader 4"
        mt4_dir.mkdir(parents=True)
        mock_compiler = mt4_dir / "metaeditor.exe"
        mock_compiler.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        mock_compiler.chmod(mock_compiler.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_WSL_DRIVE_C"] = str(mock_c)
        env["PATH"] = "/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"Expected standard WSL directory discovery without cmd.exe in PATH, got {proc.returncode}")
        self.assertIn(f"Compiler resolved: {mock_compiler}", proc.stdout)

    def test_scenario_HARN_02_wine64_fallback_resolution(self):
        bin_dir = self.work_dir / "bin_wine64"
        bin_dir.mkdir()
        mock_wine64 = bin_dir / "wine64"
        mock_wine64.write_text(
            "#!/usr/bin/env bash\n"
            "if [[ \"$*\" == *\"metaeditor.exe\"* ]]; then\n"
            "    exit 0\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        mock_wine64.chmod(mock_wine64.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_DISABLE_WSL"] = "1"
        env["PATH"] = f"{bin_dir}:/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"Expected exit 0 with wine64 fallback, got {proc.returncode}")
        self.assertIn("Compiler resolved: wine:metaeditor.exe", proc.stdout)

    def test_scenario_HARN_02_cmd_where_slow_query_times_out_safely(self):
        bin_dir = self.work_dir / "bin_slow_cmd"
        bin_dir.mkdir()
        mock_cmd = bin_dir / "cmd.exe"
        mock_cmd.write_text(
            "#!/usr/bin/env bash\nsleep 3\nexit 0\n",
            encoding="utf-8",
        )
        mock_cmd.chmod(mock_cmd.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_QUERY_TIMEOUT"] = "1"
        env["MQL_DISABLE_WSL"] = "0"
        env["MQL_WSL_DRIVE_C"] = "/nonexistent/drive_c"
        env["MQL_WSL_DRIVE_D"] = "/nonexistent/drive_d"
        env["PATH"] = f"{bin_dir}:/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Error: No viable MetaEditor compiler executable found.", proc.stderr)

    def test_scenario_ERR_HARN_01_diagnostic_on_check_compiler_failure(self):
        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_DISABLE_WSL"] = "1"
        env["PATH"] = "/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--check-compiler"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 2, f"Expected exit code 2, got {proc.returncode}")
        self.assertIn("Error:", proc.stderr)
        self.assertIn("MT4_COMPILER_PATH", proc.stderr)
        self.assertIn("WSL", proc.stderr)
        self.assertIn("Wine", proc.stderr)

    def test_scenario_ERR_HARN_01_diagnostic_on_file_compilation_failure(self):
        dummy_source = self.work_dir / "DummyStrategy.mq4"
        dummy_source.write_text("// dummy mql source\nvoid OnTick() {}\n", encoding="utf-8")

        env = os.environ.copy()
        env.pop("MT4_COMPILER_PATH", None)
        env.pop("MQL_COMPILER_PATH", None)
        env["MQL_DISABLE_WSL"] = "1"
        env["PATH"] = "/usr/bin:/bin"

        proc = subprocess.run(
            [str(HARNESS_PATH), "--file", str(dummy_source)],
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 2, f"Expected exit code 2, got {proc.returncode}")
        self.assertIn("Error:", proc.stderr)
        self.assertIn("MT4_COMPILER_PATH", proc.stderr)
        self.assertIn("WSL", proc.stderr)
        self.assertIn("Wine", proc.stderr)


if __name__ == "__main__":
    unittest.main()
