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
  --log <path>           Specify compilation log file output path
  --strict               Treat compiler warnings as errors (exit code 1)
  --dry-run              Validate configuration and parameters without compiling
  --test-sanitize        Run path sanitization and special character verification suite
  -h, --help             Show this help message
EOF
}

emit_compiler_not_found_diagnostic() {
    cat <<'EOF' >&2
Error: No viable MetaEditor compiler executable found.
Compiler resolution failed across the resolution hierarchy:
  1. Environment variables: Neither 'MT4_COMPILER_PATH' nor 'MQL_COMPILER_PATH' is set to a valid executable file.
  2. Windows WSL interop: Standard installation paths in /mnt/c/Program Files (x86)/ and cmd.exe where queries were not found.
  3. Linux Wine fallback: Wine is not installed or metaeditor.exe was not found in Wine prefix (~/.wine/drive_c/).

Actionable diagnostic guidance:
  - If MetaTrader is installed in a non-standard location, export MT4_COMPILER_PATH="/path/to/metaeditor.exe"
  - If running in WSL, ensure MetaTrader 4 is installed in Windows or metaeditor.exe is in the Windows PATH
  - If running on a headless Linux host, install Wine and configure MetaEditor under your Wine prefix
EOF
}

is_viable_compiler() {
    local target="$1"
    if [[ ! -f "$target" ]]; then
        return 1
    fi
    if [[ "$target" =~ \.[eE][xX][eE]$ ]] || [[ -x "$target" ]]; then
        return 0
    fi
    return 1
}

