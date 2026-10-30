# MQL4 Developer Plugin for Antigravity

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)
[![MQL4: Strict Mode](https://img.shields.io/badge/MQL4-%23property%20strict-brightgreen.svg)](https://docs.mql4.com)
[![Platform: MetaTrader 4](https://img.shields.io/badge/Platform-MetaTrader%204%20(Build%20600%2B)-orange.svg)](https://www.metatrader4.com)
[![Antigravity: Plugin](https://img.shields.io/badge/Antigravity-Plugin%20v1.0-purple.svg)](https://github.com/satriyabajuhitam/mql4-developer)

A production-grade development plugin and agent skill suite for **MetaTrader 4 (MQL4 Build 600+ with `#property strict`)** designed for **Google Antigravity** and compatible AI agent ecosystems (Claude Code, Cursor, etc.).

Equipped with headless MetaEditor compiler verification, zero-DLL execution libraries, an adversarial trading safety reviewer subagent, and modular progressive-disclosure references.

---

## 🌟 Key Features

- **Headless MetaEditor Compilation Harness (`scripts/verify-mql.sh`)**: Multi-tier cross-platform compiler discovery across Windows WSL interop, environment variables (`METAEDITOR_EXE`), and Wine. Enforces strict zero-warning compilation, detects log output in real time, and asserts POSIX exit code 0.
- **Pure DLL-Free MQL4 Libraries (`include/MqlDeveloper/`)**:
  - `CMql4Trade.mqh`: Robust OOP trade manager with Two-Step ECN execution (opens with SL/TP 0.0, modifies after fill), mutex-based trade context serialization with exponential backoff (`IsTradeContextBusy()`), reverse order pool loops (`OrdersTotal() - 1` down to 0), and epsilon-safe lot sizing.
  - `JAson.mqh`: DLL-free RFC 8259 DOM JSON parser and serializer with byte-safe WebRequest binary formatting.
  - `CChartDashboard.mqh`: Native High-DPI auto-scaling chart dashboard with interactive event routing and zero-leak namespace cleanup (`OnDeinit`).
- **Dedicated Adversarial Reviewer Subagent (`agents/mql-reviewer.md`)**: Independent auditor evaluating algorithmic trading code against strict trading safety invariants, memory leak prevention, and intra-bar lookahead detection.
- **Project-Wide Coding Rules (`rules/mql4-rules.md`)**: Mandatory strict compiler directives, type-safe API enforcement (`MarketInfo` deprecation), and algorithmic execution guardrails.
- **Modular Progressive Disclosure References (`skills/mql4-developer/`)**: Lean Tier 3 references for rapid agent retrieval without LLM context bloat.

---

## 📂 Directory Structure

```
mql4-developer/
├── agents/
│   └── mql-reviewer.md       # Adversarial trading safety subagent
├── rules/
│   └── mql4-rules.md         # MQL4 development rules and invariants
├── scripts/
│   ├── verify-mql.sh         # Headless MetaEditor compiler harness
│   └── audit_references.py   # Reference integrity & link auditor
├── skills/
│   └── mql4-developer/       # Core agent skill & progressive disclosure references
│       ├── SKILL.md
│       └── references/
│           ├── mql4-core.md
│           ├── trading-operations.md
│           ├── indicators-and-ui.md
│           ├── external-communication.md
│           └── backtesting-simulation.md
├── include/
│   └── MqlDeveloper/         # Reusable DLL-free MQL4 libraries
│       ├── CMql4Trade.mqh
│       ├── JAson.mqh
│       └── CChartDashboard.mqh
├── tests/                    # Automated Python behavior test suite (154 tests)
├── install.sh                # Multi-platform installer with atomic staging
├── plugin.json               # Antigravity plugin manifest
├── LICENSE
└── README.md
```

---

## 🚀 Installation Guide

Choose the installation method that best fits your workflow:

### Method 1: Automated Installer (Recommended)

Clone the repository and run the built-in installer script:

```bash
git clone https://github.com/satriyabajuhitam/mql4-developer.git
cd mql4-developer
```

#### A. Install into a specific project workspace:
```bash
# Physical copy mode (standalone, self-contained in your project):
./install.sh --copy --project /path/to/your/project

# Symlink mode (ideal if you plan to pull updates from git):
./install.sh --symlink --project /path/to/your/project
```

#### B. Install globally (available to all Antigravity workspaces):
```bash
./install.sh --global
```

#### C. Pre-flight dry run & collision testing:
```bash
# Verify parameters without modifying filesystem:
./install.sh --dry-run --project /path/to/your/project

# Run complete collision and permission test suite:
./install.sh --test-collision
```

---

### Method 2: Git Submodule (Recommended for Git-Tracked Projects)

If your project is already a Git repository, add `mql4-developer` as a submodule to easily track upstream releases:

```bash
cd /path/to/your/project

# Add submodule under .agents/plugins/ (or .agent/plugins/)
git submodule add https://github.com/satriyabajuhitam/mql4-developer.git .agent/plugins/mql4-developer
```

---

### Method 3: Direct Git Clone (Quick & Simple)

In your project root, create the plugins directory and clone directly:

```bash
cd /path/to/your/project

# Create plugins folder if it doesn't exist
mkdir -p .agent/plugins

# Clone plugin repository
git clone https://github.com/satriyabajuhitam/mql4-developer.git .agent/plugins/mql4-developer
```

---

### Method 4: Standalone Skill for Claude Code / Cursor

If you only want the AI agent knowledge base (without the Antigravity plugin wrapper):

```bash
# Clone to temporary location
git clone https://github.com/satriyabajuhitam/mql4-developer.git /tmp/mql4-developer

# For Claude Code:
mkdir -p ~/.claude/skills
cp -r /tmp/mql4-developer/skills/mql4-developer ~/.claude/skills/

# Clean up
rm -rf /tmp/mql4-developer
```

---

## 🛠️ Usage & Verification

### 1. Verifying Installation in Antigravity
Open your project in Antigravity. The plugin will be discovered automatically. You can verify it by checking the loaded skills and agents:
- The skill `mql4-developer` will be available in chat.
- The subagent `mql-reviewer` will be available for adversarial code reviews.

### 2. Using the MQL4 Developer Skill
In your prompt or chat session, invoke or ask for MQL4 development assistance:
```
"Buat Expert Advisor MQL4 untuk strategi MA Crossover dengan two-step ECN execution dan risk 1% per trade"
"Bantu buat custom indicator RSI multi-timeframe dengan OnCalculate closed-bar indexing"
"Bagaimana cara mengirim notifikasi WebRequest JSON ke REST API di MQL4 tanpa DLL?"
```

The agent will automatically load the appropriate modular reference:
- Language syntax & OOP $\rightarrow$ `references/mql4-core.md`
- Order management & risk $\rightarrow$ `references/trading-operations.md`
- Custom indicators & panels $\rightarrow$ `references/indicators-and-ui.md`
- REST API & WebRequest $\rightarrow$ `references/external-communication.md`
- Strategy tester & optimization $\rightarrow$ `references/backtesting-simulation.md`

### 3. Using the Adversarial Reviewer Subagent
Before deploying or committing any MQL code, have the `mql-reviewer` subagent audit your code:
```
@mql-reviewer review my EA in Experts/MyExpert.mq4
```
The reviewer checks:
1. Strict mode (`#property strict`)
2. Two-Step ECN Execution & order send ticket verification
3. Mutex trade context serialization (`IsTradeContextBusy()`)
4. Reverse order loop traversal (`OrdersTotal() - 1` down to 0)
5. Pointer safety & memory leak prevention in `OnDeinit`
6. Lookahead bias & closed-bar indexing (`[1]`)

### 4. Headless Compilation Harness (`verify-mql.sh`)
You can compile your `.mq4` source files headlessly from the terminal:

```bash
# Basic compilation:
bash .agent/plugins/mql4-developer/scripts/verify-mql.sh Experts/MyEA.mq4

# Specify include directory and custom output:
bash .agent/plugins/mql4-developer/scripts/verify-mql.sh Experts/MyEA.mq4 -I include/ -o build/MyEA.ex4

# Treat warnings as fatal errors (strict CI mode):
bash .agent/plugins/mql4-developer/scripts/verify-mql.sh Experts/MyEA.mq4 --warnings-as-errors
```

#### Compiler Discovery & Configuration:
`verify-mql.sh` automatically searches for `metaeditor.exe` in:
- `METAEDITOR_EXE` environment variable (if exported).
- Standard Windows paths (`C:\Program Files (x86)\...` or WSL `/mnt/c/...`).
- Linux Wine prefixes (`~/.wine/drive_c/...`).

You can override the compiler path explicitly:
```bash
export METAEDITOR_EXE="/mnt/c/Program Files (x86)/MetaTrader 4/metaeditor.exe"
# or
bash .agent/plugins/mql4-developer/scripts/verify-mql.sh Experts/MyEA.mq4 --compiler "/path/to/metaeditor.exe"
```

### 5. Including the Libraries in MetaTrader 4
To use the included DLL-free libraries in your MT4 terminal:
1. Copy the `include/MqlDeveloper/` folder into your terminal's `MQL4/Include/` directory:
   ```bash
   cp -r .agent/plugins/mql4-developer/include/MqlDeveloper /path/to/MT4/MQL4/Include/
   ```
2. In your EA or script:
   ```mql4
   #property strict
   #include <MqlDeveloper/CMql4Trade.mqh>
   #include <MqlDeveloper/JAson.mqh>
   #include <MqlDeveloper/CChartDashboard.mqh>

   CMql4Trade trade;

   int OnInit() {
       trade.Init(123456, 10, "MyEA");
       return INIT_SUCCEEDED;
   }
   ```

---

## 🧪 Running Automated Tests

The plugin includes an exhaustive behavior and integration test suite written in Python:

```bash
# Run all 154 unit & integration tests
python3 -m unittest discover -s tests

# Run reference link and consistency auditor
python3 scripts/audit_references.py --check-links
```

---

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.
