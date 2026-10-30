#property strict

//+------------------------------------------------------------------+
//| Module: CMql4Trade.mqh                                           |
//| Purpose: Idiomatic OOP Trade Manager for MetaTrader 4            |
//+------------------------------------------------------------------+
class CMql4Trade
{
protected:
    ulong    m_magic;
    int      m_slippage;
    int      m_retryCount;
    int      m_mutexTimeoutMs;

public:
    CMql4Trade(void) : m_magic(0), m_slippage(3), m_retryCount(3), m_mutexTimeoutMs(2000) {}
    virtual ~CMql4Trade(void) {}

    void     SetMagicNumber(const ulong magic) { m_magic = magic; }
    void     SetSlippage(const int slippage)   { m_slippage = slippage; }
    void     SetRetryCount(const int retries)  { m_retryCount = retries; }

    virtual bool     AcquireTradeMutex(const int timeoutMs = 2000) { return true; }
    virtual void     ReleaseTradeMutex(void) {}

    virtual int      Buy(const string symbol, const double lots, const double sl = 0.0, const double tp = 0.0, const string comment = "") { return 0; }
    virtual int      Sell(const string symbol, const double lots, const double sl = 0.0, const double tp = 0.0, const string comment = "") { return 0; }

    virtual bool     ModifyStops(const int ticket, const double sl, const double tp) { return false; }
    virtual bool     Close(const int ticket, const double lots = 0.0) { return false; }
    virtual bool     CloseAll(const string symbol = "", const int magic = -1) { return false; }
    virtual bool     CloseAllBuy(const string symbol = "", const int magic = -1) { return false; }
    virtual bool     CloseAllSell(const string symbol = "", const int magic = -1) { return false; }

    virtual double   NormalizeLots(const string symbol, const double rawLots) { return rawLots; }
    virtual bool     CheckFreezeLevel(const string symbol, const double targetPrice) { return true; }
    virtual bool     CheckStopLevel(const string symbol, const double targetPrice) { return true; }
};
