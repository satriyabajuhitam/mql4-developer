import os
import re
import subprocess
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))
MQH_PATH = PLUGIN_ROOT / "include" / "MqlDeveloper" / "CTelegramClient.mqh"
TEST_MQ4_PATH = PLUGIN_ROOT / "tests" / "test_telegram_client.mq4"
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"


class TestTelegramClientScaffoldingAndSanitization(unittest.TestCase):
    """
    Automated behavior tests for CTelegramClient scaffolding and null-byte sanitization:
    - [TG-NULL-SANITIZE]: Native OOP CTelegramClient with StringToCharSafe invoking StringToCharArray
      with explicit StringLen(payload) sizing without trailing 0x00 null byte.
    - [ERR-TG-UNINITIALIZED]: Defensive parameter validation aborting on uninitialized tokens,
      chat IDs, or empty text without calling WebRequest.
    """

    def setUp(self) -> None:
        self.assertTrue(MQH_PATH.is_file(), f"Target file does not exist: {MQH_PATH}")
        self.content = MQH_PATH.read_text(encoding="utf-8")

    def _run_harness(self, file_path: Path | str, strict: bool = True) -> subprocess.CompletedProcess[str]:
        cmd = ["bash", str(HARNESS_PATH), "--file", str(file_path)]
        if strict:
            cmd.append("--strict")
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

    def test_scenario_TG_NULL_SANITIZE_preprocessor_and_zero_dll_guardrails(self) -> None:
        """[TG-NULL-SANITIZE] CTelegramClient declares #property strict and zero DLL imports."""
        self.assertRegex(
            self.content,
            r"#property\s+strict",
            "CTelegramClient.mqh must declare #property strict",
        )
        self.assertNotRegex(
            self.content,
            r"#import\b",
            "CTelegramClient.mqh must not contain any external DLL #import declarations",
        )
        self.assertIn("class CTelegramClient", self.content)

    def test_scenario_TG_NULL_SANITIZE_string_to_char_safe_implementation(self) -> None:
        """[TG-NULL-SANITIZE] StringToCharSafe resizes array to StringLen and omits null byte."""
        # Must have StringToCharSafe seam
        self.assertIn("StringToCharSafe", self.content)

        # Must call StringLen(payload)
        self.assertRegex(
            self.content,
            r"StringLen\s*\(\s*payload\s*\)",
            "StringToCharSafe must compute StringLen(payload)",
        )

        # Must call ArrayResize with len
        self.assertRegex(
            self.content,
            r"ArrayResize\s*\(\s*\w+\s*,\s*len\s*\)",
            "StringToCharSafe must size the output array to exact length",
        )

        # Must call StringToCharArray with explicit len parameter
        self.assertRegex(
            self.content,
            r"StringToCharArray\s*\(\s*payload\s*,\s*\w+\s*,\s*0\s*,\s*len",
            "StringToCharArray must be passed explicit length to eliminate trailing null terminator",
        )

    def test_scenario_ERR_TG_UNINITIALIZED_parameter_validation_guards(self) -> None:
        """[ERR-TG-UNINITIALIZED] SendMessage validates bot token, chat ID, and text before WebRequest."""
        self.assertIn("ValidateParameters", self.content)
        self.assertIn("SendMessage", self.content)

        # Defensive validation checks on token, chat ID, and text
        self.assertRegex(
            self.content,
            r"StringLen\s*\(\s*m_botToken\s*\)\s*==\s*0",
            "Must validate non-empty bot token",
        )
        self.assertRegex(
            self.content,
            r"StringLen\s*\(\s*m_chatId\s*\)\s*==\s*0",
            "Must validate non-empty chat ID",
        )
        self.assertRegex(
            self.content,
            r"StringLen\s*\(\s*text\s*\)\s*==\s*0",
            "Must validate non-empty message text",
        )

        # Actionable diagnostic error logging
        self.assertIn("Print(", self.content)
        self.assertIn("[ERR-TG-UNINITIALIZED]", self.content)

    def test_scenario_TG_NULL_SANITIZE_mql4_test_suite_compilation_strict(self) -> None:
        """[TG-NULL-SANITIZE] Verify tests/test_telegram_client.mq4 compiles cleanly under --strict."""
        self.assertTrue(TEST_MQ4_PATH.is_file(), f"Test file does not exist: {TEST_MQ4_PATH}")
        proc = self._run_harness(TEST_MQ4_PATH, strict=True)
        self.assertEqual(
            proc.returncode,
            0,
            f"test_telegram_client.mq4 failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
        )

    def test_scenario_TG_NULL_SANITIZE_header_direct_compilation_strict(self) -> None:
        """[TG-NULL-SANITIZE] Verify include/MqlDeveloper/CTelegramClient.mqh compiles cleanly under --strict."""
        proc = self._run_harness(MQH_PATH, strict=True)
        self.assertEqual(
            proc.returncode,
            0,
            f"CTelegramClient.mqh failed direct compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
        )


    def test_scenario_TG_SEND_SUCCESS_webrequest_execution_and_dom_parsing(self) -> None:
        """[TG-SEND-SUCCESS] SendMessage executes POST WebRequest with json header and parses ok and message_id."""
        # Seam and endpoint verification
        self.assertIn("SendMessage", self.content)
        self.assertIn("GetEndpointUrl", self.content)
        self.assertIn("GetLastMessageId", self.content)

        # WebRequest dispatch with Content-Type header
        self.assertIn("Content-Type: application/json\\r\\n", self.content)
        self.assertRegex(
            self.content,
            r"WebRequest\s*\(.*\"POST\"",
            "Must execute POST WebRequest",
        )

        # JSON response parsing with JAson.mqh
        self.assertRegex(
            self.content,
            r"\.Deserialize\s*\(\s*response[_\w]*\s*\)",
            "Must deserialize response body using JAson.mqh",
        )
        self.assertRegex(
            self.content,
            r"\[\s*\"ok\"\s*\]\.ToBool\s*\(\s*\)",
            "Must validate json[\"ok\"].ToBool()",
        )
        self.assertRegex(
            self.content,
            r"\[\s*\"message_id\"\s*\]\.ToInt\s*\(\s*\)",
            "Must extract message_id integer",
        )

    def test_scenario_EDGE_TG_PARSE_MODE_serialization_and_formatting(self) -> None:
        """[EDGE-TG-PARSE-MODE] BuildJsonPayload and SendMessage support optional parse_mode formatting."""
        self.assertIn("BuildJsonPayload", self.content)

        # parse_mode parameter and inclusion in payload
        self.assertRegex(
            self.content,
            r"\[\s*\"parse_mode\"\s*\]\s*=",
            "Must serialize parse_mode into JSON payload when provided",
        )
        self.assertRegex(
            self.content,
            r"StringLen\s*\(\s*parse_?[mM]ode\s*\)\s*>\s*0",
            "Must conditionally include parse_mode only when non-empty",
        )

    def test_scenario_ERR_TG_HTTP_FAIL_handling_webrequest_terminal_and_http_errors(self) -> None:
        """[ERR-TG-HTTP-FAIL] SendMessage captures terminal errors, HTTP failure codes, and parses JSON descriptions."""
        # Must check terminal error code via GetLastError
        self.assertRegex(
            self.content,
            r"GetLastError\s*\(\s*\)",
            "CTelegramClient must capture system/terminal error via GetLastError()",
        )

        # Must log [ERR-TG-HTTP-FAIL] tag
        self.assertIn("[ERR-TG-HTTP-FAIL]", self.content)

        # Must inspect ok status and parse description
        self.assertRegex(
            self.content,
            r"\[\s*\"ok\"\s*\]\.ToBool\s*\(\s*\)",
            "Must check json[\"ok\"].ToBool()",
        )
        self.assertRegex(
            self.content,
            r"\[\s*\"description\"\s*\]\.ToStr\s*\(\s*\)",
            "Must parse Telegram error description string via JAson",
        )
        self.assertRegex(
            self.content,
            r"\[\s*\"error_code\"\s*\]\.ToInt\s*\(\s*\)",
            "Must parse Telegram error_code integer via JAson",
        )

    def test_scenario_ERR_TG_JSON_PARSE_malformed_json_handling_and_snippet_preview(self) -> None:
        """[ERR-TG-JSON-PARSE] ParseResponse intercepts Deserialize failure, logs preview snippet, and cleans DOM."""
        self.assertIn("ParseResponse", self.content)
        self.assertIn("[ERR-TG-JSON-PARSE]", self.content)

        # Must check Deserialize return value
        self.assertRegex(
            self.content,
            r"!\s*\w+\.Deserialize\s*\(\s*response[_\w]*\s*\)",
            "ParseResponse must detect Deserialize failure",
        )

        # Must create preview snippet using StringSubstr
        self.assertRegex(
            self.content,
            r"StringSubstr\s*\(\s*response[_\w]*\s*,\s*0\s*,\s*\d+\s*\)",
            "Must extract preview snippet using StringSubstr",
        )

        # Must safely clean up DOM structures without memory leaks
        self.assertRegex(
            self.content,
            r"\.Clear\s*\(\s*\)",
            "Must release DOM structures via Clear() to satisfy Memory Safety Invariant",
        )

    def test_scenario_EDGE_TG_RATE_LIMIT_rate_limiting_and_backoff(self) -> None:
        """[EDGE-TG-RATE-LIMIT] HandleRateLimit parses retry_after via JAson, sets cooldown timestamp, guards retry storms."""
        self.assertIn("HandleRateLimit", self.content)
        self.assertIn("GetCooldownUntil", self.content)
        self.assertIn("IsInCooldown", self.content)
        self.assertIn("[EDGE-TG-RATE-LIMIT]", self.content)

        # Parse retry_after
        self.assertRegex(
            self.content,
            r"\[\s*\"retry_after\"\s*\]\.ToInt\s*\(\s*\)",
            "Must parse parameters.retry_after via JAson",
        )

        # Cooldown tracking
        self.assertRegex(
            self.content,
            r"m_cooldownUntil\s*=\s*TimeCurrent\s*\(\s*\)\s*\+\s*retryAfter",
            "Must record cooldown expiration timestamp based on TimeCurrent() + retry_after",
        )

        # Immediate retry storm guard in SendMessage
        self.assertRegex(
            self.content,
            r"TimeCurrent\s*\(\s*\)\s*<\s*m_cooldownUntil",
            "SendMessage must check cooldown before dispatch to guard against immediate retry storms",
        )


if __name__ == "__main__":
    unittest.main()
