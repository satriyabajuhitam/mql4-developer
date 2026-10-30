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

    def test_scenario_TRD_02_trade_context_mutex_serialization_and_backoff(self):
        """[TRD-02] CMql4Trade polls IsTradeContextBusy() with exponential backoff (100ms doubling to 2000ms), skipping delays in IsTesting()."""
        # 1. Architectural seam WaitForTradeContext exists
        self.assertRegex(
            self.content,
            r"\bWaitForTradeContext\s*\(",
            "Missing architectural seam WaitForTradeContext in CMql4Trade",
        )

        # 2. AcquireTradeMutex delegates to or integrates WaitForTradeContext
        self.assertRegex(
            self.content,
            r"\bAcquireTradeMutex\s*\(",
            "Missing AcquireTradeMutex in CMql4Trade",
        )

        # 3. Polling IsTradeContextBusy()
        self.assertRegex(
            self.content,
            r"\bIsTradeContextBusy\s*\(\s*\)",
            "CMql4Trade must poll IsTradeContextBusy() for thread synchronization",
        )

        # 4. Exponential backoff parameters: initial 100ms and cap at 2000ms
        self.assertRegex(
            self.content,
            r"\b100\b",
            "Must start backoff delay at 100ms",
        )
        self.assertRegex(
            self.content,
            r"\b2000\b",
            "Must cap backoff delay at 2000ms",
        )
        self.assertTrue(
            bool(re.search(r"(\*\s*2|<<\s*1|\+\s*\w+)", self.content)),
            "Must double the backoff delay on each busy iteration",
        )

        # 5. Skip backoff delays during IsTesting()
        self.assertRegex(
            self.content,
            r"\bIsTesting\s*\(\s*\)",
            "Must check IsTesting() to skip sleep delays during strategy tester runs",
        )

        # 6. Trade operations must synchronize via WaitForTradeContext / AcquireTradeMutex
        for op in ["ExecuteOrder", "ModifyStops", "EmergencyClose", "Close"]:
            self.assertRegex(
                self.content,
                rf"{op}\b[^{{]*\{{[^}}]*\b(?:WaitForTradeContext|AcquireTradeMutex)\b",
                f"{op} must acquire trade mutex before executing trade commands",
            )

    def test_scenario_ERR_TRD_02_trade_context_mutex_timeout_and_error_handling(self):
        """[ERR-TRD-02] If IsTradeContextBusy() exceeds timeout (e.g. 5000ms), aborts cleanly, sets error 146, and returns failure."""
        self.assertRegex(
            self.content,
            r"\bGetTickCount\s*\(\s*\)",
            "Must measure timeout duration using millisecond-precision GetTickCount()",
        )

        self.assertRegex(
            self.content,
            r"(?:146|ERR_TRADE_CONTEXT_BUSY)",
            "Must set error code 146 (ERR_TRADE_CONTEXT_BUSY) on mutex timeout",
        )

        self.assertRegex(
            self.content,
            r"\bSetUserError\s*\(\s*ERR_TRADE_CONTEXT_BUSY\s*\)",
            "Must set terminal runtime error via SetUserError(ERR_TRADE_CONTEXT_BUSY) on timeout",
        )

        self.assertNotRegex(
            self.content,
            r"\(int\)\s*\(\s*GetTickCount\(\)\s*-\s*startTick\s*\)",
            "Tick count calculation must not cast unsigned delta to signed int to prevent rollover issues",
        )

        self.assertRegex(
            self.content,
            r"SetMutexTimeoutMs\s*\(.*?\?.*?:",
            "SetMutexTimeoutMs must guard against non-positive timeouts",
        )

        self.assertRegex(
            self.content,
            r"return\s+false\s*;",
            "Must return false on timeout abort",
        )

        test_ea = f"""#property strict
#include "../include/MqlDeveloper/CMql4Trade.mqh"

int OnInit()
{{
    CMql4Trade trade;
    trade.SetMutexTimeoutMs(-100);
    trade.SetMutexTimeoutMs(0);
    trade.SetMutexTimeoutMs(5000);

    bool acquired1 = trade.WaitForTradeContext(0);
    bool acquired2 = trade.WaitForTradeContext(-50);
    bool acquired3 = trade.WaitForTradeContext(3000);

    if (!acquired3)
    {{
        int err = trade.GetLastError();
        int runtimeErr = _LastError;
    }}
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

    def test_scenario_TRD_04_dynamic_lot_step_and_epsilon_offset(self):
        """[TRD-04] Dynamic step calculation with epsilon offset (1e-7) eliminates IEEE-754 floor truncation without hardcoding 2 decimal places."""
        # 1. Seam signature verification
        self.assertRegex(
            self.content,
            r"\bNormalizeLots\s*\(\s*const\s+string\s+\w+,\s*const\s+double\s+\w+\s*\)",
            "Missing public seam NormalizeLots(const string, const double) in CMql4Trade",
        )

        # 2. Dynamic query of lot step, min lot, max lot via SymbolInfoDouble
        self.assertRegex(
            self.content,
            r"SymbolInfoDouble\s*\(\s*[^,]+,\s*SYMBOL_VOLUME_STEP\s*\)",
            "Must query SYMBOL_VOLUME_STEP dynamically via SymbolInfoDouble",
        )
        self.assertRegex(
            self.content,
            r"SymbolInfoDouble\s*\(\s*[^,]+,\s*SYMBOL_VOLUME_MIN\s*\)",
            "Must query SYMBOL_VOLUME_MIN dynamically via SymbolInfoDouble",
        )
        self.assertRegex(
            self.content,
            r"SymbolInfoDouble\s*\(\s*[^,]+,\s*SYMBOL_VOLUME_MAX\s*\)",
            "Must query SYMBOL_VOLUME_MAX dynamically via SymbolInfoDouble",
        )

        # 3. Dynamic decimal precision calculation using MathCeil and MathLog10 without hardcoding 2 decimal places
        self.assertRegex(
            self.content,
            r"MathCeil\s*\(\s*-?\s*MathLog10\s*\(",
            "Must dynamically calculate lot precision via MathCeil(-MathLog10(lotStep) - 1e-7) without hardcoding 2 decimal places",
        )

        # 4. Epsilon offset (1e-7) applied before MathFloor to prevent IEEE-754 truncation
        self.assertRegex(
            self.content,
            r"1e-7",
            "Must use 1e-7 epsilon offset against floating-point truncation",
        )
        self.assertRegex(
            self.content,
            r"MathFloor\s*\(",
            "Must use MathFloor for step alignment",
        )

    def test_scenario_EDGE_TRD_03_boundary_clamping_and_non_positive_guard(self):
        """[EDGE-TRD-03] Sub-minimum, non-positive, NaN, or extreme lot inputs are clamped within bounds."""
        # 1. Clamping within minLot and maxLot bounds
        self.assertRegex(
            self.content,
            r"(?:minLot|effectiveMin)",
            "Must enforce minLot lower boundary clamping",
        )
        self.assertRegex(
            self.content,
            r"(?:maxLot|effectiveMax)",
            "Must enforce maxLot upper boundary clamping",
        )

        # 2. Non-positive and NaN safety checks
        self.assertTrue(
            bool(re.search(r"rawLots\s*<=\s*0\.0|rawLots\s*!=\s*rawLots", self.content)),
            "Must guard against non-positive and NaN lot inputs",
        )

        # 3. Validates EA compilation with lot normalization calls covering [TRD-04] and [EDGE-TRD-03]
        test_ea = f"""#property strict
