#!/usr/bin/env bash
# =============================================================================
# scripts/sync-includes.sh
# Standalone include synchronization tooling for MqlDeveloper
# Auto-detects MT4 data paths, environment variables, Windows/WSL paths,
# or workspace shared/Include with idempotent healing and collision safety.
# =============================================================================
set -euo pipefail

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

CLI_DEST=""
FORCE="false"
DRY_RUN="false"
RESOLVED_DEST=""
RESOLUTION_METHOD=""

usage() {
    cat <<EOF
Usage: ./scripts/sync-includes.sh [options] [destination]

Options:
  --dest <dir>, -d <dir> Override destination Include directory
  --force, -f            Overwrite existing collision files or directories
  --dry-run              Display detected paths without modifying filesystem
  --help, -h             Show this help message

Auto-detection hierarchy (when no destination is specified):
  1. CLI positional argument \$1 / --dest <path>
  2. MT4_INCLUDE_PATH environment variable
  3. MT4_DATA_DIR environment variable
  4. WORKSPACE_INCLUDE_DIR environment variable
  5. Windows/WSL MetaTrader AppData paths (/mnt/c/Users/*/AppData/Roaming/MetaQuotes/Terminal/*/MQL4/Include)
  6. Workspace shared/Include (\${PWD}/shared/Include)
EOF
}

# Seam: resolve_destination
# Probes target include destination in strict hierarchical order
resolve_destination() {
    local explicit_dest="${1:-}"

    # 1. CLI positional argument or --dest flag
    if [[ -n "$explicit_dest" ]]; then
        RESOLVED_DEST="$explicit_dest"
        RESOLUTION_METHOD="CLI argument"
        return 0
    fi

    # 2. MT4_INCLUDE_PATH environment variable
    if [[ -n "${MT4_INCLUDE_PATH:-}" ]]; then
        RESOLVED_DEST="${MT4_INCLUDE_PATH}"
        RESOLUTION_METHOD="MT4_INCLUDE_PATH environment variable"
        return 0
    fi

    # 3. MT4_DATA_DIR environment variable
    if [[ -n "${MT4_DATA_DIR:-}" ]]; then
        if [[ -d "${MT4_DATA_DIR}/MQL4/Include" ]]; then
            RESOLVED_DEST="${MT4_DATA_DIR}/MQL4/Include"
        elif [[ "$MT4_DATA_DIR" == */Include || "$MT4_DATA_DIR" == */include ]]; then
            RESOLVED_DEST="${MT4_DATA_DIR}"
        else
            RESOLVED_DEST="${MT4_DATA_DIR}/MQL4/Include"
        fi
        RESOLUTION_METHOD="MT4_DATA_DIR environment variable"
        return 0
    fi

    # 4. WORKSPACE_INCLUDE_DIR environment variable
    if [[ -n "${WORKSPACE_INCLUDE_DIR:-}" ]]; then
        RESOLVED_DEST="${WORKSPACE_INCLUDE_DIR}"
        RESOLUTION_METHOD="WORKSPACE_INCLUDE_DIR environment variable"
        return 0
    fi

    # 5. Standard Windows/WSL MetaTrader data paths
    # Support mock search dir or search skip for test isolation
    if [[ -n "${MT4_APPDATA_SEARCH_DIR:-}" ]]; then
        if [[ -d "${MT4_APPDATA_SEARCH_DIR}" ]]; then
            RESOLVED_DEST="${MT4_APPDATA_SEARCH_DIR}"
            RESOLUTION_METHOD="Windows/WSL MetaTrader AppData path"
            return 0
        fi
    elif [[ "${MT4_SKIP_WSL_SEARCH:-false}" != "true" ]]; then
        # Shell globbing for WSL Windows mount paths
        local prev_nullglob
        prev_nullglob="$(shopt -p nullglob || true)"
        shopt -s nullglob
        local wsl_cands=( /mnt/c/Users/*/AppData/Roaming/MetaQuotes/Terminal/*/MQL4/Include )
        eval "$prev_nullglob"
        for cand in "${wsl_cands[@]}"; do
            if [[ -d "$cand" ]]; then
                RESOLVED_DEST="$cand"
                RESOLUTION_METHOD="Windows/WSL MetaTrader AppData path"
                return 0
            fi
        done

        if [[ -n "${APPDATA:-}" ]]; then
            prev_nullglob="$(shopt -p nullglob || true)"
            shopt -s nullglob
            local win_cands=( "${APPDATA}/MetaQuotes/Terminal/"*/MQL4/Include )
            eval "$prev_nullglob"
            for cand in "${win_cands[@]}"; do
                if [[ -d "$cand" ]]; then
                    RESOLVED_DEST="$cand"
                    RESOLUTION_METHOD="Windows/WSL MetaTrader AppData path"
                    return 0
                fi
            done
        fi
    fi

    # 6. Workspace shared/Include
    local ws_cands=(
        "${PWD}/shared/Include"
        "${PROJECT_ROOT:-}/shared/Include"
        "$(dirname "${SCRIPT_DIR}")/shared/Include"
    )
    for cand in "${ws_cands[@]}"; do
        if [[ -n "$cand" && -d "$cand" ]]; then
            RESOLVED_DEST="$cand"
            RESOLUTION_METHOD="workspace shared/Include"
            return 0
        fi
    done

    return 1
}

