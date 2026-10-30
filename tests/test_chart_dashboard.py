import os
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"
DASHBOARD_MQH_PATH = PLUGIN_ROOT / "include" / "MqlDeveloper" / "CChartDashboard.mqh"


class TestChartDashboardDpiLayoutAndDestruction(unittest.TestCase):
    """
    Automated behavior tests for CChartDashboard DPI layout and namespace destruction:
    - [GUI-01]: UI dimensions and fonts scale proportionally using TERMINAL_SCREEN_DPI / 96.0,
                constructed purely from native objects without Win32 DLLs.
    - [GUI-03]: Calling Deinit() invokes ObjectsDeleteAll(0, m_prefix) and ChartRedraw(0),
                leaving zero orphaned visual elements on the chart.
    """

    def setUp(self):
        self.assertTrue(DASHBOARD_MQH_PATH.exists(), f"CChartDashboard.mqh not found at {DASHBOARD_MQH_PATH}")
        self.dashboard_content = DASHBOARD_MQH_PATH.read_text(encoding="utf-8")

    def _run_harness(self, file_path, strict=True):
        cmd = ["bash", str(HARNESS_PATH), "--file", str(file_path)]
        if strict:
            cmd.append("--strict")
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

    def test_scenario_GUI_01_native_pure_mql4_dll_free_and_strict(self):
        """
        [GUI-01] Verify CChartDashboard.mqh is pure MQL4 without DLL imports and adheres to strict mode.
        """
        self.assertIn("#property strict", self.dashboard_content, "CChartDashboard.mqh must declare #property strict")
        self.assertNotIn("#import", self.dashboard_content, "CChartDashboard.mqh must be pure native MQL4 without Win32 DLL imports (#import)")

    def test_scenario_GUI_01_dpi_autoscaling_and_native_objects(self):
        """
        [GUI-01] Verify high-DPI scaling calculation and native object constants.
        """
        self.assertIn("TERMINAL_SCREEN_DPI", self.dashboard_content, "Must query TERMINAL_SCREEN_DPI for high-DPI scaling")
        self.assertIn("96.0", self.dashboard_content, "Must normalize DPI against baseline 96.0")

        for obj_type in ["OBJ_RECTANGLE_LABEL", "OBJ_LABEL", "OBJ_BUTTON", "OBJ_EDIT"]:
            self.assertIn(obj_type, self.dashboard_content, f"CChartDashboard must implement native chart object {obj_type}")

        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   if(!dashboard.Init(0, 0, "TestDash_"))
      return INIT_FAILED;

   int scaledW = dashboard.Scale(240);
   int scaledH = dashboard.Scale(180);
   int scaledFont = dashboard.Scale(9);
   if(scaledW <= 0 || scaledH <= 0 || scaledFont <= 0)
      return INIT_FAILED;

   if(!dashboard.Create(10, 20, 240, 180, "Dashboard Panel"))
      return INIT_FAILED;

   if(!dashboard.CreateCard("card_main", 10, 20, 220, 140, C'24,28,36', clrDodgerBlue))
      return INIT_FAILED;
   if(!dashboard.CreateLabel("lbl_title", 20, 30, "System Status: ACTIVE", clrLimeGreen, 10))
      return INIT_FAILED;
   if(!dashboard.CreateButton("btn_action", 20, 60, 100, 28, "Execute", clrSteelBlue, clrWhite, 9))
      return INIT_FAILED;
   if(!dashboard.CreateEdit("edt_lots", 130, 60, 80, 28, "0.10", C'40,44,52', clrWhite, 9, "Segoe UI", false))
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Dashboard creation and DPI layout failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_GUI_01_dpi_boundary_and_dimension_clamping(self):
        """
        [GUI-01] Verify boundary conditions: divide-by-zero protection, anti-truncation, and dimension validation.
        """
        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;

   if(dashboard.GetDpiScale() <= 0.0)
      return INIT_FAILED;

   if(dashboard.Scale(0) != 0)
      return INIT_FAILED;

   if(dashboard.Scale(1) < 1)
      return INIT_FAILED;

   if(dashboard.Scale(-5) > -1)
      return INIT_FAILED;

   if(dashboard.Create(10, 20, 0, 100, "InvalidZeroWidth"))
      return INIT_FAILED;

   if(dashboard.Create(10, 20, 100, -5, "InvalidNegativeHeight"))
      return INIT_FAILED;

   if(dashboard.CreateCard("", 10, 20, 100, 100, clrWhite))
      return INIT_FAILED;

   if(dashboard.CreateCard("card_zero_w", 10, 20, 0, 50, clrWhite))
      return INIT_FAILED;

   if(dashboard.CreateButton("btn_zero_h", 10, 20, 50, 0, "Test", clrRed))
      return INIT_FAILED;

   if(dashboard.CreateEdit("edt_zero_dim", 10, 20, 0, 0, "Val", clrGray))
      return INIT_FAILED;

   if(dashboard.CreateLabel("", 10, 20, "Text", clrWhite))
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Boundary clamping validation script failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_GUI_03_zero_leak_namespace_destruction(self):
        """
        [GUI-03] Verify Deinit() invokes ObjectsDeleteAll(0, m_prefix) and ChartRedraw(0).
        """
        self.assertIn("ObjectsDeleteAll", self.dashboard_content, "Deinit must invoke ObjectsDeleteAll targeting m_prefix")
        self.assertIn("ChartRedraw", self.dashboard_content, "Deinit must invoke ChartRedraw to purge visuals immediately")

        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   if(!dashboard.Init(0, 0, "TestDash_"))
      return INIT_FAILED;

   if(!dashboard.Create(10, 20, 200, 100, "Cleanup Panel"))
      return INIT_FAILED;

   dashboard.Deinit();

   return INIT_SUCCEEDED;
}}

