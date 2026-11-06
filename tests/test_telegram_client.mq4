#property strict

#include "../include/MqlDeveloper/CTelegramClient.mqh"

//+------------------------------------------------------------------+
//| Test Suite: CTelegramClient Scaffolding and Null Sanitization     |
//+------------------------------------------------------------------+

bool TestNullByteSanitization()
{
    // [TG-NULL-SANITIZE]: Given a JSON request body string constructed for WebRequest,
    // when converting into char[] payload, then CTelegramClient invokes StringToCharArray
    // with explicit length StringLen(payload) so array size equals length without an appended 0x00 null byte.
    string jsonPayload = "{\"chat_id\":\"-100123456789\",\"text\":\"Signal Buy\"}";
    int expectedLen = StringLen(jsonPayload);
    
    // Test char[] overload
    char postDataChar[];
    int charCount = CTelegramClient::StringToCharSafe(jsonPayload, postDataChar);
    
    if(charCount != expectedLen)
    {
        Print("FAILED: [TG-NULL-SANITIZE] postDataChar count ", charCount, " != expectedLen ", expectedLen);
        return false;
    }
    
    if(ArraySize(postDataChar) != expectedLen)
    {
        Print("FAILED: [TG-NULL-SANITIZE] ArraySize(postDataChar) ", ArraySize(postDataChar), " != expectedLen ", expectedLen);
        return false;
    }
    
    // The last byte must be '}' (ASCII 125, 0x7D), NEVER 0x00 null byte
    if(postDataChar[expectedLen - 1] != 125)
    {
        Print("FAILED: [TG-NULL-SANITIZE] postDataChar[", expectedLen - 1, "] is ", (int)postDataChar[expectedLen - 1], " expected 125 ('}')");
        return false;
    }
    
    // Test uchar[] overload
    uchar postDataUchar[];
    int ucharCount = CTelegramClient::StringToCharSafe(jsonPayload, postDataUchar);
    
    if(ucharCount != expectedLen)
    {
        Print("FAILED: [TG-NULL-SANITIZE] postDataUchar count ", ucharCount, " != expectedLen ", expectedLen);
        return false;
    }
    
    if(ArraySize(postDataUchar) != expectedLen)
    {
        Print("FAILED: [TG-NULL-SANITIZE] ArraySize(postDataUchar) ", ArraySize(postDataUchar), " != expectedLen ", expectedLen);
        return false;
    }
    
    if(postDataUchar[expectedLen - 1] != 125)
    {
        Print("FAILED: [TG-NULL-SANITIZE] postDataUchar[", expectedLen - 1, "] is ", (int)postDataUchar[expectedLen - 1], " expected 125 ('}')");
        return false;
    }

    // Test empty string payload
    char emptyData[];
    int emptyCount = CTelegramClient::StringToCharSafe("", emptyData);
    if(emptyCount != 0 || ArraySize(emptyData) != 0)
    {
        Print("FAILED: [TG-NULL-SANITIZE] Empty string payload did not produce 0-length array");
        return false;
    }

    return true;
}

bool TestUninitializedParameterValidation()
{
    // [ERR-TG-UNINITIALIZED]: Given a CTelegramClient instance where Bot Token, Target Chat ID,
    // or message text is empty or uninitialized, when SendMessage is invoked, then CTelegramClient
    // performs defensive parameter validation, logs an actionable diagnostic error to the terminal journal,
    // aborts without calling WebRequest, and returns false.

    // Case 1: Uninitialized client (empty token and chat ID)
    CTelegramClient clientUninitialized;
    if(clientUninitialized.SendMessage("Test Message"))
    {
        Print("FAILED: [ERR-TG-UNINITIALIZED] Expected SendMessage to return false on uninitialized client");
        return false;
    }

    // Case 2: Configured token, but empty chat ID
    CTelegramClient clientMissingChatId;
    clientMissingChatId.SetBotToken("123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11");
    if(clientMissingChatId.SendMessage("Test Message"))
    {
        Print("FAILED: [ERR-TG-UNINITIALIZED] Expected SendMessage to return false on empty chat ID");
        return false;
    }

    // Case 3: Configured chat ID, but empty bot token
    CTelegramClient clientMissingToken;
    clientMissingToken.SetChatId("-100123456789");
    if(clientMissingToken.SendMessage("Test Message"))
    {
        Print("FAILED: [ERR-TG-UNINITIALIZED] Expected SendMessage to return false on empty bot token");
        return false;
    }

    // Case 4: Fully initialized client, but empty message text
    CTelegramClient clientValid("123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11", "-100123456789");
    if(clientValid.SendMessage(""))
    {
        Print("FAILED: [ERR-TG-UNINITIALIZED] Expected SendMessage to return false on empty message text");
        return false;
    }

    return true;
}

