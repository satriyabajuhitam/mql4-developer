#!/usr/bin/env python3
"""Automated static scanner auditing MQL reference documentation for forbidden legacy symbols.

Enforces [ERR-REF-01]: Zero tolerance for deprecated MarketInfo, dangerous delete &this;,
and unchecked OrderSend invocations. Reports offending file, line number, and context.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple


@dataclass
class Violation:
    file: str
    line: int
    symbol: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: [{self.symbol}] {self.message}"


DEPRECATION_KEYWORDS = (
    r"(?:instead of|banned|forbidden|deprecated|legacy|never\s+(?:write|use|call)|"
    r"do\s+not\s+use|syntax\s+attempting|illegal|corrupts|anti-pattern|prohibited)"
)

DEPRECATION_EXPLANATION_PATTERN = re.compile(
    rf"(?:{DEPRECATION_KEYWORDS}\s+.*?(?:MarketInfo|delete\s*&|OrderSend)|"
    rf"(?:MarketInfo|delete\s*&|OrderSend).*?\s+{DEPRECATION_KEYWORDS})",
    re.IGNORECASE,
)

MARKETINFO_CALL_PATTERN = re.compile(r"\bMarketInfo\s*\(")
DELETE_THIS_PATTERN = re.compile(r"\bdelete\s*&\s*\(?\s*this\b\s*\)?")
ORDERSEND_CALL_PATTERN = re.compile(r"\bOrderSend\s*\(")
ORDERSEND_NAME_REFERENCE = re.compile(r"\bOrderSend\s*\(\s*\)")
ASSIGNMENT_BEFORE_ORDERSEND = re.compile(r"(?<![=!<>])=\s*(?:\([^)]+\)\s*)*\bOrderSend\s*\(")
ASSIGNMENT_IN_PARENS = re.compile(r"(?<![=!<>])=\s*\(.*?\bOrderSend\s*\(")


def is_in_condition(line: str) -> bool:
    if "OrderSend" not in line:
        return False
    if re.search(r"\breturn\b[^;]*?\bOrderSend\b", line):
        return True
    m = re.search(r"\b(?:if|while)\s*\(", line)
    if not m:
        return False
    start_pos = m.end() - 1
    order_pos = line.find("OrderSend")
    if order_pos < start_pos:
        return False
    paren_depth = 0
    for i in range(start_pos, len(line)):
        if line[i] == "(":
            paren_depth += 1
        elif line[i] == ")":
            paren_depth -= 1
        if i == order_pos:
            # C-style grammar: OrderSend is strictly in the condition if parenthetical depth remains unclosed
            return paren_depth > 0
    return False


def split_code_and_comment(line: str) -> Tuple[str, str]:
    if "//" in line:
        code_part, comment_part = line.split("//", 1)
        return code_part.strip(), "//" + comment_part
    return line.strip(), ""


def scan_content_for_forbidden_symbols(content: str, filename: str) -> List[Violation]:
    violations: List[Violation] = []
    lines = content.splitlines()
    prev_code = ""

    for idx, line in enumerate(lines):
        line_num = idx + 1
        stripped = line.strip()
        if not stripped:
            continue

        if re.match(r"^\|?\s*[-:]+[-| :]*$", stripped):
            continue

        if stripped.startswith("//") or stripped.startswith("*") or stripped.startswith("/*"):
            if DEPRECATION_EXPLANATION_PATTERN.search(stripped):
                continue
            if not MARKETINFO_CALL_PATTERN.search(stripped) and not DELETE_THIS_PATTERN.search(stripped) and not ORDERSEND_CALL_PATTERN.search(stripped):
                continue

        code_part, _ = split_code_and_comment(line)
        code_no_strings = re.sub(r'"(?:\\.|[^"\\])*"', '""', code_part)

        if MARKETINFO_CALL_PATTERN.search(code_no_strings):
            if not DEPRECATION_EXPLANATION_PATTERN.search(code_no_strings):
                violations.append(
                    Violation(
                        file=filename,
                        line=line_num,
                        symbol="MarketInfo",
                        message=f"Forbidden deprecated MarketInfo() call detected: '{stripped}'",
                    )
                )

        if DELETE_THIS_PATTERN.search(code_no_strings):
            if not DEPRECATION_EXPLANATION_PATTERN.search(code_no_strings):
                violations.append(
                    Violation(
                        file=filename,
                        line=line_num,
                        symbol="delete &this",
                        message=f"Forbidden invalid 'delete &this;' construct detected: '{stripped}'",
                    )
                )

        if ORDERSEND_CALL_PATTERN.search(code_no_strings):
            is_name_only = ORDERSEND_NAME_REFERENCE.search(code_no_strings) and not re.search(r"\bOrderSend\s*\([^)]+", code_no_strings)
            if is_name_only:
                pass
            elif DEPRECATION_EXPLANATION_PATTERN.search(line):
                pass
            else:
                has_assignment = bool(
                    ASSIGNMENT_BEFORE_ORDERSEND.search(code_no_strings)
                    or ASSIGNMENT_IN_PARENS.search(code_no_strings)
                )
                if not has_assignment and prev_code and re.search(r"(?<![=!<>])=\s*$", prev_code):
                    has_assignment = True

                in_condition = is_in_condition(code_no_strings)

                if not has_assignment and not in_condition:
                    violations.append(
                        Violation(
                            file=filename,
                            line=line_num,
                            symbol="OrderSend",
                            message=f"Unchecked bare OrderSend() invocation without return value validation: '{stripped}'",
                        )
                    )

        if code_part.strip():
            prev_code = code_part.strip()

    return violations


def github_slug(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    return s.replace(" ", "-")


def extract_document_anchors(content: str) -> set[str]:
    anchors: set[str] = set()
    for line in content.splitlines():
        m = re.match(r"^#{1,6}\s+(.+)$", line)
        if m:
            heading = m.group(1).strip()
            anchors.add(github_slug(heading))
            collapsed = re.sub(r"\s+", "-", re.sub(r"[^\w\s-]", "", heading.lower()))
            anchors.add(collapsed)

        glossary_m = re.match(r"^\*\*([^*]+)\*\*:", line.strip())
        if glossary_m:
            term = glossary_m.group(1).strip()
            anchors.add(github_slug(term))
            anchors.add(re.sub(r"\s+", "-", re.sub(r"[^\w\s-]", "", term.lower())))

    for m in re.finditer(r"<(?:[a-zA-Z0-9]+)[^>]+(?:id|name)=[\"\']([^\"\']+)[\"\']", content):
        anchors.add(m.group(1))

    return anchors


def scan_markdown_links_and_anchors(
    content: str, filename: str, base_dir: Path | None = None
) -> List[Violation]:
    violations: List[Violation] = []
    own_anchors: set[str] | None = None
    target_cache: dict[Path, set[str]] = {}

    lines = content.splitlines()
    for idx, line in enumerate(lines):
        line_num = idx + 1
        matches = re.finditer(r"\[.*?\]\(([^)#\s]+(?:#[^)\s]+)?|#[^)\s]+)\)", line)
        for match in matches:
            raw_target = match.group(1).strip()
            if raw_target.startswith("http://") or raw_target.startswith("https://") or raw_target.startswith("mailto:"):
                continue

            if "#" in raw_target:
                target_file_str, anchor = raw_target.split("#", 1)
            else:
                target_file_str, anchor = raw_target, None

            if not target_file_str:
                if own_anchors is None:
                    own_anchors = extract_document_anchors(content)
                if anchor and anchor not in own_anchors:
                    violations.append(
                        Violation(
                            file=filename,
                            line=line_num,
                            symbol="MissingAnchor",
                            message=f"Missing internal anchor '#{anchor}' in {filename}",
                        )
                    )
            else:
                if base_dir is not None:
                    resolved_file = (Path(base_dir) / target_file_str).resolve()
                else:
                    resolved_file = (Path(filename).parent / target_file_str).resolve()

                if not resolved_file.exists():
                    violations.append(
                        Violation(
                            file=filename,
                            line=line_num,
                            symbol="BrokenLink",
                            message=f"Broken link to non-existent file: '{target_file_str}' (resolved to {resolved_file})",
                        )
                    )
                elif anchor:
                    if resolved_file not in target_cache:
                        target_content = resolved_file.read_text(encoding="utf-8")
                        target_cache[resolved_file] = extract_document_anchors(target_content)

                    if anchor not in target_cache[resolved_file]:
                        violations.append(
                            Violation(
                                file=filename,
                                line=line_num,
                                symbol="MissingAnchor",
                                message=f"Missing anchor '#{anchor}' in target file {resolved_file}",
                            )
                        )

    return violations


def scan_directory(dir_path: Path, check_links: bool = False) -> List[Violation]:
    violations: List[Violation] = []
    if not dir_path.is_dir():
        return violations

    for md_file in sorted(dir_path.rglob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        violations.extend(scan_content_for_forbidden_symbols(content, str(md_file)))
        if check_links:
            violations.extend(scan_markdown_links_and_anchors(content, str(md_file), base_dir=md_file.parent))

    return violations


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit MQL reference documentation for forbidden legacy symbols ([ERR-REF-01]) and link integrity ([EDGE-REF-02])."
    )
    parser.add_argument(
        "--path",
        "-p",
        type=str,
        default=None,
        help="Path to directory or file to audit (defaults to references directory).",
    )
    parser.add_argument(
        "--check-links",
        action="store_true",
        help="Validate markdown links and anchor points for integrity ([EDGE-REF-02]).",
    )
    args = parser.parse_args()

    if args.path:
        target = Path(args.path)
    else:
        script_dir = Path(__file__).resolve().parent
        plugin_root = script_dir.parent
        target = plugin_root / "skills" / "mql4-developer" / "references"

    if not target.exists():
        sys.stderr.write(f"Error: Target path does not exist: {target}\n")
        return 2

    violations: List[Violation] = []
    if target.is_file():
        content = target.read_text(encoding="utf-8")
        violations.extend(scan_content_for_forbidden_symbols(content, str(target)))
        if args.check_links:
            violations.extend(scan_markdown_links_and_anchors(content, str(target), base_dir=target.parent))
    else:
        violations = scan_directory(target, check_links=args.check_links)

    if violations:
        print(f"FAILED: Found {len(violations)} violation(s):")
        for v in violations:
            print(f"  {v}")
        return 1

    print(f"PASSED: Reference suite at {target} is clean (0 violations detected).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
