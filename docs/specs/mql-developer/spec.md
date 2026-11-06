# Spec: Include Synchronization, Telegram Client, and Reviewer Orchestration

Domain: mql-developer
Status: ready-for-agent

## Context & Motivation
MetaTrader 4 (MQL4 Build 600+) remains the core execution platform for algorithmic trading, prop firm evaluation, and automated trade execution. The `mql4-developer` plugin provides high-assurance tooling, including a headless cross-platform compiler harness (`scripts/verify-mql.sh`), an OOP trade manager (`CMql4Trade.mqh`), an RFC 8259 DOM JSON parser (`JAson.mqh`), and an adversarial reviewer subagent (`mql-reviewer`).

However, empirical audits across real-world consumer workspaces (such as `trading-labs`) revealed three critical architectural bottlenecks that impede library adoption and compromise runtime safety:

1. **Include Path Impedance**: Consumer compilation pipelines and trading projects expect `#include <MqlDeveloper/...>` and synchronize headers directly to MetaTrader 4 terminal Include directories (`MQL4/Include/MqlDeveloper/`) or consumer shared directories (`shared/Include/MqlDeveloper/`). However, plugin headers reside in `include/MqlDeveloper/` within the plugin root. Without automated include linking and synchronization tooling, consumers must manually copy headers or encounter compilation failures due to missing header includes.
2. **Duplicated Network & WebRequest Logic**: Consumer alert EAs and trade notification systems duplicated ~720 lines of raw `WebRequest` boilerplate and parsed JSON response bodies via fragile substring searches (`StringFind`), neglecting the plugin's native RFC 8259 DOM parser (`JAson.mqh`). This introduces significant maintenance overhead, subtle bugs with trailing null bytes (`\0`) in HTTP POST payloads causing HTTP 400 Bad Request errors, unhandled HTTP status codes, and silent failures when Telegram API JSON schemas change.
3. **Reviewer Subagent Underutilization**: In consumer review workflows, generic code reviews (`/code-review`) were routinely run without delegating MQL4 source changes to the specialized `mql-reviewer` subagent. Consequently, critical algorithmic trading invariants (Two-Step ECN execution, trade context mutex serialization with exponential backoff, reverse order loops, freeze/stop level proximity verification, epsilon-safe lot sizing, memory safety, and closed-bar signal indexing) were bypassed. Furthermore, consumer workspaces lacked standardized lifecycle hook templates to execute automated headless compilation verification upon stopping turns or completing tickets.

To resolve these impediments, this specification establishes:
- Automated include synchronization tooling via `install.sh --link-includes <DEST>` and standalone `scripts/sync-includes.sh` to deterministically link or mirror `include/MqlDeveloper/` into consumer workspaces and MetaTrader 4 terminal data directories.
- A production-ready, pure native MQL4 OOP module `include/MqlDeveloper/CTelegramClient.mqh` implementing robust Telegram Bot API communication, byte-safe payload serialization without trailing null terminators (`\0`), and RFC 8259 DOM response parsing via `JAson.mqh`.
- Reviewer subagent governance in `rules/AGENTS.md` mandating automated delegation of `.mq4` and `.mqh` diffs to `mql-reviewer`, accompanied by a canonical `hooks.json.template` triggering headless compilation verification dynamically filtered to modified MQL files during the `Stop` lifecycle event.

---

## Requirements
### Requirement: Include Synchronization Tooling
The plugin MUST provide deterministic CLI tooling to link or synchronize 'include/MqlDeveloper/' into consumer workspaces and MetaTrader 4 terminal Include directories.

#### Scenario: [SYNC-LINK-DEST] Deterministic symlink or copy via install.sh --link-includes <DEST>
- GIVEN a consumer workspace or MetaTrader 4 data directory destination path passed via `--link-includes <DEST>`
- WHEN `install.sh --link-includes <DEST>` is executed in either symlink mode (default) or `--copy` mode
- THEN the script MUST verify that the plugin source directory `include/MqlDeveloper/` exists and contains valid MQL headers
- AND the script MUST create parent destination directories if they do not exist
- AND the script MUST link or physically copy `include/MqlDeveloper/` into `<DEST>/MqlDeveloper` (or directly into `<DEST>` if the destination path already terminates in `MqlDeveloper`)
- AND all deployed headers (`CMql4Trade.mqh`, `JAson.mqh`, `CChartDashboard.mqh`, `CTelegramClient.mqh`) MUST be readable and declare `#property strict`
- AND consumer MQL source code referencing `#include <MqlDeveloper/CTelegramClient.mqh>` or `#include <MqlDeveloper/CMql4Trade.mqh>` MUST compile cleanly without path impedance

