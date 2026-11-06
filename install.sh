#!/usr/bin/env bash
set -euo pipefail

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

PLUGIN_NAME="mql4-developer"
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="symlink"
SCOPE="project"
PROJECT_PATH="."
DRY_RUN="false"
FORCE="false"
TEST_COLLISION="false"
LINK_INCLUDES="false"
LINK_INCLUDES_DEST=""

print_header() {
    echo -e "${BLUE}${BOLD}=================================================================${NC}"
    echo -e "${BLUE}${BOLD}   MQL4 Developer: MetaTrader 4 Plugin for Antigravity         ${NC}"
    echo -e "${BLUE}${BOLD}=================================================================${NC}"
}

usage() {
    cat <<EOF
Usage: ./install.sh [options]

Options:
  --project <dir>       Install to a specific project workspace (default: current directory)
  --global              Install globally to ~/.gemini/config/plugins/
  --symlink, -s         Link source directory (default)
  --copy, -c            Copy plugin directory and assets physically
  --source <dir>        Override source directory containing plugin.json
  --link-includes <dir> Link or copy include/MqlDeveloper/ headers to target Include directory
  --force, -f           Overwrite existing target directory if collision detected
  --dry-run             Validate manifest and parameters without modifying filesystem
  --test-collision      Run destination collision and permission pre-flight test suite
  --help, -h            Show this help message

Examples:
  ./install.sh --dry-run
  ./install.sh --test-collision
  ./install.sh --project ./my-trading-app
  ./install.sh --copy --project ./my-trading-app
  ./install.sh --force --project ./my-trading-app
  ./install.sh --global
EOF
}

