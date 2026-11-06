"""
Automated tests for Reviewer Subagent Orchestration & Lifecycle Automation:
- [REV-DELEGATION-RULE]: Governance rule directing coordinator to delegate .mq4/.mqh diffs to mql-reviewer
- [REV-HOOK-TEMPLATE]: Canonical hooks.json.template triggering headless compilation verification on modified MQL files during Stop lifecycle event
- [EDGE-HOOK-DIFF-FILTER]: Dynamic git diff filtering strictly to modified MQL files (*.mq4, *.mqh)
- [ERR-HOOK-COMPILE-FAIL]: Hook halting on compiler error and emitting file path, line number, and exit code 1
- [ERR-HOOK-HARNESS-MISSING]: Hook aborting when compiler verification harness is missing or non-executable
"""

import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))
RULES_AGENTS = PLUGIN_ROOT / "rules" / "AGENTS.md"
HOOK_TEMPLATE = PLUGIN_ROOT / "hooks.json.template"
VERIFY_SCRIPT = PLUGIN_ROOT / "scripts" / "verify-mql.sh"


class TestReviewerGovernance(unittest.TestCase):
    def test_scenario_REV_DELEGATION_RULE(self) -> None:
        """[REV-DELEGATION-RULE] rules/AGENTS.md mandates mql-reviewer delegation and covers trading invariants."""
        self.assertTrue(RULES_AGENTS.is_file(), f"Expected rules/AGENTS.md to exist at {RULES_AGENTS}")
        content = RULES_AGENTS.read_text(encoding="utf-8")

        # Seam verification: delegation_invariant anchor or header
        self.assertTrue(
            'id="delegation_invariant"' in content or "#delegation_invariant" in content or "delegation_invariant" in content,
            "rules/AGENTS.md must contain the delegation_invariant seam anchor",
        )

        # Mandatory subagent delegation check
        self.assertIn("mql-reviewer", content, "rules/AGENTS.md must reference mql-reviewer subagent")
        self.assertIn("/code-review", content, "rules/AGENTS.md must distinguish mql-reviewer from generic /code-review")

        # Mandatory file patterns (.mq4 and .mqh)
        self.assertIn(".mq4", content, "rules/AGENTS.md must cover .mq4 files")
        self.assertIn(".mqh", content, "rules/AGENTS.md must cover .mqh files")

        # Invariant coverage checks
        # 1. Two-Step ECN Execution
        self.assertIn("Two-Step ECN", content)
        # 2. Trade Context Mutex Serialization
        self.assertTrue(
            "Trade Context" in content and "IsTradeContextBusy" in content,
            "Must cover trade context mutex serialization with IsTradeContextBusy",
        )
        self.assertIn("backoff", content.lower(), "Must mention exponential backoff")
        # 3. Reverse Order Pool Traversal
        self.assertIn("Reverse Order", content)
        self.assertTrue(
            "OrdersTotal() - 1" in content or "reverse" in content.lower(),
            "Must cover reverse order pool traversal (OrdersTotal() - 1 down to 0)",
        )
        # 4. Freeze & Stop Level Proximity Verification
        self.assertTrue(
            "MODE_FREEZELEVEL" in content or "freeze" in content.lower(),
            "Must cover freeze level proximity verification",
        )
        self.assertTrue(
            "MODE_STOPLEVEL" in content or "stop level" in content.lower(),
            "Must cover stop level proximity verification",
        )
        # 5. Epsilon-Safe Lot Sizing
        self.assertIn("Epsilon", content)
        self.assertTrue(
            "MODE_LOTSTEP" in content or "lot" in content.lower(),
            "Must cover dynamic lot step precision",
        )
        # 6. Memory & Type Safety
        self.assertTrue(
            "Memory" in content or "pointer" in content.lower(),
            "Must cover memory safety / pointer lifecycle",
        )
        # 7. Closed-Bar Signal Indexing
        self.assertTrue(
            "Closed-Bar" in content or "[1]" in content,
            "Must cover closed-bar signal indexing ([1])",
        )

        # Review-blocking defect classification
        self.assertTrue(
            "blocking" in content.lower() or "defect" in content.lower(),
            "Must specify that trading safety invariant violations are review-blocking defects",
        )

    def test_scenario_REV_HOOK_TEMPLATE(self) -> None:
        """[REV-HOOK-TEMPLATE] hooks.json.template defines Stop hook invoking verify-mql.sh on modified files."""
        self.assertTrue(HOOK_TEMPLATE.is_file(), f"Expected hooks.json.template to exist at {HOOK_TEMPLATE}")
        template_text = HOOK_TEMPLATE.read_text(encoding="utf-8")
        data = json.loads(template_text)

        # Must define a Stop lifecycle hook
        stop_hooks: list[dict[str, object]] = []
        if "Stop" in data and isinstance(data["Stop"], list):
            stop_hooks = data["Stop"]
        else:
            for k, v in data.items():
                if isinstance(v, dict) and "Stop" in v and isinstance(v["Stop"], list):
                    stop_hooks.extend(v["Stop"])

        self.assertGreater(len(stop_hooks), 0, "hooks.json.template must define at least one Stop hook")

        # The hook command must invoke verify-mql.sh
        hook_cmd: str | None = None
        for hook in stop_hooks:
            cmd = str(hook.get("command", ""))
            if "verify-mql.sh" in cmd:
                hook_cmd = cmd
                break

        self.assertIsNotNone(hook_cmd, "Stop hook must invoke scripts/verify-mql.sh")
        assert isinstance(hook_cmd, str)

        # Test command execution in a temporary git repository
        with tempfile.TemporaryDirectory() as temp_dir:
            work_dir = Path(temp_dir)
            scripts_dir = work_dir / "scripts"
            scripts_dir.mkdir(parents=True)
            installed_verify = scripts_dir / "verify-mql.sh"
            shutil.copy2(VERIFY_SCRIPT, installed_verify)
            installed_verify.chmod(0o755)

            # Initialize git repo in work_dir
            subprocess.run(["git", "init"], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "TestUser"], cwd=work_dir, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=work_dir, check=True)

            # Initial clean commit with dummy file
            (work_dir / "README.md").write_text("# Test Repo\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=work_dir, check=True)
            subprocess.run(["git", "commit", "-m", "initial commit"], cwd=work_dir, check=True)

            # Mock compiler harness
            mock_compiler = work_dir / "mock_compiler.sh"
            mock_compiler.write_text(
                '#!/usr/bin/env bash\n'
                'for arg in "$@"; do\n'
                '  if [[ "$arg" =~ ^/log:(.*)$ ]]; then\n'
                '    echo "Result: 0 errors, 0 warnings" > "${BASH_REMATCH[1]}"\n'
                '  fi\n'
                'done\n'
                'exit 0\n',
                encoding="utf-8",
            )
            mock_compiler.chmod(0o755)

            env = os.environ.copy()
            env["MT4_COMPILER_PATH"] = str(mock_compiler)

            # Sub-case 1: Zero MQL files modified -> exit code 0
            (work_dir / "notes.txt").write_text("some notes\n", encoding="utf-8")
            res_no_mql = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res_no_mql.returncode, 0, f"Expected 0 when no MQL files modified, got {res_no_mql.returncode}: {res_no_mql.stderr}")

            # Sub-case 2: Clean MQL file modified -> compiler invoked and exits 0
            test_mq4 = work_dir / "Expert.mq4"
            test_mq4.write_text("#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n", encoding="utf-8")
            res_clean_mql = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res_clean_mql.returncode, 0, f"Expected 0 for clean MQL file, got {res_clean_mql.returncode}: {res_clean_mql.stderr}")

            # Sub-case 3: Compiler failure -> exit non-zero (blocks turn completion)
            failing_compiler = work_dir / "fail_compiler.sh"
            failing_compiler.write_text(
                '#!/usr/bin/env bash\n'
                'for arg in "$@"; do\n'
                '  if [[ "$arg" =~ ^/log:(.*)$ ]]; then\n'
                '    echo "Expert.mq4(10,5) : error 101: syntax error" > "${BASH_REMATCH[1]}"\n'
                '    echo "Result: 1 errors, 0 warnings" >> "${BASH_REMATCH[1]}"\n'
                '  fi\n'
                'done\n'
                'exit 1\n',
                encoding="utf-8",
            )
            failing_compiler.chmod(0o755)
            env_fail = env.copy()
            env_fail["MT4_COMPILER_PATH"] = str(failing_compiler)

            res_fail = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env_fail,
            )
            self.assertNotEqual(res_fail.returncode, 0, "Hook must return non-zero exit code on compiler failure")

    def test_scenario_EDGE_HOOK_DIFF_FILTER(self) -> None:
        """[EDGE-HOOK-DIFF-FILTER] & [ERR-HOOK-COMPILE-FAIL] Dynamic git diff filtering and compiler failure gate."""
        self.assertTrue(HOOK_TEMPLATE.is_file(), f"Expected hooks.json.template to exist at {HOOK_TEMPLATE}")
        template_text = HOOK_TEMPLATE.read_text(encoding="utf-8")
        data = json.loads(template_text)

        stop_hooks: list[dict[str, object]] = []
        if "Stop" in data and isinstance(data["Stop"], list):
            stop_hooks = data["Stop"]
        else:
            for k, v in data.items():
                if isinstance(v, dict) and "Stop" in v and isinstance(v["Stop"], list):
                    stop_hooks.extend(v["Stop"])

        self.assertGreater(len(stop_hooks), 0, "hooks.json.template must define at least one Stop hook")

        hook_cmd: str | None = None
        for hook in stop_hooks:
            cmd = str(hook.get("command", ""))
            if "verify-mql.sh" in cmd:
                hook_cmd = cmd
                break

        self.assertIsNotNone(hook_cmd, "Stop hook must invoke scripts/verify-mql.sh")
        assert isinstance(hook_cmd, str)

        with tempfile.TemporaryDirectory() as temp_dir:
            work_dir = Path(temp_dir)
            scripts_dir = work_dir / "scripts"
            scripts_dir.mkdir(parents=True)
            installed_verify = scripts_dir / "verify-mql.sh"
            shutil.copy2(VERIFY_SCRIPT, installed_verify)
            installed_verify.chmod(0o755)

            # Initialize git repository
            subprocess.run(["git", "init"], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "TestUser"], cwd=work_dir, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=work_dir, check=True)

            # Baseline initial commit
            (work_dir / "README.md").write_text("# Initial\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=work_dir, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=work_dir, check=True)

            invocations_log = work_dir / "invocations.log"
            mock_compiler = work_dir / "mock_compiler.sh"
            mock_compiler.write_text(
                '#!/usr/bin/env bash\n'
                'for arg in "$@"; do\n'
                '  echo "ARG: $arg" >> "' + str(invocations_log) + '"\n'
                '  if [[ "$arg" =~ ^/log:(.*)$ ]]; then\n'
                '    echo "Result: 0 errors, 0 warnings" > "${BASH_REMATCH[1]}"\n'
                '  fi\n'
                'done\n'
                'exit 0\n',
                encoding="utf-8",
            )
            mock_compiler.chmod(0o755)

            env = os.environ.copy()
            env["MT4_COMPILER_PATH"] = str(mock_compiler)

            # ---------------------------------------------------------
            # Sub-test 1: [EDGE-HOOK-DIFF-FILTER] Non-MQL changes only (staged & unstaged)
            # ---------------------------------------------------------
            (work_dir / "notes.txt").write_text("unstaged notes\n", encoding="utf-8")
            (work_dir / "app.py").write_text("print('hello')\n", encoding="utf-8")
            subprocess.run(["git", "add", "app.py"], cwd=work_dir, check=True)

            res_no_mql = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res_no_mql.returncode, 0, f"Expected 0 with no MQL files, got {res_no_mql.returncode}: {res_no_mql.stderr}")
            self.assertFalse(invocations_log.exists(), "Compiler must not be invoked when no MQL files are modified")

            # ---------------------------------------------------------
            # Sub-test 2: [EDGE-HOOK-DIFF-FILTER] Mixed changes with staged .mqh and unstaged .mq4
            # ---------------------------------------------------------
            inc_dir = work_dir / "include"
            inc_dir.mkdir(parents=True, exist_ok=True)
            test_mqh = inc_dir / "CustomHeader.mqh"
            test_mqh.write_text("#property strict\nint headerVal = 1;\n", encoding="utf-8")
            subprocess.run(["git", "add", str(test_mqh)], cwd=work_dir, check=True)

            test_mq4 = work_dir / "ExpertAdvisor.mq4"
            test_mq4.write_text("#property strict\nint OnInit() { return(INIT_SUCCEEDED); }\n", encoding="utf-8")

            res_mixed = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res_mixed.returncode, 0, f"Expected 0 with valid MQL files, got {res_mixed.returncode}: {res_mixed.stderr}")
            self.assertTrue(invocations_log.exists(), "Compiler must be invoked for modified MQL files")
            inv_text = invocations_log.read_text(encoding="utf-8")
            self.assertIn("CustomHeader.log", inv_text, "Expected CustomHeader.mqh to be compiled (producing CustomHeader.log)")
            self.assertIn("ExpertAdvisor.mq4", inv_text, "Expected ExpertAdvisor.mq4 to be compiled")
            self.assertNotIn("notes.txt", inv_text, "Non-MQL file must not be compiled")
            self.assertNotIn("app.py", inv_text, "Non-MQL file must not be compiled")

            # ---------------------------------------------------------
            # Sub-test 3: [ERR-HOOK-COMPILE-FAIL] Syntax error outputs exact file, line number, exit 1
            # ---------------------------------------------------------
            fail_compiler = work_dir / "fail_compiler.sh"
            fail_compiler.write_text(
                '#!/usr/bin/env bash\n'
                'for arg in "$@"; do\n'
                '  if [[ "$arg" =~ ^/log:(.*)$ ]]; then\n'
                '    echo "BrokenStrategy.mq4(42,15) : error 101: syntax error, unexpected token" > "${BASH_REMATCH[1]}"\n'
                '    echo "Result: 1 errors, 0 warnings" >> "${BASH_REMATCH[1]}"\n'
                '  fi\n'
                'done\n'
                'exit 1\n',
                encoding="utf-8",
            )
            fail_compiler.chmod(0o755)

            env_fail = env.copy()
            env_fail["MT4_COMPILER_PATH"] = str(fail_compiler)

            broken_mq4 = work_dir / "BrokenStrategy.mq4"
            broken_mq4.write_text("#property strict\nbroken syntax\n", encoding="utf-8")

            res_err = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env_fail,
            )
            self.assertEqual(res_err.returncode, 1, f"Expected exit code 1 on compilation failure, got {res_err.returncode}")
            combined_err = (res_err.stderr + res_err.stdout)
            self.assertIn("BrokenStrategy.mq4", combined_err, "Compiler output must contain offending file name")
            self.assertIn("42", combined_err, "Compiler output must contain offending line number")
            self.assertTrue(
                "error 101" in combined_err or "syntax error" in combined_err,
                "Compiler output must contain actionable compiler error diagnostics",
            )

            # ---------------------------------------------------------
            # Sub-test 4: Early sequential termination on failure
            # ---------------------------------------------------------
            invocations_seq_log = work_dir / "invocations_seq.log"
            seq_compiler = work_dir / "seq_compiler.sh"
            seq_compiler.write_text(
                '#!/usr/bin/env bash\n'
                'for arg in "$@"; do\n'
                '  echo "ARG: $arg" >> "' + str(invocations_seq_log) + '"\n'
                '  if [[ "$arg" =~ ^/compile:(.*00_Failing\\.mq4)$ ]]; then\n'
                '    for a in "$@"; do\n'
                '      if [[ "$a" =~ ^/log:(.*)$ ]]; then\n'
                '        echo "00_Failing.mq4(5,1) : error 102: undeclared identifier" > "${BASH_REMATCH[1]}"\n'
                '        echo "Result: 1 errors, 0 warnings" >> "${BASH_REMATCH[1]}"\n'
                '      fi\n'
                '    done\n'
                '    exit 1\n'
                '  elif [[ "$arg" =~ ^/log:(.*)$ ]]; then\n'
                '    echo "Result: 0 errors, 0 warnings" > "${BASH_REMATCH[1]}"\n'
                '  fi\n'
                'done\n'
                'exit 0\n',
                encoding="utf-8",
            )
            seq_compiler.chmod(0o755)

            # Clean previous MQL files
            test_mq4.unlink()
            test_mqh.unlink()
            broken_mq4.unlink()

            failing_file = work_dir / "00_Failing.mq4"
            failing_file.write_text("#property strict\nint x = undefined;\n", encoding="utf-8")
            passing_file = work_dir / "99_Passing.mq4"
            passing_file.write_text("#property strict\nint OnInit() { return 0; }\n", encoding="utf-8")

            env_seq = env.copy()
            env_seq["MT4_COMPILER_PATH"] = str(seq_compiler)

            res_seq = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env_seq,
            )
            self.assertEqual(res_seq.returncode, 1, "Expected exit code 1 on first sequential failure")
            seq_log_text = invocations_seq_log.read_text(encoding="utf-8")
            self.assertIn("00_Failing.mq4", seq_log_text, "00_Failing.mq4 should have been compiled")
            self.assertNotIn("99_Passing.mq4", seq_log_text, "Sequential loop must halt immediately and not compile 99_Passing.mq4")

            # ---------------------------------------------------------
            # Sub-test 5: [EDGE-HOOK-DIFF-FILTER] MQL files with spaces in filename
            # ---------------------------------------------------------
            failing_file.unlink()
            passing_file.unlink()
            invocations_spaces_log = work_dir / "invocations_spaces.log"
            spaces_compiler = work_dir / "spaces_compiler.sh"
            spaces_compiler.write_text(
                '#!/usr/bin/env bash\n'
                'for arg in "$@"; do\n'
                '  echo "ARG: $arg" >> "' + str(invocations_spaces_log) + '"\n'
                '  if [[ "$arg" =~ ^/log:(.*)$ ]]; then\n'
                '    echo "Result: 0 errors, 0 warnings" > "${BASH_REMATCH[1]}"\n'
                '  fi\n'
                'done\n'
                'exit 0\n',
                encoding="utf-8",
            )
            spaces_compiler.chmod(0o755)

            spaces_file = work_dir / "My Scalper (v2.0).mq4"
            spaces_file.write_text("#property strict\nint OnInit() { return 0; }\n", encoding="utf-8")

            env_spaces = env.copy()
            env_spaces["MT4_COMPILER_PATH"] = str(spaces_compiler)

            res_spaces = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env_spaces,
            )
            self.assertEqual(res_spaces.returncode, 0, f"Expected 0 for file with spaces, got {res_spaces.returncode}: {res_spaces.stderr}")
            self.assertTrue(invocations_spaces_log.exists(), "Compiler must be invoked for file with spaces")
            spaces_log_text = invocations_spaces_log.read_text(encoding="utf-8")
            self.assertIn("My Scalper (v2.0).mq4", spaces_log_text, "Expected file with spaces to be passed to compiler")

    def test_scenario_ERR_HOOK_HARNESS_MISSING(self) -> None:
        """[ERR-HOOK-HARNESS-MISSING] Hook aborting when compiler verification harness is missing or non-executable."""
        self.assertTrue(HOOK_TEMPLATE.is_file(), f"Expected hooks.json.template to exist at {HOOK_TEMPLATE}")
        template_text = HOOK_TEMPLATE.read_text(encoding="utf-8")
        data = json.loads(template_text)

        stop_hooks: list[dict[str, object]] = []
        if "Stop" in data and isinstance(data["Stop"], list):
            stop_hooks = data["Stop"]
        else:
            for k, v in data.items():
                if isinstance(v, dict) and "Stop" in v and isinstance(v["Stop"], list):
                    stop_hooks.extend(v["Stop"])

        self.assertGreater(len(stop_hooks), 0, "hooks.json.template must define at least one Stop hook")

        hook_cmd: str | None = None
        for hook in stop_hooks:
            cmd = str(hook.get("command", ""))
            if "verify-mql.sh" in cmd:
                hook_cmd = cmd
                break

        self.assertIsNotNone(hook_cmd, "Stop hook must invoke scripts/verify-mql.sh")
        assert hook_cmd is not None

        # Verify static command contract has preflight check and remediation instructions
        self.assertIn("./scripts/verify-mql.sh", hook_cmd)
        self.assertTrue(
            "-x" in hook_cmd or "-f" in hook_cmd,
            "Hook command must check harness existence or executable permission",
        )
        self.assertIn("chmod +x", hook_cmd, "Hook command must include chmod +x remediation advice")
        self.assertIn("./install.sh", hook_cmd, "Hook command must include ./install.sh remediation advice")
        self.assertIn(">&2", hook_cmd, "Hook command must redirect diagnostic remediation advice to stderr")
        self.assertIn("exit 1", hook_cmd, "Hook command must exit with code 1 on missing harness")

        with tempfile.TemporaryDirectory() as temp_dir:
            work_dir = Path(temp_dir)

            # Initialize git repository
            subprocess.run(["git", "init"], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "TestUser"], cwd=work_dir, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=work_dir, check=True)

            # Initial commit with baseline file
            (work_dir / "README.md").write_text("# Initial\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=work_dir, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=work_dir, check=True)

            # ---------------------------------------------------------
            # Sub-test 1: Missing ./scripts/verify-mql.sh with modified MQL file
            # ---------------------------------------------------------
            test_mq4 = work_dir / "SignalTrader.mq4"
            test_mq4.write_text("#property strict\nint OnInit() { return 0; }\n", encoding="utf-8")

            res_missing = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_missing.returncode, 1, "Hook must exit with code 1 when harness is missing")
            self.assertIn(
                "./scripts/verify-mql.sh",
                res_missing.stderr,
                "Diagnostic stderr must mention ./scripts/verify-mql.sh",
            )
            self.assertIn(
                "chmod +x",
                res_missing.stderr,
                "Diagnostic stderr must include chmod +x advice",
            )
            self.assertIn(
                "./install.sh",
                res_missing.stderr,
                "Diagnostic stderr must include ./install.sh advice",
            )

            # ---------------------------------------------------------
            # Sub-test 2: Non-executable ./scripts/verify-mql.sh with modified MQL file
            # ---------------------------------------------------------
            scripts_dir = work_dir / "scripts"
            scripts_dir.mkdir(parents=True, exist_ok=True)
            installed_verify = scripts_dir / "verify-mql.sh"
            shutil.copy2(VERIFY_SCRIPT, installed_verify)
            installed_verify.chmod(0o644)  # non-executable

            res_noexec = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_noexec.returncode, 1, "Hook must exit with code 1 when harness lacks executable permissions")
            self.assertIn(
                "./scripts/verify-mql.sh",
                res_noexec.stderr,
                "Diagnostic stderr must mention ./scripts/verify-mql.sh",
            )
            self.assertIn(
                "chmod +x",
                res_noexec.stderr,
                "Diagnostic stderr must include chmod +x advice",
            )
            self.assertIn(
                "./install.sh",
                res_noexec.stderr,
                "Diagnostic stderr must include ./install.sh advice",
            )

            # ---------------------------------------------------------
            # Sub-test 3: Missing ./scripts/verify-mql.sh but ZERO MQL files modified
            # ---------------------------------------------------------
            installed_verify.unlink()  # remove harness again
            test_mq4.unlink()          # remove MQL file
            (work_dir / "notes.txt").write_text("updated documentation\n", encoding="utf-8")

            res_no_mql = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                res_no_mql.returncode,
                0,
                f"Hook must exit with code 0 when zero MQL files are modified, even if harness is missing. Got: {res_no_mql.returncode}: {res_no_mql.stderr}",
            )

            # ---------------------------------------------------------
            # Sub-test 4: Harness restored with execute permissions -> succeeds
            # ---------------------------------------------------------
            shutil.copy2(VERIFY_SCRIPT, installed_verify)
            installed_verify.chmod(0o755)

            mock_compiler = work_dir / "mock_compiler.sh"
            mock_compiler.write_text(
                '#!/usr/bin/env bash\n'
                'for arg in "$@"; do\n'
                '  if [[ "$arg" =~ ^/log:(.*)$ ]]; then\n'
                '    echo "Result: 0 errors, 0 warnings" > "${BASH_REMATCH[1]}"\n'
                '  fi\n'
                'done\n'
                'exit 0\n',
                encoding="utf-8",
            )
            mock_compiler.chmod(0o755)

            valid_mq4 = work_dir / "CleanExpert.mq4"
            valid_mq4.write_text("#property strict\nint OnInit() { return 0; }\n", encoding="utf-8")

            env = os.environ.copy()
            env["MT4_COMPILER_PATH"] = str(mock_compiler)

            res_restored = subprocess.run(
                ["bash", "-c", hook_cmd],
                cwd=work_dir,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(
                res_restored.returncode,
                0,
                f"Hook must succeed when harness is executable and compiler passes. Got: {res_restored.returncode}: {res_restored.stderr}",
            )


if __name__ == "__main__":
    unittest.main()