//+------------------------------------------------------------------+
//| Mock Client for WebRequest Verification                          |
//+------------------------------------------------------------------+
class CMockTelegramClient : public CTelegramClient
{
private:
    int    m_mockHttpStatus;
    string m_mockResponseBody;
    string m_capturedMethod;
    string m_capturedUrl;
    string m_capturedHeaders;
    string m_capturedPayload;
    int    m_mockTerminalError;

public:
    CMockTelegramClient(void)
        : CTelegramClient(),
          m_mockHttpStatus(200),
          m_mockResponseBody("{\"ok\":true,\"result\":{\"message_id\":98765}}"),
          m_capturedMethod(""),
          m_capturedUrl(""),
          m_capturedHeaders(""),
          m_capturedPayload(""),
          m_mockTerminalError(0)
    {
    }

    CMockTelegramClient(const string token, const string chatId, const int timeoutMs = 5000)
        : CTelegramClient(token, chatId, timeoutMs),
          m_mockHttpStatus(200),
          m_mockResponseBody("{\"ok\":true,\"result\":{\"message_id\":98765}}"),
          m_capturedMethod(""),
          m_capturedUrl(""),
          m_capturedHeaders(""),
          m_capturedPayload(""),
          m_mockTerminalError(0)
    {
    }

    void SetMockResponse(const int httpStatus, const string responseBody)
    {
        m_mockHttpStatus = httpStatus;
        m_mockResponseBody = responseBody;
        m_mockTerminalError = 0;
    }

    void SetMockTerminalError(const int terminalError)
    {
        m_mockHttpStatus = -1;
        m_mockTerminalError = terminalError;
        m_mockResponseBody = "";
    }

    string GetCapturedMethod(void) const   { return m_capturedMethod; }
    string GetCapturedUrl(void) const      { return m_capturedUrl; }
    string GetCapturedHeaders(void) const  { return m_capturedHeaders; }
    string GetCapturedPayload(void) const  { return m_capturedPayload; }

protected:
    virtual int ExecuteWebRequest(const string method,
                                  const string url,
                                  const string headers,
                                  const int timeoutMs,
                                  const char &postData[],
                                  char &resultData[],
                                  string &resultHeaders)
    {
        m_capturedMethod = method;
        m_capturedUrl = url;
        m_capturedHeaders = headers;
        if(ArraySize(postData) > 0)
            m_capturedPayload = CharArrayToString(postData, 0, WHOLE_ARRAY, CP_UTF8);
        else
            m_capturedPayload = "";

        if(m_mockHttpStatus == -1)
        {
            if(m_mockTerminalError > 0)
                m_lastErrorCode = m_mockTerminalError;
            return -1;
        }

        resultHeaders = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n";
        StringToCharSafe(m_mockResponseBody, resultData);
        return m_mockHttpStatus;
    }
};

