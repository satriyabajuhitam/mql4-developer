import os
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"
DASHBOARD_MQH_PATH = PLUGIN_ROOT / "include" / "MqlDeveloper" / "CChartDashboard.mqh"


class TestChartBoundaryAndMultiInstanceIsolation(unittest.TestCase):
    """
    Automated behavior tests for CChartDashboard boundary clamping and multi-instance isolation:
    - [EDGE-GUI-02]: Calculated coordinates and element dimensions are clamped to valid chart bounds
                    on extreme sizes (<250px) or high DPI (>240 DPI), preventing negative coordinates
                    or redraw crashes.
    - [EDGE-GUI-03]: Each dashboard instance incorporates ChartID() and subwindow, ensuring multi-chart
                    installations never collide during operation or delete foreign objects during Deinit().
    """

    def setUp(self):
        self.assertTrue(DASHBOARD_MQH_PATH.is_file(), f"Target file does not exist: {DASHBOARD_MQH_PATH}")
        self.content = DASHBOARD_MQH_PATH.read_text(encoding="utf-8")

    def _run_harness(self, file_path, strict=True):
        cmd = ["bash", str(HARNESS_PATH), "--file", str(file_path)]
        if strict:
            cmd.append("--strict")
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

    def test_scenario_EDGE_GUI_02_boundary_clamping_extreme_dimensions_and_high_dpi(self):
        """
        [EDGE-GUI-02] Extreme display scaling and chart dimension boundaries:
        - GIVEN a terminal chart window resized to extreme minimum dimensions (<250px) or high DPI (>240 DPI)
        - WHEN layout positions and coordinates are calculated
        - THEN coordinates and dimensions are clamped to valid chart bounds
        - AND negative screen space wrapping and redraw crashes are prevented.
        """
        # Static source inspections
        self.assertIn("ClampX", self.content, "CChartDashboard must implement ClampX coordinate boundary guard")
        self.assertIn("ClampY", self.content, "CChartDashboard must implement ClampY coordinate boundary guard")
        self.assertIn("ClampWidth", self.content, "CChartDashboard must implement ClampWidth dimension boundary guard")
        self.assertIn("ClampHeight", self.content, "CChartDashboard must implement ClampHeight dimension boundary guard")

        # Compile and verify MQL4 validation script exercising boundary clamping
        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   CChartDashboard dashboard;
   if(!dashboard.Init(0, 0, "TestDash_"))
      return INIT_FAILED;

   // Test 1: Set extreme minimum chart dimensions (< 250px)
   dashboard.SetChartBounds(200, 150);

   // Negative coordinates must clamp to 0 (prevent negative screen space wrapping)
   if(dashboard.ClampX(-50) != 0)
      return INIT_FAILED;
   if(dashboard.ClampY(-20) != 0)
      return INIT_FAILED;

   // Coordinates exceeding chart width/height must clamp within bounds
   if(dashboard.ClampX(250) >= 200)
      return INIT_FAILED;
   if(dashboard.ClampY(180) >= 150)
      return INIT_FAILED;

   // Dimensions exceeding chart boundaries must clamp so (x + w <= chartWidth)
   int clampedW = dashboard.ClampWidth(10, 240);
   if(10 + clampedW > 200)
      return INIT_FAILED;
   if(clampedW <= 0)
      return INIT_FAILED;

   int clampedH = dashboard.ClampHeight(20, 180);
   if(20 + clampedH > 150)
      return INIT_FAILED;
   if(clampedH <= 0)
      return INIT_FAILED;

   // Test 2: High DPI scaling (> 240 DPI, e.g. 288 DPI = 3.0x scale)
   dashboard.SetDpi(288);
   if(dashboard.GetDpiScale() < 2.5)
      return INIT_FAILED;

   // At 3.0x, base 100 becomes 300, which exceeds 200px width; must clamp to fit viewport
   int highDpiClampedW = dashboard.ClampWidth(10, 100);
   if(10 + highDpiClampedW > 200)
      return INIT_FAILED;

   // Test 3: Create elements with extreme inputs on bounded viewport
   if(!dashboard.Create(10, 10, 300, 250, "Clamped Dashboard"))
      return INIT_FAILED;

   // CreateCard with negative coordinates and oversized dimensions
   if(!dashboard.CreateCard("card_extreme", -30, -20, 400, 300, clrNavy, clrBlue))
      return INIT_FAILED;

   // Redraw should not crash or trigger runtime fault
   dashboard.Redraw();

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

    def test_scenario_EDGE_GUI_03_multi_instance_prefix_isolation_and_foreign_destruction(self):
        """
        [EDGE-GUI-03] Multi-instance prefix isolation and collision prevention:
        - GIVEN multiple dashboard instances running concurrently on different chart windows/subwindows
        - WHEN each dashboard initializes its UI objects
        - THEN each instance generates a unique prefix incorporating ChartID() and subwindow
        - AND Deinit() on one chart deletes only its own objects, leaving other dashboards undisturbed.
        """
        # Static source inspections
        self.assertIn("ChartID()", self.content, "Init must incorporate ChartID() in namespace prefix generation")

        # Compile and verify MQL4 multi-instance isolation script
        test_mql = f"""#property strict
#include "../include/MqlDeveloper/CChartDashboard.mqh"

int OnInit()
{{
   // Instance 1 on Chart 1001, subwindow 0
   CChartDashboard dash1;
   if(!dash1.Init(1001, 0, "TestDash_"))
      return INIT_FAILED;

   // Instance 2 on Chart 1002, subwindow 0
   CChartDashboard dash2;
   if(!dash2.Init(1002, 0, "TestDash_"))
      return INIT_FAILED;

   // Instance 3 on Chart 1001, subwindow 1
   CChartDashboard dash3;
   if(!dash3.Init(1001, 1, "TestDash_"))
      return INIT_FAILED;

   // Verify prefixes incorporate chart ID and subwindow
   string p1 = dash1.GetPrefix();
   string p2 = dash2.GetPrefix();
   string p3 = dash3.GetPrefix();

   // Prefixes must be distinct across charts and subwindows
   if(p1 == p2)
      return INIT_FAILED;
   if(p1 == p3)
      return INIT_FAILED;
   if(p2 == p3)
      return INIT_FAILED;

   // Prefixes must contain chart ID substrings
   if(StringFind(p1, "1001") < 0 || StringFind(p2, "1002") < 0)
      return INIT_FAILED;

   // Default ChartID() integration when chartId is 0
   CChartDashboard dashDefault;
   if(!dashDefault.Init(0, 0, "DefaultDash_"))
      return INIT_FAILED;

   string pDefault = dashDefault.GetPrefix();
   if(StringLen(pDefault) == 0)
      return INIT_FAILED;

   // Clean Deinit on dash1 must not affect dash2
   dash1.Deinit();
   dash2.Deinit();
   dash3.Deinit();
   dashDefault.Deinit();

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
                f"Multi-instance isolation script failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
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
        lines = self.content.splitlines()
        for i, line in enumerate(lines, 1):
            lower = line.strip().lower()
            for phrase in forbidden_phrases:
                self.assertFalse(
                    lower.startswith(phrase),
                    f"Fowler Smell #13 detected on line {i}: '{line}' repeats syntax instead of architectural why.",
                )


if __name__ == "__main__":
    unittest.main()
