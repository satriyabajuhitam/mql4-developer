import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))
MQH_PATH = PLUGIN_ROOT / "include" / "MqlDeveloper" / "CMql4Trade.mqh"
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"


class TestMql4TradeECNExecution(unittest.TestCase):
    """
    Automated behavior tests for CMql4Trade Two-Step ECN Execution and Modify Recovery:
    - [TRD-01]: Under Market Execution (MODE_TRADEEXECUTION == 2), orders open with SL=0.0 and TP=0.0,
      verifying MODE_STOPLEVEL and MODE_FREEZELEVEL before immediately attaching stops via OrderModify.
    - [ERR-TRD-01]: If secondary OrderModify fails, logs critical warning, refreshes rates, retries up
      to max retries, and triggers emergency closure or fail-safe alerts if retries exhaust.
    """

    def setUp(self):
        self.assertTrue(MQH_PATH.is_file(), f"Target file does not exist: {MQH_PATH}")
        self.content = MQH_PATH.read_text(encoding="utf-8")

    def test_scenario_TRD_01_public_api_and_seam_declaration(self):
        """[TRD-01] CMql4Trade exposes Buy, Sell, and ExecuteOrder public seams."""
        self.assertIn("class CMql4Trade", self.content)
        self.assertRegex(
            self.content,
            r"\bBuy\s*\(\s*const\s+string\s+\w+,\s*const\s+double\s+\w+,\s*const\s+double\s+\w+\s*=\s*0\.0,\s*const\s+double\s+\w+\s*=\s*0\.0",
        )
        self.assertRegex(
            self.content,
            r"\bSell\s*\(\s*const\s+string\s+\w+,\s*const\s+double\s+\w+,\s*const\s+double\s+\w+\s*=\s*0\.0,\s*const\s+double\s+\w+\s*=\s*0\.0",
        )
        self.assertRegex(
            self.content,
            r"\bExecuteOrder\s*\(",
            "Missing architectural seam ExecuteOrder in CMql4Trade",
        )

    def test_scenario_TRD_01_two_step_ecn_market_execution_sequence(self):
        """[TRD-01] Under Market Execution, initial OrderSend has SL=0.0/TP=0.0 followed by OrderModify."""
        # 1. Verification of Market Execution query using SymbolInfoInteger instead of legacy MarketInfo
        self.assertRegex(
            self.content,
            r"SymbolInfoInteger\s*\(\s*[^,]+,\s*SYMBOL_TRADE_EXEMODE\s*\)",
            "Market execution mode must be queried via SymbolInfoInteger(..., SYMBOL_TRADE_EXEMODE)",
        )
        self.assertNotIn("MarketInfo", self.content, "Legacy MarketInfo API is forbidden")

        # 2. Initial OrderSend sends 0.0 stoploss and 0.0 takeprofit when in Market Execution / ECN
        self.assertRegex(
            self.content,
            r"OrderSend\s*\(.*?(?:0\.0|zeroSL).*?(?:0\.0|zeroTP)",
            "Initial OrderSend under ECN must pass zero SL and TP",
        )

        # 3. Mode stoplevel and freezelevel verification prior to modification
        self.assertRegex(
            self.content,
            r"SymbolInfoInteger\s*\(\s*[^,]+,\s*SYMBOL_TRADE_STOPS_LEVEL\s*\)",
            "StopLevel must be checked via SYMBOL_TRADE_STOPS_LEVEL",
        )
        self.assertRegex(
            self.content,
            r"SymbolInfoInteger\s*\(\s*[^,]+,\s*SYMBOL_TRADE_FREEZE_LEVEL\s*\)",
            "FreezeLevel must be checked via SYMBOL_TRADE_FREEZE_LEVEL",
        )

        # 4. Secondary OrderModify attaches the requested stops
        self.assertRegex(
            self.content,
            r"OrderModify\s*\(",
            "Secondary OrderModify must be invoked to attach requested stops",
        )

    def test_scenario_ERR_TRD_01_modify_retry_loop_and_rate_refresh(self):
        """[ERR-TRD-01] OrderModify failure triggers retry loop with RefreshRates up to configured retry limit."""
        self.assertRegex(
            self.content,
            r"RefreshRates\s*\(\s*\)",
            "Must invoke RefreshRates() during modification retry loop",
        )
        self.assertRegex(
            self.content,
            r"(?:m_retryCount|retries|attempt)",
            "Must track retry attempts against configured retry limit",
        )

    def test_scenario_ERR_TRD_01_critical_unprotected_position_warning(self):
        """[ERR-TRD-01] Logs critical severity warning when OrderModify fails, indicating unprotected position."""
        pattern = re.compile(
            r'PrintFormat\s*\(\s*"[^"]*(?:CRITICAL|unprotected|Unprotected)[^"]*',
            re.IGNORECASE,
        )
        self.assertTrue(
            pattern.search(self.content),
            "Must log critical severity warning explicitly mentioning unprotected position",
        )

    def test_scenario_ERR_TRD_01_emergency_closure_and_failsafe_alert(self):
        """[ERR-TRD-01] Exhausted retries trigger emergency closure or fail-safe alert."""
        self.assertRegex(
            self.content,
            r"\bEmergencyClose\s*\(|OrderClose\s*\(",
            "Must execute emergency order closure if retries exhaust",
        )
        self.assertRegex(
            self.content,
            r"\bAlert\s*\(",
            "Must trigger fail-safe alert if emergency recovery or stops cannot be attached",
        )

    def test_scenario_forbidden_legacy_symbols_absence(self):
        """Zero tolerance for deprecated MarketInfo, delete &this;, or unassigned OrderSend."""
        self.assertNotIn("MarketInfo", self.content)
        self.assertNotRegex(self.content, r"\bdelete\s*&\s*this\b")

        # Every OrderSend function call must be assigned or checked
        lines = self.content.splitlines()
        for i, line in enumerate(lines, 1):
            code_part = line.split("//")[0].strip()
            code_no_strings = re.sub(r'"(?:\\.|[^"\\])*"', '""', code_part)
            if re.search(r"\bOrderSend\s*\(", code_no_strings):
                self.assertTrue(
                    re.search(r"(?:int\s+\w+\s*=|ticket\s*=|OrderSend\s*\(.*?\)\s*[<>!=])", code_no_strings),
                    f"Line {i}: OrderSend call must check or assign return ticket: {line.strip()}",
                )

    def test_scenario_headless_compilation_under_strict(self):
        """Validates that CMql4Trade.mqh compiles cleanly via scripts/verify-mql.sh --strict."""
        proc = subprocess.run(
            ["bash", str(HARNESS_PATH), "--file", str(MQH_PATH), "--strict"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Compilation failed with exit code {proc.returncode}.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
        )
        self.assertIn("0 errors, 0 warnings", proc.stdout)

    def test_scenario_mql_expert_advisor_compilation_with_trade_calls(self):
        """Validates that an MQL4 EA instantiating CMql4Trade and calling Buy/Sell compiles cleanly."""
        test_ea = f"""#property strict
#include "../include/MqlDeveloper/CMql4Trade.mqh"

int OnInit()
{{
    CMql4Trade trade;
    trade.SetMagicNumber(123456);
    trade.SetSlippage(5);
    trade.SetRetryCount(4);
    trade.SetForceEcn(true);

    int buyTicket = trade.Buy(_Symbol, 0.1, 1.0500, 1.0600, "TDD Buy Test");
    int sellTicket = trade.Sell(_Symbol, 0.1, 1.0600, 1.0500, "TDD Sell Test");

    trade.ModifyStops(buyTicket, 1.0510, 1.0610);
    trade.Close(buyTicket, 0.1);

    return(INIT_SUCCEEDED);
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_ea)
            temp_path = tf.name

        try:
            proc = subprocess.run(
                ["bash", str(HARNESS_PATH), "--file", temp_path, "--strict"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"EA script compilation failed with exit code {proc.returncode}.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
            self.assertIn("0 errors, 0 warnings", proc.stdout)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)
            ex4_path = temp_path.replace(".mq4", ".ex4")
            if os.path.exists(ex4_path):
                os.remove(ex4_path)


if __name__ == "__main__":
    unittest.main()