bool TestSendMessageSuccess()
{
    // [TG-SEND-SUCCESS]: Given an initialized CTelegramClient and a 200 OK response from Telegram API,
    // when SendMessage is invoked, then CTelegramClient executes POST WebRequest,
    // parses the response body using CJAVal::Deserialize, confirms json["ok"].ToBool() == true,
    // extracts integer message_id, and returns true.
    string token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11";
    string chatId = "-100123456789";
    CMockTelegramClient client(token, chatId);

    string mockResponse = "{\"ok\":true,\"result\":{\"message_id\":98765,\"date\":1700000000,\"chat\":{\"id\":-100123456789,\"title\":\"Alerts\"}}}";
    client.SetMockResponse(200, mockResponse);

    bool result = client.SendMessage("Trade Alert: Buy EURUSD executed at 1.08500");
    if(!result)
    {
        Print("FAILED: [TG-SEND-SUCCESS] SendMessage returned false on valid 200 OK response");
        return false;
    }

    if(client.GetLastMessageId() != 98765)
    {
        Print("FAILED: [TG-SEND-SUCCESS] GetLastMessageId() is ", client.GetLastMessageId(), " expected 98765");
        return false;
    }

    if(client.GetCapturedMethod() != "POST")
    {
        Print("FAILED: [TG-SEND-SUCCESS] Captured method is '", client.GetCapturedMethod(), "' expected 'POST'");
        return false;
    }

    string expectedUrl = "https://api.telegram.org/bot" + token + "/sendMessage";
    if(client.GetCapturedUrl() != expectedUrl)
    {
        Print("FAILED: [TG-SEND-SUCCESS] Captured URL '", client.GetCapturedUrl(), "' != expected '", expectedUrl, "'");
        return false;
    }

    if(StringFind(client.GetCapturedHeaders(), "Content-Type: application/json") < 0)
    {
        Print("FAILED: [TG-SEND-SUCCESS] Missing Content-Type application/json header in: ", client.GetCapturedHeaders());
        return false;
    }

    string payload = client.GetCapturedPayload();
    if(StringFind(payload, "\"chat_id\":\"-100123456789\"") < 0)
    {
        Print("FAILED: [TG-SEND-SUCCESS] Payload missing chat_id: ", payload);
        return false;
    }

    if(StringFind(payload, "\"text\":\"Trade Alert: Buy EURUSD executed at 1.08500\"") < 0)
    {
        Print("FAILED: [TG-SEND-SUCCESS] Payload missing text: ", payload);
        return false;
    }

    return true;
}

bool TestParseModeFormattingAndEscaping()
{
    // [EDGE-TG-PARSE-MODE]: Given message text formatted with HTML or Markdown tags,
    // when SendMessage is called with a parse mode argument, then CTelegramClient
    // serializes "parse_mode" into the JSON payload with RFC 8259 escaping and valid formatting.
    string token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11";
    string chatId = "-100123456789";
    CMockTelegramClient client(token, chatId);

    // Case 1: HTML parse mode
    if(!client.SendMessage("<b>Alert:</b> <code>Buy EURUSD</code>", "HTML"))
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] SendMessage failed with HTML parse_mode");
        return false;
    }
    string payloadHtml = client.GetCapturedPayload();
    if(StringFind(payloadHtml, "\"parse_mode\":\"HTML\"") < 0)
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] Expected parse_mode HTML in payload: ", payloadHtml);
        return false;
    }

    // Case 2: MarkdownV2 parse mode
    if(!client.SendMessage("*Alert:* Buy EURUSD", "MarkdownV2"))
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] SendMessage failed with MarkdownV2 parse_mode");
        return false;
    }
    string payloadMd = client.GetCapturedPayload();
    if(StringFind(payloadMd, "\"parse_mode\":\"MarkdownV2\"") < 0)
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] Expected parse_mode MarkdownV2 in payload: ", payloadMd);
        return false;
    }

    // Case 3: Empty parse mode should NOT serialize "parse_mode" key
    if(!client.SendMessage("Plain text message", ""))
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] SendMessage failed with empty parse_mode");
        return false;
    }
    string payloadPlain = client.GetCapturedPayload();
    if(StringFind(payloadPlain, "parse_mode") >= 0)
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] Empty parse_mode serialized unexpected key in payload: ", payloadPlain);
        return false;
    }

    // Case 4: RFC 8259 character escaping in message text
    string specialText = "Special: \"quotes\" and \\slash and \nnewline";
    if(!client.SendMessage(specialText, "HTML"))
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] SendMessage failed with special characters");
        return false;
    }
    string payloadSpecial = client.GetCapturedPayload();
    if(StringFind(payloadSpecial, "\\\"quotes\\\"") < 0)
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] Escaped quotes not found in payload: ", payloadSpecial);
        return false;
    }

    // Verify round-trip parsing of the payload by JAson
    CJAVal parsedJson;
    if(!parsedJson.Deserialize(payloadSpecial))
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] Generated payload could not be deserialized as valid RFC 8259 JSON");
        return false;
    }
    if(parsedJson["text"].ToStr() != specialText)
    {
        Print("FAILED: [EDGE-TG-PARSE-MODE] Round-trip text mismatch: '", parsedJson["text"].ToStr(), "' != '", specialText, "'");
        return false;
    }

    return true;
}

