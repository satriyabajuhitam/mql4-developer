---
title: "MQL External Communication, APIs, and Integration"
description: "Native WebRequest HTTP/REST integration, byte-safe POST payloads, JSON parsing, native network sockets, Python IPC bridge, and cryptographic security."
category: "external-communication"
---

# MQL External Communication, APIs, and Integration

Complete engineering guide for bridging MetaTrader with external services, web servers, Python machine learning pipelines, and cryptographic licensing without external DLLs.

## Table of Contents

- [WebRequest Architecture and Security Boundaries](#webrequest-architecture-and-security-boundaries)
- [Byte-Safe POST Payloads and UTF-8 Encoding](#byte-safe-post-payloads-and-utf-8-encoding)
- [JSON DOM Modeling and Parsing](#json-dom-modeling-and-parsing)
- [Native Network Sockets](#native-network-sockets)
- [Official Python-to-MetaTrader 5 IPC Bridge](#official-python-to-metatrader-5-ipc-bridge)
- [Native Cryptography and Licensing](#native-cryptography-and-licensing)
- [Cross-Reference & Architectural Alignment](#cross-reference--architectural-alignment)

---

## WebRequest Architecture and Security Boundaries

`WebRequest()` enables native HTTP and HTTPS requests from Expert Advisors and Scripts without external DLLs.

### Runtime Constraints
1. **URL Whitelisting**: Every target domain must be explicitly authorized in the terminal under `Tools > Options > Expert Advisors > Allow WebRequest for listed URL`.
2. **Context Restriction**: `WebRequest()` is strictly forbidden and returns error 4060 (`ERR_FUNCTION_NOT_ALLOWED`) inside Custom Indicators and the Strategy Tester.
3. **Synchronous Blocking**: Execution halts until the remote server responds or the timeout expires.

---

## Byte-Safe POST Payloads and UTF-8 Encoding

When sending JSON or binary data via HTTP POST, converting MQL strings directly to char arrays using legacy string copying can inject null terminators into the payload or miscalculate payload size. Always specify `CP_UTF8` and explicitly track byte length.

```mql4
#property strict

class CHttpClient
{
public:
   static int PostJson(const string url, const string jsonBody, string &responseOut, const int timeoutMs = 5000)
   {
      ResetLastError();

      char postData[];
      const int stringLength = StringLen(jsonBody);
      // Convert to UTF-8 without copying null terminator into the active wire buffer
      ArrayResize(postData, stringLength);
      StringToCharArray(jsonBody, postData, 0, stringLength, CP_UTF8);

      string headers = "Content-Type: application/json; charset=utf-8\r\n";
      char resultData[];
      string resultHeaders;

      const int httpStatus = WebRequest("POST", url, headers, timeoutMs, postData, resultData, resultHeaders);
      if(httpStatus == -1)
      {
         const int err = GetLastError();
         PrintFormat("WebRequest POST failed to %s. Error: %d", url, err);
         return -1;
      }

      if(ArraySize(resultData) > 0)
         responseOut = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);
      else
         responseOut = "";

      return httpStatus;
   }

   static int Get(const string url, string &responseOut, const int timeoutMs = 5000)
   {
      ResetLastError();

      char postData[];
      char resultData[];
      string resultHeaders;
      const string headers = "Accept: application/json\r\n";

      const int httpStatus = WebRequest("GET", url, headers, timeoutMs, postData, resultData, resultHeaders);
      if(httpStatus == -1)
      {
         const int err = GetLastError();
         PrintFormat("WebRequest GET failed to %s. Error: %d", url, err);
         return -1;
      }

      if(ArraySize(resultData) > 0)
         responseOut = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);
      else
         responseOut = "";

      return httpStatus;
   }
};
```

---

## JSON DOM Modeling and Parsing

Parsing untrusted JSON edge data requires resilient scalar boundary extraction and structured node models.

```mql4
#property strict

enum ENUM_JSON_TYPE
{
   JSON_TYPE_NULL,
   JSON_TYPE_BOOLEAN,
   JSON_TYPE_NUMBER,
   JSON_TYPE_STRING,
   JSON_TYPE_OBJECT,
   JSON_TYPE_ARRAY
};

class CJsonDomNode
{
private:
   ENUM_JSON_TYPE       m_type;
   string               m_key;
   string               m_stringValue;
   double               m_numberValue;
   bool                 m_boolValue;

public:
                        CJsonDomNode() : m_type(JSON_TYPE_NULL), m_numberValue(0.0), m_boolValue(false) {}
                       ~CJsonDomNode() {}

   void                 SetString(const string k, const string v)
   {
      m_key = k;
      m_stringValue = v;
      m_type = JSON_TYPE_STRING;
   }

   void                 SetNumber(const string k, const double v)
   {
      m_key = k;
      m_numberValue = v;
      m_type = JSON_TYPE_NUMBER;
   }

   string               GetKey() const { return m_key; }
   string               GetString() const { return m_stringValue; }
   double               GetNumber() const { return m_numberValue; }
   ENUM_JSON_TYPE       GetType() const { return m_type; }
};
```

---

## Native Network Sockets

MQL5 provides non-blocking, native network sockets, eliminating unsafe Win32 DLL imports (`ws2_32.dll` or `kernel32.dll`).

```mql5
// Native Socket Communication (MQL5)
int ConnectAndQuery(const string host, const int port, const string message, string &reply)
{
   ResetLastError();
   const int socket = SocketCreate();
   if(socket == INVALID_HANDLE)
   {
      PrintFormat("SocketCreate error: %d", GetLastError());
      return -1;
   }

   if(!SocketConnect(socket, host, port, 3000))
   {
      PrintFormat("SocketConnect error: %d", GetLastError());
      SocketClose(socket);
      return -1;
   }

   char sendBuffer[];
   StringToCharArray(message, sendBuffer, 0, StringLen(message), CP_UTF8);
   const int bytesSent = SocketSend(socket, sendBuffer, ArraySize(sendBuffer));

   char readBuffer[2048];
   ArrayInitialize(readBuffer, 0);
   const int bytesRead = SocketRead(socket, readBuffer, sizeof(readBuffer), 3000);
   if(bytesRead > 0)
      reply = CharArrayToString(readBuffer, 0, bytesRead, CP_UTF8);

   SocketClose(socket);
   return bytesRead;
}
```

---

## Official Python-to-MetaTrader 5 IPC Bridge

Modern automated trading environments connect external Python AI/ML models directly to running MetaTrader terminals using the official `MetaTrader5` Python package.

```python
"""
Official MetaTrader5 Python IPC Client
High-speed memory mapped bridge for algorithmic trading and machine learning inference.
"""

import MetaTrader5 as mt5
import pandas as pd

def initialize_terminal() -> bool:
    if not mt5.initialize():
        print(f"MetaTrader5 initialization failed, error code = {mt5.last_error()}")
        return False
    print(f"Connected to MetaTrader 5 Build {mt5.version()}")
    return True

def fetch_rates_dataframe(symbol: str, timeframe: int, count: int) -> pd.DataFrame:
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def shutdown_terminal() -> None:
    mt5.shutdown()
```

---

## Native Cryptography and Licensing

Do not use toy single-byte XOR obfuscation. MQL provides native cryptographic operations (`CryptEncode`, `CryptDecode`) supporting AES-256, SHA-256, and MD5.

```mql4
#property strict

class CSecurityLicense
{
public:
   static bool VerifySha256Signature(const string payload, const string expectedHexHash)
   {
      uchar src[];
      uchar key[];
      uchar result[];

      StringToCharArray(payload, src, 0, StringLen(payload), CP_UTF8);
      ResetLastError();

      // Native SHA-256 hash generation
      const int res = CryptEncode(CRYPT_HASH_SHA256, src, key, result);
      if(res <= 0)
      {
         PrintFormat("CryptEncode failed with error: %d", GetLastError());
         return false;
      }

      string hexResult = "";
      for(int i = 0; i < ArraySize(result); i++)
         hexResult += StringFormat("%02x", result[i]);

      return (StringCompare(hexResult, expectedHexHash, false) == 0);
   }

   static bool EncryptAes256(const uchar &plainData[], const uchar &key[], uchar &cipherData[])
   {
      ResetLastError();
      const int res = CryptEncode(CRYPT_AES256, plainData, key, cipherData);
      return (res > 0);
   }

   static bool DecryptAes256(const uchar &cipherData[], const uchar &key[], uchar &plainData[])
   {
      ResetLastError();
      const int res = CryptDecode(CRYPT_AES256, cipherData, key, plainData);
      return (res > 0);
   }
};
```

---

<a id="references"></a>
## Cross-Reference & Architectural Alignment

- **Parent Skill Guide**: [MQL Developer Skill Guide](../SKILL.md)
- **Domain Glossary**: [Algorithmic Trading & MQL Development Glossary](../../../GLOSSARY.md)
- **Architectural Decision Records (ADRs)**:
  - [ADR 0001: Plugin Architecture & Antigravity Packaging](../../../docs/adr/0001-mql-developer-plugin-architecture.md)
  - [ADR 0002: Cross-Platform MetaEditor Interoperability](../../../docs/adr/0002-cross-platform-metaeditor-interop.md)
  - [ADR 0003: MQL4 Primary Compatibility Strategy](../../../docs/adr/0003-mql4-primary-compatibility.md)
  - [ADR 0004: Execution Engine ECN Two-Step & Mutex](../../../docs/adr/0004-mql4-execution-engine-ecn-and-mutex.md)
- **Related Reference Modules**:
  - [MQL4 Core Language Reference](mql4-core.md)
  - [Trading Operations & Position Management](trading-operations.md)
  - [Custom Indicators & Graphical Interfaces](indicators-and-ui.md)
  - [Strategy Tester, Simulation & Optimization](backtesting-simulation.md)
