# Standardizing Include Synchronization, CTelegramClient Module, and Reviewer Orchestration

Standardize plugin include integration via automated synchronization tooling (`--link-includes` and `scripts/sync-includes.sh`), provide a native OOP Telegram transport module (`CTelegramClient.mqh`) powered by `JAson.mqh`, and enforce automated reviewer subagent orchestration in agent rule configurations.

## Context & Rationale

Empirical audit of the `mql4-developer` plugin in real-world consumer workspaces (e.g., `trading-labs`) revealed that while safety rules and compiler harnesses were utilized at 85-90%, runtime library adoption hovered at ~40-45%. The primary bottlenecks identified were:
1. **Include Path Impedance**: Consumer compilation pipelines synchronize headers to terminal `MQL4/Include/`, while plugin headers reside in `.agents/plugins/mql4-developer/include/MqlDeveloper/`. Without automated include linking, consumer projects cannot reliably reference `#include <MqlDeveloper/...>`.
2. **Duplicated Network & WebRequest Logic**: Consumer alert projects duplicated ~720 lines of raw `WebRequest` boilerplate and parsed JSON response bodies via fragile substring searches (`StringFind`), neglecting the plugin's native RFC 8259 parser (`JAson.mqh`).
3. **Reviewer Subagent Underutilization**: Review workflows relied on generic code review rather than delegating MQL4 code changes to the specialized `mql-reviewer` subagent.

## Consequences

- `install.sh` is enhanced with a `--link-includes [DEST_DIR]` flag and accompanied by `scripts/sync-includes.sh` to deterministically link or copy `include/MqlDeveloper` into consumer workspaces (`shared/Include/MqlDeveloper`) or MetaTrader data folders (`MQL4/Include/MqlDeveloper`).
- A dedicated, pure MQL4 OOP module `include/MqlDeveloper/CTelegramClient.mqh` is introduced, handling outbound message formatting, WebRequest execution, null-terminator string sanitization, and structured DOM response parsing via `JAson.mqh`.
- Plugin governance in `rules/AGENTS.md` explicitly mandates routing `.mq4`/`.mqh` changes to the `mql-reviewer` subagent, and a canonical `hooks.json.template` is provided for consumer-side lifecycle automated verification.