bool TestHttpFailureAndTerminalErrorRecovery()
{
    // [ERR-TG-HTTP-FAIL]: Given an HTTP failure status (401, 404, 500) or terminal error 4060,
    // when SendMessage runs, then CTelegramClient captures the error code via GetLastError(),
    // parses any JSON description message if returned, logs actionable diagnostics,
    // and returns false without leaking memory.

    string token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11";
    string chatId = "-100123456789";

    // Subcase 1: Terminal network error (4060 ERR_FUNCTION_NOT_ALLOWED unwhitelisted URL)
    {
        CMockTelegramClient client(token, chatId);
        client.SetMockTerminalError(4060);

        bool result = client.SendMessage("Test terminal error");
        if(result)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] SendMessage returned true on terminal error 4060");
            return false;
        }

        if(client.GetLastHttpStatus() != -1)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected HTTP status -1, got: ", client.GetLastHttpStatus());
            return false;
        }

        if(client.GetLastErrorCode() != 4060)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected error code 4060, got: ", client.GetLastErrorCode());
            return false;
        }

        if(StringFind(client.GetLastErrorDescription(), "4060") < 0)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Error description missing '4060': ", client.GetLastErrorDescription());
            return false;
        }
    }

    // Subcase 2: HTTP 401 Unauthorized with Telegram error JSON
    {
        CMockTelegramClient client(token, chatId);
        string resp401 = "{\"ok\":false,\"error_code\":401,\"description\":\"Unauthorized\"}";
        client.SetMockResponse(401, resp401);

        bool result = client.SendMessage("Test 401 error");
        if(result)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] SendMessage returned true on HTTP 401");
            return false;
        }

        if(client.GetLastHttpStatus() != 401)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected HTTP status 401, got: ", client.GetLastHttpStatus());
            return false;
        }

        if(client.GetLastErrorCode() != 401)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected error code 401, got: ", client.GetLastErrorCode());
            return false;
        }

        if(client.GetLastErrorDescription() != "Unauthorized")
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected description 'Unauthorized', got: '", client.GetLastErrorDescription(), "'");
            return false;
        }
    }

    // Subcase 3: HTTP 404 Not Found with Telegram error JSON
    {
        CMockTelegramClient client(token, chatId);
        string resp404 = "{\"ok\":false,\"error_code\":404,\"description\":\"Not Found\"}";
        client.SetMockResponse(404, resp404);

        bool result = client.SendMessage("Test 404 error");
        if(result)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] SendMessage returned true on HTTP 404");
            return false;
        }

        if(client.GetLastHttpStatus() != 404)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected HTTP status 404, got: ", client.GetLastHttpStatus());
            return false;
        }

        if(client.GetLastErrorCode() != 404)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected error code 404, got: ", client.GetLastErrorCode());
            return false;
        }

        if(client.GetLastErrorDescription() != "Not Found")
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected description 'Not Found', got: '", client.GetLastErrorDescription(), "'");
            return false;
        }
    }

    // Subcase 4: HTTP 500 Internal Server Error with Telegram error JSON
    {
        CMockTelegramClient client(token, chatId);
        string resp500 = "{\"ok\":false,\"error_code\":500,\"description\":\"Internal Server Error\"}";
        client.SetMockResponse(500, resp500);

        bool result = client.SendMessage("Test 500 error");
        if(result)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] SendMessage returned true on HTTP 500");
            return false;
        }

        if(client.GetLastHttpStatus() != 500)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected HTTP status 500, got: ", client.GetLastHttpStatus());
            return false;
        }

        if(client.GetLastErrorCode() != 500)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected error code 500, got: ", client.GetLastErrorCode());
            return false;
        }

        if(client.GetLastErrorDescription() != "Internal Server Error")
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected description 'Internal Server Error', got: '", client.GetLastErrorDescription(), "'");
            return false;
        }
    }

    // Subcase 5: HTTP 500 with empty response body
    {
        CMockTelegramClient client(token, chatId);
        client.SetMockResponse(500, "");

        bool result = client.SendMessage("Test 500 empty body");
        if(result)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] SendMessage returned true on HTTP 500 empty body");
            return false;
        }

        if(client.GetLastHttpStatus() != 500)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected HTTP status 500, got: ", client.GetLastHttpStatus());
            return false;
        }

        if(client.GetLastErrorCode() != 500)
        {
            Print("FAILED: [ERR-TG-HTTP-FAIL] Expected error code 500, got: ", client.GetLastErrorCode());
            return false;
        }
    }

    return true;
}

