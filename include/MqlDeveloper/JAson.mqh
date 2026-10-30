#property strict

//+------------------------------------------------------------------+
//| Module: JAson.mqh                                                |
//| Purpose: Pure DLL-free RFC 8259 JSON DOM parser for MQL4         |
//+------------------------------------------------------------------+

enum enJAType
{
    jtUNDEF = 0,
    jtNULL  = 1,
    jtBOOL  = 2,
    jtINT   = 3,
    jtDBL   = 4,
    jtSTR   = 5,
    jtARRAY = 6,
    jtOBJ   = 7
};

struct MqlJsonHttpResult
{
    int      httpStatus;
    int      errorCode;
    string   responseHeaders;
    char     responseBody[];
    string   responseText;

    bool     IsSuccess(void) const { return (httpStatus >= 200 && httpStatus < 300 && errorCode == 0); }
    bool     IsError(void) const   { return (!IsSuccess()); }
};

struct MqlWebRequestResult : public MqlJsonHttpResult
{
};

class CJAVal
{
public:
    enJAType m_type;
    string   m_key;
    string   m_str;
    long     m_int;
    double   m_dbl;
    bool     m_bool;
    CJAVal*  m_e[];
    CJAVal*  m_parent;

    CJAVal(void)
        : m_type(jtUNDEF),
          m_key(""),
          m_str(""),
          m_int(0),
          m_dbl(0.0),
          m_bool(false),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
    }

    CJAVal(const enJAType type)
        : m_type(type),
          m_key(""),
          m_str(""),
          m_int(0),
          m_dbl(0.0),
          m_bool(false),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
    }

    CJAVal(const string val)
        : m_type(jtSTR),
          m_key(""),
          m_str(val),
          m_int(0),
          m_dbl(0.0),
          m_bool(false),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
    }

    CJAVal(const int val)
        : m_type(jtINT),
          m_key(""),
          m_str(""),
          m_int(val),
          m_dbl(val),
          m_bool(val != 0),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
    }

    CJAVal(const long val)
        : m_type(jtINT),
          m_key(""),
          m_str(""),
          m_int(val),
          m_dbl((double)val),
          m_bool(val != 0),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
    }

    CJAVal(const double val)
        : m_type(jtDBL),
          m_key(""),
          m_str(""),
          m_int((long)val),
          m_dbl(val),
          m_bool(val != 0.0),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
    }

    CJAVal(const bool val)
        : m_type(jtBOOL),
          m_key(""),
          m_str(""),
          m_int(val ? 1 : 0),
          m_dbl(val ? 1.0 : 0.0),
          m_bool(val),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
    }

    CJAVal(const CJAVal &val)
        : m_type(jtUNDEF),
          m_key(""),
          m_str(""),
          m_int(0),
          m_dbl(0.0),
          m_bool(false),
          m_parent(NULL)
    {
        ArrayResize(m_e, 0);
        Copy(val);
    }

    virtual ~CJAVal(void)
    {
        Clear();
    }

    virtual void Clear(void)
    {
        const int total = ArraySize(m_e);
        for(int i = total - 1; i >= 0; --i)
        {
            if(CheckPointer(m_e[i]) == POINTER_DYNAMIC)
            {
                delete m_e[i];
                m_e[i] = NULL;
            }
        }
        ArrayResize(m_e, 0);
        m_type = jtUNDEF;
        m_key = "";
        m_str = "";
        m_int = 0;
        m_dbl = 0.0;
        m_bool = false;
        m_parent = NULL;
    }

    void Copy(const CJAVal &val)
    {
        Clear();
        m_type = val.m_type;
        m_key = val.m_key;
        m_str = val.m_str;
        m_int = val.m_int;
        m_dbl = val.m_dbl;
        m_bool = val.m_bool;

        const int total = ArraySize(val.m_e);
        if(total > 0)
        {
            ArrayResize(m_e, total);
            for(int i = 0; i < total; ++i)
            {
                m_e[i] = new CJAVal();
                m_e[i].m_parent = GetPointer(this);
                if(CheckPointer(val.m_e[i]) != POINTER_INVALID)
                    m_e[i].Copy(val.m_e[i]);
            }
        }
    }

    CJAVal* operator=(const CJAVal &val)
    {
        Copy(val);
        return GetPointer(this);
    }

    CJAVal* operator=(const string val)
    {
        Clear();
        m_type = jtSTR;
        m_str = val;
        return GetPointer(this);
    }

    CJAVal* operator=(const int val)
    {
        Clear();
        m_type = jtINT;
        m_int = val;
        m_dbl = val;
        m_bool = (val != 0);
        return GetPointer(this);
    }

    CJAVal* operator=(const long val)
    {
        Clear();
        m_type = jtINT;
        m_int = val;
        m_dbl = (double)val;
        m_bool = (val != 0);
        return GetPointer(this);
    }

    CJAVal* operator=(const double val)
    {
        Clear();
        m_type = jtDBL;
        m_dbl = val;
        m_int = (long)val;
        m_bool = (val != 0.0);
        return GetPointer(this);
    }

    CJAVal* operator=(const bool val)
    {
        Clear();
        m_type = jtBOOL;
        m_bool = val;
        m_int = val ? 1 : 0;
        m_dbl = val ? 1.0 : 0.0;
        return GetPointer(this);
    }

    CJAVal* operator[](const string key)
    {
        if(m_type == jtUNDEF)
            m_type = jtOBJ;

        const int total = ArraySize(m_e);
        for(int i = 0; i < total; ++i)
        {
            if(CheckPointer(m_e[i]) != POINTER_INVALID && m_e[i].m_key == key)
                return m_e[i];
        }

        ArrayResize(m_e, total + 1);
        m_e[total] = new CJAVal();
        m_e[total].m_key = key;
        m_e[total].m_parent = GetPointer(this);
        return m_e[total];
    }

    const CJAVal* operator[](const string key) const
    {
        const int total = ArraySize(m_e);
        for(int i = 0; i < total; ++i)
        {
            if(CheckPointer(m_e[i]) != POINTER_INVALID && m_e[i].m_key == key)
                return m_e[i];
        }
        return NULL;
    }

    CJAVal* operator[](const int index)
    {
        if(m_type == jtUNDEF)
            m_type = jtARRAY;

        if(index < 0)
            return GetPointer(this);

        const int currentSize = ArraySize(m_e);
        if(index >= currentSize)
        {
            ArrayResize(m_e, index + 1);
            for(int i = currentSize; i <= index; ++i)
            {
                m_e[i] = new CJAVal();
                m_e[i].m_parent = GetPointer(this);
            }
        }

        return m_e[index];
    }

    const CJAVal* operator[](const int index) const
    {
        if(index >= 0 && index < ArraySize(m_e))
            return m_e[index];
        return NULL;
    }

    virtual int ToInt(void) const
    {
        switch(m_type)
        {
            case jtINT:   return (int)m_int;
            case jtDBL:   return (int)m_dbl;
            case jtBOOL:  return m_bool ? 1 : 0;
            case jtSTR:   return (int)StringToInteger(m_str);
            default:      return 0;
        }
    }

    virtual long ToLong(void) const
    {
        switch(m_type)
        {
            case jtINT:   return m_int;
            case jtDBL:   return (long)m_dbl;
            case jtBOOL:  return m_bool ? 1 : 0;
            case jtSTR:   return StringToInteger(m_str);
            default:      return 0;
        }
    }

    virtual double ToDbl(void) const
    {
        switch(m_type)
        {
            case jtDBL:   return m_dbl;
            case jtINT:   return (double)m_int;
            case jtBOOL:  return m_bool ? 1.0 : 0.0;
            case jtSTR:   return StringToDouble(m_str);
            default:      return 0.0;
        }
    }

    virtual string ToStr(void) const
    {
        switch(m_type)
        {
            case jtSTR:   return m_str;
            case jtINT:   return IntegerToString(m_int);
            case jtDBL:   return DoubleToString(m_dbl, 8);
            case jtBOOL:  return m_bool ? "true" : "false";
            case jtNULL:  return "null";
            default:      return "";
        }
    }

    virtual bool ToBool(void) const
    {
        switch(m_type)
        {
            case jtBOOL:  return m_bool;
            case jtINT:   return (m_int != 0);
            case jtDBL:   return (m_dbl != 0.0);
            case jtSTR:   return (m_str == "true" || m_str == "1");
            default:      return false;
        }
    }

    virtual enJAType Type(void) const { return m_type; }
    virtual int      Size(void) const { return ArraySize(m_e); }
    virtual string   Key(void)  const { return m_key; }

    virtual bool HasKey(const string key) const
    {
        const int total = ArraySize(m_e);
        for(int i = 0; i < total; ++i)
        {
            if(CheckPointer(m_e[i]) != POINTER_INVALID && m_e[i].m_key == key)
                return true;
        }
        return false;
    }

    virtual bool Deserialize(const string jsonString)
    {
        Clear();
        int pos = 0;
        const int len = StringLen(jsonString);
        if(len == 0)
            return false;

        SkipWhitespace(jsonString, pos, len);
        if(pos >= len)
            return false;

        if(!ParseValue(jsonString, pos, len))
        {
            Clear();
            return false;
        }

        SkipWhitespace(jsonString, pos, len);
        if(pos != len)
        {
            Clear();
            return false;
        }
        return true;
    }

    virtual string Serialize(void)
    {
        switch(m_type)
        {
            case jtNULL:  return "null";
            case jtBOOL:  return m_bool ? "true" : "false";
            case jtINT:   return IntegerToString(m_int);
            case jtDBL:   return DoubleToString(m_dbl, 8);
            case jtSTR:   return "\"" + EscapeString(m_str) + "\"";
            case jtARRAY:
            {
                string res = "[";
                const int total = ArraySize(m_e);
                for(int i = 0; i < total; ++i)
                {
                    if(i > 0)
                        res += ",";
                    if(CheckPointer(m_e[i]) != POINTER_INVALID)
                        res += m_e[i].Serialize();
                    else
                        res += "null";
                }
                res += "]";
                return res;
            }
            case jtOBJ:
            {
                string res = "{";
                const int total = ArraySize(m_e);
                for(int i = 0; i < total; ++i)
                {
                    if(i > 0)
                        res += ",";
                    if(CheckPointer(m_e[i]) != POINTER_INVALID)
                    {
                        res += "\"" + EscapeString(m_e[i].m_key) + "\":";
                        res += m_e[i].Serialize();
                    }
                }
                res += "}";
                return res;
            }
            default: return "";
        }
    }

    virtual int SerializeWebRequestPost(char &postData[])
    {
        const string payload = Serialize();
        const int len = StringLen(payload);
        ArrayResize(postData, len);
        if(len > 0)
            StringToCharArray(payload, postData, 0, len, CP_UTF8);
        return len;
    }

    virtual int SerializeWebRequestPost(uchar &postData[])
    {
        const string payload = Serialize();
        const int len = StringLen(payload);
        ArrayResize(postData, len);
        if(len > 0)
            StringToCharArray(payload, postData, 0, len, CP_UTF8);
        return len;
    }

    virtual int WebRequestPost(const string url,
                               const string headers,
                               const int timeoutMs,
                               MqlJsonHttpResult &result)
    {
        ResetLastError();
        ArrayResize(result.responseBody, 0);
        result.responseText = "";
        result.responseHeaders = "";
        result.errorCode = 0;
        result.httpStatus = -1;

        char postData[];
        SerializeWebRequestPost(postData);

        string effectiveHeaders = headers;
        if(effectiveHeaders == "")
            effectiveHeaders = "Content-Type: application/json; charset=utf-8\r\n";

        result.httpStatus = WebRequest("POST", url, effectiveHeaders, timeoutMs, postData, result.responseBody, result.responseHeaders);
        if(result.httpStatus == -1)
        {
            result.errorCode = GetLastError();
            return -1;
        }

        if(ArraySize(result.responseBody) > 0)
            result.responseText = CharArrayToString(result.responseBody, 0, WHOLE_ARRAY, CP_UTF8);

        return result.httpStatus;
    }

