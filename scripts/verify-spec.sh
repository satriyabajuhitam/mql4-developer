#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Search candidate locations dynamically without hardcoding machine-specific absolute paths
CANDIDATES=(
    "${AGY_MATT_PATH:-}/scripts/verify-spec.sh"
    "${SCRIPT_DIR}/../../agy-matt/scripts/verify-spec.sh"
    "${SCRIPT_DIR}/../.agent/plugins/agy-matt/scripts/verify-spec.sh"
    "${SCRIPT_DIR}/../../.agent/plugins/agy-matt/scripts/verify-spec.sh"
)

SPEC_RUNNER=""
for cand in "${CANDIDATES[@]}"; do
    if [[ -n "$cand" && -x "$cand" ]]; then
        SPEC_RUNNER="$cand"
        break
    fi
done

if [[ -z "$SPEC_RUNNER" ]]; then
    for py_cand in "${SCRIPT_DIR}/../../agy-matt/scripts/internal/verify_spec.py" "${SCRIPT_DIR}/../.agent/plugins/agy-matt/scripts/internal/verify_spec.py"; do
        if [[ -f "$py_cand" ]]; then
            exec python3 "$py_cand" "$@"
        fi
    done
    echo "Error: verify-spec.sh engine not found in adjacent workspace or plugin paths." >&2
    exit 1
fi

exec "$SPEC_RUNNER" "$@"
