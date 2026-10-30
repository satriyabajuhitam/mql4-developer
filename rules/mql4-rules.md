# MQL4 Development Rules & Safety Invariants

Canonical coding standards and runtime safety invariants for MetaTrader 4 algorithmic trading development within Antigravity.

---

## Preprocessor Rules

1. **Mandatory Strict Mode**: Every MQL4 source file (`.mq4`, `.mqh`) MUST declare `#property strict` at the top of the file. Legacy non-strict mode causes silent variable promotion, loose type conversions, and undeclared array bounds errors.
2. **Standard Indicator Buffers**: When defining custom indicators, use `#property indicator_buffers` with explicit property mappings matching allocated buffer pointers.
3. **Prohibition of DLL Imports**: Production code MUST NOT import external Windows DLLs (`#import "kernel32.dll"`, `user32.dll`). All functionality (including JSON parsing, networking, and UI rendering) must execute in pure MQL4.

---

## Algorithmic Trading Execution Invariants

1. **Two-Step ECN Execution**:
   - Market orders on ECN brokers must be submitted with SL = 0 and TP = 0.
   - Attach protective stops exclusively via subsequent `OrderModify` after verifying `MODE_STOPLEVEL` and `MODE_FREEZELEVEL`.
2. **Trade Context Serialization**:
   - Always verify that the terminal trade context is free before sending trade requests.
   - Poll `IsTradeContextBusy()` with exponential backoff (100ms, 200ms, 400ms, 800ms up to 2000ms).
3. **Reverse Order Traversal**:
   - When iterating over the order pool for closure or modification, iterate backwards: `for (int i = OrdersTotal() - 1; i >= 0; i--)`.
   - Call `RefreshRates()` before each `OrderClose` invocation.
4. **Epsilon-Safe Lot Sizing**:
   - Never hardcode 2 decimal digits for lot normalization.
   - Calculate precision dynamically from `MODE_LOTSTEP`.
   - Add $10^{-7}$ epsilon offset before `MathFloor` to avoid IEEE-754 floating-point under-allocation.

---

## Memory & Type Safety

1. **Deprecated API Ban**:
   - Do NOT use `MarketInfo()`. Use type-safe `SymbolInfoDouble()`, `SymbolInfoInteger()`, or `SymbolInfoString()`.
2. **Pointer Lifecycle**:
   - Dynamic objects allocated with `new` must be freed with `delete pointer;`.
   - Never write `delete &this;`. Obtain object pointers via `GetPointer(this)`.
   - Implement complete cleanup routines in `OnDeinit()`.
3. **Ticket & Pass Formatting**:
   - Order tickets, magic numbers, and optimization passes must be formatted using `%I64u` or `%llu`. Never use `%d` which truncates 64-bit integer values.
