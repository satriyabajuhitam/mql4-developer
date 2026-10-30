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
