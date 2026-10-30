# MQL4 Development Rules & Safety Invariants

Canonical coding standards and runtime safety invariants for MetaTrader 4 algorithmic trading development within Antigravity.

---

## Preprocessor Rules

1. **Mandatory Strict Mode**: Every MQL4 source file (`.mq4`, `.mqh`) MUST declare `#property strict` at the top of the file. Legacy non-strict mode causes silent variable promotion, loose type conversions, and undeclared array bounds errors.
2. **Standard Indicator Buffers**: When defining custom indicators, use `#property indicator_buffers` with explicit property mappings matching allocated buffer pointers.
3. **Prohibition of DLL Imports**: Production code MUST NOT import external Windows DLLs (`#import "kernel32.dll"`, `user32.dll`). All functionality (including JSON parsing, networking, and UI rendering) must execute in pure MQL4.
4. **Conditional Compilation & Cross-Version Macro Branches**:
   - When writing cross-platform or dual-mode MQL4/MQL5 source code using preprocessor conditional directives (`#ifdef __MQL5__`, `#ifndef __MQL5__`, `#else`, `#endif`):
     - MQL4 compilation and auditing targets evaluate only active MQL4 branches. In an MQL4 context, `__MQL5__` is undefined; code enclosed within `#ifdef __MQL5__` (or the `#else` block of `#ifndef __MQL5__`) represents inactive compiler branches.
     - The `mql-reviewer` agent and static analysis parsers MUST parse preprocessor conditional blocks accurately, evaluating only active MQL4 branches. Inactive MT5-specific syntax (such as `MqlTradeRequest`, `OrderSend(request, result)`, or MT5 object models) MUST NOT trigger false positives for MQL4 trading safety invariants or syntax rules.

---

## Algorithmic Trading Execution Invariants

1. **Two-Step ECN Execution**:
   - Market orders on ECN/STP brokers must be submitted with SL = 0.0 and TP = 0.0. Direct opening with stops causes broker error 130 (`ERR_INVALID_STOPS`).
   - Attach protective stops exclusively via subsequent `OrderModify` after verifying `MODE_STOPLEVEL` and `MODE_FREEZELEVEL`.
2. **Trade Context Serialization**:
   - Always verify that the terminal trade context is free before sending trade requests.
   - Poll `IsTradeContextBusy()` with exponential backoff (100ms, 200ms, 400ms, 800ms up to 2000ms max timeout) and refresh market prices with `RefreshRates()` upon acquisition.
   - Direct execution without mutex serialization triggers broker error 146 (`ERR_TRADE_CONTEXT_BUSY`).
3. **Reverse Order Traversal**:
   - When iterating over the order pool for batch closure, deletion, or modification, iterate backwards: `for (int i = OrdersTotal() - 1; i >= 0; i--)`. Forward iteration skips positions due to list index shifting upon order removal.
   - Always call `RefreshRates()` before each `OrderClose` invocation.
4. **Freeze & Stop Level Proximity**:
   - Never modify or close an order when current market price is within `MODE_FREEZELEVEL` points of the order open price, stop loss, or take profit.
   - Never place proposed stop loss or take profit within `MODE_STOPLEVEL` points of the current market price.
   - Violating freeze levels causes broker error 145 (`ERR_TRADE_EXPIRATION_DENIED`) or error 130 (`ERR_INVALID_STOPS`).
5. **Epsilon-Safe Lot Sizing**:
   - Never hardcode 2 decimal digits (`NormalizeDouble(lots, 2)`) or use raw `MathFloor` division for lot sizing.
   - Calculate precision dynamically from `MODE_LOTSTEP`.
   - Add $10^{-7}$ (0.0000001) epsilon offset before `MathFloor` to eliminate IEEE-754 floating-point under-allocation.
   - Clamp lots between `MODE_MINLOT` and `MODE_MAXLOT`.
6. **Return Ticket Validation**:
   - Every `OrderSend` call must assign its return value to an integer ticket variable and validate that `ticket >= 0`.
   - If `ticket < 0`, immediately query `GetLastError()`, log server error diagnostics, and trigger error recovery.
   - Unverified orders (ignoring ticket or omitting error checks) are strictly prohibited and classified as critical trading regressions.

---

## Memory & Type Safety

1. **Deprecated API Ban**:
   - Do NOT use `MarketInfo()`. Use type-safe `SymbolInfoDouble()`, `SymbolInfoInteger()`, or `SymbolInfoString()`.
2. **Pointer Lifecycle & Memory Safety**:
   - Dynamic objects allocated with `new` must be freed with `delete pointer;`.
   - Never write `delete &this;`. Obtain object pointers via `GetPointer(this)`.
   - Guard pointer dereferencing with `CheckPointer()` (validating `POINTER_DYNAMIC` or `!= POINTER_INVALID`).
   - Implement complete cleanup routines in `OnDeinit()`, deleting dynamic objects in reverse creation order.
3. **Resource Handle Release**:
   - Indicator handles created via `iCustom()` or technical indicators must be released using `IndicatorRelease()`.
   - File handles must be closed with `FileClose()`.
   - Graphical objects must be unmapped and deleted during deinitialization.
4. **Ticket & Pass Formatting**:
   - Order tickets, magic numbers, and optimization passes must be formatted using `%I64u` or `%llu`. Never use `%d` which truncates 64-bit integer values.

---

## Strategy Tester & Lookahead Bias Invariants

1. **New-Bar Atomic Guard**:
   - Signal routines reading open bar index `[0]` must be guarded by an atomic new-bar condition (`Time[0] != lastBarTime`).
   - Unchecked zero-bar evaluations produce intra-bar lookahead bias, invalid backtest results, and Strategy Tester false positives.
2. **Closed-Bar Indexing Mandate**:
   - Confirmed trade signals and indicator metrics must evaluate closed-bar `[1]` indexing (such as `Close[1]`, `iClose(NULL, 0, 1)`, or `iRSI(..., 1)`) to eliminate repainting and intra-bar noise.
3. **Tester Simulation Modeling**:
   - Backtest simulations and expert validation suites must account for variable spreads and commission friction, preventing optimistic modeling bias.

