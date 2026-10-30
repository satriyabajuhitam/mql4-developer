import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"


class TestCompilationExecution(unittest.TestCase):
    """
    Automated behavior tests for MQL headless compilation execution:
    - [HARN-01]: Headless MT4 compilation and exit code assertion (0 on clean, 1 on error with line numbers).
    - [HARN-03]: Strict warning and syntax error gating (--strict treats warnings as code 1 failures).
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.work_dir = Path(self.temp_dir.name)

        self.mql_file = self.work_dir / "expert.mq4"
        self.mql_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )

        self.mock_compiler = self.work_dir / "metaeditor.exe"
        self.args_log = self.work_dir / "compiler_args.txt"
        self._write_mock_compiler_script()

    def _write_mock_compiler_script(self):
        script_content = f"""#!/usr/bin/env bash
set -e

echo "$@" >> "{self.args_log}"

log_file=""
for arg in "$@"; do
    if [[ "$arg" =~ ^/log:(.*)$ ]]; then
        log_file="${{BASH_REMATCH[1]}}"
    fi
done

if [[ -n "$log_file" && -n "${{MOCK_LOG_CONTENT:-}}" ]]; then
    if [[ "${{MOCK_LOG_ENCODING:-}}" == "utf-16le" ]]; then
        printf "%b" "$MOCK_LOG_CONTENT" | iconv -f UTF-8 -t UTF-16LE > "$log_file"
    else
        printf "%b" "$MOCK_LOG_CONTENT" > "$log_file"
    fi
fi

if [[ -n "${{MOCK_COMPILER_EXIT_CODE:-}}" ]]; then
    exit "${{MOCK_COMPILER_EXIT_CODE}}"
fi

