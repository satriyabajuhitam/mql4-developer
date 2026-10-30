# MQL4 Trade Execution Engine: Two-Step ECN Handling and Mutex Concurrency

Standardize the MQL4 trading execution engine around mandatory Two-Step ECN order placement (zero initial SL/TP followed by immediate modification) and terminal trade-context mutex serialization (`IsTradeContextBusy`).

## Context & Rationale

MetaTrader 4 brokers operating in Market Execution (ECN/STP) mode reject `OrderSend` requests containing non-zero Stop Loss or Take Profit values (error 130 `ERR_INVALID_STOPS`). Additionally, MetaTrader 4 executes trading commands on a single internal thread per terminal; concurrent requests from multiple EAs or rapid ticks fail with error 146 (`ERR_TRADE_CONTEXT_BUSY`). To guarantee bulletproof execution across any broker account without requote failures or dropped transactions, the MQL4 trade manager must enforce two-step execution and serialize terminal access via a dedicated trade mutex.

## Consequences

- All market order requests open with SL = 0 and TP = 0, followed immediately by an `OrderModify` call protected by retry logic and `MODE_FREEZELEVEL` checks.
- All order operations (`OrderSend`, `OrderModify`, `OrderClose`, `OrderDelete`) must acquire the trade context mutex via an `IsTradeContextBusy()` loop before dispatching server commands.
- Trailing stop and break-even logic verify `MODE_FREEZELEVEL` and `MODE_STOPLEVEL` before attempting modifications.