#### Scenario: [SYNC-STANDALONE] Standalone execution via scripts/sync-includes.sh auto-detecting MT4 / workspace paths
- GIVEN an execution environment without explicit command-line flags
- WHEN `scripts/sync-includes.sh` is invoked standalone
- THEN the script MUST probe for destination directories in hierarchical order: CLI positional argument `$1`, `--dest <path>`, environment variable `MT4_INCLUDE_PATH`, environment variable `MT4_DATA_DIR`, environment variable `WORKSPACE_INCLUDE_DIR`, standard Windows/WSL MetaTrader data paths (`/mnt/c/Users/*/AppData/Roaming/MetaQuotes/Terminal/*/MQL4/Include`), and workspace `shared/Include`
- AND upon detecting a valid target directory, the script MUST establish a symbolic link from `include/MqlDeveloper/` to the resolved target directory
- AND the script MUST emit structured output confirming source path, destination path, and resolution method
- AND the process MUST exit with code 0

#### Scenario: [ERR-SYNC-COLLISION] Aborting when destination collision or invalid non-directory path is specified
- GIVEN a destination path where `<DEST>/MqlDeveloper` already exists as a non-directory regular file, or points to an incompatible non-empty directory without `--force`
- WHEN `install.sh --link-includes <DEST>` or `scripts/sync-includes.sh --dest <DEST>` is executed
- THEN the script MUST detect the destination collision or invalid non-directory target prior to modifying filesystem state
- AND the script MUST abort immediately without overwriting, modifying, or corrupting existing consumer files
- AND the script MUST emit an actionable diagnostic error describing the conflicting path to stderr and exit with non-zero exit code 1

#### Scenario: [EDGE-SYNC-IDEMPOTENT] Idempotent re-synchronization and broken symlink healing
- GIVEN a destination directory where `MqlDeveloper` is already linked or synchronized from a prior execution or contains a broken symlink from a relocated repository
- WHEN `scripts/sync-includes.sh` or `install.sh --link-includes <DEST>` is executed repeatedly
- THEN the synchronization tooling MUST detect the existing symlink or directory
- AND IF the symlink is broken or points to a stale source directory, the script MUST atomically remove and replace the symlink with the active plugin header path
- AND IF the destination is already correctly linked to the plugin source directory, the script MUST report no-op synchronization and exit with code 0 without errors

#### Scenario: [ERR-SYNC-PERMISSION] Permission denied when writing to destination directory
- GIVEN a destination path where filesystem write permissions are denied or restricted (e.g. read-only filesystem or privileged root directory without elevation)
- WHEN `install.sh --link-includes <DEST>` or `scripts/sync-includes.sh --dest <DEST>` attempts directory creation or symlink establishment
- THEN the script MUST intercept the filesystem IO failure prior to partial state corruption
- AND the script MUST emit an explicit diagnostic message specifying permission denial and the target path to stderr
- AND the script MUST exit with non-zero exit code 1

### Requirement: Native OOP Telegram Transport Client
The plugin MUST provide a production-ready 'include/MqlDeveloper/CTelegramClient.mqh' implementing pure native MQL4 HTTP communication and RFC 8259 DOM response parsing via 'JAson.mqh'.

#### Scenario: [TG-SEND-SUCCESS] Successful message dispatch and DOM parsing of 'ok: true' and 'message_id'
- GIVEN an initialized `CTelegramClient` instance configured with a valid Bot Token, chat identifier, and timeout settings
- WHEN `CTelegramClient::SendMessage("Trade Alert: Buy EURUSD executed at 1.08500")` is called and the Telegram HTTP API returns HTTP status 200 with JSON payload `{"ok":true,"result":{"message_id":98765,"date":1700000000,"chat":{"id":-100123456789,"title":"Alerts"}}}`
- THEN `CTelegramClient` MUST construct the target endpoint URL `https://api.telegram.org/bot<TOKEN>/sendMessage`
- AND `CTelegramClient` MUST invoke native `WebRequest` using the `POST` method with header `Content-Type: application/json\r\n`
- AND `CTelegramClient` MUST parse the returned response body using `CJAVal::Deserialize` from `JAson.mqh`
- AND `CTelegramClient` MUST verify that `json["ok"].ToBool()` evaluates to true
- AND `CTelegramClient` MUST extract the generated `message_id` integer via `json["result"]["message_id"].ToInt()`, store the last message ID, and return boolean true