void OnDeinit(const int reason)
{{
   CChartDashboard dashboard;
   dashboard.Init(0, 0, "TestDash_");
   dashboard.Deinit();
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Dashboard destruction test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_GUI_03_prefix_isolation_and_empty_prefix_fallback(self):
        """
        [GUI-03] Verify empty prefix falls back to safe namespace to prevent chart wipeout.
        """
        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   dashboard.Init(0, 0, "");

   if(StringLen(dashboard.GetPrefix()) == 0)
      return INIT_FAILED;

   dashboard.Deinit();

   CChartDashboard dashCustomChart;
   dashCustomChart.Init(12345, 0, "Custom_");
   dashCustomChart.Deinit();

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Prefix fallback and chart isolation test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_GUI_02_chartevent_routing_and_input_sanitization(self):
        """
        [GUI-02] OnChartEvent routes click events to action callbacks, resetting button state,
        and sanitizes numeric edit field entries before applying them to configuration.
        """
        self.assertIn("#include \"CMql4Trade.mqh\"", self.dashboard_content, "CChartDashboard must include CMql4Trade.mqh for trade action integration")
        self.assertIn("CHARTEVENT_OBJECT_CLICK", self.dashboard_content, "Must handle CHARTEVENT_OBJECT_CLICK in OnEvent")
        self.assertIn("CHARTEVENT_OBJECT_ENDEDIT", self.dashboard_content, "Must handle CHARTEVENT_OBJECT_ENDEDIT in OnEvent")
        self.assertIn("ResetButton", self.dashboard_content, "Must reset button state on click")
        self.assertIn("SetTradeManager", self.dashboard_content, "Must support trade manager attachment")
        self.assertIn("RegisterAction", self.dashboard_content, "Must support registering button action callbacks")

        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

bool g_actionCalled = false;
void OnTestAction(void)
{{
   g_actionCalled = true;
}}

int OnInit()
{{
   CChartDashboard dashboard;
   CMql4Trade trade;

   if(!dashboard.Init(0, 0, "TestDash_"))
      return INIT_FAILED;

   dashboard.SetTradeManager(&trade);

   if(!dashboard.Create(10, 20, 260, 200, "Interactive Dashboard"))
      return INIT_FAILED;

   if(!dashboard.CreateButton("btn_exec", 20, 60, 100, 28, "Execute", clrSteelBlue))
      return INIT_FAILED;

   if(!dashboard.CreateEdit("edt_lots", 130, 60, 90, 28, "0.10", C'40,44,52', clrWhite, 9, "Segoe UI", false))
      return INIT_FAILED;

   dashboard.RegisterAction("btn_exec", OnTestAction);
   dashboard.RegisterTradeAction("btn_close_all", DASHBOARD_ACTION_CLOSE_ALL);
   dashboard.RegisterTradeAction("btn_pause", DASHBOARD_ACTION_PAUSE_TRADING);
   dashboard.RegisterEditField("edt_lots", 0.10, 0.01, 50.0, 2);

   long lp = 0;
   double dp = 0.0;
   string spForeign = "Foreign_btn_exec";
   string spExec = "TestDash_btn_exec";
   string spPause = "TestDash_btn_pause";
   string spLots = "TestDash_edt_lots";

   // Foreign prefix must be ignored
   dashboard.OnEvent(CHARTEVENT_OBJECT_CLICK, lp, dp, spForeign);

   // Matching prefix click event routes to action and resets button
   dashboard.OnEvent(CHARTEVENT_OBJECT_CLICK, lp, dp, spExec);

   // Trade action routing
   dashboard.OnEvent(CHARTEVENT_OBJECT_CLICK, lp, dp, spPause);
   if(!dashboard.IsTradingPaused())
      return INIT_FAILED;

   // Overload with string parameter
   dashboard.OnEvent(CHARTEVENT_OBJECT_CLICK, "TestDash_btn_exec");

   // Edit field sanitization and configuration application
   dashboard.OnEvent(CHARTEVENT_OBJECT_ENDEDIT, lp, dp, spLots);
   double configuredLots = dashboard.GetConfigValue("edt_lots", 0.0);
   if(configuredLots <= 0.0)
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Interactive event routing test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_ERR_GUI_01_input_validation_failure_and_rollback(self):
        """
        [ERR-GUI-01] Invalid alphanumeric or out-of-bounds inputs to edit fields are detected,
        rejected, reverted to the last valid value, and trigger an on-chart alert notice.
        """
        self.assertIn("Alert(", self.dashboard_content, "Must trigger on-chart Alert notice on validation failure")
        self.assertIn("lastValid", self.dashboard_content, "Must maintain last valid value for rollback")

        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   if(!dashboard.Init(0, 0, "TestDash_"))
      return INIT_FAILED;

   if(!dashboard.Create(10, 20, 260, 200, "Validation Dashboard"))
      return INIT_FAILED;

   if(!dashboard.CreateEdit("edt_risk", 20, 60, 100, 28, "2.0", C'40,44,52', clrWhite, 9, "Segoe UI", false))
      return INIT_FAILED;

   dashboard.RegisterEditField("edt_risk", 2.0, 0.5, 10.0, 1);

   // Direct method validation testing
   if(!dashboard.ValidateInput("edt_risk", "5.0"))
      return INIT_FAILED;

   // Alphanumeric failure detection
   if(dashboard.ValidateInput("edt_risk", "invalid_text"))
      return INIT_FAILED;

   // Negative value failure detection
   if(dashboard.ValidateInput("edt_risk", "-2.5"))
      return INIT_FAILED;

   // Out-of-bounds upper limit failure detection
   if(dashboard.ValidateInput("edt_risk", "25.0"))
      return INIT_FAILED;

   // Out-of-bounds lower limit failure detection
   if(dashboard.ValidateInput("edt_risk", "0.1"))
      return INIT_FAILED;

   long lp = 0;
   double dp = 0.0;
   string spRisk = "TestDash_edt_risk";

   // Rollback verification on invalid input event
   dashboard.OnEvent(CHARTEVENT_OBJECT_ENDEDIT, lp, dp, spRisk);
   dashboard.OnEvent(CHARTEVENT_OBJECT_ENDEDIT, "TestDash_edt_risk");

   if(dashboard.GetEditValue("edt_risk") != 2.0)
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Validation failure and rollback test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_GUI_02_prefix_isolation_and_foreign_object_collision_prevention(self):
        """
        [GUI-02] Prefix isolation and collision prevention:
        - Avoid collisions with chart objects that share substring prefixes (e.g. Dash_ vs Dash_0_)
        - Foreign edit fields and unmapped objects must be rejected by OnEvent without touching configs or visual state
        - Full object names (sparam) must be resolvable by FindEditField, ValidateInput, and GetEditValue.
        """
        self.assertIn("StripPrefix", self.dashboard_content, "Must implement StripPrefix to safely resolve full chart object names")
        self.assertIn("IsDashboardButton", self.dashboard_content, "Must guard button clicks with IsDashboardButton")

        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   if(!dashboard.Init(0, 0, "Dash_"))
      return INIT_FAILED;

   if(!dashboard.Create(10, 20, 260, 200, "Collision Guard Test"))
      return INIT_FAILED;

   if(!dashboard.CreateButton("btn_action", 20, 60, 100, 28, "Action", clrSteelBlue))
      return INIT_FAILED;

   if(!dashboard.CreateEdit("edt_volume", 130, 60, 90, 28, "1.50", C'40,44,52', clrWhite, 9, "Segoe UI", false))
      return INIT_FAILED;

   dashboard.RegisterEditField("edt_volume", 1.50, 0.10, 10.0, 2);

   // 1. IsDashboardButton returns true for registered buttons, false for cards and unowned objects
   if(!dashboard.IsDashboardButton("btn_action"))
      return INIT_FAILED;
   if(!dashboard.IsDashboardButton("btn_close_all"))
      return INIT_FAILED;
   if(dashboard.IsDashboardButton("panel_bg"))
      return INIT_FAILED;
   if(dashboard.IsDashboardButton("0_foreign_btn"))
      return INIT_FAILED;

   // 2. ValidateInput works with short name and full prefixed object name
   string fullName = dashboard.GetPrefix() + "edt_volume";
   if(!dashboard.ValidateInput("edt_volume", "5.0"))
      return INIT_FAILED;
   if(!dashboard.ValidateInput(fullName, "5.0"))
      return INIT_FAILED;

   // Boundary checks with full prefixed name
   if(dashboard.ValidateInput(fullName, "15.0"))
      return INIT_FAILED;
   if(dashboard.ValidateInput(fullName, "0.05"))
      return INIT_FAILED;

   // 3. Values accessible via both short and full prefixed name
   if(dashboard.GetEditValue(fullName) != 1.50)
      return INIT_FAILED;

   // 4. Foreign event with substring prefix must be safely ignored by OnEvent
   long lp = 0;
   double dp = 0.0;
   string spSubstringCollision = dashboard.GetPrefix() + "0_foreign_object";
   dashboard.OnEvent(CHARTEVENT_OBJECT_CLICK, lp, dp, spSubstringCollision);
   dashboard.OnEvent(CHARTEVENT_OBJECT_ENDEDIT, lp, dp, spSubstringCollision);

   // Config table must not be corrupted by foreign object
   if(dashboard.GetConfigString("0_foreign_object", "") != "")
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Prefix isolation and collision prevention test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_ERR_GUI_01_numeric_sanitization_scientific_and_boundary_validation(self):
        """
        [ERR-GUI-01] Rigorous numeric input sanitization and boundary testing:
        - Rejection of scientific notation ('1e5', '1E-2')
        - Rejection of multiple decimal points ('1.2.3', '1..2', '1.2,3')
        - Rejection of empty string and whitespace-only
        - Sanitization of leading/trailing whitespace ('  2.50  ')
        - Floating point tolerance on exact min/max bounds (0.01, 50.0)
        """
        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   if(!dashboard.Init(0, 0, "TestDash_"))
      return INIT_FAILED;

   if(!dashboard.Create(10, 20, 260, 200, "Validation Test"))
      return INIT_FAILED;

   dashboard.RegisterEditField("edt_lots", 0.10, 0.01, 50.0, 2);

   // 1. Scientific notation must be rejected as invalid alphanumeric input
   if(dashboard.ValidateInput("edt_lots", "1e5"))
      return INIT_FAILED;
   if(dashboard.ValidateInput("edt_lots", "1E-2"))
      return INIT_FAILED;
   if(dashboard.ValidateInput("edt_lots", "1e+2"))
      return INIT_FAILED;

   // 2. Multiple decimal points and mixed delimiters must be rejected
   if(dashboard.ValidateInput("edt_lots", "1.2.3"))
      return INIT_FAILED;
   if(dashboard.ValidateInput("edt_lots", "1..2"))
      return INIT_FAILED;
   if(dashboard.ValidateInput("edt_lots", "1.2,3"))
      return INIT_FAILED;

   // 3. Empty string and whitespace-only must be rejected
   if(dashboard.ValidateInput("edt_lots", ""))
      return INIT_FAILED;
   if(dashboard.ValidateInput("edt_lots", "   "))
      return INIT_FAILED;

   // 4. Leading and trailing whitespace must be sanitized and accepted
   if(!dashboard.ValidateInput("edt_lots", "  2.50  "))
      return INIT_FAILED;
   if(!dashboard.ValidateInput("edt_lots", "5,0"))
      return INIT_FAILED;

   // 5. Exact boundary edge cases (min lot = 0.01, max lot = 50.0)
   if(!dashboard.ValidateInput("edt_lots", "0.01"))
      return INIT_FAILED;
   if(!dashboard.ValidateInput("edt_lots", "50.0"))
      return INIT_FAILED;
   if(!dashboard.ValidateInput("edt_lots", "50.00"))
      return INIT_FAILED;

   // Boundary violations
   if(dashboard.ValidateInput("edt_lots", "0.009"))
      return INIT_FAILED;
   if(dashboard.ValidateInput("edt_lots", "0.00"))
      return INIT_FAILED;
   if(dashboard.ValidateInput("edt_lots", "50.01"))
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Numeric sanitization and boundary test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_GUI_02_button_state_reset_and_trade_manager_null_safety(self):
        """
        [GUI-02] Button state reset and trade manager safety:
        - Buttons reset state unconditionally without throwing unhandled exceptions when trade manager is NULL
        - Error alerts emitted rather than false positive emergency notices on NULL trade manager
        """
        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   if(!dashboard.Init(0, 0, "TestDash_"))
      return INIT_FAILED;

   if(!dashboard.Create(10, 20, 260, 200, "Button Safety Test"))
      return INIT_FAILED;

   if(!dashboard.CreateButton("btn_test", 20, 60, 100, 28, "Test", clrSteelBlue))
      return INIT_FAILED;

   // Trade manager is intentionally NULL; actions must fail safely without crash
   dashboard.SetTradeManager(NULL);

   // Dispatch emergency close button without trade manager: must handle gracefully
   long lp = 0;
   double dp = 0.0;
   string spEmerg = "TestDash_btn_emergency";
   dashboard.OnEvent(CHARTEVENT_OBJECT_CLICK, lp, dp, spEmerg);

   // ResetButton must accept short and full names
   if(!dashboard.ResetButton("btn_test"))
      return INIT_FAILED;
   if(!dashboard.ResetButton(dashboard.GetPrefix() + "btn_test"))
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Button safety and null trade manager test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_clean_comment_discipline_fowler_smell_13_ban(self):
        """
        Audit CChartDashboard.mqh for Fowler Code Smell #13 (ban on obvious comments narrating syntax).
        """
        forbidden_phrases = [
            "// set ",
            "// return ",
            "// create ",
            "// delete ",
            "// initialize ",
            "// constructor",
            "// destructor",
            "// call ",
        ]
        lines = self.dashboard_content.splitlines()
        for i, line in enumerate(lines, 1):
            lower = line.strip().lower()
            for phrase in forbidden_phrases:
                self.assertFalse(
                    lower.startswith(phrase),
                    f"Fowler Smell #13 detected on line {i}: '{line}' repeats syntax instead of architectural why.",
                )


if __name__ == "__main__":
    unittest.main()

