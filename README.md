# MQL Developer Plugin for Antigravity

Production-grade development suite for MetaTrader 4 and MetaTrader 5 (MQL4/MQL5) algorithmic trading, headless compiler verification, and adversarial safety review within Google Antigravity.

## Features

- **Headless MetaEditor Compilation Harness (`scripts/verify-mql.sh`)**: Multi-tier cross-platform compiler discovery across Windows WSL interop, environment variables, and Wine with strict warning detection and POSIX exit code assertions.
- **Pure DLL-Free MQL4 Libraries (`include/MqlDeveloper/`)**:
  - `CMql4Trade.mqh`: Robust OOP trade manager with Two-Step ECN execution, mutex-based trade context serialization, reverse closure loops, and epsilon-safe lot normalization.
  - `JAson.mqh`: DLL-free RFC 8259 DOM JSON parser and serializer with byte-safe WebRequest binary formatting.
  - `CChartDashboard.mqh`: Native High-DPI auto-scaling chart dashboard with interactive event routing and zero-leak namespace cleanup.
- **Dedicated Adversarial Reviewer Subagent (`agents/mql-reviewer.md`)**: Independent reviewer enforcing non-negotiable trading invariants, memory leak prevention, and intra-bar lookahead detection.
- **Project-Wide Coding Rules (`rules/mql4-rules.md`)**: Strict compiler directives, type safety standards, and algorithmic execution guardrails.
- **Modular Progressive Disclosure References (`skills/mql4-developer/`)**: Lean Tier 3 references for rapid agent retrieval without context bloat.

## Directory Structure

```
├── agents/
│   └── mql-reviewer.md       # Adversarial trading safety subagent
├── rules/
│   └── mql4-rules.md         # MQL4 development rules and invariants
├── scripts/
│   └── verify-mql.sh         # Headless MetaEditor compiler harness
├── skills/
│   └── mql4-developer/       # Core agent skill & Tier 3 references
├── include/
│   └── MqlDeveloper/         # Reusable MQL4 libraries
│       ├── CMql4Trade.mqh
│       ├── JAson.mqh
│       └── CChartDashboard.mqh
├── tests/                    # Automated behavior tests
├── plugin.json               # Plugin manifest
├── .gitignore
├── LICENSE
└── README.md
```

## Installation

To install the plugin into an Antigravity project workspace, clone or copy this repository into your project's `.agents/plugins/mql4-developer/` or `.agent/plugins/mql4-developer/` directory.

## License

MIT License. See [LICENSE](LICENSE) for details.
