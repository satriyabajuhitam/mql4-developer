import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))
HARNESS_PATH = PLUGIN_ROOT / "scripts" / "verify-mql.sh"
JASON_MQH_PATH = PLUGIN_ROOT / "include" / "MqlDeveloper" / "JAson.mqh"


class TestWebRequestSerializationAndErrorHandling(unittest.TestCase):
    """
    Automated behavior tests for byte-safe WebRequest POST serialization and error handling:
    - [JSON-02]: Serialization passes StringLen(payload) to StringToCharArray to omit trailing
                 null bytes, producing binary buffers free of 0x00 terminators.
    - [ERR-JSON-02]: WebRequest failures capture GetLastError() and return explicit error
                     states without hanging or corrupting response buffers.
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

    def test_scenario_JSON_02_byte_safe_serialization_omits_null_terminator(self):
        """
        [JSON-02] Verify SerializeWebRequestPost passes StringLen(payload) to StringToCharArray
        and resizes buffer without trailing 0x00 null terminator.
        """
        self.assertIn("SerializeWebRequestPost", self.jason_content)

        # Verify StringToCharArray receives StringLen(payload) as count parameter
        self.assertRegex(
            self.jason_content,
            r"StringToCharArray\s*\(\s*payload\s*,\s*postData\s*,\s*0\s*,\s*len\s*,\s*CP_UTF8\s*\)",
            "SerializeWebRequestPost must pass StringLen(payload) as count to StringToCharArray with CP_UTF8",
        )

        # Verify buffer resize uses exact string length without +1 null terminator allocation
        self.assertRegex(
            self.jason_content,
            r"ArrayResize\s*\(\s*postData\s*,\s*len\s*\)",
            "postData array must be sized strictly to len without trailing null byte",
        )

        # Compile MQL4 test script validating binary buffer contents
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   CJAVal json;
   json["symbol"] = "EURUSD";
   json["action"] = "ORDER_SEND";
   json["magic"] = 12345;

   char postData[];
   int bytes = json.SerializeWebRequestPost(postData);

   string serialized = json.Serialize();
   int expectedLen = StringLen(serialized);

   // Buffer size must strictly match payload length
   if(bytes != expectedLen || ArraySize(postData) != expectedLen)
      return INIT_FAILED;

   // Last byte must be closing brace '}' (ASCII 125, 0x7D), NEVER null byte 0x00
   if(postData[expectedLen - 1] != 125)
      return INIT_FAILED;

   // Overload with uchar array must also be supported
   uchar uPostData[];
   int uBytes = json.SerializeWebRequestPost(uPostData);
   if(uBytes != expectedLen || ArraySize(uPostData) != expectedLen || uPostData[expectedLen - 1] != 125)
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
                f"Binary buffer validation failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_JSON_02_empty_and_scalar_payload_boundaries(self):
        """
        [JSON-02] Verify serialization with empty and primitive values produces exact binary buffers.
        """
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   // Empty object
   CJAVal emptyObj(jtOBJ);
   char emptyBuf[];
   int lenObj = emptyObj.SerializeWebRequestPost(emptyBuf);
   if(lenObj != 2 || ArraySize(emptyBuf) != 2) // "{}"
      return INIT_FAILED;
   if(emptyBuf[0] != '{' || emptyBuf[1] != '}')
      return INIT_FAILED;

   // Scalar string
   CJAVal strVal("hello_world");
   char strBuf[];
   int lenStr = strVal.SerializeWebRequestPost(strBuf);
   string s = strVal.Serialize();
   if(lenStr != StringLen(s) || ArraySize(strBuf) != StringLen(s))
      return INIT_FAILED;
   if(strBuf[lenStr - 1] != '"')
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
                f"Empty and scalar serialization test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)

    def test_scenario_ERR_JSON_02_http_result_struct_declaration(self):
        """
        [ERR-JSON-02] Verify explicit HTTP error result structure declaration with required diagnostic fields.
        """
        self.assertIn("struct MqlJsonHttpResult", self.jason_content, "JAson.mqh must declare struct MqlJsonHttpResult")
        self.assertIn("struct MqlWebRequestResult", self.jason_content, "JAson.mqh must declare struct MqlWebRequestResult")

        # Check required fields
        for field in ["httpStatus", "errorCode", "responseHeaders", "responseBody", "responseText"]:
            self.assertIn(field, self.jason_content, f"MqlJsonHttpResult must contain field {field}")

        # Check helper methods
        self.assertIn("IsSuccess", self.jason_content, "MqlJsonHttpResult must implement IsSuccess()")
        self.assertIn("IsError", self.jason_content, "MqlJsonHttpResult must implement IsError()")

    def test_scenario_ERR_JSON_02_capture_get_last_error_on_webrequest_failure(self):
        """
        [ERR-JSON-02] Verify WebRequest execution captures GetLastError() on failure and populates explicit error state.
        """
        self.assertIn("ResetLastError", self.jason_content, "Must call ResetLastError() prior to WebRequest")
        self.assertIn("GetLastError", self.jason_content, "Must capture GetLastError() upon WebRequest failure")

        # Compile MQL4 test script verifying WebRequestPost and CJAHttp error handling
        test_mql = """#property strict
#include "../include/MqlDeveloper/JAson.mqh"

int OnInit()
{
   CJAVal json;
   json["test"] = "payload";

   MqlJsonHttpResult result;

   // 1. Test CJAVal::WebRequestPost
   int status = json.WebRequestPost("https://invalid-non-whitelisted-endpoint.local/api", "", 3000, result);
   if(status != -1 && status < 200)
      return INIT_FAILED;

   // If WebRequest returned -1, errorCode must be captured via GetLastError()
   if(result.httpStatus == -1)
   {
      if(result.errorCode == 0)
         return INIT_FAILED;
      if(result.IsSuccess())
         return INIT_FAILED;
      if(!result.IsError())
         return INIT_FAILED;
   }

   // 2. Test CJAHttp::ExecuteWebRequest binary overload
   char postData[];
   json.SerializeWebRequestPost(postData);

   MqlWebRequestResult reqResult;
   int execStatus = CJAHttp::ExecuteWebRequest("POST", "https://invalid-non-whitelisted-endpoint.local/api", "", 3000, postData, reqResult);
   if(execStatus == -1)
   {
      if(reqResult.errorCode == 0)
         return INIT_FAILED;
      if(reqResult.IsSuccess())
         return INIT_FAILED;
   }

   // 3. Test CJAHttp::Post convenience wrappers
   MqlJsonHttpResult postRes;
   int pStatus = CJAHttp::Post("https://invalid-non-whitelisted-endpoint.local/api", json, postRes);
   if(pStatus == -1 && postRes.errorCode == 0)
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
                f"WebRequest error handling test failed compilation.\nStdout: {proc.stdout}\nStderr: {proc.stderr}",
            )
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            log_path = temp_path.replace(".mq4", ".log")
            if os.path.exists(log_path):
                os.remove(log_path)


if __name__ == "__main__":
    unittest.main()
