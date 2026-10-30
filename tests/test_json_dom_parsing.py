import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"
JASON_MQH_PATH = PLUGIN_ROOT / "include" / "MqlDeveloper" / "JAson.mqh"


class TestJsonDomParsingAndMemory(unittest.TestCase):
    """
    Automated behavior tests for pure MQL4 JSON DOM parser and memory lifecycle:
    - [JSON-01]: DOM parsing and type extraction supporting variant types and bracket operator.
    - [JSON-03]: DOM memory lifecycle, recursive dynamic pointer deletion, and leak-free destruction.
    """

    def setUp(self):
        self.assertTrue(JASON_MQH_PATH.exists(), f"JAson.mqh not found at {JASON_MQH_PATH}")
        self.jason_content = JASON_MQH_PATH.read_text(encoding="utf-8")

    def _run_harness(self, file_path, strict=True):
        cmd = ["bash", str(HARNESS_PATH), "--file", str(file_path)]
        if strict:
            cmd.append("--strict")
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

    def test_scenario_JSON_01_pure_mql4_dll_free_and_strict(self):
        """
        [JSON-01] Verify JAson.mqh is pure MQL4 without DLL imports and adheres to strict mode.
        """
        self.assertIn("#property strict", self.jason_content, "JAson.mqh must declare #property strict")
        self.assertNotIn("#import", self.jason_content, "JAson.mqh must be pure MQL4 without DLL imports (#import)")

    def test_scenario_JSON_01_variant_types_and_bracket_operator(self):
        """
        [JSON-01] Verify variant node types and bracket operator chaining on DOM tree.
        """
        required_types = ["jtUNDEF", "jtNULL", "jtBOOL", "jtINT", "jtDBL", "jtSTR", "jtARRAY", "jtOBJ"]
        for t in required_types:
            self.assertIn(t, self.jason_content, f"Enum enJAType must declare variant type {t}")

        # Compile MQL4 test script exercising DOM bracket chaining and type extractions
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   CJAVal json;
   string sample = "{\\"user\\":{\\"id\\":42,\\"name\\":\\"trader\\"},\\"rates\\":[1.1234,1.1235],\\"active\\":true,\\"extra\\":null}";
   bool ok = json.Deserialize(sample);
   if(!ok) return INIT_FAILED;

   // Overloaded bracket syntax and type extraction
   int userId = json["user"]["id"].ToInt();
   string userName = json["user"]["name"].ToStr();
   double rate0 = json["rates"][0].ToDbl();
   double rate1 = json["rates"][1].ToDbl();
   bool isActive = json["active"].ToBool();
   enJAType extraType = json["extra"].Type();

   if(userId != 42 || userName != "trader" || rate0 <= 0.0 || !isActive || extraType != jtNULL)
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Bracket chaining test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_JSON_03_memory_lifecycle_and_pointer_management(self):
        """
        [JSON-03] Verify dynamic child node pointers m_e[] are recursively deleted in Clear() and destructor.
        """
        self.assertTrue(re.search(r"CJAVal\s*\*\s*m_e\s*\[\s*\]", self.jason_content), "CJAVal must declare child pointer array m_e[]")
        self.assertIn("delete", self.jason_content, "JAson.mqh must implement dynamic pointer deletion")
        self.assertIn("CheckPointer", self.jason_content, "JAson.mqh must guard pointer deletion with CheckPointer")

        # Compile MQL4 script verifying nested DOM allocation and explicit Clear() reset
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   // Deep nested dynamic allocation
   CJAVal root;
   root["level1"]["level2"]["level3"]["level4"]["level5"] = 999;
   if(root["level1"]["level2"]["level3"]["level4"]["level5"].ToInt() != 999)
      return INIT_FAILED;

   // Explicit reset and recursive clearing
   root.Clear();
   if(root.Size() != 0 || root.Type() != jtUNDEF)
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Memory lifecycle test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)


    def test_scenario_JSON_01_malformed_syntax_error_returns_false(self):
        """
        [JSON-01] Verify that malformed syntax gracefully returns false without crashing.
        """
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   CJAVal val;

   // Test 1: Unclosed object
   if(val.Deserialize("{\\"key\\": 123"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   // Test 2: Missing colon
   if(val.Deserialize("{\\"key\\" 123}"))
      return INIT_FAILED;

   // Test 3: Unclosed string
   if(val.Deserialize("{\\"key\\": \\"unterminated}"))
      return INIT_FAILED;

   // Test 4: Trailing garbage
   if(val.Deserialize("{\\"key\\": 123} trailing"))
      return INIT_FAILED;

   // Test 5: Empty input
   if(val.Deserialize(""))
      return INIT_FAILED;

   return INIT_SUCCEEDED;
}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Malformed syntax test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_JSON_01_nested_arrays_and_primitives_matrix(self):
        """
        [JSON-01] Verify parsing and extraction across arrays, objects, scientific numbers, and escape characters.
        """
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   CJAVal json;
   string payload = "{\\"matrix\\":[[10, 20],[30, 40]], \\"exp\\": 1.25e-3, \\"neg\\": -987.65, \\"str\\": \\"hello\\\\nworld\\", \\"flags\\":[true, false, null]}";
   if(!json.Deserialize(payload))
      return INIT_FAILED;

   if(json["matrix"][0][0].ToInt() != 10) return INIT_FAILED;
   if(json["matrix"][0][1].ToInt() != 20) return INIT_FAILED;
   if(json["matrix"][1][0].ToInt() != 30) return INIT_FAILED;
   if(json["matrix"][1][1].ToInt() != 40) return INIT_FAILED;

   if(json["exp"].ToDbl() <= 0.0) return INIT_FAILED;
   if(json["neg"].ToDbl() >= 0.0) return INIT_FAILED;
   if(json["flags"][0].ToBool() != true) return INIT_FAILED;
   if(json["flags"][1].ToBool() != false) return INIT_FAILED;
   if(json["flags"][2].Type() != jtNULL) return INIT_FAILED;

   return INIT_SUCCEEDED;
}
"""
        with tempfile.NamedTemporaryFile(dir=str(PLUGIN_ROOT / "tests"), suffix=".mq4", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(test_mql)
            temp_path = tf.name

        try:
            proc = self._run_harness(temp_path, strict=True)
            self.assertEqual(
                proc.returncode,
                0,
                f"Nested matrix test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)


if __name__ == "__main__":
    unittest.main()

