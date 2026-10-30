# Algorithmic Trading & MQL Development

Domain vocabulary for developing, verifying, and running automated trading systems on MetaTrader 4 and MetaTrader 5 platforms.

## Language

**Expert Advisor (EA)**:
An automated trading program executing algorithmic strategies, order management, and risk rules on market ticks and timer events.
_Avoid_: Bot, robot, trading script

**Position**:
The current open market exposure and commitment in a financial instrument resulting from executed deals.
_Avoid_: Order, deal, ticket

**Order**:
A pending or immediate request submitted to a broker to execute a transaction or establish an open position.
_Avoid_: Position, deal, transaction

**Deal**:
The completed historical execution record when an order is matched and filled by the broker.
_Avoid_: Order, trade, position

**Netting Account**:
An account margin model where only one aggregate position exists per symbol, with new deals modifying the existing net volume.
_Avoid_: Single-ticket account

**Hedging Account**:
An account margin model where multiple independent positions can exist simultaneously on the same symbol, each with its own ticket.
_Avoid_: Independent order account

**Terminal Ground Truth**:
The objective verification requirement where code correctness is validated strictly by automated terminal exit code 0 from the MetaEditor compiler.
_Avoid_: Manual compilation check, mental simulation

**ONNX Inference**:
The native execution of Open Neural Network Exchange machine learning models directly inside the MetaTrader 5 runtime environment without external API latency.
_Avoid_: Python webhook prediction, external REST inference

**Filling Mode**:
The broker execution policy defining how unfilled order volume is handled (e.g., FOK, IOC, Return).
_Avoid_: Order execution type, fill style

**Magic Number**:
A unique numeric identifier assigned to an EA's orders and positions to prevent execution collisions between independent strategies.
_Avoid_: Strategy tag, trade ID, bot identifier

**Lookahead Bias**:
An evaluation defect where backtesting or signal logic incorporates data from future or unclosed price bars into historical trade decisions.
_Avoid_: Bar leakage, future peek, forward leak

**Memory Safety Invariant**:
The structural discipline requiring all dynamically instantiated MQL objects to be validated with `CheckPointer` and explicitly deleted in `OnDeinit`.
_Avoid_: Garbage collection assumption, auto-destructor assumption

**Order Pool**:
The unified collection of open market and pending orders in MetaTrader 4 accessed sequentially via `OrdersTotal()` and `OrderSelect()`.
_Avoid_: Position table, trade database

**Trade Context Busy**:
A MetaTrader 4 terminal state (error 146) where a trade request is rejected because the terminal's single trading thread is currently occupied by another execution.
_Avoid_: Server overload, broker lag

**Market Execution (ECN)**:
A broker execution mode in MT4 where orders must be submitted with zero Stop Loss and Take Profit, requiring a subsequent `OrderModify` call after order confirmation.
_Avoid_: Instant execution, direct order fill

**Pip Multiplier**:
The scaling factor converting broker `Point` values into standard trading pips (10 points for 5-digit/3-digit quotes, 1 point for 4-digit/2-digit quotes).
_Avoid_: Fractional pip guessing, hardcoded point conversion

**Reverse Order Loop**:
The mandatory iteration pattern from `OrdersTotal() - 1` down to `0` required when closing or deleting orders in MT4 to prevent index shifting bugs.
_Avoid_: Forward index loop, ascending order traversal

**Trade Context Mutex**:
A programmatic synchronization lock that polls `IsTradeContextBusy()` with controlled backoff delays before attempting trade operations to prevent MT4 error 146.
_Avoid_: Unchecked execution, aggressive retry spam

**Two-Step ECN Execution**:
An order placement protocol where an order is opened without Stop Loss or Take Profit to satisfy ECN market execution rules, followed immediately by an `OrderModify` call once the order ticket is assigned.
_Avoid_: Direct SL/TP submission, single-step ECN order
