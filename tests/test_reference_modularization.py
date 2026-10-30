import os
import re
import unittest
from pathlib import Path

# Resolve candidates for plugin root and references directories dynamically
PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))

CANDIDATE_DIRS = [
    PLUGIN_ROOT / "skills" / "mql4-developer",
    Path.cwd() / "skills" / "mql4-developer",
    Path.cwd() / ".agents" / "skills" / "mql4-developer",
]

EXPECTED_FILES = {
    "mql4-core.md",
    "trading-operations.md",
    "indicators-and-ui.md",
    "external-communication.md",
    "backtesting-simulation.md",
}

LEGACY_FILES = {
    "architecture-patterns.md",
    "backtesting.md",
    "mql4-reference.md",
    "mql5-reference.md",
    "security-licensing.md",
}


def get_skill_dirs():
    dirs = []
    seen = set()
    for d in CANDIDATE_DIRS:
        resolved = d.resolve()
        if resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            dirs.append(resolved)
    return dirs


class TestReferenceModularization(unittest.TestCase):
    """TDD tests enforcing REF-01 and REF-02 for MQL developer Tier 3 references."""

    def test_scenario_REF_01_exactly_five_bounded_references_exist(self):
        skill_dirs = get_skill_dirs()
        self.assertTrue(len(skill_dirs) > 0, "No skill directories found")

        for skill_dir in skill_dirs:
            ref_dir = skill_dir / "references"
            self.assertTrue(ref_dir.is_dir(), f"References directory missing at {ref_dir}")

            md_files = {p.name for p in ref_dir.glob("*.md")}
            self.assertEqual(
                md_files,
                EXPECTED_FILES,
                f"Reference directory at {ref_dir} must contain exactly {EXPECTED_FILES}, found: {md_files}",
            )

            # Ensure none of the legacy sprawl files remain
            for legacy in LEGACY_FILES:
                self.assertNotIn(
                    legacy,
                    md_files,
                    f"Legacy reference file '{legacy}' should have been modularized/removed in {ref_dir}",
                )

    def test_scenario_REF_01_frontmatter_and_toc_and_concise_length(self):
        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            ref_dir = skill_dir / "references"
            for filename in EXPECTED_FILES:
                file_path = ref_dir / filename
                if not file_path.is_file():
                    continue

                content = file_path.read_text(encoding="utf-8")
                lines = content.splitlines()

                # Frontmatter check
                self.assertTrue(
                    content.startswith("---"),
                    f"{filename} in {ref_dir} must start with YAML frontmatter delimiter '---'",
                )
                self.assertIn(
                    "\ntitle:",
                    content,
                    f"{filename} in {ref_dir} frontmatter must declare 'title:'",
                )

                # TOC check
                self.assertTrue(
                    re.search(r"##\s+(?:Table of Contents|Contents)", content, re.IGNORECASE) is not None,
                    f"{filename} in {ref_dir} must contain a 'Table of Contents' section",
                )

                # Concise line count check (bounded between 80 and 1500 lines)
                self.assertGreater(
                    len(lines),
                    80,
                    f"{filename} in {ref_dir} is too short ({len(lines)} lines) to be comprehensive",
                )
                self.assertLess(
                    len(lines),
                    1500,
                    f"{filename} in {ref_dir} exceeds concise threshold ({len(lines)} lines)",
                )

    def test_scenario_REF_01_no_duplicate_class_implementations(self):
        """Verify no duplicate class definitions are duplicated across reference files."""
        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            ref_dir = skill_dir / "references"
            class_declarations = {}
            for filename in EXPECTED_FILES:
                file_path = ref_dir / filename
                if not file_path.is_file():
                    continue
                content = file_path.read_text(encoding="utf-8")
                # Find class declarations e.g. "class CTradeManager" or "class CJsonHelper"
                matches = re.findall(r"class\s+([A-Za-z0-9_]+)\s*\{", content)
                for cls in matches:
                    if cls not in class_declarations:
                        class_declarations[cls] = []
                    class_declarations[cls].append(filename)

            duplicates = {cls: files for cls, files in class_declarations.items() if len(files) > 1}
            self.assertEqual(
                duplicates,
                {},
                f"Found duplicated class implementations across references in {ref_dir}: {duplicates}",
            )

    def test_scenario_REF_02_elimination_of_legacy_bugs(self):
        """Assert purge of MarketInfo, delete &this, %d on tickets, and verify stoplevel/freezelevel."""
        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            ref_dir = skill_dir / "references"
            for filename in EXPECTED_FILES:
                file_path = ref_dir / filename
                if not file_path.is_file():
                    continue

                content = file_path.read_text(encoding="utf-8")
                lines = content.splitlines()

                # 1. Zero MarketInfo calls (must use SymbolInfo*)
                marketinfo_matches = [
                    (i + 1, line)
                    for i, line in enumerate(lines)
                    if "MarketInfo(" in line and not line.strip().startswith("//") and not line.strip().startswith("*")
                ]
                self.assertEqual(
                    marketinfo_matches,
                    [],
                    f"Forbidden legacy MarketInfo found in {filename} at lines: {marketinfo_matches}",
                )

                # 2. Zero 'delete &this;'
                delete_this_matches = [
                    (i + 1, line)
                    for i, line in enumerate(lines)
                    if "delete &this" in line
                ]
                self.assertEqual(
                    delete_this_matches,
                    [],
                    f"Fatal bug 'delete &this' found in {filename} at lines: {delete_this_matches}",
                )

                # 3. No %d format specifier used with ticket or pass
                bad_ticket_format = []
                for i, line in enumerate(lines):
                    # Check PrintFormat or StringFormat formatting tickets or pass with %d
                    if "PrintFormat" in line or "StringFormat" in line:
                        if re.search(r"(?:ticket|pass|order|deal)\s*(?:#|:|=|\s+)\s*%d", line, re.IGNORECASE):
                            bad_ticket_format.append((i + 1, line))
                self.assertEqual(
                    bad_ticket_format,
                    [],
                    f"Format string %d on 64-bit ticket/pass found in {filename} at lines: {bad_ticket_format}",
                )

            # 4. Check trading operations specifically for freezelevel and stoplevel
            trading_file = ref_dir / "trading-operations.md"
            if trading_file.is_file():
                trading_content = trading_file.read_text(encoding="utf-8")
                self.assertIn(
                    "FREEZELEVEL",
                    trading_content,
                    "trading-operations.md must check FREEZELEVEL / SYMBOL_TRADE_FREEZE_LEVEL",
                )
                self.assertIn(
                    "STOPLEVEL",
                    trading_content,
                    "trading-operations.md must check STOPLEVEL / SYMBOL_TRADE_STOPS_LEVEL",
                )

    def test_navigation_table_in_skill_markdown(self):
        """Verify SKILL.md navigation table references exactly the 5 modular references."""
        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            skill_md = skill_dir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"SKILL.md missing at {skill_md}")
            content = skill_md.read_text(encoding="utf-8")

            # Must link to all 5 expected files
            for expected in EXPECTED_FILES:
                self.assertIn(
                    f"references/{expected}",
                    content,
                    f"SKILL.md at {skill_md} must reference 'references/{expected}'",
                )

            # Must NOT link to legacy files
            for legacy in LEGACY_FILES:
                self.assertNotIn(
                    f"references/{legacy}",
                    content,
                    f"SKILL.md at {skill_md} must not reference legacy file 'references/{legacy}'",
                )


if __name__ == "__main__":
    unittest.main()
