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
    bool     m_forceEcn;
    int      m_lastError;

public:
    CMql4Trade(void)
        : m_magic(0),
          m_slippage(3),
          m_retryCount(3),
          m_mutexTimeoutMs(5000),
          m_forceEcn(false),
          m_lastError(0)
    {
    }

    virtual ~CMql4Trade(void) {}

    void     SetMagicNumber(const ulong magic)   { m_magic = magic; }
    void     SetSlippage(const int slippage)     { m_slippage = slippage; }
    void     SetRetryCount(const int retries)    { m_retryCount = (retries > 0) ? retries : 1; }
    void     SetMutexTimeoutMs(const int ms)     { m_mutexTimeoutMs = (ms > 0) ? ms : 5000; }
    void     SetForceEcn(const bool force)       { m_forceEcn = force; }

    ulong    GetMagicNumber(void) const          { return m_magic; }
    int      GetSlippage(void) const             { return m_slippage; }
    int      GetRetryCount(void) const           { return m_retryCount; }
    int      GetMutexTimeoutMs(void) const       { return m_mutexTimeoutMs; }
    int      GetLastError(void) const            { return m_lastError; }
    bool     GetForceEcn(void) const             { return m_forceEcn; }

    virtual bool IsMarketExecution(const string symbol) const
    {
        return (SymbolInfoInteger(symbol, SYMBOL_TRADE_EXEMODE) == SYMBOL_TRADE_EXECUTION_MARKET);
    }

    virtual bool IsEcn(const string symbol) const
    {
        return (m_forceEcn || IsMarketExecution(symbol));
    }

    virtual bool WaitForTradeContext(const int timeoutMs = 0)
    {
        const uint effectiveTimeout = (timeoutMs > 0) ? (uint)timeoutMs : (uint)((m_mutexTimeoutMs > 0) ? m_mutexTimeoutMs : 5000);
        const uint startTick = GetTickCount();
        int delay = 100;

        while (IsTradeContextBusy())
        {
            // Unsigned 32-bit tick delta guarantees seamless duration measurement across GetTickCount() 49.7-day rollover.
            const uint elapsed = GetTickCount() - startTick;
            if (elapsed >= effectiveTimeout)
            {
                m_lastError = ERR_TRADE_CONTEXT_BUSY;
                SetUserError(ERR_TRADE_CONTEXT_BUSY);
                PrintFormat("CRITICAL: Trade context mutex acquisition timed out after %u ms. Terminal error: %d", effectiveTimeout, m_lastError);
                return false;
            }

            if (!IsTesting())
                Sleep(delay);

            delay = MathMin(delay * 2, 2000);
        }

        RefreshRates();
        return true;
    }

    virtual bool AcquireTradeMutex(const int timeoutMs = 0)
    {
        return WaitForTradeContext(timeoutMs);
    }

    virtual void ReleaseTradeMutex(void)
    {
    }

    virtual bool CheckFreezeLevel(const string symbol, const double targetPrice)
    {
        if (targetPrice <= 0.0)
            return true;

        const double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
        const int freezePoints = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_FREEZE_LEVEL);
        if (freezePoints <= 0 || point <= 0.0)
            return true;

        const double freezeDist = freezePoints * point;
        const double epsilon = point * 1e-4;
        const double bid = SymbolInfoDouble(symbol, SYMBOL_BID);
        const double ask = SymbolInfoDouble(symbol, SYMBOL_ASK);

        if (MathAbs(targetPrice - bid) <= (freezeDist + epsilon) || MathAbs(targetPrice - ask) <= (freezeDist + epsilon))
            return false;

        return true;
    }

    virtual bool CheckStopLevel(const string symbol, const double targetPrice)
    {
        if (targetPrice <= 0.0)
            return true;

        const double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
        const int stopPoints = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL);
        if (stopPoints <= 0 || point <= 0.0)
            return true;

        const double stopDist = stopPoints * point;
        const double epsilon = point * 1e-4;
        const double bid = SymbolInfoDouble(symbol, SYMBOL_BID);
        const double ask = SymbolInfoDouble(symbol, SYMBOL_ASK);

        if (MathAbs(targetPrice - bid) < (stopDist - epsilon) || MathAbs(targetPrice - ask) < (stopDist - epsilon))
            return false;

        return true;
    }

    virtual bool IsOrderFrozen(const string symbol, const double sl, const double tp, const double openPrice = 0.0, const int cmd = -1)
    {
        if (sl > 0.0 && !CheckFreezeLevel(symbol, sl))
            return true;
        if (tp > 0.0 && !CheckFreezeLevel(symbol, tp))
            return true;
        if (cmd > OP_SELL && openPrice > 0.0 && !CheckFreezeLevel(symbol, openPrice))
            return true;
        return false;
    }

    virtual bool IsOrderFrozen(const int ticket)
    {
        RefreshRates();
        if (!OrderSelect(ticket, SELECT_BY_TICKET))
            return false;
        return IsOrderFrozen(OrderSymbol(), OrderStopLoss(), OrderTakeProfit(), OrderOpenPrice(), OrderType());
    }

    virtual bool VerifyStops(const string symbol, const int cmd, const double sl, const double tp)
    {
        const double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
        if (point <= 0.0)
            return true;

        const int stopPoints   = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL);
        const int freezePoints = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_FREEZE_LEVEL);

        const double stopDist   = stopPoints * point;
        const double freezeDist = freezePoints * point;
        const double epsilon    = point * 1e-4;

        const double bid = SymbolInfoDouble(symbol, SYMBOL_BID);
        const double ask = SymbolInfoDouble(symbol, SYMBOL_ASK);

        if (cmd == OP_BUY)
        {
            if (sl > 0.0)
            {
                if ((bid - sl) < (stopDist - epsilon))
                    return false;
                if (freezeDist > 0.0 && MathAbs(bid - sl) <= (freezeDist + epsilon))
                    return false;
            }
            if (tp > 0.0)
            {
                if ((tp - bid) < (stopDist - epsilon))
                    return false;
                if (freezeDist > 0.0 && MathAbs(tp - bid) <= (freezeDist + epsilon))
                    return false;
            }
        }
        else if (cmd == OP_SELL)
        {
            if (sl > 0.0)
            {
                if ((sl - ask) < (stopDist - epsilon))
                    return false;
                if (freezeDist > 0.0 && MathAbs(sl - ask) <= (freezeDist + epsilon))
                    return false;
            }
            if (tp > 0.0)
            {
                if ((ask - tp) < (stopDist - epsilon))
                    return false;
                if (freezeDist > 0.0 && MathAbs(ask - tp) <= (freezeDist + epsilon))
                    return false;
            }
        }

        return true;
    }

    virtual int Buy(const string symbol, const double lots, const double sl = 0.0, const double tp = 0.0, const string comment = "")
    {
        RefreshRates();
        const double ask = SymbolInfoDouble(symbol, SYMBOL_ASK);
        return ExecuteOrder(symbol, OP_BUY, lots, ask, sl, tp, comment);
    }

    virtual int Sell(const string symbol, const double lots, const double sl = 0.0, const double tp = 0.0, const string comment = "")
    {
        RefreshRates();
        const double bid = SymbolInfoDouble(symbol, SYMBOL_BID);
        return ExecuteOrder(symbol, OP_SELL, lots, bid, sl, tp, comment);
    }

    virtual int ExecuteOrder(const string symbol, const int cmd, const double lots, const double price, const double sl = 0.0, const double tp = 0.0, const string comment = "")
    {
        if (!AcquireTradeMutex(m_mutexTimeoutMs))
            return -1;

        const bool isEcnAccount = IsEcn(symbol);
        int ticket = -1;
        ResetLastError();

        if (isEcnAccount)
        {
            // Initial ECN market order must open with zero stops to prevent broker rejection (error 130).
            ticket = OrderSend(symbol, cmd, lots, price, m_slippage, 0.0, 0.0, comment, (int)m_magic, 0, clrNONE);
        }
        else
        {
            ticket = OrderSend(symbol, cmd, lots, price, m_slippage, sl, tp, comment, (int)m_magic, 0, clrNONE);
        }

        if (ticket < 0)
        {
            m_lastError = ::GetLastError();
            PrintFormat("Order placement failed for %s (cmd: %d, lots: %.2f). Error: %d", symbol, cmd, lots, m_lastError);
            ReleaseTradeMutex();
            return -1;
        }

        // Secondary modification required for ECN when stops are specified.
        if (isEcnAccount && (sl > 0.0 || tp > 0.0))
        {
            const bool modified = ModifyStopsWithRetry(ticket, symbol, cmd, lots, sl, tp);
            if (!modified)
            {
                PrintFormat("CRITICAL: Unprotected open position detected for Ticket #%I64u on %s. Secondary OrderModify exhausted all retries.", (ulong)ticket, symbol);
                EmergencyClose(ticket, lots, symbol, cmd);
                ReleaseTradeMutex();
                return -1;
            }
        }

        ReleaseTradeMutex();
        return ticket;
    }

    virtual bool ModifyStops(const int ticket, const double sl, const double tp)
    {
        if (!AcquireTradeMutex(m_mutexTimeoutMs))
            return false;

        RefreshRates();

        if (!OrderSelect(ticket, SELECT_BY_TICKET))
        {
            m_lastError = ::GetLastError();
            ReleaseTradeMutex();
            return false;
        }

        const string symbol = OrderSymbol();
        const int cmd = OrderType();
        const int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);

        const double normalizedSL = NormalizeDouble(sl, digits);
        const double normalizedTP = NormalizeDouble(tp, digits);

        if (IsOrderFrozen(symbol, OrderStopLoss(), OrderTakeProfit(), OrderOpenPrice(), cmd))
        {
            PrintFormat("ModifyStops rejected: Ticket #%I64u within SYMBOL_TRADE_FREEZE_LEVEL zone.", (ulong)ticket);
            m_lastError = 145;
            ReleaseTradeMutex();
            return false;
        }

        if (!VerifyStops(symbol, cmd, normalizedSL, normalizedTP))
        {
            PrintFormat("ModifyStops rejected: Proposed stops violate StopLevel or FreezeLevel for Ticket #%I64u on %s.", (ulong)ticket, symbol);
            m_lastError = 130;
            ReleaseTradeMutex();
            return false;
        }

        ResetLastError();
        const bool result = OrderModify(ticket, OrderOpenPrice(), normalizedSL, normalizedTP, 0, clrNONE);
        if (!result)
        {
            m_lastError = ::GetLastError();
            PrintFormat("OrderModify failed for Ticket #%I64u. Error: %d", (ulong)ticket, m_lastError);
            ReleaseTradeMutex();
            return false;
        }

        ReleaseTradeMutex();
        return true;
    }

    virtual bool ModifyStopsWithRetry(const int ticket, const string symbol, const int cmd, const double lots, const double sl, const double tp)
    {
        const int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
        const double normalizedSL = NormalizeDouble(sl, digits);
        const double normalizedTP = NormalizeDouble(tp, digits);

        for (int attempt = 1; attempt <= m_retryCount; attempt++)
        {
            if (!AcquireTradeMutex(m_mutexTimeoutMs))
                return false;

            RefreshRates();

            if (!OrderSelect(ticket, SELECT_BY_TICKET))
            {
                m_lastError = ::GetLastError();
                PrintFormat("CRITICAL: Unprotected open position detected for Ticket #%I64u on %s. OrderSelect failed: %d",
                            (ulong)ticket, symbol, m_lastError);
                ReleaseTradeMutex();
                Sleep(100);
                continue;
            }

            if (IsOrderFrozen(symbol, OrderStopLoss(), OrderTakeProfit(), OrderOpenPrice(), cmd))
            {
                m_lastError = 145;
                PrintFormat("CRITICAL: Unprotected open position detected for Ticket #%I64u on %s. Stops inside SYMBOL_TRADE_FREEZE_LEVEL on attempt %d/%d.",
                            (ulong)ticket, symbol, attempt, m_retryCount);
                ReleaseTradeMutex();
                Sleep(100);
                continue;
            }

            if (!VerifyStops(symbol, cmd, normalizedSL, normalizedTP))
            {
                PrintFormat("CRITICAL: Unprotected open position detected for Ticket #%I64u on %s. Stop/freeze distance violated on attempt %d/%d.",
                            (ulong)ticket, symbol, attempt, m_retryCount);
                ReleaseTradeMutex();
                Sleep(100);
                continue;
            }

            ResetLastError();
            const bool success = OrderModify(ticket, OrderOpenPrice(), normalizedSL, normalizedTP, 0, clrNONE);
            ReleaseTradeMutex();

            if (success)
                return true;

            m_lastError = ::GetLastError();
            PrintFormat("CRITICAL: Unprotected open position detected for Ticket #%I64u on %s. OrderModify attempt %d/%d failed with error: %d",
                        (ulong)ticket, symbol, attempt, m_retryCount, m_lastError);
            Sleep(100);
        }

        return false;
    }

    virtual bool EmergencyClose(const int ticket, const double lots, const string symbol, const int cmd)
    {
        if (!AcquireTradeMutex(m_mutexTimeoutMs))
            return false;

        RefreshRates();
        const double closePrice = (cmd == OP_BUY) ? SymbolInfoDouble(symbol, SYMBOL_BID)
                                                  : SymbolInfoDouble(symbol, SYMBOL_ASK);

        ResetLastError();
        const bool closed = OrderClose(ticket, lots, closePrice, m_slippage * 2, clrRed);
        ReleaseTradeMutex();

        if (!closed)
        {
            m_lastError = ::GetLastError();
            PrintFormat("CRITICAL FAIL-SAFE ALERT: Emergency closure failed for Ticket #%I64u on %s! Error: %d. Position is UNMANAGED!",
                        (ulong)ticket, symbol, m_lastError);
            Alert(StringFormat("CRITICAL FAIL-SAFE: Ticket #%I64u on %s unprotected and close failed! Error: %d",
                               (ulong)ticket, symbol, m_lastError));
            return false;
        }

        PrintFormat("Emergency closure executed successfully for Ticket #%I64u on %s.", (ulong)ticket, symbol);
        return true;
    }

    virtual bool Close(const int ticket, const double lots = 0.0)
    {
        if (!AcquireTradeMutex(m_mutexTimeoutMs))
            return false;

        RefreshRates();

        if (!OrderSelect(ticket, SELECT_BY_TICKET))
        {
            m_lastError = ::GetLastError();
            ReleaseTradeMutex();
            return false;
        }

        const string symbol = OrderSymbol();
        const int cmd = OrderType();
        const double closeLots = (lots > 0.0) ? lots : OrderLots();

        if (IsOrderFrozen(symbol, OrderStopLoss(), OrderTakeProfit(), OrderOpenPrice(), cmd))
        {
            m_lastError = 145;
            PrintFormat("OrderClose rejected: Ticket #%I64u is within SYMBOL_TRADE_FREEZE_LEVEL zone.", (ulong)ticket);
            ReleaseTradeMutex();
            return false;
        }

        RefreshRates();
        const double closePrice = (cmd == OP_BUY) ? SymbolInfoDouble(symbol, SYMBOL_BID)
                                                  : SymbolInfoDouble(symbol, SYMBOL_ASK);

        ResetLastError();
        const bool closed = OrderClose(ticket, closeLots, closePrice, m_slippage, clrNONE);
        if (!closed)
            m_lastError = ::GetLastError();

        ReleaseTradeMutex();
        return closed;
    }