exit 0
"""
        self.mock_compiler.write_text(script_content, encoding="utf-8")
        self.mock_compiler.chmod(
            self.mock_compiler.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        )

    def _run_harness(self, extra_args=None, env_vars=None, target_file=None):
        env = os.environ.copy()
        env["MT4_COMPILER_PATH"] = str(self.mock_compiler)
        env.pop("MQL_COMPILER_PATH", None)
        if env_vars:
            env.update(env_vars)

        target = str(target_file) if target_file else str(self.mql_file)
        cmd = [str(HARNESS_PATH), "--file", target]
        if extra_args:
            cmd.extend(extra_args)

        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=env,
        )

    def test_scenario_HARN_01_clean_compilation_exits_0(self):
        env_vars = {
            "MOCK_LOG_CONTENT": "Result: 0 errors, 0 warnings, 15 msec elapsed\n",
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 0, f"Expected 0 on clean build, got {proc.returncode}. Stderr: {proc.stderr}")
        self.assertIn("0 errors, 0 warnings", proc.stdout)

        self.assertTrue(self.args_log.exists(), "Compiler was not invoked")
        invoked_args = self.args_log.read_text(encoding="utf-8")
        self.assertIn(f"/compile:{self.mql_file}", invoked_args)
        self.assertIn("/log:", invoked_args)

    def test_scenario_HARN_01_syntax_error_exits_1_with_line_numbers_and_description(self):
        log_content = (
            f"{self.mql_file}(15,10) : error 123: undeclared identifier 'x'\n"
            "Result: 1 errors, 0 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 1, f"Expected 1 on syntax error, got {proc.returncode}")
        self.assertIn("15", proc.stderr)
        self.assertIn("undeclared identifier 'x'", proc.stderr)

    def test_scenario_HARN_01_multiple_errors_reported_on_stderr(self):
        log_content = (
            f"{self.mql_file}(12,4) : error 101: syntax error\n"
            f"{self.mql_file}(28,2) : error 105: type mismatch\n"
            "Result: 2 errors, 0 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertIn("12", proc.stderr)
        self.assertIn("syntax error", proc.stderr)
        self.assertIn("28", proc.stderr)
        self.assertIn("type mismatch", proc.stderr)

    def test_scenario_HARN_01_missing_log_file_exits_1_with_diagnostic(self):
        env_vars = {
            "MOCK_COMPILER_EXIT_CODE": "1",
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertTrue(
            "Error:" in proc.stderr or "failed" in proc.stderr.lower(),
            f"Expected error diagnostic on stderr, got: {proc.stderr}",
        )

    def test_scenario_HARN_01_utf16le_log_clean_compilation(self):
        env_vars = {
            "MOCK_LOG_CONTENT": "Result: 0 errors, 0 warnings, 22 msec elapsed\n",
            "MOCK_LOG_ENCODING": "utf-16le",
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 0, f"Expected 0 on UTF-16LE clean build, got {proc.returncode}. Stderr: {proc.stderr}")
        self.assertIn("0 errors, 0 warnings", proc.stdout)

    def test_scenario_HARN_01_utf16le_log_compilation_error(self):
        log_content = (
            f"{self.mql_file}(42,7) : error 201: unexpected token ';'\n"
            "Result: 1 errors, 0 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
            "MOCK_LOG_ENCODING": "utf-16le",
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertIn("42", proc.stderr)
        self.assertIn("unexpected token ';'", proc.stderr)

    def test_scenario_HARN_01_incomplete_log_missing_summary_exits_1(self):
        env_vars = {
            "MOCK_LOG_CONTENT": "Compiling expert.mq4...\nInitializing AST parser\n",
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing", proc.stderr.lower())

    def test_scenario_HARN_01_compiler_crash_non_zero_exit_exits_1(self):
        env_vars = {
            "MOCK_COMPILER_EXIT_CODE": "139",
            "MOCK_LOG_CONTENT": "Result: 0 errors, 0 warnings\n",
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertIn("non-zero", proc.stderr.lower())

    def test_scenario_HARN_01_standalone_fatal_error_without_colon_prefix_exits_1(self):
        log_content = (
            "fatal error: cannot open include file 'stdlib.mqh'\n"
            "Result: 0 errors, 0 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertIn("stdlib.mqh", proc.stderr)

    def test_scenario_HARN_01_alternative_summary_format_clean_compilation(self):
        env_vars = {
            "MOCK_LOG_CONTENT": "0 error(s), 0 warning(s), 35 msec elapsed\n",
        }
        proc = self._run_harness(env_vars=env_vars)

        self.assertEqual(proc.returncode, 0)
        self.assertIn("0 errors, 0 warnings", proc.stdout)

    def test_scenario_HARN_03_warning_without_strict_exits_0(self):
        log_content = (
            f"{self.mql_file}(22,5) : warning 202: variable 'y' not used\n"
            "Result: 0 errors, 1 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
        }
        proc = self._run_harness(extra_args=[], env_vars=env_vars)

        self.assertEqual(proc.returncode, 0, f"Expected 0 without --strict, got {proc.returncode}. Stderr: {proc.stderr}")

    def test_scenario_HARN_03_warning_with_strict_exits_1(self):
        log_content = (
            f"{self.mql_file}(22,5) : warning 202: variable 'y' not used\n"
            "Result: 0 errors, 1 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
        }
        proc = self._run_harness(extra_args=["--strict"], env_vars=env_vars)

        self.assertEqual(proc.returncode, 1, f"Expected 1 with --strict on warnings, got {proc.returncode}")
        self.assertIn("22", proc.stderr)
        self.assertIn("variable 'y' not used", proc.stderr)

    def test_scenario_HARN_03_clean_build_with_strict_exits_0(self):
        env_vars = {
            "MOCK_LOG_CONTENT": "Result: 0 errors, 0 warnings\n",
        }
        proc = self._run_harness(extra_args=["--strict"], env_vars=env_vars)

        self.assertEqual(proc.returncode, 0, f"Expected 0 with --strict on clean build, got {proc.returncode}")

    def test_scenario_HARN_03_multiple_warnings_with_strict_exits_1(self):
        log_content = (
            f"{self.mql_file}(10,3) : warning 150: implicit conversion from 'double' to 'int'\n"
            f"{self.mql_file}(25,8) : warning 202: local variable 'z' is not used\n"
            "Result: 0 errors, 2 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
        }
        proc = self._run_harness(extra_args=["--strict"], env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertIn("10", proc.stderr)
        self.assertIn("implicit conversion", proc.stderr)
        self.assertIn("25", proc.stderr)
        self.assertIn("local variable 'z' is not used", proc.stderr)

    def test_scenario_HARN_03_standalone_warning_under_strict_exits_1(self):
        log_content = (
            "warning: function 'OrderSend' is deprecated\n"
            "Result: 0 errors, 1 warnings\n"
        )
        env_vars = {
            "MOCK_LOG_CONTENT": log_content,
        }
        proc = self._run_harness(extra_args=["--strict"], env_vars=env_vars)

        self.assertEqual(proc.returncode, 1)
        self.assertIn("OrderSend", proc.stderr)

    def test_scenario_EDGE_HARN_02_spaces_and_parentheses_in_filepath(self):
        spaced_dir = self.work_dir / "EA Project (v1.0)"
        spaced_dir.mkdir(parents=True, exist_ok=True)
        spaced_file = spaced_dir / "My EA (Production).mq4"
        spaced_file.write_text(
            '#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n',
            encoding="utf-8",
        )
        env_vars = {
            "MOCK_LOG_CONTENT": "Result: 0 errors, 0 warnings\n",
        }
        proc = self._run_harness(target_file=spaced_file, env_vars=env_vars)

        self.assertEqual(proc.returncode, 0, f"Expected 0 for spaced paths, got {proc.returncode}. Stderr: {proc.stderr}")
        invoked_args = self.args_log.read_text(encoding="utf-8")
        self.assertIn(f"/compile:{spaced_file}", invoked_args)

    def test_scenario_compile_file_direct_seam(self):
        log_file = self.work_dir / "direct_test.log"
        log_file.write_text(
            f"{self.mql_file}(99,1) : error 999: fatal syntax fault\nResult: 1 errors, 0 warnings\n",
            encoding="utf-8",
        )
        bash_cmd = f"""
source "{HARNESS_PATH}"
compile_file "{self.mock_compiler}" "{self.mql_file}" 0 "{log_file}"
"""
        proc = subprocess.run(
            ["bash", "-c", bash_cmd],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("99", proc.stderr)
        self.assertIn("fatal syntax fault", proc.stderr)


if __name__ == "__main__":
    unittest.main()
