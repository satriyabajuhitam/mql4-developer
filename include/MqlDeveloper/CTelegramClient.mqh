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
    string   m_chatId;
    int      m_timeoutMs;
    int      m_lastMessageId;
    int      m_lastErrorCode;
    int      m_lastHttpStatus;
    string   m_lastErrorDescription;
    datetime m_rateLimitResetTime;

public:
    //--- Constructors & Destructor
    CTelegramClient(void)
        : m_botToken(""),
          m_chatId(""),
          m_timeoutMs(5000),
          m_lastMessageId(0),
          m_lastErrorCode(0),
          m_lastHttpStatus(0),
          m_lastErrorDescription(""),
          m_rateLimitResetTime(0)
    {
    }

    CTelegramClient(const string botToken, const string chatId, const int timeoutMs = 5000)
        : m_botToken(botToken),
          m_chatId(chatId),
          m_timeoutMs(timeoutMs > 0 ? timeoutMs : 5000),
          m_lastMessageId(0),
          m_lastErrorCode(0),
          m_lastHttpStatus(0),
          m_lastErrorDescription(""),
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
        m_chatId = chatId;
        m_timeoutMs = (timeoutMs > 0) ? timeoutMs : 5000;
        m_lastMessageId = 0;
        m_lastErrorCode = 0;
        m_lastHttpStatus = 0;
        m_lastErrorDescription = "";
        m_rateLimitResetTime = 0;
        return true;
    }

    void   SetBotToken(const string botToken)          { m_botToken = botToken; }
    void   SetChatId(const string chatId)              { m_chatId = chatId; }
    void   SetTimeout(const int timeoutMs)             { m_timeoutMs = (timeoutMs > 0) ? timeoutMs : 5000; }

    string GetBotToken(void) const                     { return m_botToken; }
    string GetChatId(void) const                       { return m_chatId; }
    int    GetTimeout(void) const                      { return m_timeoutMs; }
    int    GetLastMessageId(void) const                { return m_lastMessageId; }
    int    GetLastErrorCode(void) const                { return m_lastErrorCode; }
    int    GetLastHttpStatus(void) const               { return m_lastHttpStatus; }
    string GetLastErrorDescription(void) const         { return m_lastErrorDescription; }
    datetime GetRateLimitResetTime(void) const         { return m_rateLimitResetTime; }

    //--- URL and Payload Helpers
    virtual string GetEndpointUrl(void) const
    {
        return "https://api.telegram.org/bot" + m_botToken + "/sendMessage";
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

    //+------------------------------------------------------------------+
    //| SendMessage: Primary Public API Dispatch Seam                    |
    //+------------------------------------------------------------------+
    virtual bool SendMessage(const string text, const string parseMode = "")
    {
        ResetLastError();
        m_lastErrorCode = 0;
        m_lastHttpStatus = 0;
        m_lastErrorDescription = "";

        if(!ValidateParameters(text))
            return false;

        const string payload = BuildJsonPayload(text, parseMode);
        char postData[];
        StringToCharSafe(payload, postData);

        // Network WebRequest execution and response DOM parsing implemented in Ticket 05
        return false;
    }
};