bool TestMalformedJsonResponseRecovery()
{
    // [ERR-TG-JSON-PARSE]: Given non-JSON response content (e.g. HTML 502 Bad Gateway),
    // when CJAVal::Deserialize returns false, then CTelegramClient intercepts the failure,
    // logs a snippet preview to the terminal journal, cleans up DOM memory safely, and returns false.

    string token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11";
    string chatId = "-100123456789";

    // Subcase 1: HTML 502 Bad Gateway response from proxy/gateway
    {
        CMockTelegramClient client(token, chatId);
        string html502 = "<html><head><title>502 Bad Gateway</title></head><body><center><h1>502 Bad Gateway</h1></center><hr><center>cloudflare</center></body></html>";
        client.SetMockResponse(502, html502);

        bool result = client.SendMessage("Test 502 HTML");
        if(result)
        {
            Print("FAILED: [ERR-TG-JSON-PARSE] SendMessage returned true on HTML 502 Bad Gateway");
            return false;
        }

        if(client.GetLastHttpStatus() != 502)
        {
            Print("FAILED: [ERR-TG-JSON-PARSE] Expected HTTP status 502, got: ", client.GetLastHttpStatus());
            return false;
        }

        // Preview snippet must contain snippet from response body
        if(StringFind(client.GetLastErrorDescription(), "502 Bad Gateway") < 0)
        {
            Print("FAILED: [ERR-TG-JSON-PARSE] Expected preview of '502 Bad Gateway' in: ", client.GetLastErrorDescription());
            return false;
        }
    }

    // Subcase 2: Truncated JSON stream
    {
        CMockTelegramClient client(token, chatId);
        string truncated = "{\"ok\":true,\"result\":{\"message_id\":";
        client.SetMockResponse(200, truncated);

        bool result = client.SendMessage("Test truncated JSON");
        if(result)
        {
            Print("FAILED: [ERR-TG-JSON-PARSE] SendMessage returned true on truncated JSON");
            return false;
        }

        if(StringFind(client.GetLastErrorDescription(), "Failed to parse JSON response") < 0)
        {
            Print("FAILED: [ERR-TG-JSON-PARSE] Expected 'Failed to parse JSON response' in: ", client.GetLastErrorDescription());
            return false;
        }
    }

    // Subcase 3: Direct ParseResponse seam validation with HTML body
    {
        CTelegramClient directClient;
        string invalidHtml = "<html><body>Service Unavailable</body></html>";
        bool parseRes = directClient.ParseResponse(invalidHtml);
        if(parseRes)
        {
            Print("FAILED: [ERR-TG-JSON-PARSE] ParseResponse returned true on invalid HTML");
            return false;
        }

        if(StringFind(directClient.GetLastErrorDescription(), "Service Unavailable") < 0)
        {
            Print("FAILED: [ERR-TG-JSON-PARSE] Direct ParseResponse missing snippet preview in: ", directClient.GetLastErrorDescription());
            return false;
        }
    }

    return true;
}

