---
title: "MQL Trading Operations and Position Management"
description: "Order execution, position management, ECN two-step orders, trade context mutex, epsilon-safe lot sizing, and freeze level compliant trailing stops for MQL4/MQL5."
category: "trading"
---

# MQL Trading Operations and Position Management

Comprehensive engineering guide for robust trade execution, order lifecycle handling, risk management, and order modification under institutional conditions.

## Table of Contents

- [Trade Architecture: MQL4 vs MQL5](#trade-architecture-mql4-vs-mql5)
- [Epsilon-Safe Lot Normalization](#epsilon-safe-lot-normalization)
- [ECN Two-Step Order Execution](#ecn-two-step-order-execution)
- [Safe Order Closure with Rate Refresh](#safe-order-closure-with-rate-refresh)
- [StopLevel and FreezeLevel Compliant Trailing Stops](#stoplevel-and-freezelevel-compliant-trailing-stops)
- [Trade Context Mutex and Retry Loop](#trade-context-mutex-and-retry-loop)
- [Complete Trade Manager Seam](#complete-trade-manager-seam)
- [Cross-Reference & Architectural Alignment](#cross-reference--architectural-alignment)

---

## Trade Architecture: MQL4 vs MQL5

| Feature | MQL4 Paradigm | MQL5 Paradigm |
| :--- | :--- | :--- |
| Core Abstraction | Orders pool (`OrdersTotal()`, `OrderSelect()`) | Orders (requests), Deals (executions), Positions (state) |
| Order Execution | `OrderSend()` returns int ticket directly | `OrderSend()` takes `MqlTradeRequest` & fills `MqlTradeResult` |
| Ticket Sizing | `int` (legacy) or `ulong` (Build 600+ compatible) | Explicit 64-bit unsigned integer (`ulong`) |
| Market Information | `SymbolInfo*` (mandatory; legacy `MarketInfo` banned) | `SymbolInfo*` |
| Account Types | Exclusively Hedging (multiple positions per symbol) | Netting or Hedging accounts |

---

## Epsilon-Safe Lot Normalization

Standard floating-point division `lotSize / lotStep` suffers from IEEE-754 floor truncation (e.g. `0.3 / 0.1` evaluating to `2.9999999999999996`). Adding an epsilon delta `1e-9` ensures correct lot discretization. Hardcoded decimal rounding (`NormalizeDouble(..., 2)`) breaks indices (1.0 or 0.1 step) and crypto CFDs (0.001 or 0.0001 step); lot precision must be computed dynamically.

```mql4
#property strict

class CRiskCalculator
{
public:
   static double NormalizeLots(const string symbol, double rawLots)
   {
      const double minLot  = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
      const double maxLot  = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
      const double lotStep = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);

      if(lotStep <= 0.0)
         return minLot;

      // Calculate dynamic decimal precision based on volume step
      const int lotDigits = (int)MathCeil(MathAbs(MathLog10(lotStep)));

      // Epsilon-safe step floor alignment
      const double steps = MathFloor((rawLots + 1e-9) / lotStep);
      double normalized = NormalizeDouble(steps * lotStep, lotDigits);

      if(normalized < minLot)
         normalized = minLot;
      if(normalized > maxLot)
         normalized = maxLot;

      return normalized;
   }

   static double CalculateRiskLots(const string symbol, const double riskPercent, const double stopLossPoints)
   {
      if(stopLossPoints <= 0.0)
         return 0.0;

      const double equity    = AccountInfoDouble(ACCOUNT_EQUITY);
      const double riskMoney = equity * (riskPercent / 100.0);
      const double tickSize  = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
      const double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
      const double point     = SymbolInfoDouble(symbol, SYMBOL_POINT);

      if(tickSize <= 0.0 || tickValue <= 0.0 || point <= 0.0)
         return 0.0;

      const double pointValuePerLot = (tickValue / tickSize) * point;
      const double lossPerLot       = stopLossPoints * pointValuePerLot;

      if(lossPerLot <= 0.0)
         return 0.0;

      const double rawLots = riskMoney / lossPerLot;
      return NormalizeLots(symbol, rawLots);
   }
};
```

---

## ECN Two-Step Order Execution

ECN/STP brokers reject market orders that include Stop Loss or Take Profit in the initial request. Execution requires a two-step sequence:
1. Open market order with SL = 0 and TP = 0.
2. Modify the open position with target SL and TP once the ticket is confirmed.

```mql4
#property strict

int SendEcnMarketOrder(const string symbol, const int cmd, const double volume,
                       const double slPrice, const double tpPrice,
                       const int slippage, const int magicNumber, const string comment)
{
   ResetLastError();

   const double openPrice = (cmd == OP_BUY) ? SymbolInfoDouble(symbol, SYMBOL_ASK)
                                           : SymbolInfoDouble(symbol, SYMBOL_BID);

   // Step 1: Open order with zero stops
   const int ticket = OrderSend(symbol, cmd, volume, openPrice, slippage, 0.0, 0.0, comment, magicNumber, 0, clrNONE);
   if(ticket < 0)
   {
      const int err = GetLastError();
      PrintFormat("ECN Step 1 OrderSend failed for %s. Error: %d", symbol, err);
      return -1;
   }

   // Step 2: If stops are defined, modify order
   if(slPrice > 0.0 || tpPrice > 0.0)
   {
      if(!OrderModify(ticket, openPrice, slPrice, tpPrice, 0, clrNONE))
      {
         const int err = GetLastError();
         PrintFormat("ECN Step 2 OrderModify failed for Ticket #%I64u. Error: %d", (ulong)ticket, err);
      }
   }

   return ticket;
}
```

---

## Safe Order Closure with Rate Refresh

Closing multiple orders in a loop causes network latency between calls. Failing to call `RefreshRates()` reuses stale prices, triggering requote errors (`ERR_REQUOTE` 138). Furthermore, loops must iterate in reverse order to preserve indexing when positions are removed.

```mql4
#property strict

int CloseAllSymbolOrders(const string symbol, const int magicNumber, const int slippage)
{
   int closedCount = 0;

   // Reverse iteration preserves valid index positions when orders close
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;

      if(OrderSymbol() != symbol || (magicNumber > 0 && OrderMagicNumber() != magicNumber))
         continue;

      const int cmd = OrderType();
      if(cmd != OP_BUY && cmd != OP_SELL)
         continue;

      // Refresh prices before each closure to prevent requotes
      RefreshRates();

      const double closePrice = (cmd == OP_BUY) ? SymbolInfoDouble(symbol, SYMBOL_BID)
                                                : SymbolInfoDouble(symbol, SYMBOL_ASK);

      ResetLastError();
      const bool closed = OrderClose(OrderTicket(), OrderLots(), closePrice, slippage, clrNONE);
      if(closed)
      {
         closedCount++;
      }
      else
      {
         const int err = GetLastError();
         PrintFormat("OrderClose failed for Ticket #%I64u. Error: %d", (ulong)OrderTicket(), err);
      }
   }

   return closedCount;
}
```

---

## StopLevel and FreezeLevel Compliant Trailing Stops

Trade servers reject order modifications with `ERR_INVALID_STOPS` (130) or `ERR_TRADE_MODIFY_DENIED` (145) if stops violate two broker thresholds:
- `MODE_STOPLEVEL` (`SYMBOL_TRADE_STOPS_LEVEL`): Minimum distance between market price and new stop loss.
- `MODE_FREEZELEVEL` (`SYMBOL_TRADE_FREEZE_LEVEL`): Distance within which open orders or stops cannot be modified, deleted, or closed.

```mql4
#property strict

bool ModifyTrailingStop(const int ticket, const double newStopLoss, const double takeProfit)
{
   if(!OrderSelect(ticket, SELECT_BY_TICKET))
      return false;

   const string symbol = OrderSymbol();
   const double point  = SymbolInfoDouble(symbol, SYMBOL_POINT);
   const int    digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);

   const int stopLevelPoints   = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL);
   const int freezeLevelPoints = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_FREEZE_LEVEL);

   const double stopLevelDistance   = stopLevelPoints * point;
   const double freezeLevelDistance = freezeLevelPoints * point;

   const double currentBid = SymbolInfoDouble(symbol, SYMBOL_BID);
   const double currentAsk = SymbolInfoDouble(symbol, SYMBOL_ASK);

   // Verify FreezeLevel invariant: Current price must not be inside freeze zone of existing stops
   if(OrderType() == OP_BUY)
   {
      if(OrderStopLoss() > 0.0 && MathAbs(currentBid - OrderStopLoss()) <= freezeLevelDistance)
      {
         PrintFormat("Modification blocked: Ticket #%I64u within BUY freeze zone.", (ulong)ticket);
         return false;
      }

      // Verify StopLevel invariant: New stop loss must be at least stopLevelDistance below Bid
      if((currentBid - newStopLoss) < stopLevelDistance)
      {
         PrintFormat("Modification blocked: Ticket #%I64u violates StopLevel distance.", (ulong)ticket);
         return false;
      }
   }
   else if(OrderType() == OP_SELL)
   {
      if(OrderStopLoss() > 0.0 && MathAbs(OrderStopLoss() - currentAsk) <= freezeLevelDistance)
      {
         PrintFormat("Modification blocked: Ticket #%I64u within SELL freeze zone.", (ulong)ticket);
         return false;
      }

      // Verify StopLevel invariant: New stop loss must be at least stopLevelDistance above Ask
      if((newStopLoss - currentAsk) < stopLevelDistance)
      {
         PrintFormat("Modification blocked: Ticket #%I64u violates StopLevel distance.", (ulong)ticket);
         return false;
      }
   }

   const double normalizedSL = NormalizeDouble(newStopLoss, digits);
   const double normalizedTP = NormalizeDouble(takeProfit, digits);

   // Avoid no-op modifications if price has not changed
   if(MathAbs(normalizedSL - OrderStopLoss()) < (point / 2.0))
      return true;

   ResetLastError();
   const bool success = OrderModify(ticket, OrderOpenPrice(), normalizedSL, normalizedTP, 0, clrNONE);
   if(!success)
   {
      const int err = GetLastError();
      PrintFormat("OrderModify failed for Ticket #%I64u. Error: %d", (ulong)ticket, err);
      return false;
   }

   return true;
}
```

---

## Trade Context Mutex and Retry Loop

Under MQL4, only one thread may access the trade subsystem at any moment. When multiple Expert Advisors run simultaneously, `IsTradeContextBusy()` flags contention (`ERR_TRADE_CONTEXT_BUSY` 146).

```mql4
#property strict

bool AcquireTradeContext(const int timeoutSeconds)
{
   const datetime startTime = TimeCurrent();
   while(IsTradeContextBusy())
   {
      if(TimeCurrent() - startTime >= timeoutSeconds)
         return false;
      Sleep(100);
   }
   return true;
}
```

---

## Complete Trade Manager Seam

```mql4
#property strict

class CMql4TradeManager
{
private:
   int                  m_magicNumber;
   int                  m_slippage;

public:
                        CMql4TradeManager(const int magic, const int slippage)
                        : m_magicNumber(magic), m_slippage(slippage) {}
                       ~CMql4TradeManager() {}

   int                  OpenBuy(const string symbol, const double lots, const double sl, const double tp, const string comment)
   {
      if(!AcquireTradeContext(5))
         return -1;
      return SendEcnMarketOrder(symbol, OP_BUY, lots, sl, tp, m_slippage, m_magicNumber, comment);
   }

   int                  OpenSell(const string symbol, const double lots, const double sl, const double tp, const string comment)
   {
      if(!AcquireTradeContext(5))
         return -1;
      return SendEcnMarketOrder(symbol, OP_SELL, lots, sl, tp, m_slippage, m_magicNumber, comment);
   }

   int                  CloseAll(const string symbol)
   {
      if(!AcquireTradeContext(5))
         return 0;
      return CloseAllSymbolOrders(symbol, m_magicNumber, m_slippage);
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
  - [Custom Indicators & Graphical Interfaces](indicators-and-ui.md)
  - [External Communication & REST APIs](external-communication.md)
  - [Strategy Tester, Simulation & Optimization](backtesting-simulation.md)
