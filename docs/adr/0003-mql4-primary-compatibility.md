# Target Architecture: MQL4 / MetaTrader 4 Primary Compatibility

Pivot the primary development, review, and verification focus of the `mql-developer` plugin to MetaTrader 4 (MQL4 Build 600+ with `#property strict`).

## Context & Rationale

While MetaTrader 5 offers modern machine learning and native matrix types, MetaTrader 4 remains the dominant platform across global retail Forex brokers, prop trading firms, and legacy algorithmic systems. MQL4 Build 600+ incorporates the modern MetaQuotes C++ compiler engine (supporting OOP, classes, and templates) while retaining the MT4 order-pool trade model (`OrderSend`, `OrderModify`, `OrderClose`, `OrderSelect`). Focusing on MQL4 ensures direct compatibility with the operator's active trading infrastructure while applying modern software engineering discipline to legacy platform constraints.

## Consequences

- The trade execution engine exclusively targets the MT4 order pool model and hedging environment.
- The plugin and `mql-reviewer` enforce MT4-specific runtime invariants: two-step ECN order execution (zero SL/TP on `OrderSend` followed by `OrderModify`), trade context mutex loops (`IsTradeContextBusy`), reverse order closure loops, and 4/5-digit pip normalization.
- MT5-only capabilities (native ONNX, `matrix`/`vector`, `CTrade`, `OrderSendAsync`) are segregated or de-prioritized.
- The verification harness (`scripts/verify-mql.sh`) targets MT4's 32-bit `metaeditor.exe` compiler.