bool TestRateLimitAndCooldownBackoff()
{
    // [EDGE-TG-RATE-LIMIT]: Rate limiting handling and backoff on Telegram HTTP 429
    string token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11";
    string chatId = "-100123456789";

    // Subcase 1: Process HTTP 429 response with parameters.retry_after
    {
        CMockTelegramClient client(token, chatId);
        string resp429 = "{\"ok\":false,\"error_code\":429,\"description\":\"Too Many Requests: retry after 5\",\"parameters\":{\"retry_after\":5}}";
        client.SetMockResponse(429, resp429);

        datetime beforeCall = TimeCurrent();
        bool result = client.SendMessage("Test Rate Limit");

        if(result)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] SendMessage returned true on HTTP 429 response");
            return false;
        }

        if(client.GetLastHttpStatus() != 429)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] Expected HTTP status 429, got: ", client.GetLastHttpStatus());
            return false;
        }

        if(client.GetLastErrorCode() != 429)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] Expected error code 429, got: ", client.GetLastErrorCode());
            return false;
        }

        datetime cooldownUntil = client.GetCooldownUntil();
        datetime expectedCooldown = beforeCall + 5;
        if(cooldownUntil != expectedCooldown)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] Expected cooldownUntil ", expectedCooldown, ", got: ", cooldownUntil);
            return false;
        }

        if(!client.IsInCooldown())
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] Expected IsInCooldown() to return true");
            return false;
        }

        // Subcase 2: Immediate retry storm prevention while in cooldown
        // Set mock to 200 OK to ensure that if SendMessage is called, it would succeed if not blocked by cooldown
        client.SetMockResponse(200, "{\"ok\":true,\"result\":{\"message_id\":99999}}");

        bool retryResult = client.SendMessage("Immediate Retry During Cooldown");
        if(retryResult)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] SendMessage during active cooldown returned true");
            return false;
        }

        if(client.GetLastErrorCode() != 429)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] Expected error code 429 on cooldown abort, got: ", client.GetLastErrorCode());
            return false;
        }

        // Subcase 3: Once cooldown is reset, SendMessage dispatches normally
        client.ResetCooldown();
        if(client.IsInCooldown())
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] Expected IsInCooldown() to return false after ResetCooldown()");
            return false;
        }

        bool afterCooldownResult = client.SendMessage("Message after cooldown reset");
        if(!afterCooldownResult)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] SendMessage failed after cooldown was reset");
            return false;
        }

        if(client.GetLastMessageId() != 99999)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] Expected message_id 99999 after cooldown, got: ", client.GetLastMessageId());
            return false;
        }
    }

    // Subcase 4: Direct HandleRateLimit seam testing
    {
        CTelegramClient directClient;
        CJAVal json429;
        json429.Deserialize("{\"ok\":false,\"error_code\":429,\"parameters\":{\"retry_after\":12}}");

        datetime beforeSeam = TimeCurrent();
        directClient.HandleRateLimit(json429);

        if(directClient.GetCooldownUntil() != beforeSeam + 12)
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] HandleRateLimit seam did not set cooldown to TimeCurrent() + 12");
            json429.Clear();
            return false;
        }

        if(!directClient.IsInCooldown())
        {
            Print("FAILED: [EDGE-TG-RATE-LIMIT] HandleRateLimit seam directClient.IsInCooldown() returned false");
            json429.Clear();
            return false;
        }

        json429.Clear();
    }

    return true;
}

int OnInit()
{
    Print("Running CTelegramClient Unit Tests...");
    
    if(!TestNullByteSanitization())
        return(INIT_FAILED);
        
    if(!TestUninitializedParameterValidation())
        return(INIT_FAILED);

    if(!TestSendMessageSuccess())
        return(INIT_FAILED);

    if(!TestParseModeFormattingAndEscaping())
        return(INIT_FAILED);

    if(!TestHttpFailureAndTerminalErrorRecovery())
        return(INIT_FAILED);

    if(!TestMalformedJsonResponseRecovery())
        return(INIT_FAILED);

    if(!TestRateLimitAndCooldownBackoff())
        return(INIT_FAILED);
        
    Print("All CTelegramClient Unit Tests Passed.");
    return(INIT_SUCCEEDED);
}
