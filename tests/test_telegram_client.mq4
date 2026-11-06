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

int OnInit()
{
    Print("Running CTelegramClient Unit Tests...");
    
    if(!TestNullByteSanitization())
        return(INIT_FAILED);
        
    if(!TestUninitializedParameterValidation())
        return(INIT_FAILED);
        
    Print("All CTelegramClient Unit Tests Passed.");
    return(INIT_SUCCEEDED);
}
