import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"


class TestCompilerPathSanitization(unittest.TestCase):
    """
    Automated behavior tests for compiler path sanitization and special character handling:
    - [EDGE-HARN-02]: Quoting and escaping of source paths containing spaces, parentheses,
      or Windows drive prefixes without word-splitting across bash, WSL, or Wine.
    - CLI verification flag: `verify-mql.sh --test-sanitize`.
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.work_dir = Path(self.temp_dir.name)

        self.mock_compiler = self.work_dir / "metaeditor.exe"
        self.args_log = self.work_dir / "compiler_args.txt"
        self._write_mock_compiler_script()

    def _write_mock_compiler_script(self):
        script_content = f"""#!/usr/bin/env bash
set -e

echo "ARGC: $#" >> "{self.args_log}"
for arg in "$@"; do
    echo "ARG: $arg" >> "{self.args_log}"
done

log_file=""
for arg in "$@"; do
    if [[ "$arg" =~ ^/log:(.*)$ ]]; then
        log_file="${{BASH_REMATCH[1]}}"
    fi
done

if [[ -n "$log_file" ]]; then
    printf "Result: 0 errors, 0 warnings\\n" > "$log_file"
fi

exit 0
"""
        self.mock_compiler.write_text(script_content, encoding="utf-8")
        self.mock_compiler.chmod(
            self.mock_compiler.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        )

    def _run_harness(self, args, env_vars=None):
        env = os.environ.copy()
        env["MT4_COMPILER_PATH"] = str(self.mock_compiler)
        env.pop("MQL_COMPILER_PATH", None)
        if env_vars:
            env.update(env_vars)

        cmd = ["bash", str(HARNESS_PATH)] + args
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=env,
        )

    def test_cli_test_sanitize_boundary_flag_exits_0(self):
        proc = subprocess.run(
            ["bash", str(HARNESS_PATH), "--test-sanitize"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"--test-sanitize failed with exit code {proc.returncode}.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
        )
        self.assertIn("[EDGE-HARN-02]", proc.stdout)

    def test_scenario_EDGE_HARN_02_spaces_and_parentheses_no_word_splitting(self):
        nested_dir = self.work_dir / "Project Files (x86)" / "Experts (v1.0)"
        nested_dir.mkdir(parents=True, exist_ok=True)
        source_file = nested_dir / "My Strategy (Prod v1.0).mq4"
        source_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )

        proc = self._run_harness(["--file", str(source_file)])
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0, got {proc.returncode}. Stderr: {proc.stderr}",
        )

        invoked_log = self.args_log.read_text(encoding="utf-8")
        self.assertIn("ARGC: 2", invoked_log)
        self.assertIn(f"ARG: /compile:{source_file}", invoked_log)

    def test_scenario_EDGE_HARN_02_windows_drive_prefix_translation(self):
        mock_c = self.work_dir / "drive_c"
        mock_c.mkdir(parents=True, exist_ok=True)
        target_dir = mock_c / "Program Files (x86)" / "MT4" / "experts"
        target_dir.mkdir(parents=True, exist_ok=True)
        source_file = target_dir / "My EA (v1.0).mq4"
        source_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )

        windows_path = r"C:\Program Files (x86)\MT4\experts\My EA (v1.0).mq4"
        env = {"MQL_WSL_DRIVE_C": str(mock_c)}

        proc = self._run_harness(["--file", windows_path], env_vars=env)
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0 for Windows drive path, got {proc.returncode}. Stderr: {proc.stderr}",
        )

    def test_scenario_EDGE_HARN_02_enclosing_quotes_stripped_and_sanitized(self):
        nested_dir = self.work_dir / "Trading Systems"
        nested_dir.mkdir(parents=True, exist_ok=True)
        source_file = nested_dir / "Trend Follower (v2.1).mq4"
        source_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )

        quoted_path = f'"{source_file}"'
        proc = self._run_harness(["--file", quoted_path])
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0 for quoted path, got {proc.returncode}. Stderr: {proc.stderr}",
        )

    def test_scenario_EDGE_HARN_02_nested_mixed_quotes_with_inter_quote_spaces(self):
        nested_dir = self.work_dir / "Trading Systems"
        nested_dir.mkdir(parents=True, exist_ok=True)
        source_file = nested_dir / "Trend Follower (v2.1).mq4"
        source_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )

        quoted_path = f" '  \"{source_file}\"  ' "
        proc = self._run_harness(["--file", quoted_path])
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0 for mixed quoted path, got {proc.returncode}. Stderr: {proc.stderr}",
        )

    def test_scenario_EDGE_HARN_02_special_characters_dollar_brackets_ampersand(self):
        nested_dir = self.work_dir / "Trading Systems [Live]"
        nested_dir.mkdir(parents=True, exist_ok=True)
        source_file = nested_dir / "Scalper [v1.0] (Gold) $100 & More.mq4"
        source_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )

        proc = self._run_harness(["--file", str(source_file)])
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0 for special character path, got {proc.returncode}. Stderr: {proc.stderr}",
        )
        invoked_log = self.args_log.read_text(encoding="utf-8")
        self.assertIn(f"ARG: /compile:{source_file}", invoked_log)

    def test_scenario_EDGE_HARN_02_custom_log_with_spaces_and_parentheses(self):
        nested_dir = self.work_dir / "Trading Systems"
        nested_dir.mkdir(parents=True, exist_ok=True)
        source_file = nested_dir / "Trend Follower (v2.1).mq4"
        source_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )
        custom_log = self.work_dir / "Build Logs (v1.0)" / "Compilation [Run 1].log"

        proc = self._run_harness(["--file", str(source_file), "--log", str(custom_log)])
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0 for custom log with spaces, got {proc.returncode}. Stderr: {proc.stderr}",
        )
        self.assertTrue(custom_log.is_file())
        self.assertIn("Result: 0 errors, 0 warnings", custom_log.read_text(encoding="utf-8"))

    def test_scenario_EDGE_HARN_02_direct_seam_sanitize_path(self):
        mock_c = self.work_dir / "drive_c"
        mock_c.mkdir(parents=True, exist_ok=True)

        bash_cmd = f"""
