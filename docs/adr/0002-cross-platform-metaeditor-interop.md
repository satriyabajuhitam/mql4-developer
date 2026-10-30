# Cross-Platform MetaEditor Interop and Trading Safety Invariants

Establish a tiered headless compilation harness (`scripts/verify-mql.sh`) and codify five mandatory trading invariants into the MQL plugin ruleset and `mql-reviewer` subagent.

## Context & Rationale

MetaTrader 5 compilation relies on the proprietary `metaeditor64.exe` executable, which runs natively on Windows. In cross-platform development environments such as Linux or WSL, developer agents lack a direct POSIX compiler binary. To maintain Antigravity's Terminal Ground Truth invariant without requiring manual operator intervention, `scripts/verify-mql.sh` implements an automated resolution chain: checking user-defined `MQL_COMPILER_PATH`, resolving WSL Windows interop (`cmd.exe /c metaeditor64.exe`), and falling back to Wine. In addition, trading code introduces high financial risk; therefore, the plugin strictly audits five trading safety invariants (unchecked return codes, dynamic memory management, broker filling mode, unique magic numbers, and lookahead bias).

## Consequences

- Terminal exit code 0 is required for all automated MQL code modifications.
- Subagent `mql-reviewer` enforces explicit `CheckPointer()` and `delete` on pointers, mandatory `trade.ResultRetcode()` assertions, dynamic `SYMBOL_FILLING_MODE` handling, and closed-bar indexing (`[1]`).
- Backtesting and live trading systems developed under this plugin follow zero-collision magic number conventions.
