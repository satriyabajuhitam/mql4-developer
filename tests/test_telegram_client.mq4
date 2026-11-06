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

public:
    CMockTelegramClient(void)
        : CTelegramClient(),
          m_mockHttpStatus(200),
          m_mockResponseBody("{\"ok\":true,\"result\":{\"message_id\":98765}}"),
          m_capturedMethod(""),
          m_capturedUrl(""),
          m_capturedHeaders(""),
          m_capturedPayload("")
    {
    }

    CMockTelegramClient(const string token, const string chatId, const int timeoutMs = 5000)
        : CTelegramClient(token, chatId, timeoutMs),
          m_mockHttpStatus(200),
          m_mockResponseBody("{\"ok\":true,\"result\":{\"message_id\":98765}}"),
          m_capturedMethod(""),
          m_capturedUrl(""),
          m_capturedHeaders(""),
          m_capturedPayload("")
    {
    }

    void SetMockResponse(const int httpStatus, const string responseBody)
    {
        m_mockHttpStatus = httpStatus;
        m_mockResponseBody = responseBody;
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
        
    Print("All CTelegramClient Unit Tests Passed.");
    return(INIT_SUCCEEDED);
}
