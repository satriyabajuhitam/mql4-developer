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


def scan_directory(dir_path: Path) -> List[Violation]:
    violations: List[Violation] = []
    if not dir_path.is_dir():
        return violations

    for md_file in sorted(dir_path.rglob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        violations.extend(scan_content_for_forbidden_symbols(content, str(md_file)))

    return violations


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit MQL reference documentation for forbidden legacy symbols ([ERR-REF-01])."
    )
    parser.add_argument(
        "--path",
        "-p",
        type=str,
        default=None,
        help="Path to directory or file to audit (defaults to references directory).",
    )
    args = parser.parse_args()

    if args.path:
        target = Path(args.path)
    else:
        script_dir = Path(__file__).resolve().parent
        plugin_root = script_dir.parent
        target = plugin_root / "skills" / "mql-developer" / "references"

    if not target.exists():
        sys.stderr.write(f"Error: Target path does not exist: {target}\n")
        return 2

    violations: List[Violation] = []
    if target.is_file():
        content = target.read_text(encoding="utf-8")
        violations = scan_content_for_forbidden_symbols(content, str(target))
    else:
        violations = scan_directory(target)

    if violations:
        print(f"FAILED: Found {len(violations)} forbidden symbol violation(s):")
        for v in violations:
            print(f"  {v}")
        return 1

    print(f"PASSED: Reference suite at {target} is clean (0 forbidden symbols detected).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