sanitize_path() {
    local raw_path="$1"
    local target_mode="${2:-posix}"

    while true; do
        raw_path="${raw_path#"${raw_path%%[![:space:]]*}"}"
        raw_path="${raw_path%"${raw_path##*[![:space:]]}"}"
        if [[ "$raw_path" =~ ^\"(.*)\"$ ]]; then
            raw_path="${BASH_REMATCH[1]}"
        elif [[ "$raw_path" =~ ^\'(.*)\'$ ]]; then
            raw_path="${BASH_REMATCH[1]}"
        else
            break
        fi
    done

    raw_path="${raw_path#"${raw_path%%[![:space:]]*}"}"
    raw_path="${raw_path%"${raw_path##*[![:space:]]}"}"

    if [[ -z "$raw_path" ]]; then
        echo ""
        return 0
    fi

    if [[ "$raw_path" =~ ^~(/.*)?$ ]]; then
        raw_path="${HOME}${BASH_REMATCH[1]}"
    fi

    if [[ "$target_mode" == "windows" || "$target_mode" == "win" ]]; then
        if [[ "$raw_path" =~ ^([A-Za-z]):[\\/](.*)$ ]]; then
            local drive_letter="${BASH_REMATCH[1]^^}"
            local rest_path="${BASH_REMATCH[2]//\//\\}"
            echo "${drive_letter}:\\${rest_path}"
            return 0
        fi

        local wine_prefix="${WINEPREFIX:-$HOME/.wine}"
        if [[ "$wine_prefix" =~ ^~(/.*)?$ ]]; then
            wine_prefix="${HOME}${BASH_REMATCH[1]}"
        fi
        if [[ "$raw_path" == "$wine_prefix/drive_c/"* ]]; then
            local rel="${raw_path#"$wine_prefix/drive_c/"}"
            echo "C:\\${rel//\//\\}"
            return 0
        fi

        if [[ "$raw_path" =~ ^/mnt/([a-zA-Z])/(.*)$ ]]; then
            local drive_letter="${BASH_REMATCH[1]^^}"
            local rest_path="${BASH_REMATCH[2]//\//\\}"
            echo "${drive_letter}:\\${rest_path}"
            return 0
        fi

        local c_mount="${MQL_WSL_DRIVE_C:-/mnt/c}"
        local d_mount="${MQL_WSL_DRIVE_D:-/mnt/d}"
        if [[ "$raw_path" == "$c_mount/"* ]]; then
            local rel="${raw_path#"$c_mount/"}"
            echo "C:\\${rel//\//\\}"
            return 0
        elif [[ "$raw_path" == "$d_mount/"* ]]; then
            local rel="${raw_path#"$d_mount/"}"
            echo "D:\\${rel//\//\\}"
            return 0
        fi

        if command -v wslpath >/dev/null 2>&1; then
            local wp
            wp=$(wslpath -w "$raw_path" 2>/dev/null || true)
            if [[ -n "$wp" ]]; then
                echo "$wp"
                return 0
            fi
        fi

        if [[ "$raw_path" != /* ]]; then
            echo "${raw_path//\//\\}"
        else
            echo "$raw_path"
        fi
        return 0
    else
        if [[ "$raw_path" =~ ^([A-Za-z]):[\\/](.*)$ ]]; then
            local drive_letter="${BASH_REMATCH[1]}"
            local rest_path="${BASH_REMATCH[2]}"
            local drive_lower="${drive_letter,,}"
            local converted_rest="${rest_path//\\//}"

            if [[ -n "${MQL_WSL_DRIVE_C:-}" && "$drive_lower" == "c" ]]; then
                echo "$MQL_WSL_DRIVE_C/$converted_rest"
                return 0
            fi
            if [[ -n "${MQL_WSL_DRIVE_D:-}" && "$drive_lower" == "d" ]]; then
                echo "$MQL_WSL_DRIVE_D/$converted_rest"
                return 0
            fi

            local wine_prefix="${WINEPREFIX:-$HOME/.wine}"
            if [[ "$wine_prefix" =~ ^~(/.*)?$ ]]; then
                wine_prefix="${HOME}${BASH_REMATCH[1]}"
            fi
            local wine_candidate="$wine_prefix/drive_c/$converted_rest"
            if [[ "$drive_lower" == "c" && -e "$wine_candidate" ]]; then
                echo "$wine_candidate"
                return 0
            fi

            if command -v wslpath >/dev/null 2>&1; then
                local wpath
                wpath=$(wslpath -u "$raw_path" 2>/dev/null || true)
                if [[ -n "$wpath" ]]; then
                    echo "$wpath"
                    return 0
                fi
            elif command -v cygpath >/dev/null 2>&1; then
                local cpath
                cpath=$(cygpath -u "$raw_path" 2>/dev/null || true)
                if [[ -n "$cpath" ]]; then
                    echo "$cpath"
                    return 0
                fi
            fi

            local c_mount="${MQL_WSL_DRIVE_C:-/mnt/c}"
            local d_mount="${MQL_WSL_DRIVE_D:-/mnt/d}"
            local candidate=""

            if [[ "$drive_lower" == "c" ]]; then
                candidate="$c_mount/$converted_rest"
                echo "$candidate"
                return 0
            elif [[ "$drive_lower" == "d" ]]; then
                candidate="$d_mount/$converted_rest"
                echo "$candidate"
                return 0
            else
                candidate="/mnt/$drive_lower/$converted_rest"
                echo "$candidate"
                return 0
            fi
        fi

        if [[ "$raw_path" == *\\* && ! -e "$raw_path" ]]; then
            raw_path="${raw_path//\\//}"
        fi

        echo "$raw_path"
        return 0
    fi
}

normalize_path() {
    local raw_path="$1"
    local sanitized
    sanitized=$(sanitize_path "$raw_path" "posix")

    if [[ -z "$sanitized" ]]; then
        return 1
    fi

    if [[ -f "$sanitized" ]]; then
        echo "$sanitized"
        return 0
    fi

    return 1
}

find_cmd_exe() {
    if command -v cmd.exe >/dev/null 2>&1; then
        echo "cmd.exe"
        return 0
    fi
    local c_mount="${MQL_WSL_DRIVE_C:-/mnt/c}"
    if [[ -x "$c_mount/Windows/system32/cmd.exe" ]]; then
        echo "$c_mount/Windows/system32/cmd.exe"
        return 0
    fi
    return 1
}

is_wsl_interop_available() {
    if [[ "${MQL_DISABLE_WSL:-0}" == "1" ]]; then
        return 1
    fi
    if find_cmd_exe >/dev/null 2>&1; then
        return 0
    fi
    local c_mount="${MQL_WSL_DRIVE_C:-/mnt/c}"
    if [[ -d "$c_mount" ]]; then
        return 0
    fi
    return 1
}

resolve_compiler() {
    if [[ -n "${MT4_COMPILER_PATH:-}" ]]; then
        local normalized_mt4
        if normalized_mt4=$(normalize_path "$MT4_COMPILER_PATH"); then
            if is_viable_compiler "$normalized_mt4"; then
                echo "$normalized_mt4"
                return 0
            fi
        elif [[ "$MT4_COMPILER_PATH" =~ ^wine: ]]; then
            echo "$MT4_COMPILER_PATH"
            return 0
        fi
    fi

    if [[ -n "${MQL_COMPILER_PATH:-}" ]]; then
        local normalized_mql
        if normalized_mql=$(normalize_path "$MQL_COMPILER_PATH"); then
            if is_viable_compiler "$normalized_mql"; then
                echo "$normalized_mql"
                return 0
            fi
        elif [[ "$MQL_COMPILER_PATH" =~ ^wine: ]]; then
            echo "$MQL_COMPILER_PATH"
            return 0
        fi
    fi

    if is_wsl_interop_available; then
        local cmd_bin
        if cmd_bin=$(find_cmd_exe); then
            local timeout_sec="${MQL_QUERY_TIMEOUT:-5}"
            local cmd_path=""
            if command -v timeout >/dev/null 2>&1; then
                cmd_path=$(timeout "${timeout_sec}s" "$cmd_bin" /c "where metaeditor.exe" 2>/dev/null | tr -d '\r' | head -n 1 || true)
                if [[ -z "$cmd_path" ]]; then
                    cmd_path=$(timeout "${timeout_sec}s" "$cmd_bin" /c "where metaeditor64.exe" 2>/dev/null | tr -d '\r' | head -n 1 || true)
                fi
            else
                cmd_path=$("$cmd_bin" /c "where metaeditor.exe" 2>/dev/null | tr -d '\r' | head -n 1 || true)
                if [[ -z "$cmd_path" ]]; then
                    cmd_path=$("$cmd_bin" /c "where metaeditor64.exe" 2>/dev/null | tr -d '\r' | head -n 1 || true)
                fi
            fi

            if [[ -n "$cmd_path" ]]; then
                local normalized
                if normalized=$(normalize_path "$cmd_path"); then
                    if is_viable_compiler "$normalized"; then
                        echo "$normalized"
                        return 0
                    fi
                fi
            fi
        fi

        local c_mount="${MQL_WSL_DRIVE_C:-/mnt/c}"
        local d_mount="${MQL_WSL_DRIVE_D:-/mnt/d}"
        shopt -s nullglob
        local wsl_paths=(
            "$c_mount/Program Files (x86)/MetaTrader 4/metaeditor.exe"
            "$c_mount/Program Files/MetaTrader 4/metaeditor.exe"
            "$c_mount/Program Files (x86)/MetaTrader 5/metaeditor.exe"
            "$c_mount/Program Files (x86)/MetaTrader 5/metaeditor64.exe"
            "$c_mount/Program Files/MetaTrader 5/metaeditor.exe"
            "$c_mount/Program Files/MetaTrader 5/metaeditor64.exe"
            "$c_mount/Program Files (x86)/"*MetaTrader*"/metaeditor.exe"
            "$c_mount/Program Files (x86)/"*MetaTrader*"/metaeditor64.exe"
            "$c_mount/Program Files/"*MetaTrader*"/metaeditor.exe"
            "$c_mount/Program Files/"*MetaTrader*"/metaeditor64.exe"
            "$d_mount/Program Files (x86)/MetaTrader 4/metaeditor.exe"
            "$d_mount/Program Files/MetaTrader 4/metaeditor.exe"
            "$d_mount/Program Files (x86)/"*MetaTrader*"/metaeditor.exe"
            "$d_mount/Program Files (x86)/"*MetaTrader*"/metaeditor64.exe"
            "$d_mount/Program Files/"*MetaTrader*"/metaeditor.exe"
            "$d_mount/Program Files/"*MetaTrader*"/metaeditor64.exe"
        )
        shopt -u nullglob
        for p in "${wsl_paths[@]}"; do
            if is_viable_compiler "$p"; then
                echo "$p"
                return 0
            fi
        done
    fi

    local wine_bin=""
    if command -v wine >/dev/null 2>&1; then
        wine_bin="wine"
    elif command -v wine64 >/dev/null 2>&1; then
        wine_bin="wine64"
    fi

    if [[ -n "$wine_bin" ]]; then
        local raw_wine_prefix="${WINEPREFIX:-$HOME/.wine}"
        local wine_prefix="$raw_wine_prefix"
        if [[ "$wine_prefix" =~ ^~(/.*)?$ ]]; then
            wine_prefix="${HOME}${BASH_REMATCH[1]}"
        fi

        shopt -s nullglob
        local wine_paths=(
            "$wine_prefix/drive_c/Program Files (x86)/MetaTrader 4/metaeditor.exe"
            "$wine_prefix/drive_c/Program Files/MetaTrader 4/metaeditor.exe"
            "$wine_prefix/drive_c/Program Files (x86)/MetaTrader 5/metaeditor.exe"
            "$wine_prefix/drive_c/Program Files (x86)/MetaTrader 5/metaeditor64.exe"
            "$wine_prefix/drive_c/Program Files/MetaTrader 5/metaeditor.exe"
            "$wine_prefix/drive_c/Program Files/MetaTrader 5/metaeditor64.exe"
            "$wine_prefix/drive_c/Program Files (x86)/"*MetaTrader*"/metaeditor.exe"
            "$wine_prefix/drive_c/Program Files (x86)/"*MetaTrader*"/metaeditor64.exe"
            "$wine_prefix/drive_c/Program Files/"*MetaTrader*"/metaeditor.exe"
            "$wine_prefix/drive_c/Program Files/"*MetaTrader*"/metaeditor64.exe"
        )
        shopt -u nullglob
        for wp in "${wine_paths[@]}"; do
            if [[ -f "$wp" ]]; then
                echo "wine:$wp"
                return 0
            fi
        done

        local timeout_sec="${MQL_QUERY_TIMEOUT:-5}"
        local wine_detected_target=""
        if command -v timeout >/dev/null 2>&1; then
            if timeout "${timeout_sec}s" "$wine_bin" cmd /c "where metaeditor.exe" >/dev/null 2>&1; then
                wine_detected_target="metaeditor.exe"
            elif timeout "${timeout_sec}s" "$wine_bin" cmd /c "where metaeditor64.exe" >/dev/null 2>&1; then
                wine_detected_target="metaeditor64.exe"
            fi
        else
            if "$wine_bin" cmd /c "where metaeditor.exe" >/dev/null 2>&1; then
                wine_detected_target="metaeditor.exe"
            elif "$wine_bin" cmd /c "where metaeditor64.exe" >/dev/null 2>&1; then
                wine_detected_target="metaeditor64.exe"
            fi
        fi

        if [[ -n "$wine_detected_target" ]]; then
            echo "wine:$wine_detected_target"
            return 0
        fi
    fi

    return 1
}

is_windows_pe() {
    local target="$1"
    if [[ -f "$target" ]]; then
        local magic
        magic=$(head -c 2 "$target" 2>/dev/null || true)
        if [[ "$magic" == "MZ" ]]; then
            return 0
        fi
    fi
    return 1
}

to_compiler_path() {
    local raw_path="$1"
    local compiler="$2"

    if [[ "$compiler" =~ ^wine: ]]; then
        if command -v winepath >/dev/null 2>&1; then
            local wp
            wp=$(winepath -w "$raw_path" 2>/dev/null || true)
            if [[ -n "$wp" ]]; then
                echo "$wp"
                return 0
            fi
        fi
        sanitize_path "$raw_path" "windows"
        return 0
    elif is_windows_pe "$compiler"; then
        if command -v wslpath >/dev/null 2>&1; then
            local wp
            wp=$(wslpath -w "$raw_path" 2>/dev/null || true)
            if [[ -n "$wp" ]]; then
                echo "$wp"
                return 0
            fi
        fi
        sanitize_path "$raw_path" "windows"
        return 0
    fi

    echo "$raw_path"
    return 0
}

read_log_file() {
    local target_log="$1"
    if [[ ! -f "$target_log" ]]; then
        return 1
    fi
    local null_count=0
    null_count=$(tr -d -c '\0' < "$target_log" 2>/dev/null | wc -c || echo 0)
    local content=""
    if [[ $null_count -gt 0 ]]; then
        content=$(iconv -f UTF-16LE -t UTF-8 "$target_log" 2>/dev/null || tr -d '\0' < "$target_log")
    else
        content=$(cat "$target_log")
    fi
    printf "%s\n" "$content" | tr -d '\r' | sed '1s/^\xef\xbb\xbf//'
}

compile_file() {
    local compiler="$1"
    local target_file="$2"
    local strict_mode="${3:-0}"
    local custom_log="${4:-}"

    if [[ ! -f "$target_file" ]]; then
        echo "Error: Target source file does not exist: $target_file" >&2
        return 1
    fi

    local abs_target
    abs_target=$(readlink -f "$target_file" 2>/dev/null || realpath "$target_file" 2>/dev/null || echo "$target_file")

    local log_file="$custom_log"
    if [[ -z "$log_file" ]]; then
        local target_dir
        target_dir=$(dirname "$abs_target")
        if [[ -w "$target_dir" ]]; then
            log_file="${abs_target%.*}.log"
        else
            log_file=$(mktemp --suffix=.log 2>/dev/null || mktemp "${TMPDIR:-/tmp}/mql_compile_XXXXXX.log")
        fi
        rm -f "$log_file" "${log_file}.log" 2>/dev/null || true
    else
        if [[ "$log_file" != /* ]]; then
            log_file="$PWD/$log_file"
        fi
        local log_dir
        log_dir=$(dirname "$log_file")
        mkdir -p "$log_dir" 2>/dev/null || true
    fi

    local compile_target="$abs_target"
    local wrapper_mq4=""
    local wrapper_ex4=""
    if [[ "$abs_target" =~ \.[mM][qQ][hH]$ ]]; then
        local target_base
        target_base=$(basename "$abs_target")
        if [[ "$target_base" =~ [\"\\$'\r\n'] ]]; then
            echo "Error: Target header filename contains illegal preprocessor characters: $target_base" >&2
            return 1
        fi

        local target_parent_dir
        target_parent_dir=$(dirname "$abs_target")

        if [[ ! -w "$target_parent_dir" ]]; then
            echo "Error: Directory not writable for temporary compilation wrapper: $target_parent_dir" >&2
            return 1
        fi

        wrapper_mq4=$(mktemp "${target_parent_dir}/__verify_wrapper_XXXXXX.mq4")
        wrapper_ex4="${wrapper_mq4%.*}.ex4"
        printf '#property strict\n#include "%s"\nint OnInit() { return(INIT_SUCCEEDED); }\n' "$target_base" > "$wrapper_mq4"
        compile_target="$wrapper_mq4"
    fi

    local compile_path
    local log_path
    compile_path=$(to_compiler_path "$compile_target" "$compiler")
    log_path=$(to_compiler_path "$log_file" "$compiler")

    local comp_exit=0
    if [[ "$compiler" =~ ^wine: ]]; then
        local wine_target="${compiler#wine:}"
        WINEDEBUG=-all wine "$wine_target" "/compile:$compile_path" "/log:$log_path" >/dev/null 2>&1 || comp_exit=$?
    else
        "$compiler" "/compile:$compile_path" "/log:$log_path" >/dev/null 2>&1 || comp_exit=$?
    fi

    if [[ -n "$wrapper_mq4" ]]; then
        rm -f "$wrapper_mq4" "$wrapper_ex4" 2>/dev/null || true
    fi

    local actual_log="$log_file"
    local wait_count=0
    while [[ ! -f "$actual_log" && ! -f "${log_file}.log" && $wait_count -lt 20 ]]; do
        sleep 0.05
        wait_count=$((wait_count + 1))
    done

    if [[ ! -f "$actual_log" && -f "${log_file}.log" ]]; then
        actual_log="${log_file}.log"
    fi

    if [[ ! -f "$actual_log" ]]; then
        echo "Error: Compiler execution failed with exit code $comp_exit and no log was produced: $log_file" >&2
        return 1
    fi

    local log_content
    log_content=$(read_log_file "$actual_log")
    if [[ -z "$log_content" ]]; then
        echo "Error: Compilation log is empty: $actual_log" >&2
        return 1
    fi

    local error_lines=()
    local warning_lines=()
    local summary_errors=-1
    local summary_warnings=-1

    while IFS= read -r line || [[ -n "$line" ]]; do
        local trimmed
        trimmed=$(echo "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')
        [[ -z "$trimmed" ]] && continue

        if [[ "$trimmed" =~ ([0-9]+)[[:space:]]+error(s)?(\([sS]\))?,[[:space:]]*([0-9]+)[[:space:]]+warning ]]; then
            summary_errors="${BASH_REMATCH[1]}"
            summary_warnings="${BASH_REMATCH[4]}"
        elif [[ "$trimmed" =~ (:[[:space:]]*(fatal[[:space:]]+)?error|^[[:space:]]*(fatal[[:space:]]+)?error([[:space:]]+[0-9]+)?(:|[[:space:]])|^[[:space:]]*[cC]annot[[:space:]]+open) ]]; then
            error_lines+=("$trimmed")
        elif [[ "$trimmed" =~ (:[[:space:]]*warning|^[[:space:]]*warning([[:space:]]+[0-9]+)?(:|[[:space:]])) ]]; then
            warning_lines+=("$trimmed")
        fi
    done <<< "$log_content"

    local total_errors=0
    if [[ $summary_errors -ge 0 ]]; then
        total_errors=$summary_errors
    fi
    if [[ ${#error_lines[@]} -gt $total_errors ]]; then
        total_errors=${#error_lines[@]}
    fi

    local total_warnings=0
    if [[ $summary_warnings -ge 0 ]]; then
        total_warnings=$summary_warnings
    fi
    if [[ ${#warning_lines[@]} -gt $total_warnings ]]; then
        total_warnings=${#warning_lines[@]}
    fi

    if [[ $summary_errors -lt 0 ]]; then
        if [[ ${#error_lines[@]} -gt 0 ]]; then
            for err in "${error_lines[@]}"; do
                echo "$err" >&2
            done
            return 1
        elif [[ $comp_exit -ne 0 ]]; then
            echo "Error: Compiler process terminated with exit code $comp_exit and incomplete log." >&2
            echo "$log_content" >&2
            return 1
        else
            echo "Error: Incomplete compilation log: missing compilation summary line." >&2
            echo "$log_content" >&2
            return 1
        fi
    fi

    if [[ $comp_exit -ne 0 ]]; then
        if [[ $comp_exit -eq 1 && $total_errors -eq 0 && $summary_errors -ge 0 ]]; then
            :
        else
            echo "Error: Compiler process terminated with non-zero exit code $comp_exit." >&2
            for err in "${error_lines[@]}"; do
                echo "$err" >&2
            done
            return 1
        fi
    fi

    if [[ $total_errors -gt 0 ]]; then
        for err in "${error_lines[@]}"; do
            echo "$err" >&2
        done
        if [[ ${#error_lines[@]} -eq 0 ]]; then
            echo "Error: Compilation failed with $total_errors error(s)." >&2
            echo "$log_content" >&2
        fi
        return 1
    fi

    if [[ $strict_mode -eq 1 && $total_warnings -gt 0 ]]; then
        for warn in "${warning_lines[@]}"; do
            echo "$warn" >&2
        done
        if [[ ${#warning_lines[@]} -eq 0 ]]; then
            echo "Error: Strict mode breach: compilation produced $total_warnings warning(s)." >&2
        fi
        return 1
    fi

    if [[ $total_warnings -gt 0 ]]; then
        for warn in "${warning_lines[@]}"; do
            echo "Warning: $warn"
        done
    fi

    echo "Compilation successful: 0 errors, $total_warnings warnings"
    return 0
}

run_test_sanitize() {
    local test_count=0
    local pass_count=0
    local temp_suite_dir=""
    temp_suite_dir=$(mktemp -d "${TMPDIR:-/tmp}/mql_test_sanitize_XXXXXX")
    trap 'rm -rf "${temp_suite_dir:-}" 2>/dev/null || true' EXIT

    test_count=$((test_count + 1))
    local p1="experts/My EA (v1.0).mq4"
    local r1
    r1=$(sanitize_path "$p1")
    if [[ "$r1" == "$p1" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 1: expected '$p1', got '$r1'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p2="\"experts/My EA (v1.0).mq4\""
    local r2
    r2=$(sanitize_path "$p2")
    if [[ "$r2" == "$p1" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 2: expected '$p1', got '$r2'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p3="'experts/My EA (v1.0).mq4'"
    local r3
    r3=$(sanitize_path "$p3")
    if [[ "$r3" == "$p1" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 3: expected '$p1', got '$r3'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p4="   experts/My EA (v1.0).mq4   "
    local r4
    r4=$(sanitize_path "$p4")
    if [[ "$r4" == "$p1" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 4: expected '$p1', got '$r4'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local mock_c="$temp_suite_dir/drive_c"
    mkdir -p "$mock_c"
    local p5="C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4"
    local r5
    r5=$(MQL_WSL_DRIVE_C="$mock_c" sanitize_path "$p5" "posix")
    local expected5="$mock_c/Program Files (x86)/MT4/experts/My EA (v1.0).mq4"
    if [[ "$r5" == "$expected5" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 5: expected '$expected5', got '$r5'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p6="C:/Program Files (x86)/MT4/experts/My EA (v1.0).mq4"
    local r6
    r6=$(MQL_WSL_DRIVE_C="$mock_c" sanitize_path "$p6" "posix")
    if [[ "$r6" == "$expected5" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 6: expected '$expected5', got '$r6'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local mock_d="$temp_suite_dir/drive_d"
    mkdir -p "$mock_d"
    local p7="D:\\Projects\\Trend EA (v2).mq4"
    local r7
    r7=$(MQL_WSL_DRIVE_D="$mock_d" sanitize_path "$p7" "posix")
    local expected7="$mock_d/Projects/Trend EA (v2).mq4"
    if [[ "$r7" == "$expected7" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 7: expected '$expected7', got '$r7'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p8="/mnt/c/Program Files (x86)/MT4/experts/My EA (v1.0).mq4"
    local r8
    r8=$(sanitize_path "$p8" "windows")
    local expected8="C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4"
    if [[ "$r8" == "$expected8" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 8: expected '$expected8', got '$r8'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p9="$HOME/.wine/drive_c/Program Files/MT4/experts/My EA (v1.0).mq4"
    local r9
    r9=$(WINEPREFIX="$HOME/.wine" sanitize_path "$p9" "windows")
    local expected9="C:\\Program Files\\MT4\\experts\\My EA (v1.0).mq4"
    if [[ "$r9" == "$expected9" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 9: expected '$expected9', got '$r9'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local mock_compiler="$temp_suite_dir/metaeditor.exe"
    local args_capture="$temp_suite_dir/compiler_args.log"
    cat <<MOCK_EOF > "$mock_compiler"
#!/usr/bin/env bash
echo "ARGC: \$#" >> "$args_capture"
for a in "\$@"; do
    echo "ARG: \$a" >> "$args_capture"
    if [[ "\$a" =~ ^/log:(.*)$ ]]; then
        printf "Result: 0 errors, 0 warnings\\n" > "\${BASH_REMATCH[1]}"
    fi
done
exit 0
MOCK_EOF
    chmod +x "$mock_compiler"

    local nested_src_dir="$temp_suite_dir/My Projects (v1.0)/Experts"
    mkdir -p "$nested_src_dir"
    local test_source="$nested_src_dir/My EA (Production).mq4"
    echo "#property strict" > "$test_source"

    local compile_output=""
    local compile_code=0
    compile_output=$(MT4_COMPILER_PATH="$mock_compiler" bash "${BASH_SOURCE[0]}" --file "$test_source" 2>&1) || compile_code=$?
    if [[ $compile_code -ne 0 ]]; then
        echo "FAIL [EDGE-HARN-02] Test 10: exit code $compile_code. Output: $compile_output" >&2
        return 1
    fi

    if [[ ! -f "$args_capture" ]]; then
        echo "FAIL [EDGE-HARN-02] Test 10: Compiler arguments capture log was not created." >&2
        return 1
    fi

    local captured_content
    captured_content=$(cat "$args_capture")
    if ! echo "$captured_content" | grep -Fq "ARG: /compile:$test_source"; then
        echo "FAIL [EDGE-HARN-02] Test 10: word-splitting detected. Content: $captured_content" >&2
        return 1
    fi
    pass_count=$((pass_count + 1))

    test_count=$((test_count + 1))
    local mock_wsl_c="$temp_suite_dir/wsl_c"
    local win_source_dir="$mock_wsl_c/Program Files (x86)/MT4/experts"
    mkdir -p "$win_source_dir"
    local win_source_file="$win_source_dir/My EA (v1.0).mq4"
    echo "#property strict" > "$win_source_file"
    rm -f "$args_capture"

    local win_compile_code=0
    local win_compile_output=""
    win_compile_output=$(MQL_WSL_DRIVE_C="$mock_wsl_c" MT4_COMPILER_PATH="$mock_compiler" bash "${BASH_SOURCE[0]}" --file "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" 2>&1) || win_compile_code=$?
    if [[ $win_compile_code -ne 0 ]]; then
        echo "FAIL [EDGE-HARN-02] Test 11: exit code $win_compile_code. Output: $win_compile_output" >&2
        return 1
    fi
    pass_count=$((pass_count + 1))

    test_count=$((test_count + 1))
    local mock_pe="$temp_suite_dir/mock_windows.exe"
    printf "MZ" > "$mock_pe"
    chmod +x "$mock_pe"
    local pe_result
    pe_result=$(to_compiler_path "/mnt/c/Program Files (x86)/MT4/experts/My EA (v1.0).mq4" "$mock_pe")
    if [[ "$pe_result" == "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 12: expected Windows path, got '$pe_result'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p13="C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4"
    local r13
    r13=$(sanitize_path "$p13" "windows")
    if [[ "$r13" == "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 13: expected Windows path with backslash after colon, got '$r13'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p14="C:/Program Files (x86)/MT4/experts/My EA (v1.0).mq4"
    local r14
    r14=$(sanitize_path "$p14" "windows")
    if [[ "$r14" == "C:\\Program Files (x86)\\MT4\\experts\\My EA (v1.0).mq4" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 14: expected Windows path with converted forward slashes, got '$r14'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p15="  '  \"experts/My EA (v1.0).mq4\"  '  "
    local r15
    r15=$(sanitize_path "$p15")
    if [[ "$r15" == "experts/My EA (v1.0).mq4" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 15: expected stripped quotes and whitespace, got '$r15'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local rel_win_dir="$temp_suite_dir/RelExperts"
    mkdir -p "$rel_win_dir"
    touch "$rel_win_dir/My EA (v1.0).mq4"
    local r16
    r16=$(cd "$temp_suite_dir" && sanitize_path "RelExperts\\My EA (v1.0).mq4" "posix")
    if [[ "$r16" == "RelExperts/My EA (v1.0).mq4" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 16: expected normalized backslashes, got '$r16'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local p17="experts/My EA [v1.0] (Gold) \$100 & More.mq4"
    local r17
    r17=$(sanitize_path "$p17")
    if [[ "$r17" == "$p17" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 17: expected preserved special characters, got '$r17'" >&2
        return 1
    fi

    test_count=$((test_count + 1))
    local custom_log_dest="$temp_suite_dir/Custom Logs (v1.0)/My Build [Run 1].log"
    rm -f "$args_capture" "$custom_log_dest"
    local custom_log_exit=0
    MT4_COMPILER_PATH="$mock_compiler" bash "${BASH_SOURCE[0]}" --file "$test_source" --log "$custom_log_dest" >/dev/null 2>&1 || custom_log_exit=$?
    if [[ $custom_log_exit -eq 0 && -f "$custom_log_dest" ]]; then
        pass_count=$((pass_count + 1))
    else
        echo "FAIL [EDGE-HARN-02] Test 18: custom log execution failed with exit code $custom_log_exit or log missing." >&2
        return 1
    fi

    echo "[EDGE-HARN-02] Path sanitization verification suite passed: $pass_count/$test_count assertions verified."
    return 0
}

main() {
    local target_file=""
    local custom_log_file=""
    local strict_mode=0
    local check_compiler=0
    local dry_run=0

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --test-sanitize)
                run_test_sanitize
                exit $?
                ;;
            --check-compiler)
                check_compiler=1
                shift
                ;;
            --file)
                if [[ $# -lt 2 ]]; then
                    echo "Error: --file requires an argument." >&2
                    exit 2
                fi
                target_file=$(sanitize_path "$2" "posix")
                shift 2
                ;;
            --log)
                if [[ $# -lt 2 ]]; then
                    echo "Error: --log requires an argument." >&2
                    exit 2
                fi
                custom_log_file=$(sanitize_path "$2" "posix")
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
            emit_compiler_not_found_diagnostic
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
        emit_compiler_not_found_diagnostic
        exit 2
    fi

    if ! compile_file "$compiler_bin" "$target_file" "$strict_mode" "$custom_log_file"; then
        exit 1
    fi
    exit 0
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main "$@"
fi