protected:
    virtual bool CloseOrdersInternal(const int cmdFilter, const string symbol = "", const int magic = -1)
    {
        if (!AcquireTradeMutex(m_mutexTimeoutMs))
            return false;

        ResetLastError();
        const int filterMagic = (magic >= 0) ? magic : ((m_magic > 0) ? (int)m_magic : -1);
        bool allSuccess = true;

        for (int i = OrdersTotal() - 1; i >= 0; i--)
        {
            if (!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
                continue;

            const string orderSymbol = OrderSymbol();
            if (symbol != "" && symbol != NULL && orderSymbol != symbol)
                continue;

            if (filterMagic >= 0 && OrderMagicNumber() != filterMagic)
                continue;

            const int cmd = OrderType();
            if (cmdFilter >= 0)
            {
                if (cmd != cmdFilter)
                    continue;
            }
            else
            {
                if (cmd != OP_BUY && cmd != OP_SELL)
                    continue;
            }

            const int ticket = OrderTicket();
            const double lots = OrderLots();

            RefreshRates();

            if (IsOrderFrozen(orderSymbol, OrderStopLoss(), OrderTakeProfit(), OrderOpenPrice(), cmd))
            {
                m_lastError = 145;
                PrintFormat("OrderClose aborted: Ticket #%I64u on %s within SYMBOL_TRADE_FREEZE_LEVEL zone.", (ulong)ticket, orderSymbol);
                allSuccess = false;
                continue;
            }

            RefreshRates();
            const double closePrice = (cmd == OP_BUY) ? SymbolInfoDouble(orderSymbol, SYMBOL_BID)
                                                      : SymbolInfoDouble(orderSymbol, SYMBOL_ASK);

            ResetLastError();
            const bool closed = OrderClose(ticket, lots, closePrice, m_slippage, clrNONE);
            if (!closed)
            {
                m_lastError = ::GetLastError();
                PrintFormat("OrderClose failed for Ticket #%I64u on %s. Error: %d", (ulong)ticket, orderSymbol, m_lastError);
                allSuccess = false;
            }
        }

        ReleaseTradeMutex();
        return allSuccess;
    }

public:
    virtual bool CloseAll(const string symbol = "", const int magic = -1)
    {
        return CloseOrdersInternal(-1, symbol, magic);
    }

    virtual bool CloseAllBuy(const string symbol = "", const int magic = -1)
    {
        return CloseOrdersInternal(OP_BUY, symbol, magic);
    }

    virtual bool CloseAllSell(const string symbol = "", const int magic = -1)
    {
        return CloseOrdersInternal(OP_SELL, symbol, magic);
    }

    virtual double NormalizeLots(const string symbol, const double rawLots)
    {
        const double lotStep = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
        const double minLot  = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
        const double maxLot  = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);

        const double effectiveMin = (minLot > 0.0) ? minLot : 0.01;
        const double effectiveMax = (maxLot > 0.0) ? maxLot : 0.0;

        if (rawLots != rawLots || rawLots <= 0.0)
            return effectiveMin;

        if (lotStep <= 0.0)
        {
            if (rawLots < effectiveMin)
                return effectiveMin;
            if (effectiveMax > 0.0 && rawLots > effectiveMax)
                return effectiveMax;
            return rawLots;
        }

        const int lotDigits = (int)MathMax(0.0, MathCeil(-MathLog10(lotStep) - 1e-7));
        const double steps = MathFloor((rawLots / lotStep) + 1e-7);
        double normalized = NormalizeDouble(steps * lotStep, lotDigits);

        if (normalized < effectiveMin)
            normalized = effectiveMin;
        if (effectiveMax > 0.0 && normalized > effectiveMax)
            normalized = effectiveMax;

        return normalized;
    }

    virtual double NormalizeLots(const double rawLots)
    {
        return NormalizeLots(_Symbol, rawLots);
    }
};