private:
    static void SkipWhitespace(const string &src, int &pos, const int len)
    {
        while(pos < len)
        {
            const ushort c = StringGetCharacter(src, pos);
            if(c == ' ' || c == '\t' || c == '\r' || c == '\n')
                pos++;
            else
                break;
        }
    }

    bool ParseValue(const string &src, int &pos, const int len)
    {
        SkipWhitespace(src, pos, len);
        if(pos >= len)
            return false;

        const ushort c = StringGetCharacter(src, pos);
        if(c == '{')
            return ParseObject(src, pos, len);
        if(c == '[')
            return ParseArray(src, pos, len);
        if(c == '"')
            return ParseString(src, pos, len);
        if(c == 't' || c == 'f')
            return ParseBool(src, pos, len);
        if(c == 'n')
            return ParseNull(src, pos, len);
        if(c == '-' || (c >= '0' && c <= '9'))
            return ParseNumber(src, pos, len);

        return false;
    }

    bool ParseObject(const string &src, int &pos, const int len)
    {
        if(pos >= len || StringGetCharacter(src, pos) != '{')
            return false;
        pos++;

        m_type = jtOBJ;
        SkipWhitespace(src, pos, len);

        if(pos < len && StringGetCharacter(src, pos) == '}')
        {
            pos++;
            return true;
        }

        while(pos < len)
        {
            SkipWhitespace(src, pos, len);
            if(pos >= len || StringGetCharacter(src, pos) != '"')
            {
                Clear();
                return false;
            }

            string key = "";
            if(!ExtractStringToken(src, pos, len, key))
            {
                Clear();
                return false;
            }

            SkipWhitespace(src, pos, len);
            if(pos >= len || StringGetCharacter(src, pos) != ':')
            {
                Clear();
                return false;
            }
            pos++;

            CJAVal* child = new CJAVal();
            child.m_key = key;
            child.m_parent = GetPointer(this);

            if(!child.ParseValue(src, pos, len))
            {
                delete child;
                Clear();
                return false;
            }

            const int nextIdx = ArraySize(m_e);
            ArrayResize(m_e, nextIdx + 1);
            m_e[nextIdx] = child;

            SkipWhitespace(src, pos, len);
            if(pos >= len)
            {
                Clear();
                return false;
            }

            const ushort nextChar = StringGetCharacter(src, pos);
            if(nextChar == '}')
            {
                pos++;
                return true;
            }
            if(nextChar == ',')
            {
                pos++;
                continue;
            }

            Clear();
            return false;
        }

        Clear();
        return false;
    }

    bool ParseArray(const string &src, int &pos, const int len)
    {
        if(pos >= len || StringGetCharacter(src, pos) != '[')
            return false;
        pos++;

        m_type = jtARRAY;
        SkipWhitespace(src, pos, len);

        if(pos < len && StringGetCharacter(src, pos) == ']')
        {
            pos++;
            return true;
        }

        while(pos < len)
        {
            CJAVal* child = new CJAVal();
            child.m_parent = GetPointer(this);

            if(!child.ParseValue(src, pos, len))
            {
                delete child;
                Clear();
                return false;
            }

            const int nextIdx = ArraySize(m_e);
            ArrayResize(m_e, nextIdx + 1);
            m_e[nextIdx] = child;

            SkipWhitespace(src, pos, len);
            if(pos >= len)
            {
                Clear();
                return false;
            }

            const ushort nextChar = StringGetCharacter(src, pos);
            if(nextChar == ']')
            {
                pos++;
                return true;
            }
            if(nextChar == ',')
            {
                pos++;
                continue;
            }

            Clear();
            return false;
        }

        Clear();
        return false;
    }

    bool ParseString(const string &src, int &pos, const int len)
    {
        string val = "";
        if(!ExtractStringToken(src, pos, len, val))
            return false;

        m_type = jtSTR;
        m_str = val;
        return true;
    }

    static bool ExtractStringToken(const string &src, int &pos, const int len, string &out)
    {
        if(pos >= len || StringGetCharacter(src, pos) != '"')
            return false;
        pos++;

        out = "";
        while(pos < len)
        {
            const ushort c = StringGetCharacter(src, pos);
            if(c == '"')
            {
                pos++;
                return true;
            }

            if(c < 32)
                return false;

            if(c == '\\')
            {
                pos++;
                if(pos >= len)
                    return false;

                const ushort esc = StringGetCharacter(src, pos);
                pos++;
                switch(esc)
                {
                    case '"':  out += "\""; break;
                    case '\\': out += "\\"; break;
                    case '/':  out += "/";  break;
                    case 'b':  out += ShortToString(8);  break;
                    case 'f':  out += ShortToString(12); break;
                    case 'n':  out += "\n"; break;
                    case 'r':  out += "\r"; break;
                    case 't':  out += "\t"; break;
                    case 'u':
                    {
                        if(pos + 4 > len)
                            return false;
                        for(int h = 0; h < 4; ++h)
                        {
                            const ushort hc = StringGetCharacter(src, pos + h);
                            if(!((hc >= '0' && hc <= '9') || (hc >= 'a' && hc <= 'f') || (hc >= 'A' && hc <= 'F')))
                                return false;
                        }
                        const string hex = StringSubstr(src, pos, 4);
                        pos += 4;
                        const int code = (int)HexToInt(hex);
                        out += ShortToString((ushort)code);
                        break;
                    }
                    default:
                        return false;
                }
            }
            else
            {
                out += ShortToString(c);
                pos++;
            }
        }

        return false;
    }

    bool ParseBool(const string &src, int &pos, const int len)
    {
        if(pos + 4 <= len && StringSubstr(src, pos, 4) == "true")
        {
            if(pos + 4 < len)
            {
                const ushort nextC = StringGetCharacter(src, pos + 4);
                if((nextC >= 'a' && nextC <= 'z') || (nextC >= 'A' && nextC <= 'Z') || (nextC >= '0' && nextC <= '9') || nextC == '_')
                    return false;
            }
            m_type = jtBOOL;
            m_bool = true;
            m_int = 1;
            m_dbl = 1.0;
            pos += 4;
            return true;
        }
        if(pos + 5 <= len && StringSubstr(src, pos, 5) == "false")
        {
            if(pos + 5 < len)
            {
                const ushort nextC = StringGetCharacter(src, pos + 5);
                if((nextC >= 'a' && nextC <= 'z') || (nextC >= 'A' && nextC <= 'Z') || (nextC >= '0' && nextC <= '9') || nextC == '_')
                    return false;
            }
            m_type = jtBOOL;
            m_bool = false;
            m_int = 0;
            m_dbl = 0.0;
            pos += 5;
            return true;
        }
        return false;
    }

    bool ParseNull(const string &src, int &pos, const int len)
    {
        if(pos + 4 <= len && StringSubstr(src, pos, 4) == "null")
        {
            if(pos + 4 < len)
            {
                const ushort nextC = StringGetCharacter(src, pos + 4);
                if((nextC >= 'a' && nextC <= 'z') || (nextC >= 'A' && nextC <= 'Z') || (nextC >= '0' && nextC <= '9') || nextC == '_')
                    return false;
            }
            m_type = jtNULL;
            pos += 4;
            return true;
        }
        return false;
    }

    bool ParseNumber(const string &src, int &pos, const int len)
    {
        const int start = pos;
        if(pos < len && StringGetCharacter(src, pos) == '-')
            pos++;

        if(pos >= len)
            return false;

        const int digitStart = pos;
        const ushort firstDigit = StringGetCharacter(src, pos);
        bool hasDigits = false;
        while(pos < len)
        {
            const ushort c = StringGetCharacter(src, pos);
            if(c >= '0' && c <= '9')
            {
                hasDigits = true;
                pos++;
            }
            else
                break;
        }

        if(!hasDigits)
            return false;

        if(firstDigit == '0' && (pos - digitStart) > 1)
            return false;

        bool isFloating = false;
        if(pos < len && StringGetCharacter(src, pos) == '.')
        {
            isFloating = true;
            pos++;
            bool hasFracDigits = false;
            while(pos < len)
            {
                const ushort c = StringGetCharacter(src, pos);
                if(c >= '0' && c <= '9')
                {
                    hasFracDigits = true;
                    pos++;
                }
                else
                    break;
            }
            if(!hasFracDigits)
                return false;
        }

        if(pos < len)
        {
            const ushort expChar = StringGetCharacter(src, pos);
            if(expChar == 'e' || expChar == 'E')
            {
                isFloating = true;
                pos++;
                if(pos < len)
                {
                    const ushort sign = StringGetCharacter(src, pos);
                    if(sign == '+' || sign == '-')
                        pos++;
                }
                bool hasExpDigits = false;
                while(pos < len)
                {
                    const ushort c = StringGetCharacter(src, pos);
                    if(c >= '0' && c <= '9')
                    {
                        hasExpDigits = true;
                        pos++;
                    }
                    else
                        break;
                }
                if(!hasExpDigits)
                    return false;
            }
        }

        if(pos < len)
        {
            const ushort nextChar = StringGetCharacter(src, pos);
            if((nextChar >= 'a' && nextChar <= 'z') || (nextChar >= 'A' && nextChar <= 'Z') || nextChar == '_' || nextChar == '.')
                return false;
        }

        const string numStr = StringSubstr(src, start, pos - start);
        if(isFloating)
        {
            m_type = jtDBL;
            m_dbl = StringToDouble(numStr);
            m_int = (long)m_dbl;
            m_bool = (m_dbl != 0.0);
        }
        else
        {
            m_type = jtINT;
            m_int = StringToInteger(numStr);
            m_dbl = (double)m_int;
            m_bool = (m_int != 0);
        }

        return true;
    }

    static string EscapeString(const string &str)
    {
        string out = "";
        const int len = StringLen(str);
        for(int i = 0; i < len; ++i)
        {
            const ushort c = StringGetCharacter(str, i);
            switch(c)
            {
                case '"':  out += "\\\""; break;
                case '\\': out += "\\\\"; break;
                case 8:    out += "\\b";  break;
                case 12:   out += "\\f";  break;
                case '\n': out += "\\n";  break;
                case '\r': out += "\\r";  break;
                case '\t': out += "\\t";  break;
                default:   out += ShortToString(c); break;
            }
        }
        return out;
    }

    static long HexToInt(const string &hex)
    {
        long val = 0;
        const int len = StringLen(hex);
        for(int i = 0; i < len; ++i)
        {
            const ushort c = StringGetCharacter(hex, i);
            val <<= 4;
            if(c >= '0' && c <= '9')
                val += (c - '0');
            else if(c >= 'a' && c <= 'f')
                val += (c - 'a' + 10);
            else if(c >= 'A' && c <= 'F')
                val += (c - 'A' + 10);
        }
        return val;
    }
};

