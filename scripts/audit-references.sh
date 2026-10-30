#!/usr/bin/env bash
set -euo pipefail

# MQL Developer - Reference Suite Invariant Static Audit Scanner
# Enforces [ERR-REF-01]: Zero tolerance for legacy MarketInfo, delete &this;, and unchecked OrderSend.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"

exec "$PYTHON_BIN" "$SCRIPT_DIR/audit_references.py" "$@"
