# Packaging MQL Developer as Antigravity Plugin with Headless Verification

Package the MQL development capability as a full Antigravity Plugin (`.agent/plugins/mql-developer/`) equipped with a dedicated reviewer subagent, rigorous MQL coding invariants, and a headless MetaEditor compilation harness (`scripts/verify-mql.sh`).

## Context & Rationale

MetaTrader algorithmic trading code requires strict safety invariants (e.g. trade return code validation, memory leak prevention, and slippage controls) and must satisfy the Antigravity Prohibition of Premature Victory ("False Green"). Because MetaEditor is natively a Windows executable, developing MQL on Linux/WSL environments without a headless verification harness leaves code unverified by the terminal. Transitioning from a standalone loose skill to an Antigravity Plugin provides isolated subagents (`mql-reviewer`), project-wide MQL invariants, and deterministic compilation verification via terminal exit 0.

## Consequences

- MQL code is subject to automated terminal compilation verification prior to milestone completion.
- Advanced MT5 features (ONNX runtime, Matrix/Vector operations, asynchronous trading) are explicitly supported and governed by specialized review invariants.
- Running compilation checks on Linux/WSL requires WSL host interop, Wine, or configured build wrappers.
