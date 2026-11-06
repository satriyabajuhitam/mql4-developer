#property strict

#include "JAson.mqh"

//+------------------------------------------------------------------+
//| Module: CTelegramClient.mqh                                      |
//| Purpose: Pure Native MQL4 Telegram Bot API Transport Client     |
//| Safety: #property strict, zero DLL imports, byte-safe payload    |
//+------------------------------------------------------------------+
class CTelegramClient
{
protected:
    string   m_botToken;
    string   m_token;
    string   m_chatId;
    string   m_chat_id;
    string   m_baseUrl;
    string   m_base_url;
    int      m_timeoutMs;
    int      m_lastMessageId;
    int      m_last_message_id;
    int      m_lastErrorCode;
    int      m_lastHttpStatus;
    string   m_lastErrorDescription;
    datetime m_cooldownUntil;
    datetime m_rateLimitResetTime;

public:
    //--- Constructors & Destructor
    CTelegramClient(void)
        : m_botToken(""),
          m_token(""),
          m_chatId(""),
          m_chat_id(""),
          m_baseUrl("https://api.telegram.org/bot"),
          m_base_url("https://api.telegram.org/bot"),
          m_timeoutMs(5000),
          m_lastMessageId(0),
          m_last_message_id(0),
          m_lastErrorCode(0),
          m_lastHttpStatus(0),
          m_lastErrorDescription(""),
          m_cooldownUntil(0),
          m_rateLimitResetTime(0)
    {
    }

    CTelegramClient(const string botToken, const string chatId, const int timeoutMs = 5000)
        : m_botToken(botToken),
          m_token(botToken),
          m_chatId(chatId),
          m_chat_id(chatId),
          m_baseUrl("https://api.telegram.org/bot"),
          m_base_url("https://api.telegram.org/bot"),
          m_timeoutMs(timeoutMs > 0 ? timeoutMs : 5000),
          m_lastMessageId(0),
          m_last_message_id(0),
          m_lastErrorCode(0),
          m_lastHttpStatus(0),
          m_lastErrorDescription(""),
          m_cooldownUntil(0),
          m_rateLimitResetTime(0)
    {
    }

    virtual ~CTelegramClient(void)
    {
    }

    //--- Initialization and Configuration
    bool Init(const string botToken, const string chatId, const int timeoutMs = 5000)
    {
        m_botToken = botToken;
        m_token = botToken;
        m_chatId = chatId;
        m_chat_id = chatId;
        m_baseUrl = "https://api.telegram.org/bot";
        m_base_url = "https://api.telegram.org/bot";
        m_timeoutMs = (timeoutMs > 0) ? timeoutMs : 5000;
        m_lastMessageId = 0;
        m_last_message_id = 0;
        m_lastErrorCode = 0;
        m_lastHttpStatus = 0;
        m_lastErrorDescription = "";
        m_cooldownUntil = 0;
        m_rateLimitResetTime = 0;
        return true;
    }

    void   SetBotToken(const string botToken)          { m_botToken = botToken; m_token = botToken; }
    void   SetToken(const string token)                { m_botToken = token; m_token = token; }
    void   SetChatId(const string chatId)              { m_chatId = chatId; m_chat_id = chatId; }
    void   SetBaseUrl(const string baseUrl)            { m_baseUrl = baseUrl; m_base_url = baseUrl; }
    void   SetTimeout(const int timeoutMs)             { m_timeoutMs = (timeoutMs > 0) ? timeoutMs : 5000; }