# Seam: verify_permissions
# Validates write and traversal permissions before filesystem mutations
verify_permissions() {
    local target_parent="$1"
    local target_dir="$2"
    local raw_dest="${3:-$target_dir}"
    local mode="${4:-symlink}"

    local check_dir="$target_parent"
    while [[ ! -d "$check_dir" && "$check_dir" != "/" && "$check_dir" != "." ]]; do
        check_dir="$(dirname "$check_dir")"
    done

    if [[ -d "$check_dir" && (! -w "$check_dir" || ! -x "$check_dir") ]]; then
        echo -e "${RED}Error: Permission denied: Cannot write to target destination ${target_dir} (${raw_dest}): directory path under ${check_dir} is not writable or searchable${NC}" >&2
        return 1
    fi

    if [[ -d "$target_parent" && (! -w "$target_parent" || ! -x "$target_parent") ]]; then
        echo -e "${RED}Error: Permission denied: Cannot write to target destination ${target_dir} (${raw_dest}): parent directory ${target_parent} is not writable${NC}" >&2
        return 1
    fi

    if [[ -d "$target_dir" && ! -L "$target_dir" && (! -w "$target_dir" || ! -x "$target_dir") ]]; then
        echo -e "${RED}Error: Permission denied: Cannot write to target destination ${target_dir} (${raw_dest}): target directory is not writable${NC}" >&2
        return 1
    fi

    # Active probe: Verify that symlink or file creation is actually permitted by the filesystem
    if [[ "$mode" == "symlink" ]]; then
        local probe_link="${check_dir}/.mql_perm_probe_$$"
        if ! ln -s . "$probe_link" 2>/dev/null; then
            echo -e "${RED}Error: Permission denied: Cannot establish symlink under ${check_dir} for target destination ${target_dir} (${raw_dest}): symlink creation restricted or unsupported on filesystem${NC}" >&2
            return 1
        fi
        rm -f "$probe_link" 2>/dev/null || true
    else
        local probe_file="${check_dir}/.mql_perm_probe_$$"
        if ! touch "$probe_file" 2>/dev/null; then
            echo -e "${RED}Error: Permission denied: Cannot create files under ${check_dir} for target destination ${target_dir} (${raw_dest}): filesystem write restricted or read-only${NC}" >&2
            return 1
        fi
        rm -f "$probe_file" 2>/dev/null || true
    fi

    return 0
}