source "{HARNESS_PATH}"
export MQL_WSL_DRIVE_C="{mock_c}"

res1=$(sanitize_path "   experts/My EA (v1.0).mq4   ")
[[ "$res1" == "experts/My EA (v1.0).mq4" ]] || {{ echo "res1 failed: $res1"; exit 1; }}

res2=$(sanitize_path '"C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4"')
[[ "$res2" == "{mock_c}/Program Files (x86)/MT4/experts/My EA (v1.0).mq4" ]] || {{ echo "res2 failed: $res2"; exit 1; }}

res3=$(sanitize_path "/mnt/c/Program Files (x86)/MT4/experts/My EA (v1.0).mq4" "windows")
[[ "$res3" == "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" ]] || {{ echo "res3 failed: $res3"; exit 1; }}

res4=$(sanitize_path "'single/quoted (test).mq4'")
[[ "$res4" == "single/quoted (test).mq4" ]] || {{ echo "res4 failed: $res4"; exit 1; }}

res5=$(sanitize_path "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" "windows")
[[ "$res5" == "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" ]] || {{ echo "res5 failed: $res5"; exit 1; }}

res6=$(sanitize_path "C:/Program Files (x86)/MT4/experts/My EA (v1.0).mq4" "windows")
[[ "$res6" == "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" ]] || {{ echo "res6 failed: $res6"; exit 1; }}

res7=$(sanitize_path "  '  \\"nested/quotes (v1.0).mq4\\"  '  ")
[[ "$res7" == "nested/quotes (v1.0).mq4" ]] || {{ echo "res7 failed: $res7"; exit 1; }}
"""
        proc = subprocess.run(
            ["bash", "-c", bash_cmd],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"sanitize_path seam failed.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