    string   GetBotToken(void) const                   { return m_botToken; }
    string   GetToken(void) const                      { return m_token; }
    string   GetChatId(void) const                     { return m_chatId; }
    string   GetBaseUrl(void) const                    { return m_baseUrl; }
    int      GetTimeout(void) const                    { return m_timeoutMs; }
    int      GetLastMessageId(void) const              { return m_lastMessageId; }
    int      GetLastErrorCode(void) const              { return m_lastErrorCode; }
    int      GetLastHttpStatus(void) const             { return m_lastHttpStatus; }
    string   GetLastErrorDescription(void) const       { return m_lastErrorDescription; }
    datetime GetCooldownUntil(void) const              { return m_cooldownUntil; }
    datetime GetRateLimitResetTime(void) const         { return m_cooldownUntil; }
    bool     IsInCooldown(void) const                  { return (TimeCurrent() < m_cooldownUntil); }
    int      GetRemainingCooldown(void) const
    {
        const datetime now = TimeCurrent();
        return (m_cooldownUntil > now) ? (int)(m_cooldownUntil - now) : 0;
    }
    void     SetCooldownUntil(const datetime cooldown) { m_cooldownUntil = cooldown; m_rateLimitResetTime = cooldown; }
    void     ResetCooldown(void)                       { m_cooldownUntil = 0; m_rateLimitResetTime = 0; }

    //--- URL and Payload Helpers
    virtual string GetEndpointUrl(void) const
    {
        string base = (StringLen(m_base_url) > 0) ? m_base_url : "https://api.telegram.org/bot";
        return base + m_botToken + "/sendMessage";
    }

    virtual string BuildJsonPayload(const string text, const string parseMode = "")
    {
        CJAVal json;
        json["chat_id"] = m_chatId;
        json["text"] = text;
        if(StringLen(parseMode) > 0)
            json["parse_mode"] = parseMode;
        return json.Serialize();
    }

    //+------------------------------------------------------------------+
    //| StringToCharSafe: Null-Byte Sanitized Payload Conversion          |
    //| [TG-NULL-SANITIZE]: Explicit count StringLen(payload) sizing      |
    //| ensures array size equals payload length without trailing 0x00.   |
    //+------------------------------------------------------------------+
    static int StringToCharSafe(const string payload, char &output[], const uint codepage = CP_UTF8)
    {
        const int len = StringLen(payload);
        ArrayResize(output, len);
        if(len > 0)
        {
            StringToCharArray(payload, output, 0, len, codepage);
        }
        return ArraySize(output);
    }

    static int StringToCharSafe(const string payload, uchar &output[], const uint codepage = CP_UTF8)
    {
        const int len = StringLen(payload);
        ArrayResize(output, len);
        if(len > 0)
        {
            StringToCharArray(payload, output, 0, len, codepage);
        }
        return ArraySize(output);
    }

    //+------------------------------------------------------------------+
    //| Defensive Parameter Validation                                   |
    //| [ERR-TG-UNINITIALIZED]: Verifies token, chat ID, and text.       |
    //+------------------------------------------------------------------+
    virtual bool ValidateParameters(const string text)
    {
        if(StringLen(m_botToken) == 0)
        {
            m_lastErrorCode = ERR_INVALID_FUNCTION_PARAMVALUE;
            m_lastErrorDescription = "Bot Token is uninitialized or empty";
            Print("CTelegramClient Error: [ERR-TG-UNINITIALIZED] Bot Token is uninitialized or empty. WebRequest dispatch aborted.");
            return false;
        }

        if(StringLen(m_chatId) == 0)
        {
            m_lastErrorCode = ERR_INVALID_FUNCTION_PARAMVALUE;
            m_lastErrorDescription = "Target Chat ID is uninitialized or empty";
            Print("CTelegramClient Error: [ERR-TG-UNINITIALIZED] Target Chat ID is uninitialized or empty. WebRequest dispatch aborted.");
            return false;
        }

        if(StringLen(text) == 0)
        {
            m_lastErrorCode = ERR_INVALID_FUNCTION_PARAMVALUE;
            m_lastErrorDescription = "Message text is empty";
            Print("CTelegramClient Error: [ERR-TG-UNINITIALIZED] Message text is empty. WebRequest dispatch aborted.");
            return false;
        }

        return true;
    }

protected:
    //+------------------------------------------------------------------+
    //| ExecuteWebRequest: Virtual execution wrapper for testing/mocking |
    //+------------------------------------------------------------------+
    virtual int ExecuteWebRequest(const string method,
                                  const string url,
                                  const string headers,
                                  const int timeoutMs,
                                  const char &postData[],
                                  char &resultData[],
                                  string &resultHeaders)
    {
        return WebRequest("POST", url, headers, timeoutMs, postData, resultData, resultHeaders);
    }

public:
    //+------------------------------------------------------------------+
    //| HandleRateLimit: Rate Limiting & Cooldown Backoff Handler        |
    //| [EDGE-TG-RATE-LIMIT]: Parses parameters.retry_after via JAson,   |
    //| logs backoff duration, records m_cooldownUntil timestamp.        |
    //+------------------------------------------------------------------+
    virtual bool HandleRateLimit(const int retryAfterSeconds)
    {
        int retryAfter = (retryAfterSeconds > 0) ? retryAfterSeconds : 5;
        m_cooldownUntil = TimeCurrent() + retryAfter;
        m_rateLimitResetTime = m_cooldownUntil;

        PrintFormat("CTelegramClient Warning: [EDGE-TG-RATE-LIMIT] Rate limit encountered (HTTP 429). Mandatory backoff duration: %d seconds. Cooldown until %s",
                    retryAfter, TimeToString(m_cooldownUntil, TIME_DATE | TIME_SECONDS));
        return true;
    }