class CJAHttp
{
public:
    static int ExecuteWebRequest(const string method,
                                 const string url,
                                 const string headers,
                                 const int timeoutMs,
                                 const char &postData[],
                                 MqlJsonHttpResult &result)
    {
        ResetLastError();
        ArrayResize(result.responseBody, 0);
        result.responseText = "";
        result.responseHeaders = "";
        result.errorCode = 0;
        result.httpStatus = -1;

        string effectiveHeaders = headers;
        if(effectiveHeaders == "")
        {
            if(method == "POST" || method == "PUT" || method == "PATCH")
                effectiveHeaders = "Content-Type: application/json; charset=utf-8\r\n";
            else
                effectiveHeaders = "Accept: application/json\r\n";
        }

        result.httpStatus = WebRequest(method, url, effectiveHeaders, timeoutMs, postData, result.responseBody, result.responseHeaders);
        if(result.httpStatus == -1)
        {
            result.errorCode = GetLastError();
            return -1;
        }

        if(ArraySize(result.responseBody) > 0)
            result.responseText = CharArrayToString(result.responseBody, 0, WHOLE_ARRAY, CP_UTF8);

        return result.httpStatus;
    }

    static int Post(const string url,
                    const char &postData[],
                    MqlJsonHttpResult &result,
                    const string headers = "",
                    const int timeoutMs = 5000)
    {
        return ExecuteWebRequest("POST", url, headers, timeoutMs, postData, result);
    }

    static int Post(const string url,
                    CJAVal &json,
                    MqlJsonHttpResult &result,
                    const string headers = "",
                    const int timeoutMs = 5000)
    {
        char postData[];
        json.SerializeWebRequestPost(postData);
        return ExecuteWebRequest("POST", url, headers, timeoutMs, postData, result);
    }

    static int Post(const string url,
                    const string jsonPayload,
                    MqlJsonHttpResult &result,
                    const string headers = "",
                    const int timeoutMs = 5000)
    {
        char postData[];
        const int len = StringLen(jsonPayload);
        ArrayResize(postData, len);
        if(len > 0)
            StringToCharArray(jsonPayload, postData, 0, len, CP_UTF8);
        return ExecuteWebRequest("POST", url, headers, timeoutMs, postData, result);
    }

    static int Get(const string url,
                   MqlJsonHttpResult &result,
                   const string headers = "Accept: application/json\r\n",
                   const int timeoutMs = 5000)
    {
        char emptyData[];
        return ExecuteWebRequest("GET", url, headers, timeoutMs, emptyData, result);
    }
};

class CJAHttpClient : public CJAHttp
{
};