validate_and_sync() {
    local source_inc_dir="$1"
    local raw_dest="$2"
    local method="$3"
    local force="$4"
    local dry_run="$5"

    local dest="${raw_dest%/}"
    while [[ "$dest" == */ && "$dest" != "/" ]]; do
        dest="${dest%/}"
    done

    local target_parent
    local target_dir

    if [[ "$(basename "$dest")" == "MqlDeveloper" ]]; then
        target_dir="$dest"
        target_parent="$(dirname "$dest")"
    else
        target_parent="$dest"
        target_dir="${dest}/MqlDeveloper"
    fi

    local src_real
    src_real="$(cd "$source_inc_dir" 2>/dev/null && pwd -P || echo "$source_inc_dir")"

    # Pre-flight check: Target directory identical to source
    local target_parent_real
    if [[ -d "$target_parent" ]]; then
        target_parent_real="$(cd "$target_parent" 2>/dev/null && pwd -P || echo "$target_parent")"
    else
        local anc="$target_parent"
        local rel=""
        while [[ ! -d "$anc" && "$anc" != "/" && "$anc" != "." ]]; do
            rel="$(basename "$anc")${rel:+/}${rel}"
            anc="$(dirname "$anc")"
        done
        local anc_real
        anc_real="$(cd "$anc" 2>/dev/null && pwd -P || echo "$anc")"
        if [[ -n "$rel" ]]; then
            target_parent_real="${anc_real}/${rel}"
        else
            target_parent_real="$anc_real"
        fi
    fi

    local target_name
    target_name="$(basename "$target_dir")"
    local target_physical="${target_parent_real}/${target_name}"

    if [[ -n "$src_real" && "$target_physical" == "$src_real" ]]; then
        echo -e "${RED}Error: Target directory collision: Destination is identical to source directory: ${target_dir}${NC}" >&2
        return 1
    fi

    if [[ -n "$src_real" && -n "$target_parent_real" && "$src_real" == "${target_physical}/"* ]]; then
        echo -e "${RED}Error: Target directory collision: Source directory is inside destination directory: ${target_dir}${NC}" >&2
        return 1
    fi

    # Verify ancestor path components
    local p="$target_parent"
    while [[ -n "$p" && "$p" != "/" && "$p" != "." ]]; do
        if [[ (-e "$p" || -L "$p") && ! -d "$p" ]]; then
            echo -e "${RED}Error: Target path collision: Path component exists and is not a directory: ${p}${NC}" >&2
            return 1
        fi
        p="$(dirname "$p")"
    done

    if ! verify_permissions "$target_parent" "$target_dir" "$raw_dest" "symlink"; then
        return 1
    fi

    # Collision checks on target_dir
    local is_broken_symlink="false"
    local is_up_to_date="false"

    if [[ -L "$target_dir" ]]; then
        local link_target
        link_target="$(readlink "$target_dir")"
        local link_real
        link_real="$(cd "$(dirname "$target_dir")" 2>/dev/null && cd "$link_target" 2>/dev/null && pwd -P || echo "$link_target")"
        if [[ "$link_real" == "$src_real" && -e "$target_dir" ]]; then
            is_up_to_date="true"
        elif [[ ! -e "$target_dir" ]]; then
            is_broken_symlink="true"
        elif [[ "$force" != "true" ]]; then
            echo -e "${RED}Error: Target directory collision: Existing symlink at ${target_dir} pointing to ${link_target}. Use --force to overwrite.${NC}" >&2
            return 1
        fi
    elif [[ -e "$target_dir" ]]; then
        if [[ "$force" != "true" ]]; then
            if [[ -d "$target_dir" ]]; then
                if [[ -n "$(ls -A "$target_dir" 2>/dev/null)" ]]; then
                    echo -e "${RED}Error: Target directory collision: Destination directory exists and is not empty: ${target_dir}. Aborting to protect existing files. Use --force to overwrite.${NC}" >&2
                    return 1
                fi
            else
                echo -e "${RED}Error: Target directory collision: Destination exists as a regular file: ${target_dir}. Use --force to overwrite.${NC}" >&2
                return 1
            fi
        fi
    fi

    # Dry-run handling
    if [[ "$dry_run" == "true" ]]; then
        echo -e "${YELLOW}Dry run mode active: No filesystem modifications performed.${NC}"
        echo -e "================================================================="
        echo -e "   MQL4 Include Synchronization: MqlDeveloper                    "
        echo -e "================================================================="
        echo -e "Source:            ${source_inc_dir}"
        echo -e "Destination:       ${target_dir}"
        echo -e "Resolution Method: ${method}"
        echo -e "================================================================="
        return 0
    fi

    # Perform synchronization / healing
    mkdir -p "${target_parent}"

    if [[ "$is_up_to_date" == "true" ]]; then
        echo -e "================================================================="
        echo -e "   MQL4 Include Synchronization: MqlDeveloper                    "
        echo -e "================================================================="
        echo -e "Source:            ${source_inc_dir}"
        echo -e "Destination:       ${target_dir}"
        echo -e "Resolution Method: ${method}"
        echo -e "================================================================="
        echo -e "${GREEN}✔ Symlink already up to date: ${target_dir} -> ${source_inc_dir}${NC}"
        return 0
    fi

    if [[ "$is_broken_symlink" == "true" ]]; then
        rm -f "${target_dir}"
        ln -sfn "${source_inc_dir}" "${target_dir}"
        echo -e "================================================================="
        echo -e "   MQL4 Include Synchronization: MqlDeveloper                    "
        echo -e "================================================================="
        echo -e "Source:            ${source_inc_dir}"
        echo -e "Destination:       ${target_dir}"
        echo -e "Resolution Method: ${method}"
        echo -e "================================================================="
        echo -e "${GREEN}✔ Successfully healed broken symlink at ${target_dir} -> ${source_inc_dir}${NC}"
        return 0
    fi

    if [[ -e "${target_dir}" || -L "${target_dir}" ]]; then
        rm -rf "${target_dir}"
    fi

    ln -sfn "${source_inc_dir}" "${target_dir}"

    # Verify deployed headers
    local deployed_mqh
    for deployed_mqh in "${target_dir}"/*.mqh; do
        if [[ -f "$deployed_mqh" ]]; then
            if ! grep -q "#property strict" "$deployed_mqh"; then
                echo -e "${RED}Error: Deployed header missing #property strict: ${deployed_mqh}${NC}" >&2
                return 1
            fi
        fi
    done

    echo -e "================================================================="
    echo -e "   MQL4 Include Synchronization: MqlDeveloper                    "
    echo -e "================================================================="
    echo -e "Source:            ${source_inc_dir}"
    echo -e "Destination:       ${target_dir}"
    echo -e "Resolution Method: ${method}"
    echo -e "================================================================="
    echo -e "${GREEN}✔ Successfully symlinked MqlDeveloper includes to ${target_dir}${NC}"
    return 0
}

main() {
    local positional_dest=""

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --dest|-d)
                CLI_DEST="${2:-}"
                if [[ -z "$CLI_DEST" || "$CLI_DEST" == --* ]]; then
                    echo -e "${RED}Error: --dest requires a directory path.${NC}" >&2
                    exit 1
                fi
                shift 2
                ;;
            --dest=*)
                CLI_DEST="${1#*=}"
                shift
                ;;
            --force|-f)
                FORCE="true"
                shift
                ;;
            --dry-run)
                DRY_RUN="true"
                shift
                ;;
            --help|-h)
                usage
                exit 0
                ;;
            *)
                if [[ "$1" == -* ]]; then
                    echo -e "${RED}Error: Unknown option: $1${NC}" >&2
                    usage >&2
                    exit 1
                elif [[ -z "$positional_dest" ]]; then
                    positional_dest="$1"
                    shift
                else
                    echo -e "${RED}Error: Unexpected multiple positional arguments: $1${NC}" >&2
                    usage >&2
                    exit 1
                fi
                ;;
        esac
    done

    local explicit_dest="${CLI_DEST:-$positional_dest}"

    if ! resolve_destination "$explicit_dest"; then
        echo -e "${RED}Error: Unable to auto-detect MetaTrader Include destination directory.${NC}" >&2
        echo -e "Probed candidates in hierarchical order:" >&2
        echo -e "  1. CLI positional argument \$1 / --dest <path>" >&2
        echo -e "  2. MT4_INCLUDE_PATH environment variable" >&2
        echo -e "  3. MT4_DATA_DIR environment variable" >&2
        echo -e "  4. WORKSPACE_INCLUDE_DIR environment variable" >&2
        echo -e "  5. Windows/WSL MetaTrader AppData paths (/mnt/c/Users/*/AppData/Roaming/MetaQuotes/Terminal/*/MQL4/Include)" >&2
        echo -e "  6. Workspace shared/Include (\${PWD}/shared/Include)" >&2
        echo -e "Please specify a destination using --dest <path> or set MT4_INCLUDE_PATH.${NC}" >&2
        exit 1
    fi

    # Determine source directory
    local source_inc_dir="${PLUGIN_ROOT}/include/MqlDeveloper"
    if [[ -n "${MQL_PLUGIN_ROOT:-}" && -d "${MQL_PLUGIN_ROOT}/include/MqlDeveloper" ]]; then
        source_inc_dir="${MQL_PLUGIN_ROOT}/include/MqlDeveloper"
    elif [[ ! -d "$source_inc_dir" && -d "${PWD}/include/MqlDeveloper" ]]; then
        source_inc_dir="${PWD}/include/MqlDeveloper"
    fi

    if [[ ! -d "$source_inc_dir" ]]; then
        echo -e "${RED}Error: Source include directory does not exist: ${source_inc_dir}${NC}" >&2
        exit 1
    fi

    local mqh_count
    mqh_count="$(find "$source_inc_dir" -maxdepth 1 -name "*.mqh" | wc -l)"
    if [[ "$mqh_count" -eq 0 ]]; then
        echo -e "${RED}Error: Source include directory contains no .mqh header files: ${source_inc_dir}${NC}" >&2
        exit 1
    fi

    if ! validate_and_sync "$source_inc_dir" "$RESOLVED_DEST" "$RESOLUTION_METHOD" "$FORCE" "$DRY_RUN"; then
        exit 1
    fi
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main "$@"
fi