    virtual bool HandleRateLimit(CJAVal &jsonResponse)
    {
        int retryAfter = 0;
        if(jsonResponse.HasKey("parameters") && jsonResponse["parameters"].HasKey("retry_after"))
        {
            retryAfter = (int)jsonResponse["parameters"]["retry_after"].ToInt();
        }
        else if(jsonResponse.HasKey("retry_after"))
        {
            retryAfter = (int)jsonResponse["retry_after"].ToInt();
        }

        if(retryAfter <= 0)
            retryAfter = 5;

        return HandleRateLimit(retryAfter);
    }

    //+------------------------------------------------------------------+
    //| ParseResponse: DOM response parser using JAson.mqh               |
    //| [ERR-TG-JSON-PARSE]: Handles malformed/non-JSON content safely.  |
    //| [ERR-TG-HTTP-FAIL]: Parses Telegram error description and code.  |
    //| [EDGE-TG-RATE-LIMIT]: Detects HTTP 429 and activates cooldown.   |
    //+------------------------------------------------------------------+
    virtual bool ParseResponse(const string response_str)
    {
        CJAVal json;
        if(!json.Deserialize(response_str))
        {
            json.Clear();
            if(m_lastErrorCode == 0)
                m_lastErrorCode = (m_lastHttpStatus != 0 && m_lastHttpStatus != 200) ? m_lastHttpStatus : ERR_INVALID_FUNCTION_PARAMVALUE;
            string preview = StringSubstr(response_str, 0, 100);
            m_lastErrorDescription = "Failed to parse JSON response: " + preview;
            Print("CTelegramClient Error: [ERR-TG-JSON-PARSE] Malformed JSON response body: ", preview);
            return false;
        }

        if(!json["ok"].ToBool())
        {
            if(json.HasKey("error_code"))
                m_lastErrorCode = (int)json["error_code"].ToInt();
            else if(m_lastHttpStatus != 0 && m_lastHttpStatus != 200)
                m_lastErrorCode = m_lastHttpStatus;

            if(json.HasKey("description"))
                m_lastErrorDescription = json["description"].ToStr();
            else
                m_lastErrorDescription = "Telegram API error";

            if(m_lastHttpStatus == 429 || m_lastErrorCode == 429)
            {
                HandleRateLimit(json);
            }

            Print("CTelegramClient Error: [ERR-TG-HTTP-FAIL] Telegram API returned HTTP status ", m_lastHttpStatus, 
                  " (code: ", m_lastErrorCode, ", description: '", m_lastErrorDescription, "')");
            json.Clear();
            return false;
        }

        if(json.HasKey("result") && json["result"].HasKey("message_id"))
        {
            m_last_message_id = (int)json["result"]["message_id"].ToInt();
        }
        else if(json.HasKey("message_id"))
        {
            m_last_message_id = (int)json["message_id"].ToInt();
        }
        else if(json.HasKey("result"))
        {
            m_last_message_id = (int)json["result"].ToInt();
        }
        m_lastMessageId = m_last_message_id;

        json.Clear();
        return true;
    }