#### Scenario: [TG-NULL-SANITIZE] Sanitization of trailing null-terminator \0 in StringToCharArray payload
- GIVEN a JSON request body string constructed for `SendMessage` (e.g. `{"chat_id":"-100123456789","text":"Signal Buy"}`)
- WHEN converting the MQL string into the binary `char[]` payload array for the native `WebRequest` call
- THEN `CTelegramClient` MUST invoke `StringToCharArray(payload, postData, 0, StringLen(payload))` passing explicit length `StringLen(payload)`
- AND the resulting `postData` array size MUST equal `StringLen(payload)` without an appended `0x00` null byte
- AND the binary payload transmitted over HTTP MUST NOT contain trailing null-terminator characters that cause Telegram API servers to reject requests with HTTP 400 Bad Request

#### Scenario: [ERR-TG-UNINITIALIZED] Validation failure on uninitialized token, chat ID, or empty text
- GIVEN a `CTelegramClient` instance where the Bot Token, Target Chat ID, or message text parameter is empty or unconfigured
- WHEN `CTelegramClient::SendMessage()` is invoked with empty or uninitialized parameters
- THEN `CTelegramClient` MUST perform defensive parameter validation before initiating any network request
- AND `CTelegramClient` MUST log an actionable diagnostic error identifying the missing configuration to the terminal journal
- AND `CTelegramClient` MUST abort execution immediately without calling `WebRequest` and return boolean false

#### Scenario: [ERR-TG-HTTP-FAIL] Handling of WebRequest network or HTTP server failure codes
- GIVEN a runtime environment where `WebRequest` fails due to unwhitelisted URLs (terminal error 4060 `ERR_FUNCTION_NOT_ALLOWED`), connection timeout, or Telegram server HTTP error responses (HTTP 401 Unauthorized, HTTP 404 Not Found, or HTTP 429 Too Many Requests)
- WHEN `CTelegramClient::SendMessage()` is executed
- THEN `CTelegramClient` MUST capture the terminal error code via `GetLastError()` and inspect the HTTP status code
- AND IF the Telegram API returned an error response JSON (e.g. `{"ok":false,"error_code":401,"description":"Unauthorized"}`), `CTelegramClient` MUST parse the `description` string using `JAson.mqh`
- AND `CTelegramClient` MUST log the error diagnostic and HTTP status to the terminal journal
- AND `CTelegramClient` MUST return boolean false without crashing the EA execution thread or leaking memory

#### Scenario: [ERR-TG-JSON-PARSE] Handling of malformed JSON responses with safe recovery
- GIVEN an HTTP response returned by an intermediary proxy, captive portal, or Cloudflare gateway returning non-JSON content (e.g. HTML 502 Bad Gateway error page or truncated byte stream)
- WHEN `CTelegramClient` passes the raw response body string to `CJAVal::Deserialize()`
- THEN `CJAVal::Deserialize()` MUST return boolean false indicating parsing failure
- AND `CTelegramClient` MUST detect the parsing failure without attempting invalid pointer or object dereferencing
- AND `CTelegramClient` MUST log an actionable error message including a preview snippet of the invalid response body to the terminal log
- AND `CTelegramClient` MUST release all allocated temporary DOM structures, satisfy the Memory Safety Invariant, and return boolean false

#### Scenario: [EDGE-TG-PARSE-MODE] Formatted text parsing modes and escaping boundaries
- GIVEN an alert message string formatted with HTML markup tags (`<b>`, `<i>`, `<code>`) or Markdown formatting
- WHEN `CTelegramClient::SendMessage(text, "HTML")` or `CTelegramClient::SendMessage(text, "MarkdownV2")` is invoked
- THEN `CTelegramClient` MUST add the `"parse_mode"` property with the corresponding format identifier to the outbound JSON payload
- AND `CTelegramClient` MUST ensure that special characters within the message text (such as quotes, backslashes, and newlines) are serialized into valid RFC 8259 escape sequences via `JAson.mqh`
- AND the resulting JSON payload MUST be accepted and rendered correctly by the Telegram Bot API

#### Scenario: [EDGE-TG-RATE-LIMIT] Rate limiting handling and backoff on Telegram HTTP 429
- GIVEN an alert dispatch triggering an HTTP 429 (Too Many Requests) response from the Telegram Bot API containing `{"ok":false,"error_code":429,"description":"Too Many Requests: retry after X","parameters":{"retry_after":5}}`
- WHEN `CTelegramClient::SendMessage()` processes the HTTP 429 response
- THEN `CTelegramClient` MUST parse the `parameters.retry_after` integer using `JAson.mqh`
- AND `CTelegramClient` MUST log the mandatory backoff duration to the terminal journal
- AND `CTelegramClient` MUST record the rate-limit cooldown timestamp to prevent immediate retry storms, returning boolean false safely

