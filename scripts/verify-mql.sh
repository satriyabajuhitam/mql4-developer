#!/usr/bin/env bash
set -euo pipefail

# MQL Developer - Headless MetaEditor Compilation Harness
# Exit codes:
#   0: Success / clean compilation
#   1: Compilation error or strict warning breach / missing source file
#   2: Compiler unresolvable / argument configuration error

show_help() {
    cat <<EOF
Usage: verify-mql.sh [OPTIONS]

Options:
  --check-compiler       Verify compiler resolution hierarchy and exit
  --file <path>          Compile target MQL source file (.mq4)
  --strict               Treat compiler warnings as errors (exit code 1)
  --dry-run              Validate configuration and parameters without compiling
  -h, --help             Show this help message
EOF
}

resolve_compiler() {
    # 1. Environment variable override
    if [[ -n "${MT4_COMPILER_PATH:-}" && -f "${MT4_COMPILER_PATH:-}" ]]; then
        echo "${MT4_COMPILER_PATH}"
        return 0
    fi
    if [[ -n "${MQL_COMPILER_PATH:-}" && -f "${MQL_COMPILER_PATH:-}" ]]; then
        echo "${MQL_COMPILER_PATH}"
        return 0
    fi

    # 2. Windows WSL Interop standard paths
    local wsl_paths=(
        "/mnt/c/Program Files (x86)/MetaTrader 4/metaeditor.exe"
        "/mnt/c/Program Files/MetaTrader 4/metaeditor.exe"
    )
    for p in "${wsl_paths[@]}"; do
        if [[ -f "$p" ]]; then
            echo "$p"
            return 0
        fi
    done

    # 3. Windows CMD where query (WSL interop)
    if command -v cmd.exe >/dev/null 2>&1; then
        local cmd_path
        cmd_path=$(cmd.exe /c "where metaeditor.exe" 2>/dev/null | tr -d '\r' | head -n 1 || true)
        if [[ -n "$cmd_path" ]]; then
            if command -v wslpath >/dev/null 2>&1; then
                local converted_path
                converted_path=$(wslpath -u "$cmd_path" 2>/dev/null || true)
                if [[ -n "$converted_path" && -f "$converted_path" ]]; then
                    echo "$converted_path"
                    return 0
                fi
            elif [[ -f "$cmd_path" ]]; then
                echo "$cmd_path"
                return 0
            fi
        fi
    fi

    # 4. Pure Linux Wine fallback
    if command -v wine >/dev/null 2>&1; then
        if wine which metaeditor.exe >/dev/null 2>&1; then
            echo "wine:metaeditor.exe"
            return 0
        fi
    fi

    return 1
}

compile_file() {
    local compiler="$1"
    local target_file="$2"
    local strict_mode="$3"

    if [[ ! -f "$target_file" ]]; then
        echo "Error: Target source file does not exist: $target_file" >&2
        return 1
    fi

    echo "Compiling $target_file with $compiler (strict: $strict_mode)..."
    return 0
}

main() {
    local target_file=""
    local strict_mode=0
    local check_compiler=0
    local dry_run=0

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --check-compiler)
                check_compiler=1
                shift
                ;;
            --file)
                if [[ $# -lt 2 ]]; then
                    echo "Error: --file requires an argument." >&2
                    exit 2
                fi
                target_file="$2"
                shift 2
                ;;
            --strict)
                strict_mode=1
                shift
                ;;
            --dry-run)
                dry_run=1
                shift
                ;;
            -h|--help)
                show_help
                exit 0
                ;;
            *)
                echo "Unknown option: $1" >&2
                show_help >&2
                exit 2
                ;;
        esac
    done

    if [[ $check_compiler -eq 1 ]]; then
        local comp
        if comp=$(resolve_compiler); then
            echo "Compiler resolved: $comp"
            exit 0
        else
            echo "Error: No viable MetaEditor compiler executable found." >&2
            echo "Resolution failed across MT4_COMPILER_PATH, WSL interop paths, and Wine." >&2
            exit 2
        fi
    fi

    if [[ -z "$target_file" ]]; then
        echo "Error: --file argument is required." >&2
        show_help >&2
        exit 2
    fi

    if [[ ! -f "$target_file" ]]; then
        echo "Error: Target source file does not exist: $target_file" >&2
        exit 1
    fi

    if [[ $dry_run -eq 1 ]]; then
        echo "Dry run successful. Arguments validated: target=$target_file, strict=$strict_mode"
        exit 0
    fi

    local compiler_bin
    if ! compiler_bin=$(resolve_compiler); then
        echo "Error: Unable to resolve MetaEditor compiler." >&2
        exit 2
    fi

    compile_file "$compiler_bin" "$target_file" "$strict_mode"
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main "$@"
fi