    //+------------------------------------------------------------------+
    //| SendMessage: Primary Public API Dispatch Seam                    |
    //| [TG-SEND-SUCCESS]: Executes POST WebRequest, parses response DOM |
    //| validating json["ok"].ToBool(), extracts message_id integer.     |
    //| [ERR-TG-HTTP-FAIL]: Captures terminal and HTTP errors via        |
    //| GetLastError(), parses error description, logs diagnostics.      |
    //| [EDGE-TG-PARSE-MODE]: Supports optional parse_mode serialization.|
    //| [EDGE-TG-RATE-LIMIT]: Checks cooldown to prevent retry storms.   |
    //+------------------------------------------------------------------+
    virtual bool SendMessage(const string text, const string parse_mode = "")
    {
        ResetLastError();
        m_lastErrorCode = 0;
        m_lastHttpStatus = 0;
        m_lastErrorDescription = "";

        if(TimeCurrent() < m_cooldownUntil)
        {
            const int remaining = (int)(m_cooldownUntil - TimeCurrent());
            m_lastErrorCode = 429;
            m_lastHttpStatus = 429;
            m_lastErrorDescription = "Rate limit cooldown active. Cooldown remaining: " + IntegerToString(remaining) + " seconds";
            PrintFormat("CTelegramClient Warning: [EDGE-TG-RATE-LIMIT] Dispatch aborted. Rate limit cooldown active for another %d seconds (until %s).",
                        remaining, TimeToString(m_cooldownUntil, TIME_DATE | TIME_SECONDS));
            return false;
        }

        if(!ValidateParameters(text))
            return false;

        const string url = GetEndpointUrl();
        const string payload = BuildJsonPayload(text, parse_mode);
        char postData[];
        StringToCharSafe(payload, postData);

        const string headers = "Content-Type: application/json\r\n";
        char resultData[];
        string resultHeaders = "";

        // WebRequest native execution
        m_lastHttpStatus = ExecuteWebRequest("POST", url, headers, m_timeoutMs, postData, resultData, resultHeaders);
        if(m_lastHttpStatus == -1)
        {
            const int sysErr = GetLastError();
            if(sysErr != 0)
                m_lastErrorCode = sysErr;
            else if(m_lastErrorCode == 0)
                m_lastErrorCode = 4060; // ERR_FUNCTION_NOT_ALLOWED fallback

            m_lastErrorDescription = "WebRequest failed with terminal error " + IntegerToString(m_lastErrorCode);
            Print("CTelegramClient Error: [ERR-TG-HTTP-FAIL] ", m_lastErrorDescription, " (HTTP status: -1)");
            return false;
        }

        string response_str = "";
        if(ArraySize(resultData) > 0)
        {
            response_str = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);
        }

        // Defensive check: non-200 HTTP status with empty response body
        if((m_lastHttpStatus < 200 || m_lastHttpStatus >= 300) && StringLen(response_str) == 0)
        {
            const int sysErr = GetLastError();
            m_lastErrorCode = (sysErr != 0) ? sysErr : m_lastHttpStatus;
            m_lastErrorDescription = "HTTP server error: status " + IntegerToString(m_lastHttpStatus);
            if(m_lastHttpStatus == 429)
            {
                HandleRateLimit(5);
            }
            Print("CTelegramClient Error: [ERR-TG-HTTP-FAIL] WebRequest failed with HTTP status ", m_lastHttpStatus, " (code: ", m_lastErrorCode, ")");
            return false;
        }

        if(!ParseResponse(response_str))
        {
            if(m_lastHttpStatus == 429 && m_cooldownUntil <= TimeCurrent())
            {
                HandleRateLimit(5);
            }
            return false;
        }

        if(m_lastHttpStatus < 200 || m_lastHttpStatus >= 300)
            return false;

        return true;
    }
};
