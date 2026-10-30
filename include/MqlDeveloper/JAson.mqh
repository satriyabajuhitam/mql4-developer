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

class CJAVal
{
public:
    enJAType    m_type;

    CJAVal(void) : m_type(jtUNDEF) {}
    virtual ~CJAVal(void) {}

    virtual void     Clear(void) { m_type = jtUNDEF; }
    virtual bool     Deserialize(const string jsonString) { return false; }
    virtual string   Serialize(void) { return ""; }

    virtual int      ToInt(void) const { return 0; }
    virtual double   ToDbl(void) const { return 0.0; }
    virtual string   ToStr(void) const { return ""; }
    virtual bool     ToBool(void) const { return false; }

    virtual int      SerializeWebRequestPost(char &postData[]) { ArrayResize(postData, 0); return 0; }
};
