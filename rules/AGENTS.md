# MQL Developer: Algorithmic Trading Rules & Safety Invariants

Canonical entrypoint for `mql4-developer` Antigravity Plugin rules.

## Trading Safety & System Invariants

All MQL4/MQL5 algorithmic trading development MUST adhere strictly to:
- **Two-Step ECN Execution**: Market orders on ECN brokers must be opened with zero stops; modify after fill.
- **Trade Context Serialization**: Verify trade context availability via `IsTradeContextBusy()` with exponential backoff.
- **Reverse Order Pool Traversal**: Always iterate order loops backwards (`OrdersTotal() - 1` down to `0`).
- **Strict Preprocessor Directives**: `#property strict` is mandatory on all production source files.
- **Pure Native Execution**: Zero external Windows DLL imports (`#import`).

@[mql4-rules](mql4-rules.md)
