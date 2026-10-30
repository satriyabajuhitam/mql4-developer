import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"
JASON_MQH_PATH = PLUGIN_ROOT / "include" / "MqlDeveloper" / "JAson.mqh"


class TestJsonErrorRecoveryAndScalarBoundaries(unittest.TestCase):
    """
    Automated behavior tests for JSON syntax error recovery and scalar primitive boundaries:
    - [ERR-JSON-01]: Malformed or truncated JSON strings return boolean false cleanly without
                     crashing the terminal or leaking memory, resetting the target instance to an empty valid state.
    - [EDGE-JSON-03]: Empty strings or whitespace return false without null pointer faults, while
                       standalone primitives (true, false, null, 12345) parse into their corresponding typed nodes.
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

    def test_scenario_ERR_JSON_01_unescaped_control_character_rejection(self):
        """
        [ERR-JSON-01] Strings containing unescaped control characters (< 32) must be rejected as invalid syntax.
        RFC 8259 Section 7 requires unescaped control characters U+0000 through U+001F to be escaped.
        """
        self.assertRegex(
            self.jason_content,
            r"c\s*<\s*32",
            "JAson.mqh must explicitly guard against unescaped control characters (c < 32) in strings",
        )

    def test_scenario_ERR_JSON_01_strict_escape_validation(self):
        """
        [ERR-JSON-01] Invalid escape sequences must return false rather than silently accepting corrupted tokens.
        RFC 8259 Section 7 strictly bounds valid escapes to quotation-mark, reverse-solidus, solidus,
        b, f, n, r, t, and 4-hex u-sequences.
        """
        self.assertRegex(
            self.jason_content,
            r"switch\s*\(\s*esc\s*\)[\s\S]*?default:\s*return\s+false;",
            "JAson.mqh must explicitly reject invalid escape sequences with default: return false;",
        )

    def test_scenario_ERR_JSON_01_trailing_garbage_clean_state_reset(self):
        """
        [ERR-JSON-01] Trailing garbage after valid JSON must cleanly call Clear() and return false.
        RFC 8259 grammar requires the document to encompass exactly one top-level value without unparsed trailing text.
        """
        self.assertRegex(
            self.jason_content,
            r"virtual\s+bool\s+Deserialize[\s\S]*?if\s*\(\s*pos\s*!=\s*len\s*\)\s*\{\s*Clear\(\s*\);\s*return\s+false;\s*\}",
            "CJAVal::Deserialize must explicitly Clear() and return false if trailing garbage remains",
        )

    def test_scenario_ERR_JSON_01_malformed_and_truncated_syntax_recovery_mql(self):
        """
        [ERR-JSON-01] MQL4 test script asserting syntax error recovery, clean false return, and empty state reset.
        Pre-populates the target instance with dynamic DOM children before each failure case to guarantee that
        all child node pointers are recursively deleted and the instance is completely reset without memory leaks.
        """
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

bool Prepopulate(CJAVal &val)
{
   val["alpha"]["child"] = 100;
   val["beta"][0] = "item1";
   val["beta"][1] = "item2";
   return (val.Type() == jtOBJ && val.Size() == 2);
}

int OnInit()
{
   CJAVal val;

   // RFC 8259 Section 4: Object grammar requires closing brace
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"key\\": 123")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0 || val.HasKey("alpha")) return INIT_FAILED;

   // Deep nested unclosed container must cascade recursive child cleanup
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"outer\\": {\\"inner\\": [1, 2,")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 Section 5: Array grammar requires closing bracket
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"key\\": [1, 2,")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 forbids trailing commas after final object member
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"key\\": 123,}")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 forbids trailing commas after final array element
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("[1, 2,]")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // Double delimiter syntax errors
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"a\\": 1,, \\"b\\": 2}")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("[1,, 2]")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 Section 4: Colon separator is required between key and value
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"key\\" 123}")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // Value token cannot be omitted after member colon
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"key\\":}")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 Section 7: Unclosed string token must not run past EOF
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"key\\": \\"unclosed}")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // Trailing garbage after valid container must invalidate entire document
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{\\"key\\": 123} trailing_garbage")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("[1, 2, 3] trailing_garbage")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 Section 6: Numbers with leading zeros are strictly invalid
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("0123")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("-0123")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("00")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 Section 6: Decimal points require at least one following digit
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("123.")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize(".123")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("+123")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("123.45.67")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // RFC 8259 Section 6: Exponent markers require at least one following digit
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("123e")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("123e+")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // Single-character invalid document fragments
   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("{")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("[")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("}")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize("]")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize(":")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   if(!Prepopulate(val)) return INIT_FAILED;
   if(val.Deserialize(",")) return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0) return INIT_FAILED;

   // Lifecycle recovery: confirm that an instance can cleanly parse valid JSON after syntax failure
   if(!val.Deserialize("{\\"recovered\\": 42}"))
      return INIT_FAILED;
   if(val.Type() != jtOBJ || val.Size() != 1 || val["recovered"].ToInt() != 42)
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
                f"Malformed and truncated syntax recovery test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_EDGE_JSON_03_empty_and_whitespace_boundaries(self):
        """
        [EDGE-JSON-03] Empty string and pure whitespace inputs must return false cleanly without null pointer faults.
        Verifies that target instance state is always reset to empty valid state (jtUNDEF).
        """
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   CJAVal val;

   val["existing"] = 999;
   if(val.Size() == 0)
      return INIT_FAILED;

   if(val.Deserialize(""))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   val["existing"] = 999;
   if(val.Deserialize("   "))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   val["existing"] = 999;
   if(val.Deserialize("\\t\\r\\n  \\t  \\n"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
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
                f"Empty and whitespace boundary test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_EDGE_JSON_03_standalone_scalar_primitives(self):
        """
        [EDGE-JSON-03] Standalone scalar primitives (true, false, null, numbers, strings) parse into typed nodes.
        RFC 8259 Section 2 permits any JSON value (scalar or container) as the root document node.
        """
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   CJAVal val;

   // Boolean literals
   if(!val.Deserialize("true"))
      return INIT_FAILED;
   if(val.Type() != jtBOOL || !val.ToBool() || val.ToInt() != 1 || val.ToDbl() != 1.0)
      return INIT_FAILED;

   if(!val.Deserialize("false"))
      return INIT_FAILED;
   if(val.Type() != jtBOOL || val.ToBool() || val.ToInt() != 0 || val.ToDbl() != 0.0)
      return INIT_FAILED;

   // Null literal
   if(!val.Deserialize("null"))
      return INIT_FAILED;
   if(val.Type() != jtNULL || val.ToStr() != "null")
      return INIT_FAILED;

   // Integer boundaries: non-zero, zero, negative zero
   if(!val.Deserialize("12345"))
      return INIT_FAILED;
   if(val.Type() != jtINT || val.ToInt() != 12345 || val.ToLong() != 12345)
      return INIT_FAILED;

   if(!val.Deserialize("-98765"))
      return INIT_FAILED;
   if(val.Type() != jtINT || val.ToInt() != -98765)
      return INIT_FAILED;

   if(!val.Deserialize("0"))
      return INIT_FAILED;
   if(val.Type() != jtINT || val.ToInt() != 0)
      return INIT_FAILED;

   if(!val.Deserialize("-0"))
      return INIT_FAILED;
   if(val.Type() != jtINT || val.ToInt() != 0)
      return INIT_FAILED;

   // Floating point and exponential notation
   if(!val.Deserialize("3.14159"))
      return INIT_FAILED;
   if(val.Type() != jtDBL || val.ToDbl() <= 3.14 || val.ToDbl() >= 3.15)
      return INIT_FAILED;

   if(!val.Deserialize("1e4"))
      return INIT_FAILED;
   if(val.Type() != jtDBL || val.ToDbl() != 10000.0)
      return INIT_FAILED;

   if(!val.Deserialize("2.5e-2"))
      return INIT_FAILED;
   if(val.Type() != jtDBL || val.ToDbl() < 0.024 || val.ToDbl() > 0.026)
      return INIT_FAILED;

   // String tokens: populated and empty
   if(!val.Deserialize("\\"standalone string\\""))
      return INIT_FAILED;
   if(val.Type() != jtSTR || val.ToStr() != "standalone string")
      return INIT_FAILED;

   if(!val.Deserialize("\\"\\""))
      return INIT_FAILED;
   if(val.Type() != jtSTR || val.ToStr() != "")
      return INIT_FAILED;

   // Surrounding whitespace padding
   if(!val.Deserialize("  \\t 12345 \\r\\n  "))
      return INIT_FAILED;
   if(val.Type() != jtINT || val.ToInt() != 12345)
      return INIT_FAILED;

   // Trailing text rejection
   if(val.Deserialize("true extra_text"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   if(val.Deserialize("12345 extra_text"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   // Trailing alphanumeric identifiers on primitives
   if(val.Deserialize("true1"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   if(val.Deserialize("false0"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   if(val.Deserialize("null_"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
      return INIT_FAILED;

   if(val.Deserialize("12345a"))
      return INIT_FAILED;
   if(val.Type() != jtUNDEF || val.Size() != 0)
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
                f"Standalone scalar primitives test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)


if __name__ == "__main__":
    unittest.main()