validate_manifest() {
    local manifest_file="$1"
    local base_path="$2"

    if [[ ! -f "$manifest_file" ]]; then
        echo -e "${RED}Error: Manifest validation failed: File not found: ${manifest_file}${NC}" >&2
        return 1
    fi

    python3 - "$manifest_file" "$base_path" << 'PYEOF'
import json
import re
import sys
from pathlib import Path

manifest_path = Path(sys.argv[1]).resolve()
base_path = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else manifest_path.parent

try:
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
except Exception as e:
    sys.stderr.write(f"Error: Manifest validation failed: Invalid JSON in {manifest_path}: {e}\n")
    sys.exit(1)

if not isinstance(manifest, dict):
    sys.stderr.write(f"Error: Manifest validation failed: Manifest root must be a JSON object, got: {type(manifest).__name__}\n")
    sys.exit(1)

required_keys = ["name", "version", "skills"]
for key in required_keys:
    if key not in manifest:
        sys.stderr.write(f"Error: Manifest validation failed: Missing required field '{key}'\n")
        sys.exit(1)

name = manifest.get("name")
if not isinstance(name, str) or not re.match(r"^[a-z0-9-]+$", name):
    sys.stderr.write(f"Error: Manifest validation failed: Field 'name' must be lowercase kebab-case, got: {name!r}\n")
    sys.exit(1)

version = manifest.get("version")
if not isinstance(version, str) or not re.match(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$", version):
    sys.stderr.write(f"Error: Manifest validation failed: Field 'version' must be valid semver, got: {version!r}\n")
    sys.exit(1)

def validate_contained_path(path_str: str, desc: str) -> Path:
    if not isinstance(path_str, str) or not path_str.strip():
        sys.stderr.write(f"Error: Manifest validation failed: {desc} path must be a non-empty string\n")
        sys.exit(1)
    p = Path(path_str)
    if p.is_absolute():
        sys.stderr.write(f"Error: Manifest validation failed: {desc} path must be relative, got absolute: {path_str}\n")
        sys.exit(1)
    resolved = (base_path / p).resolve()
    try:
        resolved.relative_to(base_path)
    except ValueError:
        sys.stderr.write(f"Error: Manifest validation failed: {desc} path escapes plugin root: {path_str}\n")
        sys.exit(1)
    return resolved

skills = manifest.get("skills")
if not isinstance(skills, list) or len(skills) == 0:
    sys.stderr.write("Error: Manifest validation failed: Field 'skills' must be a non-empty list\n")
    sys.exit(1)

for skill_path in skills:
    target = validate_contained_path(skill_path, "Skill")
    if not target.is_dir():
        sys.stderr.write(f"Error: Manifest validation failed: Skill directory does not exist: {skill_path}\n")
        sys.exit(1)
    if not (target / "SKILL.md").is_file():
        sys.stderr.write(f"Error: Manifest validation failed: Skill missing SKILL.md: {skill_path}\n")
        sys.exit(1)

if "agents" in manifest:
    agents = manifest["agents"]
    if not isinstance(agents, list):
        sys.stderr.write("Error: Manifest validation failed: Field 'agents' must be a list\n")
        sys.exit(1)
    for agent_path in agents:
        target = validate_contained_path(agent_path, "Agent")
        if not target.is_file():
            sys.stderr.write(f"Error: Manifest validation failed: Agent file does not exist: {agent_path}\n")
            sys.exit(1)

if "rules" in manifest:
    rules = manifest["rules"]
    if not isinstance(rules, list):
        sys.stderr.write("Error: Manifest validation failed: Field 'rules' must be a list\n")
        sys.exit(1)
    for rule_path in rules:
        target = validate_contained_path(rule_path, "Rule")
        if not target.is_file():
            sys.stderr.write(f"Error: Manifest validation failed: Rule file does not exist: {rule_path}\n")
            sys.exit(1)

include_dir = base_path / "include" / "MqlDeveloper"
if not include_dir.is_dir():
    sys.stderr.write("Error: Manifest validation failed: Required include directory does not exist: include/MqlDeveloper\n")
    sys.exit(1)

verify_script = base_path / "scripts" / "verify-mql.sh"
if not verify_script.is_file():
    sys.stderr.write("Error: Manifest validation failed: Required verification script does not exist: scripts/verify-mql.sh\n")
    sys.exit(1)
PYEOF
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

validate_destination() {
    local source_dir="$1"
    local target_parent="$2"
    local target_dir="$3"
    local mode="$4"
    local force="$5"
    local raw_dest="${6:-$target_dir}"

    local src_real
    src_real="$(cd "$source_dir" 2>/dev/null && pwd -P || echo "$source_dir")"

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

    if [[ ! -L "$target_dir" && -d "$target_dir" ]]; then
        local tgt_real
        tgt_real="$(cd "$target_dir" 2>/dev/null && pwd -P || echo "$target_dir")"
        if [[ -n "$src_real" && -n "$tgt_real" && "$src_real" == "$tgt_real" ]]; then
            echo -e "${RED}Error: Target directory collision: Destination is identical to source directory: ${target_dir}${NC}" >&2
            return 1
        fi
        if [[ -n "$src_real" && -n "$tgt_real" && "$src_real" == "${tgt_real}/"* ]]; then
            echo -e "${RED}Error: Target directory collision: Source directory is inside destination directory: ${target_dir}${NC}" >&2
            return 1
        fi
    fi

    local p="$target_parent"
    while [[ -n "$p" && "$p" != "/" && "$p" != "." ]]; do
        if [[ (-e "$p" || -L "$p") && ! -d "$p" ]]; then
            echo -e "${RED}Error: Target path collision: Path component exists and is not a directory: ${p}${NC}" >&2
            return 1
        fi
        p="$(dirname "$p")"
    done

    if ! verify_permissions "$target_parent" "$target_dir" "$raw_dest" "$mode"; then
        return 1
    fi

    if [[ -e "$target_dir" || -L "$target_dir" ]]; then
        if [[ -L "$target_dir" ]]; then
            local link_target
            link_target="$(readlink "$target_dir")"
            local link_real
            link_real="$(cd "$(dirname "$target_dir")" 2>/dev/null && cd "$link_target" 2>/dev/null && pwd -P || echo "$link_target")"
            if [[ "$mode" == "symlink" && "$link_real" == "$src_real" && -e "$target_dir" ]]; then
                return 0
            fi
            if [[ "$mode" == "symlink" && ! -e "$target_dir" ]]; then
                # Broken symlink detected; allow healing
                return 0
            fi
            if [[ "$force" != "true" ]]; then
                echo -e "${RED}Error: Target directory collision: Existing symlink at ${target_dir} pointing to ${link_target}. Use --force to overwrite.${NC}" >&2
                return 1
            fi
        elif [[ "$force" != "true" ]]; then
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

    return 0
}

install_plugin() {
    local source_dir="$1"
    local target_dir="$2"
    local target_parent="$3"
    local mode="$4"
    local dry_run="$5"
    local force="$6"

    if [[ "$dry_run" == "true" ]]; then
        echo -e "${YELLOW}Dry run mode active: No filesystem modifications performed.${NC}"
        echo -e "  Source: ${source_dir}"
        echo -e "  Target: ${target_dir}"
        echo -e "  Mode:   ${mode}"
        echo -e "${GREEN}✔ Manifest and pre-installation parameters verified successfully.${NC}"
        return 0
    fi

    mkdir -p "${target_parent}"

    if [[ "$mode" == "symlink" ]]; then
        if [[ -L "${target_dir}" ]]; then
            local current_link
            current_link="$(readlink "${target_dir}")"
            local current_real src_real
            current_real="$(cd "$(dirname "${target_dir}")" 2>/dev/null && cd "$current_link" 2>/dev/null && pwd -P || echo "$current_link")"
            src_real="$(cd "$source_dir" 2>/dev/null && pwd -P || echo "$source_dir")"
            if [[ "$current_real" == "$src_real" ]]; then
                echo -e "${GREEN}✔ Symlink already up to date: ${target_dir} -> ${source_dir}${NC}"
                return 0
            fi
        fi

        if [[ -e "${target_dir}" || -L "${target_dir}" ]]; then
            rm -rf "${target_dir}"
        fi

        ln -sfn "${source_dir}" "${target_dir}"
        echo -e "${GREEN}✔ Successfully symlinked ${PLUGIN_NAME} to ${target_dir}${NC}"
    else
        local staging_dir
        staging_dir="$(mktemp -d "${target_parent}/.${PLUGIN_NAME}.staging.XXXXXX")"

        trap 'rm -rf "${staging_dir}"' ERR INT TERM HUP

        cp -r "${source_dir}/plugin.json" "${staging_dir}/"
        [[ -d "${source_dir}/agents" ]] && cp -r "${source_dir}/agents" "${staging_dir}/"
        [[ -d "${source_dir}/rules" ]] && cp -r "${source_dir}/rules" "${staging_dir}/"
        [[ -d "${source_dir}/skills" ]] && cp -r "${source_dir}/skills" "${staging_dir}/"
        [[ -d "${source_dir}/scripts" ]] && cp -r "${source_dir}/scripts" "${staging_dir}/"
        [[ -d "${source_dir}/include" ]] && cp -r "${source_dir}/include" "${staging_dir}/"
        [[ -f "${source_dir}/README.md" ]] && cp "${source_dir}/README.md" "${staging_dir}/"
        [[ -f "${source_dir}/LICENSE" ]] && cp "${source_dir}/LICENSE" "${staging_dir}/"
        [[ -f "${source_dir}/hooks.json.template" ]] && cp "${source_dir}/hooks.json.template" "${staging_dir}/"

        chmod +x "${staging_dir}/scripts/"*.sh 2>/dev/null || true
        [[ -f "${staging_dir}/install.sh" ]] && chmod +x "${staging_dir}/install.sh" 2>/dev/null || true

        if [[ -e "${target_dir}" || -L "${target_dir}" ]]; then
            rm -rf "${target_dir}"
        fi

        mv "${staging_dir}" "${target_dir}"
        trap - ERR INT TERM HUP
        echo -e "${GREEN}✔ Successfully copied ${PLUGIN_NAME} to ${target_dir}${NC}"
    fi
}

install_includes() {
    local source_inc_dir="$1"
    local target_dir="$2"
    local target_parent="$3"
    local mode="$4"
    local dry_run="$5"
    local force="$6"

    if [[ "$dry_run" == "true" ]]; then
        echo -e "${YELLOW}Dry run mode active: No filesystem modifications performed.${NC}"
        echo -e "  Source: ${source_inc_dir}"
        echo -e "  Target: ${target_dir}"
        echo -e "  Mode:   ${mode}"
        echo -e "${GREEN}✔ Include synchronization parameters verified successfully.${NC}"
        return 0
    fi

    mkdir -p "${target_parent}"

    if [[ "$mode" == "symlink" ]]; then
        if [[ -L "${target_dir}" ]]; then
            local current_link
            current_link="$(readlink "${target_dir}")"
            local current_real src_real
            current_real="$(cd "$(dirname "${target_dir}")" 2>/dev/null && cd "$current_link" 2>/dev/null && pwd -P || echo "$current_link")"
            src_real="$(cd "$source_inc_dir" 2>/dev/null && pwd -P || echo "$source_inc_dir")"
            if [[ "$current_real" == "$src_real" && -e "${target_dir}" ]]; then
                echo -e "${GREEN}✔ Symlink already up to date: ${target_dir} -> ${source_inc_dir}${NC}"
                return 0
            fi
        fi

        if [[ -e "${target_dir}" || -L "${target_dir}" ]]; then
            rm -rf "${target_dir}"
        fi

        ln -sfn "${source_inc_dir}" "${target_dir}"
        echo -e "${GREEN}✔ Successfully symlinked MqlDeveloper includes to ${target_dir}${NC}"
    else
        local staging_dir
        staging_dir="$(mktemp -d "${target_parent}/.MqlDeveloper.staging.XXXXXX")"
        trap 'rm -rf "${staging_dir}"' ERR INT TERM HUP

        cp -r "${source_inc_dir}/." "${staging_dir}/"

        if [[ -e "${target_dir}" || -L "${target_dir}" ]]; then
            rm -rf "${target_dir}"
        fi

        mv "${staging_dir}" "${target_dir}"
        trap - ERR INT TERM HUP
        echo -e "${GREEN}✔ Successfully copied MqlDeveloper includes to ${target_dir}${NC}"
    fi

    local deployed_mqh
    for deployed_mqh in "${target_dir}"/*.mqh; do
        if [[ -f "$deployed_mqh" ]]; then
            if ! grep -q "#property strict" "$deployed_mqh"; then
                echo -e "${RED}Error: Deployed header missing #property strict: ${deployed_mqh}${NC}" >&2
                return 1
            fi
        fi
    done
}

run_collision_tests() {
    local source_dir="$1"
    echo -e "${BLUE}${BOLD}Running Destination Collision and Permission Pre-flight Test Suite...${NC}"

    local test_temp
    test_temp="$(mktemp -d -t mql-collision-test-XXXXXX)"
    cleanup_collision_tests() {
        if [[ -n "${test_temp:-}" && -d "${test_temp:-}" ]]; then
            chmod -R 755 "${test_temp}" 2>/dev/null || true
            rm -rf "${test_temp}" 2>/dev/null || true
        fi
    }
    trap cleanup_collision_tests INT TERM

    local failures=0

    assert_status() {
        local name="$1"
        local expected="$2"
        local actual="$3"
        if [[ "$expected" == "$actual" ]]; then
            echo -e "${GREEN}✔ ${name}${NC}"
        else
            echo -e "${RED}✘ ${name} (expected exit ${expected}, got ${actual})${NC}" >&2
            failures=$((failures + 1))
        fi
    }

    local t1_parent="${test_temp}/t1/plugins"
    local t1_dest="${t1_parent}/${PLUGIN_NAME}"
    mkdir -p "$t1_dest"
    echo "keepme" > "${t1_dest}/user_config.json"
    set +e
    validate_destination "$source_dir" "$t1_parent" "$t1_dest" "copy" "false" >/dev/null 2>&1
    local t1_res=$?
    set -e
    assert_status "Non-empty destination directory collision aborts without --force" 1 "$t1_res"
    if [[ ! -f "${t1_dest}/user_config.json" || "$(<"${t1_dest}/user_config.json")" != "keepme" ]]; then
        echo -e "${RED}✘ User configuration corrupted in Test 1${NC}" >&2
        failures=$((failures + 1))
    fi

    set +e
    validate_destination "$source_dir" "$t1_parent" "$t1_dest" "copy" "true" >/dev/null 2>&1
    local t2_res=$?
    set -e
    assert_status "Non-empty destination directory allowed with --force" 0 "$t2_res"

    local t3_parent="${test_temp}/t3/plugins"
    local t3_dest="${t3_parent}/${PLUGIN_NAME}"
    mkdir -p "$t3_parent"
    touch "$t3_dest"
    set +e
    validate_destination "$source_dir" "$t3_parent" "$t3_dest" "copy" "false" >/dev/null 2>&1
    local t3_res=$?
    set -e
    assert_status "Existing regular file destination collision aborts without --force" 1 "$t3_res"

    local t4_parent="${test_temp}/t4/plugins"
    local t4_dest="${t4_parent}/${PLUGIN_NAME}"
    local t4_other="${test_temp}/t4/other"
    mkdir -p "$t4_parent" "$t4_other"
    ln -s "$t4_other" "$t4_dest"
    set +e
    validate_destination "$source_dir" "$t4_parent" "$t4_dest" "symlink" "false" >/dev/null 2>&1
    local t4_res=$?
    set -e
    assert_status "Existing symlink pointing elsewhere aborts without --force" 1 "$t4_res"

    local t5_parent="${test_temp}/t5/plugins"
    local t5_dest="${t5_parent}/${PLUGIN_NAME}"
    mkdir -p "$t5_parent"
    ln -s "$source_dir" "$t5_dest"
    set +e
    validate_destination "$source_dir" "$t5_parent" "$t5_dest" "symlink" "false" >/dev/null 2>&1
    local t5_res=$?
    set -e
    assert_status "Idempotent symlink re-installation succeeds without --force" 0 "$t5_res"

    set +e
    validate_destination "$source_dir" "$(dirname "$source_dir")" "$source_dir" "copy" "false" >/dev/null 2>&1
    local t6_res=$?
    set -e
    assert_status "Destination identical to source directory aborts safely" 1 "$t6_res"

    set +e
    validate_destination "$source_dir" "$(dirname "$(dirname "$source_dir")")" "$(dirname "$source_dir")" "copy" "false" >/dev/null 2>&1
    local t7_res=$?
    set -e
    assert_status "Source directory inside destination directory aborts safely" 1 "$t7_res"

    local t8_root="${test_temp}/t8"
    mkdir -p "$t8_root"
    touch "${t8_root}/file-blocker"
    set +e
    validate_destination "$source_dir" "${t8_root}/file-blocker/plugins" "${t8_root}/file-blocker/plugins/${PLUGIN_NAME}" "copy" "false" >/dev/null 2>&1
    local t8_res=$?
    set -e
    assert_status "Parent path component existing as regular file aborts safely" 1 "$t8_res"

    local t9_root="${test_temp}/t9"
    local t9_ro="${t9_root}/readonly_parent"
    mkdir -p "$t9_ro"
    chmod 555 "$t9_ro"
    set +e
    validate_destination "$source_dir" "${t9_ro}/plugins" "${t9_ro}/plugins/${PLUGIN_NAME}" "copy" "false" >/dev/null 2>&1
    local t9_res=$?
    chmod 755 "$t9_ro"
    set -e
    assert_status "Restricted write permission on parent path aborts cleanly" 1 "$t9_res"

    local t10_parent="${test_temp}/t10/plugins"
    local t10_dest="${t10_parent}/${PLUGIN_NAME}"
    mkdir -p "$t10_dest"
    chmod 555 "$t10_dest"
    set +e
    validate_destination "$source_dir" "$t10_parent" "$t10_dest" "copy" "true" >/dev/null 2>&1
    local t10_res=$?
    chmod 755 "$t10_dest"
    set -e
    assert_status "Restricted write permission on target directory aborts cleanly" 1 "$t10_res"

    local t11_project="${test_temp}/t11"
    local t11_parent="${t11_project}/.agents/plugins"
    local t11_dest="${t11_parent}/${PLUGIN_NAME}"
    mkdir -p "$t11_dest"
    echo "protected" > "${t11_dest}/secret.env"
    set +e
    bash "${BASH_SOURCE[0]}" --source "$source_dir" --copy --project "$t11_project" >/dev/null 2>&1
    local t11_res=$?
    set -e
    local staging_leftover
    staging_leftover="$(find "$t11_project" -name ".${PLUGIN_NAME}.staging.*" 2>/dev/null || true)"
    if [[ $t11_res -ne 0 && -z "$staging_leftover" && -f "${t11_dest}/secret.env" && "$(<"${t11_dest}/secret.env")" == "protected" ]]; then
        echo -e "${GREEN}✔ Atomic staging protection verified with zero orphaned partial clones${NC}"
    else
        echo -e "${RED}✘ Staging directory orphaned or existing files modified in Test 11${NC}" >&2
        failures=$((failures + 1))
    fi

    local t12_root="${test_temp}/t12"
    mkdir -p "$t12_root"
    ln -s "${t12_root}/nonexistent" "${t12_root}/broken-link"
    set +e
    validate_destination "$source_dir" "${t12_root}/broken-link/plugins" "${t12_root}/broken-link/plugins/${PLUGIN_NAME}" "copy" "false" >/dev/null 2>&1
    local t12_res=$?
    set -e
    assert_status "Parent path component existing as broken symlink aborts safely" 1 "$t12_res"

    local t13_parent="${test_temp}/t13/plugins"
    local t13_dest="${t13_parent}/${PLUGIN_NAME}"
    mkdir -p "$t13_parent"
    ln -s /etc/os-release "$t13_dest"
    set +e
    validate_destination "$source_dir" "$t13_parent" "$t13_dest" "symlink" "false" >/dev/null 2>&1
    local t13_res=$?
    set -e
    assert_status "Existing symlink pointing to read-only target aborts without --force" 1 "$t13_res"

    set +e
    validate_destination "$source_dir" "$t13_parent" "$t13_dest" "symlink" "true" >/dev/null 2>&1
    local t14_res=$?
    set -e
    assert_status "Existing symlink pointing to read-only target allowed with --force" 0 "$t14_res"

    local t15_root="${test_temp}/t15"
    local t15_parent="${t15_root}/unsearchable_parent"
    mkdir -p "$t15_parent"
    chmod 000 "$t15_parent"
    set +e
    validate_destination "$source_dir" "$t15_parent" "${t15_parent}/${PLUGIN_NAME}" "copy" "false" >/dev/null 2>&1
    local t15_res=$?
    chmod 755 "$t15_parent"
    set -e
    assert_status "Inaccessible target directory parent aborts cleanly" 1 "$t15_res"

    echo -e "${BLUE}${BOLD}=================================================================${NC}"
    cleanup_collision_tests
    trap - INT TERM
    if [[ $failures -eq 0 ]]; then
        echo -e "${GREEN}${BOLD}✔ All destination collision and permission pre-flight tests passed successfully.${NC}"
        return 0
    else
        echo -e "${RED}${BOLD}✘ Destination collision test suite failed with ${failures} failure(s).${NC}" >&2
        return 1
    fi
}

main() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --test-collision)
                TEST_COLLISION="true"
                shift
                ;;
            --global)
                SCOPE="global"
                shift
                ;;
            --project)
                SCOPE="project"
                PROJECT_PATH="${2:-}"
                if [[ -z "$PROJECT_PATH" ]]; then
                    echo -e "${RED}Error: --project requires a directory path.${NC}" >&2
                    exit 1
                fi
                shift 2
                ;;
            --source)
                SOURCE_DIR="${2:-}"
                if [[ -z "$SOURCE_DIR" ]]; then
                    echo -e "${RED}Error: --source requires a directory path.${NC}" >&2
                    exit 1
                fi
                shift 2
                ;;
            --symlink|-s)
                MODE="symlink"
                shift
                ;;
            --copy|-c)
                MODE="copy"
                shift
                ;;
            --force|-f)
                FORCE="true"
                shift
                ;;
            --link-includes)
                LINK_INCLUDES="true"
                LINK_INCLUDES_DEST="${2:-}"
                if [[ -z "$LINK_INCLUDES_DEST" || "$LINK_INCLUDES_DEST" == --* ]]; then
                    echo -e "${RED}Error: --link-includes requires a directory path.${NC}" >&2
                    exit 1
                fi
                shift 2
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
                echo -e "${RED}Unknown option: $1${NC}" >&2
                usage >&2
                exit 1
                ;;
        esac
    done

    SOURCE_DIR="$(cd "$SOURCE_DIR" 2>/dev/null && pwd || echo "$SOURCE_DIR")"

    if [[ "$TEST_COLLISION" == "true" ]]; then
        run_collision_tests "$SOURCE_DIR"
        exit 0
    fi

    if [[ "$LINK_INCLUDES" == "true" ]]; then
        local source_inc_dir="${SOURCE_DIR}/include/MqlDeveloper"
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

        local dest="${LINK_INCLUDES_DEST%/}"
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

        if ! validate_destination "$source_inc_dir" "$target_parent" "$target_dir" "$MODE" "$FORCE" "$LINK_INCLUDES_DEST"; then
            exit 1
        fi

        install_includes "$source_inc_dir" "$target_dir" "$target_parent" "$MODE" "$DRY_RUN" "$FORCE"
        exit 0
    fi

    local manifest_file="${SOURCE_DIR}/plugin.json"

    validate_manifest "$manifest_file" "$SOURCE_DIR"

    local target_parent
    local target_dir

    if [[ "$SCOPE" == "global" ]]; then
        target_parent="${HOME}/.gemini/config/plugins"
        target_dir="${target_parent}/${PLUGIN_NAME}"
    else
        local resolved_project
        resolved_project="$(cd "$PROJECT_PATH" 2>/dev/null && pwd || echo "$PROJECT_PATH")"
        if [[ -d "${resolved_project}/.agent/plugins" || (-d "${resolved_project}/.agent" && ! -d "${resolved_project}/.agents") ]]; then
            target_parent="${resolved_project}/.agent/plugins"
        else
            target_parent="${resolved_project}/.agents/plugins"
        fi
        target_dir="${target_parent}/${PLUGIN_NAME}"
    fi

    if ! validate_destination "$SOURCE_DIR" "$target_parent" "$target_dir" "$MODE" "$FORCE"; then
        exit 1
    fi

    install_plugin "$SOURCE_DIR" "$target_dir" "$target_parent" "$MODE" "$DRY_RUN" "$FORCE"
}

main "$@"