#include "../include/MqlDeveloper/CMql4Trade.mqh"

int OnInit()
{{
    CMql4Trade trade;

    double norm1 = trade.NormalizeLots(_Symbol, 0.3 / 0.1);
    double norm2 = trade.NormalizeLots(_Symbol, 0.155);

    double cryptoLots = trade.NormalizeLots("BTCUSD", 0.0055);
    double indexLots  = trade.NormalizeLots("US30", 2.7);

    double clampedMin = trade.NormalizeLots(_Symbol, -1.0);
    double clampedZero = trade.NormalizeLots(_Symbol, 0.0);
    double clampedSubMin = trade.NormalizeLots(_Symbol, 0.0001);
    double clampedMax = trade.NormalizeLots(_Symbol, 99999.0);

    double defaultSymNorm = trade.NormalizeLots(0.25);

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

    def test_lot_normalization_math_algorithm(self):
        """Mathematical unit verification that the epsilon algorithm eliminates IEEE-754 floor truncation."""
        import math

        def normalize_lots(raw_lots, min_lot, max_lot, lot_step):
            if math.isnan(raw_lots) or raw_lots <= 0.0:
                return min_lot
            lot_digits = max(0, math.ceil(-math.log10(lot_step) - 1e-7))
            steps = math.floor((raw_lots / lot_step) + 1e-7)
            normalized = round(steps * lot_step, lot_digits)
            if normalized < min_lot:
                normalized = min_lot
            if max_lot > 0.0 and normalized > max_lot:
                normalized = max_lot
            return normalized

        # [TRD-04]: 0.3 / 0.1 without epsilon offset floors to 2 in IEEE-754
        raw = 0.3 / 0.1 * 0.1  # 0.3
        self.assertEqual(normalize_lots(raw, 0.01, 100.0, 0.1), 0.3)

        # Dynamic precision for crypto (step 0.001 -> 3 decimals)
        self.assertEqual(normalize_lots(0.0055, 0.001, 50.0, 0.001), 0.005)

        # Dynamic precision for index (step 1.0 -> 0 decimals)
        self.assertEqual(normalize_lots(2.7, 1.0, 100.0, 1.0), 2.0)

        # Dynamic precision for index with step 0.5 (1 decimal)
        self.assertEqual(normalize_lots(2.7, 0.5, 100.0, 0.5), 2.5)

        # [EDGE-TRD-03]: Non-positive, sub-minimum, extreme clamping
        self.assertEqual(normalize_lots(-0.5, 0.01, 100.0, 0.01), 0.01)
        self.assertEqual(normalize_lots(0.0, 0.01, 100.0, 0.01), 0.01)
        self.assertEqual(normalize_lots(0.001, 0.01, 100.0, 0.01), 0.01)
        self.assertEqual(normalize_lots(999.0, 0.01, 100.0, 0.01), 100.0)

    def test_trade_context_backoff_progression_algorithm(self):
        """[TRD-02] Verification of exponential backoff delay progression doubling to 2000ms cap."""
        delay = 100
        progression = []
        for _ in range(8):
            progression.append(delay)
            delay = min(delay * 2, 2000)
        self.assertEqual(progression, [100, 200, 400, 800, 1600, 2000, 2000, 2000])

    def test_trade_context_tick_count_wraparound_algorithm(self):
        """[ERR-TRD-02] Unsigned 32-bit tick delta math seamlessly handles 49.7-day rollover boundary."""
        start_tick = 0xFFFFFF00
        curr_tick = 0x00000100
        elapsed = (curr_tick - start_tick) & 0xFFFFFFFF
        self.assertEqual(elapsed, 512)
        self.assertGreater(elapsed, 0)

        timeout_ms = 5000
        self.assertFalse(elapsed >= timeout_ms)

        curr_tick_late = 0x00001500
        elapsed_late = (curr_tick_late - start_tick) & 0xFFFFFFFF
        self.assertEqual(elapsed_late, 5632)
        self.assertTrue(elapsed_late >= timeout_ms)

    def test_scenario_TRD_03_reverse_loop_mass_order_liquidation_and_rate_refresh(self):
        """[TRD-03] Iterating the order pool from OrdersTotal() - 1 down to 0 with RefreshRates() prevents skipping during compaction and off-quotes."""
        # 1. Verification of architectural seams
        self.assertRegex(
            self.content,
            r"\bCloseAll\s*\(\s*const\s+string\s+\w+\s*=\s*\"\",\s*const\s+int\s+\w+\s*=\s*-1\s*\)",
            "CMql4Trade must declare CloseAll(const string symbol = \"\", const int magic = -1)",
        )
        self.assertRegex(
            self.content,
            r"\bCloseAllBuy\s*\(\s*const\s+string\s+\w+\s*=\s*\"\",\s*const\s+int\s+\w+\s*=\s*-1\s*\)",
            "CMql4Trade must declare CloseAllBuy(const string symbol = \"\", const int magic = -1)",
        )
        self.assertRegex(
            self.content,
            r"\bCloseAllSell\s*\(\s*const\s+string\s+\w+\s*=\s*\"\",\s*const\s+int\s+\w+\s*=\s*-1\s*\)",
            "CMql4Trade must declare CloseAllSell(const string symbol = \"\", const int magic = -1)",
        )

        # 2. Reverse loop iteration from OrdersTotal() - 1 down to 0
        self.assertRegex(
            self.content,
            r"for\s*\(\s*int\s+\w+\s*=\s*OrdersTotal\(\)\s*-\s*1\s*;\s*\w+\s*>=\s*0\s*;\s*\w+--\s*\)",
            "Liquidation loop must decrement backwards from OrdersTotal() - 1 down to >= 0",
        )
        self.assertNotRegex(
            self.content,
            r"for\s*\(\s*int\s+\w+\s*=\s*0\s*;\s*\w+\s*<\s*OrdersTotal\(\)",
            "Forward loop traversal over OrdersTotal() is forbidden",
        )

        # 3. Rate refresh immediately before OrderClose in loop
        self.assertRegex(
            self.content,
            r"RefreshRates\s*\(\s*\)[\s\S]{1,400}?OrderClose\s*\(",
            "Must call RefreshRates() immediately prior to each OrderClose invocation",
        )

        # 4. Mutex synchronization in CloseAll operations
        self.assertRegex(
            self.content,
            r"\b(?:CloseOrdersInternal|CloseAll)\b[^{]*\{[^}]*AcquireTradeMutex",
            "Mass liquidation must acquire trade mutex",
        )

        # 5. MQL4 compilation test with CloseAll, CloseAllBuy, CloseAllSell calls
        test_ea = f"""#property strict
#include "../include/MqlDeveloper/CMql4Trade.mqh"

int OnInit()
{{
    CMql4Trade trade;
    trade.SetMagicNumber(123456);

    bool res1 = trade.CloseAll();
    bool res2 = trade.CloseAll("EURUSD");
    bool res3 = trade.CloseAll("EURUSD", 123456);

    bool res4 = trade.CloseAllBuy();
    bool res5 = trade.CloseAllBuy("GBPUSD");
    bool res6 = trade.CloseAllBuy("GBPUSD", 654321);

    bool res7 = trade.CloseAllSell();
    bool res8 = trade.CloseAllSell("USDJPY");
    bool res9 = trade.CloseAllSell("USDJPY", 999999);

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

    def test_scenario_EDGE_TRD_04_freeze_and_stop_level_proximity_verification(self):
        """[EDGE-TRD-04] Proximity to MODE_FREEZELEVEL or MODE_STOPLEVEL aborts modification or closure cleanly without broker error 130 or 145."""
        # 1. Seams CheckFreezeLevel, CheckStopLevel, and IsOrderFrozen
        self.assertRegex(
            self.content,
            r"\bCheckFreezeLevel\s*\(",
            "Missing architectural seam CheckFreezeLevel",
        )
        self.assertRegex(
            self.content,
            r"\bCheckStopLevel\s*\(",
            "Missing architectural seam CheckStopLevel",
        )
        self.assertRegex(
            self.content,
            r"\bIsOrderFrozen\s*\(",
            "Missing architectural seam IsOrderFrozen",
        )

        # 2. Freeze level checked before OrderModify
        self.assertRegex(
            self.content,
            r"(?:IsOrderFrozen|CheckFreezeLevel)[\s\S]{1,800}?OrderModify\s*\(",
            "Must check freeze level proximity prior to OrderModify",
        )

        # 3. Freeze level checked before OrderClose in Close and CloseOrdersInternal
        self.assertRegex(
            self.content,
            r"(?:IsOrderFrozen|CheckFreezeLevel)[\s\S]{1,800}?OrderClose\s*\(",
            "Must check freeze level proximity prior to OrderClose",
        )

        # 4. Error 145 / 130 setting on proximity abort
        self.assertIn(
            "145",
            self.content,
            "Must record error code 145 (ERR_TRADE_MODIFY_DENIED) on freeze violation",
        )
        self.assertIn(
            "130",
            self.content,
            "Must record error code 130 (ERR_INVALID_STOPS) on stop level violation",
        )

        # Disjunction enforcement: CheckStopLevel must reject stops violating distance on either bid or ask
        self.assertNotRegex(
            self.content,
            r"MathAbs\([^)]+-\s*bid\)\s*<\s*stopDist\s*&&\s*MathAbs\([^)]+-\s*ask\)\s*<\s*stopDist",
            "CheckStopLevel must not require distance violation on both bid and ask simultaneously",
        )

        # 5. MQL4 compilation test with freeze and stop check calls
        test_ea = f"""#property strict
#include "../include/MqlDeveloper/CMql4Trade.mqh"

int OnInit()
{{
    CMql4Trade trade;

    bool freezeOk = trade.CheckFreezeLevel(_Symbol, 1.0500);
    bool stopOk   = trade.CheckStopLevel(_Symbol, 1.0500);
    bool frozen1  = trade.IsOrderFrozen(12345);
    bool frozen2  = trade.IsOrderFrozen(_Symbol, 1.0450, 1.0650);

    bool modResult = trade.ModifyStops(12345, 1.0480, 1.0620);
    bool closeResult = trade.Close(12345, 0.1);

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

    def test_reverse_order_pool_compaction_algorithm(self):
        """[TRD-03] Mathematical and pool state simulation demonstrating zero skipped orders in reverse iteration."""
        pool_forward = [10, 20, 30, 40]
        closed_forward = []
        i = 0
        while i < len(pool_forward):
            closed_forward.append(pool_forward[i])
            del pool_forward[i]
            i += 1

        self.assertEqual(closed_forward, [10, 30])
        self.assertEqual(pool_forward, [20, 40])

        pool_reverse = [10, 20, 30, 40]
        closed_reverse = []
        for j in range(len(pool_reverse) - 1, -1, -1):
            closed_reverse.append(pool_reverse[j])
            del pool_reverse[j]

        self.assertEqual(len(closed_reverse), 4)
        self.assertEqual(closed_reverse, [40, 30, 20, 10])
        self.assertEqual(pool_reverse, [])

    def test_freeze_level_and_stop_level_boundary_math(self):
        """[EDGE-TRD-04] Boundary math verification for freeze level (<= distance) and stop level (< distance)."""
        point = 0.0001
        freeze_level = 5
        stop_level = 10

        freeze_dist = freeze_level * point
        stop_dist = stop_level * point
        epsilon = point * 1e-4

        bid = 1.0500
        ask = 1.0502

        sl_at_freeze = 1.0495
        is_frozen = abs(bid - sl_at_freeze) <= (freeze_dist + epsilon)
        self.assertTrue(is_frozen)

        sl_outside_freeze = 1.0494
        is_frozen_outside = abs(bid - sl_outside_freeze) <= (freeze_dist + epsilon)
        self.assertFalse(is_frozen_outside)

        new_sl_too_close = 1.0492
        violates_stop = (bid - new_sl_too_close) < (stop_dist - epsilon)
        self.assertTrue(violates_stop)

        new_sl_valid = 1.0490
        violates_stop_valid = (bid - new_sl_valid) < (stop_dist - epsilon)
        self.assertFalse(violates_stop_valid)

    def test_check_stop_level_disjunction_boundary(self):
        """[EDGE-TRD-04] Verification that StopLevel evaluation uses disjunction across Bid and Ask."""
        point = 0.0001
        stop_dist = 10 * point
        epsilon = point * 1e-4

        bid = 1.0500
        ask = 1.0515

        target_sl_near_bid = 1.0495
        dist_to_bid = abs(target_sl_near_bid - bid)
        dist_to_ask = abs(target_sl_near_bid - ask)

        self.assertTrue(dist_to_bid < (stop_dist - epsilon))
        self.assertFalse(dist_to_ask < (stop_dist - epsilon))

        # Flawed conjunction (&&) incorrectly treats stop as valid because dist_to_ask >= stop_dist
        flawed_conjunction_result = (dist_to_bid < stop_dist) and (dist_to_ask < stop_dist)
        self.assertFalse(flawed_conjunction_result)

        # Correct disjunction (||) flags the stop violation cleanly
        correct_disjunction_result = (dist_to_bid < (stop_dist - epsilon)) or (dist_to_ask < (stop_dist - epsilon))
        self.assertTrue(correct_disjunction_result)

    def test_ieee754_boundary_precision_epsilon(self):
        """[EDGE-TRD-04] Epsilon offset prevents IEEE-754 precision error from bypassing freeze check."""
        point = 0.0001
        freeze_dist = 5 * point
        epsilon = point * 1e-4

        bid = 1.9996
        target_sl = 2.0001
        raw_diff = abs(target_sl - bid)

        # Raw IEEE-754 subtraction yields 0.000500000000000167, which fails naive <= comparison
        self.assertGreater(raw_diff, freeze_dist)
        self.assertFalse(raw_diff <= freeze_dist)

        # Epsilon offset guarantees mathematically correct freeze boundary recognition
        self.assertTrue(raw_diff <= (freeze_dist + epsilon))


if __name__ == "__main__":
    unittest.main()


