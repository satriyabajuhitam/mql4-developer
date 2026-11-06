# MQL Developer: Algorithmic Trading Rules & Safety Invariants

Canonical entrypoint for `mql4-developer` Antigravity Plugin rules.

## Trading Safety & System Invariants

All MQL4/MQL5 algorithmic trading development MUST adhere strictly to:
- **Two-Step ECN Execution**: Market orders on ECN brokers must be opened with zero stops; modify after fill.
- **Trade Context Serialization**: Verify trade context availability via `IsTradeContextBusy()` with exponential backoff.
- **Reverse Order Pool Traversal**: Always iterate order loops backwards (`OrdersTotal() - 1` down to `0`).
- **Strict Preprocessor Directives**: `#property strict` is mandatory on all production source files.
- **Pure Native Execution**: Zero external Windows DLL imports (`#import`).

<a id="delegation_invariant"></a>

## Reviewer Subagent Delegation Invariant

All agentic workflows, pipeline coordinators, and code review sessions evaluating staged diffs, working trees, or pull requests containing `.mq4` or `.mqh` file modifications MUST strictly adhere to:

1. **Mandatory Subagent Delegation**:
   - Any code modifications affecting `.mq4` or `.mqh` files MUST be delegated to the specialized `mql-reviewer` subagent rather than relying solely on generic `/code-review`.
   - Generic code review processes lack MetaTrader runtime awareness, broker execution semantics, and algorithmic risk safeguards.

2. **Non-Negotiable Algorithmic Trading Safety Invariants**:
   The `mql-reviewer` MUST evaluate all MQL changes against:
   - **Two-Step ECN Execution**: Market orders on ECN/STP brokers must be opened with zero stops (`stoploss = 0.0` and `takeprofit = 0.0`); protective stops attached exclusively via subsequent `OrderModify` after fill confirmation.
   - **Trade Context Mutex Serialization**: Verify trade context availability by polling `IsTradeContextBusy()` with exponential backoff (100ms, 200ms, 400ms, 800ms up to 2000ms max timeout) and `RefreshRates()` before dispatching trade operations.
   - **Reverse Order Pool Traversal**: Loops iterating over the order pool for batch closure, deletion, or modification must iterate backwards (`OrdersTotal() - 1` down to `0`) with `RefreshRates()` before each `OrderClose`.
   - **Freeze & Stop Level Proximity Verification**: Never place stops within `MODE_STOPLEVEL` or attempt modifications/closures within `MODE_FREEZELEVEL` points of current market price.
   - **Epsilon-Safe Lot Sizing**: Calculate lot precision dynamically from `MODE_LOTSTEP`, adding a $10^{-7}$ (0.0000001) epsilon offset before `MathFloor`, and clamping between `MODE_MINLOT` and `MODE_MAXLOT`.
   - **Memory & Type Safety**: Proper pointer lifecycle management (`new` paired with `delete`, `CheckPointer()` guards, no `delete &this;`), indicator handle release with `IndicatorRelease()`, and file handle closure with `FileClose()`.
   - **Closed-Bar Signal Indexing**: Confirmed trading signals and technical indicators must evaluate closed-bar indexing (`[1]`, e.g. `Close[1]`, `iClose(NULL, 0, 1)`, `iRSI(..., 1)`) with atomic new-bar guards (`Time[0] != lastBarTime`) to eliminate lookahead bias and intra-bar repaint noise.

3. **Blocking Defect Classification**:
   - Any violation of these trading safety invariants MUST be classified as a review-blocking defect preventing phase completion, ticket resolution, or pull request merge approval.

@[mql4-rules](mql4-rules.md)