### Requirement: Reviewer Subagent Orchestration & Lifecycle Automation
The plugin MUST enforce automated delegation to 'mql-reviewer' when MQL files are modified and provide canonical lifecycle hook templates for consumer workspaces.

#### Scenario: [REV-DELEGATION-RULE] Governance rule directing coordinator to delegate .mq4/.mqh diffs to mql-reviewer
- GIVEN an agentic workflow, pipeline coordinator, or code review session evaluating staged diffs or pull requests containing `.mq4` or `.mqh` file modifications
- WHEN the agent evaluates governance rules in `rules/AGENTS.md` and composed quality standards
- THEN the governance rule MUST mandate that any code modifications affecting `.mq4` or `.mqh` files MUST be delegated to the specialized `mql-reviewer` subagent rather than relying solely on generic `/code-review`
- AND the `mql-reviewer` MUST evaluate the diff against non-negotiable algorithmic trading safety invariants (Two-Step ECN execution, trade context mutex serialization with exponential backoff, reverse order closure loops, freeze/stop level proximity verification, epsilon-safe lot sizing, memory safety, and closed-bar signal indexing)
- AND any trading safety invariant violation MUST be classified as a review-blocking defect preventing phase completion or merge approval

#### Scenario: [REV-HOOK-TEMPLATE] Canonical hooks.json.template triggering headless compilation verification on modified MQL files during Stop lifecycle event
- GIVEN a consumer workspace integrating the `mql4-developer` plugin
- WHEN the consumer project inspects or installs the canonical `hooks.json.template`
- THEN `hooks.json.template` MUST define a lifecycle hook registered to the `Stop` event
- AND the hook command MUST invoke `./scripts/verify-mql.sh` targeting modified MQL files
- AND IF any modified file fails headless compilation, the hook MUST block turn completion, emit compiler diagnostic errors to stderr, and return a non-zero exit code
- AND IF all modified MQL files compile cleanly with zero errors and zero strict warnings, the hook MUST exit with code 0 allowing turn completion

#### Scenario: [EDGE-HOOK-DIFF-FILTER] Hook execution filtering strictly to modified MQL files rather than static project paths
- GIVEN a git workspace containing unstaged or staged changes across multiple file types (e.g. documentation markdown, python scripts, and `.mq4`/`.mqh` files) or containing zero MQL changes
- WHEN the Stop lifecycle hook verification command is triggered
- THEN the hook command MUST dynamically query git status (`git diff --name-only HEAD` or `git status --porcelain`) and filter targets matching `*.mq4` and `*.mqh`
- AND IF zero MQL files are modified, the hook command MUST exit immediately with code 0 without invoking the compiler harness
- AND IF multiple MQL files are modified, the hook command MUST iterate through each changed MQL file and execute `./scripts/verify-mql.sh --file <file> --strict` sequentially
- AND IF any single file fails compilation, the loop MUST terminate immediately with non-zero exit code

#### Scenario: [ERR-HOOK-COMPILE-FAIL] Lifecycle hook halting on compiler error and emitting actionable diagnostics
- GIVEN a modified `.mq4` or `.mqh` source file containing syntax errors, unresolved includes, or strict warning violations
- WHEN the Stop lifecycle hook runs headless compilation verification
- THEN `scripts/verify-mql.sh` MUST capture the MetaEditor compilation log and identify the syntax error or warning
- AND the hook MUST output the exact offending file path, line number, and compiler error message directly into the agent session
- AND the hook MUST terminate with POSIX exit code 1, enforcing Antigravity Terminal Ground Truth and prohibiting premature victory ("False Green")

#### Scenario: [ERR-HOOK-HARNESS-MISSING] Hook aborting when compiler verification harness is missing or non-executable
- GIVEN a consumer workspace where `hooks.json.template` is configured but `./scripts/verify-mql.sh` is missing from disk or lacks executable permissions
- WHEN the Stop lifecycle hook triggers verification upon turn completion with modified MQL files
- THEN the hook wrapper script MUST detect the missing or non-executable compiler harness prior to command invocation
- AND the hook MUST emit an actionable diagnostic error indicating the missing harness path and remediation instructions (`chmod +x ./scripts/verify-mql.sh` or run `./install.sh`) to stderr
- AND the hook MUST exit with non-zero exit code 1 to enforce Terminal Ground Truth and prevent unverified turn completion
