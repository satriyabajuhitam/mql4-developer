#!/usr/bin/env bash
set -euo pipefail

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

PLUGIN_NAME="mql-developer"
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="symlink"
SCOPE="project"
PROJECT_PATH="."
DRY_RUN="false"
FORCE="false"

print_header() {
    echo -e "${BLUE}${BOLD}=================================================================${NC}"
    echo -e "${BLUE}${BOLD}   MQL Developer: MetaTrader 4/5 Plugin for Antigravity         ${NC}"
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
  --force, -f           Overwrite existing target directory if collision detected
  --dry-run             Validate manifest and parameters without modifying filesystem
  --help, -h            Show this help message

Examples:
  ./install.sh --dry-run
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

validate_destination() {
    local source_dir="$1"
    local target_parent="$2"
    local target_dir="$3"
    local mode="$4"
    local force="$5"

    local src_real tgt_real
    src_real="$(cd "$source_dir" 2>/dev/null && pwd -P || echo "$source_dir")"
    tgt_real="$(cd "$target_dir" 2>/dev/null && pwd -P || echo "$target_dir")"
    if [[ -n "$src_real" && -n "$tgt_real" && "$src_real" == "$tgt_real" ]]; then
        echo -e "${RED}Error: Target directory collision: Destination is identical to source directory: ${target_dir}${NC}" >&2
        return 1
    fi

    local check_dir="$target_parent"
    while [[ ! -d "$check_dir" && "$check_dir" != "/" && "$check_dir" != "." ]]; do
        check_dir="$(dirname "$check_dir")"
    done
    if [[ -d "$check_dir" && ! -w "$check_dir" ]]; then
        echo -e "${RED}Error: Permission denied: Cannot write to target directory path under ${check_dir}${NC}" >&2
        return 1
    fi

    if [[ -d "$target_parent" && ! -w "$target_parent" ]]; then
        echo -e "${RED}Error: Permission denied: Cannot write to target directory parent: ${target_parent}${NC}" >&2
        return 1
    fi

    if [[ -e "$target_dir" && ! -w "$target_dir" ]]; then
        echo -e "${RED}Error: Permission denied: Target directory is not writable: ${target_dir}${NC}" >&2
        return 1
    fi

    if [[ -e "$target_dir" || -L "$target_dir" ]]; then
        if [[ "$force" != "true" ]]; then
            if [[ -L "$target_dir" ]]; then
                local link_target
                link_target="$(readlink "$target_dir")"
                local link_real
                link_real="$(cd "$(dirname "$link_target")" 2>/dev/null && cd "$link_target" 2>/dev/null && pwd -P || echo "$link_target")"
                if [[ "$mode" == "symlink" && "$link_real" == "$src_real" ]]; then
                    return 0
                fi
                echo -e "${RED}Error: Target directory collision: Existing symlink at ${target_dir} pointing to ${link_target}. Use --force to overwrite.${NC}" >&2
                return 1
            fi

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
            current_real="$(cd "$(dirname "$current_link")" 2>/dev/null && cd "$current_link" 2>/dev/null && pwd -P || echo "$current_link")"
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
        local staging_dir="${target_parent}/.${PLUGIN_NAME}.staging.$$"
        rm -rf "${staging_dir}"
        mkdir -p "${staging_dir}"

        trap 'rm -rf "${staging_dir}"' ERR

        cp -r "${source_dir}/plugin.json" "${staging_dir}/"
        [[ -d "${source_dir}/agents" ]] && cp -r "${source_dir}/agents" "${staging_dir}/"
        [[ -d "${source_dir}/rules" ]] && cp -r "${source_dir}/rules" "${staging_dir}/"
        [[ -d "${source_dir}/skills" ]] && cp -r "${source_dir}/skills" "${staging_dir}/"
        [[ -d "${source_dir}/scripts" ]] && cp -r "${source_dir}/scripts" "${staging_dir}/"
        [[ -d "${source_dir}/include" ]] && cp -r "${source_dir}/include" "${staging_dir}/"
        [[ -f "${source_dir}/README.md" ]] && cp "${source_dir}/README.md" "${staging_dir}/"
        [[ -f "${source_dir}/LICENSE" ]] && cp "${source_dir}/LICENSE" "${staging_dir}/"

        chmod +x "${staging_dir}/scripts/"*.sh 2>/dev/null || true
        [[ -f "${staging_dir}/install.sh" ]] && chmod +x "${staging_dir}/install.sh" 2>/dev/null || true

        if [[ -e "${target_dir}" || -L "${target_dir}" ]]; then
            rm -rf "${target_dir}"
        fi

        mv "${staging_dir}" "${target_dir}"
        trap - ERR
        echo -e "${GREEN}✔ Successfully copied ${PLUGIN_NAME} to ${target_dir}${NC}"
    fi
}

main() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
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

    validate_destination "$SOURCE_DIR" "$target_parent" "$target_dir" "$MODE" "$FORCE"

    install_plugin "$SOURCE_DIR" "$target_dir" "$target_parent" "$MODE" "$DRY_RUN" "$FORCE"
}

main "$@"
