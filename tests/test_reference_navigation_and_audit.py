import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))

CANDIDATE_SKILL_DIRS = [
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


def get_skill_dirs():
    dirs = []
    seen = set()
    for d in CANDIDATE_SKILL_DIRS:
        resolved = d.resolve()
        if resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            dirs.append(resolved)
    return dirs


class TestReferenceNavigationAndAudit(unittest.TestCase):
    """TDD tests enforcing REF-03 and ERR-REF-01 for MQL developer navigation and static audit."""

    def test_scenario_REF_03_skill_navigation_index_and_relative_paths(self):
        """[REF-03] SKILL.md provides navigation index pointing to reference modules with valid relative paths and glossary/ADR links."""
        skill_dirs = get_skill_dirs()
        self.assertTrue(len(skill_dirs) > 0, "No skill directories found")

        for skill_dir in skill_dirs:
            skill_md = skill_dir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"SKILL.md missing at {skill_md}")
            content = skill_md.read_text(encoding="utf-8")

            self.assertIn("## Quick Reference Navigation", content, f"{skill_md} must contain '## Quick Reference Navigation'")

            for ref_name in EXPECTED_FILES:
                rel_path = f"references/{ref_name}"
                self.assertIn(f"]({rel_path})", content, f"Navigation index in {skill_md} must link to {rel_path}")
                target_file = (skill_dir / rel_path).resolve()
                self.assertTrue(target_file.is_file(), f"Linked reference file does not exist: {target_file}")

            self.assertTrue(
                re.search(r"\[.*?\]\((.*?GLOSSARY\.md)\)", content) is not None,
                f"{skill_md} must contain link to GLOSSARY.md",
            )
            self.assertTrue(
                re.search(r"\[.*?\]\((.*?docs/adr/.*?\.md)\)", content) is not None,
                f"{skill_md} must contain link to ADRs in docs/adr/",
            )

            for match in re.finditer(r"\[.*?\]\(([^)#]+\.md)(?:#[^)]*)?\)", content):
                link_target = match.group(1)
                if link_target.startswith("http://") or link_target.startswith("https://"):
                    continue
                resolved_target = (skill_dir / link_target).resolve()
                self.assertTrue(
                    resolved_target.exists(),
                    f"Broken markdown link in {skill_md}: '{link_target}' resolves to non-existent {resolved_target}",
                )

    def test_scenario_REF_03_references_bidirectional_links_to_glossary_and_adrs(self):
        """[REF-03] Each reference file maintains bi-directional links back to GLOSSARY.md, ADRs, and SKILL.md."""
        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            ref_dir = skill_dir / "references"
            for ref_name in EXPECTED_FILES:
                ref_path = ref_dir / ref_name
                self.assertTrue(ref_path.is_file(), f"Reference file missing: {ref_path}")
                content = ref_path.read_text(encoding="utf-8")

                self.assertTrue(
                    re.search(r"\[.*?\]\((.*?SKILL\.md)\)", content) is not None,
                    f"{ref_name} in {ref_dir} must link back to SKILL.md",
                )

                self.assertTrue(
                    re.search(r"\[.*?\]\((.*?GLOSSARY\.md)\)", content) is not None,
                    f"{ref_name} in {ref_dir} must maintain bi-directional link to GLOSSARY.md",
                )

                self.assertTrue(
                    re.search(r"\[.*?\]\((.*?docs/adr/.*?\.md)\)", content) is not None,
                    f"{ref_name} in {ref_dir} must maintain bi-directional link to ADRs in docs/adr/",
                )

                for match in re.finditer(r"\[.*?\]\(([^)#]+\.md)(?:#[^)]*)?\)", content):
                    link_target = match.group(1)
                    if link_target.startswith("http://") or link_target.startswith("https://"):
                        continue
                    resolved_target = (ref_dir / link_target).resolve()
                    self.assertTrue(
                        resolved_target.exists(),
                        f"Broken markdown link in {ref_path}: '{link_target}' resolves to non-existent {resolved_target}",
                    )

    def test_scenario_ERR_REF_01_scanner_detects_marketinfo(self):
        """[ERR-REF-01] Automated static scanner detects forbidden legacy MarketInfo and reports line number."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        bad_code = """
        void CheckSpread() {
            double spread = MarketInfo(Symbol(), MODE_SPREAD);
            Print("Spread is: ", spread);
        }
        """
        violations = scan_content_for_forbidden_symbols(bad_code, "test_file.md")
        self.assertTrue(len(violations) > 0, "Scanner must detect MarketInfo")
        self.assertTrue(any("MarketInfo" in v.symbol for v in violations))
        self.assertEqual(violations[0].line, 3)

    def test_scenario_ERR_REF_01_scanner_detects_marketinfo_whitespace_variations(self):
        """[ERR-REF-01] Scanner detects MarketInfo invocation across varied whitespace formats."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        snippets = [
            "double spread = MarketInfo (Symbol(), MODE_SPREAD);",
            "double ask = MarketInfo\t(Symbol(), MODE_ASK);",
            "double point = MarketInfo  (Symbol(), MODE_POINT);",
        ]
        for s in snippets:
            violations = scan_content_for_forbidden_symbols(s, "snippet.md")
            self.assertEqual(len(violations), 1, f"Failed to detect MarketInfo in: {s}")
            self.assertEqual(violations[0].symbol, "MarketInfo")

    def test_scenario_ERR_REF_01_scanner_detects_delete_this(self):
        """[ERR-REF-01] Automated static scanner detects forbidden delete &this; and reports line number."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        bad_code = """
        class CNode {
            void Destroy() {
                delete &this;
            }
        };
        """
        violations = scan_content_for_forbidden_symbols(bad_code, "test_file.md")
        self.assertTrue(len(violations) > 0, "Scanner must detect delete &this;")
        self.assertTrue(any("delete &this" in v.symbol for v in violations))
        self.assertEqual(violations[0].line, 4)

    def test_scenario_ERR_REF_01_scanner_detects_delete_this_formatting_variations(self):
        """[ERR-REF-01] Scanner detects delete &this with arbitrary spacing and parenthetical expressions."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        variations = [
            "delete  &this;",
            "delete & this;",
            "delete &(this);",
            "delete & (this);",
            "delete&this;",
        ]
        for var in variations:
            violations = scan_content_for_forbidden_symbols(var, "snippet.md")
            self.assertEqual(len(violations), 1, f"Failed to detect delete &this in: {var}")
            self.assertEqual(violations[0].symbol, "delete &this")

    def test_scenario_ERR_REF_01_scanner_detects_unchecked_ordersend(self):
        """[ERR-REF-01] Automated static scanner detects unchecked OrderSend and reports line number."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        bad_code = """
        void ExecuteTrade() {
            // Unchecked bare OrderSend
            OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0, 0, "test", 0, 0, clrGreen);
        }
        """
        violations = scan_content_for_forbidden_symbols(bad_code, "test_file.md")
        self.assertTrue(len(violations) > 0, "Scanner must detect unchecked OrderSend")
        self.assertTrue(any("OrderSend" in v.symbol for v in violations))
        self.assertEqual(violations[0].line, 4)

    def test_scenario_ERR_REF_01_scanner_detects_unchecked_ordersend_in_statement_body(self):
        """[ERR-REF-01] Scanner rejects unchecked OrderSend invocations following if and while conditions."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        bad_if = 'if (signal) OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0, 0, "test", 0, 0, clrGreen);'
        violations_if = scan_content_for_forbidden_symbols(bad_if, "bad_if.md")
        self.assertEqual(len(violations_if), 1, "Must detect unchecked OrderSend inside if-statement body")
        self.assertEqual(violations_if[0].symbol, "OrderSend")

        bad_while = 'while (retries-- > 0) OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0, 0, "test", 0, 0, clrGreen);'
        violations_while = scan_content_for_forbidden_symbols(bad_while, "bad_while.md")
        self.assertEqual(len(violations_while), 1, "Must detect unchecked OrderSend inside while-statement body")
        self.assertEqual(violations_while[0].symbol, "OrderSend")

    def test_scenario_ERR_REF_01_scanner_accepts_checked_ordersend(self):
        """[ERR-REF-01] Automated static scanner allows checked OrderSend where return value is captured and validated."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        good_code = """
        void ExecuteTrade() {
            const int ticket = OrderSend(symbol, cmd, volume, openPrice, slippage, 0.0, 0.0, comment, magic, 0, clrNONE);
            if(ticket < 0)
            {
               PrintFormat("Error: %d", GetLastError());
               return;
            }
        }
        """
        violations = scan_content_for_forbidden_symbols(good_code, "good_file.md")
        self.assertEqual(violations, [], "Scanner should not flag checked OrderSend")

    def test_scenario_ERR_REF_01_scanner_accepts_checked_ordersend_complex_expressions(self):
        """[ERR-REF-01] Scanner allows checked OrderSend in casts, grouped evaluations, conditions, and multiline assignments."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        cases = [
            "const int ticket = (int)OrderSend(symbol, cmd, volume, openPrice, slippage, 0.0, 0.0, comment, magic, 0, clrNONE);",
            "bool res = (OrderSend(symbol, cmd, volume, openPrice, slippage, 0.0, 0.0, comment, magic, 0, clrNONE) > 0);",
            "if (OrderSend(symbol, cmd, volume, openPrice, slippage, 0.0, 0.0, comment, magic, 0, clrNONE) < 0) return false;",
            "return OrderSend(symbol, cmd, volume, openPrice, slippage, 0.0, 0.0, comment, magic, 0, clrNONE);",
            "int ticket;\nticket =\n    OrderSend(symbol, cmd, volume, openPrice, slippage, 0.0, 0.0, comment, magic, 0, clrNONE);",
        ]
        for c in cases:
            violations = scan_content_for_forbidden_symbols(c, "valid_expression.md")
            self.assertEqual(violations, [], f"Falsely flagged valid checked OrderSend construct: {c}")

    def test_scenario_ERR_REF_01_scanner_detects_forbidden_symbols_in_markdown_tables(self):
        """[ERR-REF-01] Scanner validates markdown table rows and catches prohibited code calls embedded in table cells."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        table_with_marketinfo = "| Symbol Query | double spread = MarketInfo(Symbol(), MODE_SPREAD); |"
        v1 = scan_content_for_forbidden_symbols(table_with_marketinfo, "table.md")
        self.assertEqual(len(v1), 1, "Must detect MarketInfo embedded in table row")

        table_with_ordersend = '| Buy Operation | OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0, 0, "test", 0, 0, clrGreen); |'
        v2 = scan_content_for_forbidden_symbols(table_with_ordersend, "table.md")
        self.assertEqual(len(v2), 1, "Must detect unchecked OrderSend embedded in table row")

    def test_scenario_ERR_REF_01_scanner_rejects_trailing_comment_deprecation_masking(self):
        """[ERR-REF-01] Scanner rejects trailing comment keywords masking actual forbidden code statements."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        masked_marketinfo = "double s = MarketInfo(Symbol(), MODE_SPREAD); // instead of MarketInfo"
        v1 = scan_content_for_forbidden_symbols(masked_marketinfo, "test.md")
        self.assertEqual(len(v1), 1, "Trailing comment with deprecation keyword must not mask MarketInfo statement")

        masked_delete = "delete &this; // do not use delete &this"
        v2 = scan_content_for_forbidden_symbols(masked_delete, "test.md")
        self.assertEqual(len(v2), 1, "Trailing comment with deprecation keyword must not mask delete &this statement")

    def test_scenario_ERR_REF_01_scanner_permits_postfixed_deprecation_explanations(self):
        """[ERR-REF-01] Scanner permits documentation prose where deprecation keywords appear after symbol names."""
        from scripts.audit_references import scan_content_for_forbidden_symbols

        prose = [
            "`delete &this;` is forbidden because it corrupts memory.",
            "`MarketInfo()` is deprecated in Build 600+.",
            "Never use MarketInfo(Symbol(), MODE_ASK) in Build 600+.",
        ]
        for p in prose:
            v = scan_content_for_forbidden_symbols(p, "doc.md")
            self.assertEqual(v, [], f"Falsely flagged valid documentation prose: {p}")

    def test_scenario_ERR_REF_01_reference_suite_clean_of_forbidden_symbols(self):
        """[ERR-REF-01] Scans all production reference documentation files to ensure zero forbidden legacy symbols."""
        from scripts.audit_references import scan_directory

        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            ref_dir = skill_dir / "references"
            violations = scan_directory(ref_dir)
            self.assertEqual(
                violations,
                [],
                f"Reference suite at {ref_dir} contains forbidden legacy symbols: {violations}",
            )

    def test_audit_cli_script_execution(self):
        """[ERR-REF-01] Verifies CLI execution of scripts/audit-references.py returns exit code 0 on clean repo and exit 1 on violations."""
        script_path = PLUGIN_ROOT / "scripts" / "audit_references.py"
        self.assertTrue(script_path.is_file(), f"Audit script missing at {script_path}")

        ref_dir = PLUGIN_ROOT / "skills" / "mql4-developer" / "references"
        result = subprocess.run(
            [sys.executable, str(script_path), "--path", str(ref_dir)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, f"audit_references.py failed on references: {result.stderr}\n{result.stdout}")

        with tempfile.TemporaryDirectory() as tmpdir:
            bad_file = Path(tmpdir) / "bad.md"
            bad_file.write_text("void Test() {\n  MarketInfo(Symbol(), MODE_ASK);\n}\n", encoding="utf-8")

            bad_result = subprocess.run(
                [sys.executable, str(script_path), "--path", tmpdir],
                capture_output=True,
                text=True,
            )
            self.assertEqual(bad_result.returncode, 1, "audit_references.py should return exit code 1 on violations")
            self.assertIn("bad.md:2", bad_result.stdout + bad_result.stderr)
            self.assertIn("MarketInfo", bad_result.stdout + bad_result.stderr)

    def test_scenario_EDGE_REF_02_all_progressive_disclosure_links_and_anchors_resolve(self):
        """[EDGE-REF-02] All progressive disclosure links in SKILL.md and reference documents resolve to valid file targets and existing anchors."""
        from scripts.audit_references import scan_markdown_links_and_anchors

        skill_dirs = get_skill_dirs()
        self.assertTrue(len(skill_dirs) > 0, "No skill directories found")

        for skill_dir in skill_dirs:
            skill_md = skill_dir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"SKILL.md missing at {skill_md}")
            content = skill_md.read_text(encoding="utf-8")
            violations = scan_markdown_links_and_anchors(content, str(skill_md), base_dir=skill_dir)
            self.assertEqual(
                violations,
                [],
                f"Link/anchor violations detected in {skill_md}: {[str(v) for v in violations]}",
            )

            ref_dir = skill_dir / "references"
            for ref_name in EXPECTED_FILES:
                ref_path = ref_dir / ref_name
                self.assertTrue(ref_path.is_file(), f"Reference missing at {ref_path}")
                ref_content = ref_path.read_text(encoding="utf-8")
                ref_violations = scan_markdown_links_and_anchors(ref_content, str(ref_path), base_dir=ref_dir)
                self.assertEqual(
                    ref_violations,
                    [],
                    f"Link/anchor violations detected in {ref_path}: {[str(v) for v in ref_violations]}",
                )

    def test_scenario_EDGE_REF_02_broken_link_detection(self):
        """[EDGE-REF-02] Scanner flags relative links pointing to non-existent markdown files as verification failure."""
        from scripts.audit_references import scan_markdown_links_and_anchors

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            test_doc = base / "doc.md"
            test_doc.write_text(
                "# Title\n\n[Valid](./doc.md)\n[Missing](./nonexistent.md)\n",
                encoding="utf-8",
            )
            violations = scan_markdown_links_and_anchors(
                test_doc.read_text(encoding="utf-8"),
                str(test_doc),
                base_dir=base,
            )
            self.assertEqual(len(violations), 1)
            self.assertIn("nonexistent.md", violations[0].message)
            self.assertEqual(violations[0].line, 4)

    def test_scenario_EDGE_REF_02_missing_anchor_detection(self):
        """[EDGE-REF-02] Scanner flags relative links pointing to non-existent anchors in target file or locally."""
        from scripts.audit_references import scan_markdown_links_and_anchors

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            target = base / "target.md"
            target.write_text("# Target Section\n\nContent here.\n", encoding="utf-8")

            source = base / "source.md"
            source.write_text(
                "# Source\n\n[Good Target](target.md#target-section)\n[Bad Target Anchor](target.md#ghost-heading)\n[Bad Local Anchor](#ghost-local)\n",
                encoding="utf-8",
            )
            violations = scan_markdown_links_and_anchors(
                source.read_text(encoding="utf-8"),
                str(source),
                base_dir=base,
            )
            self.assertEqual(len(violations), 2)
            self.assertTrue(any("ghost-heading" in v.message for v in violations))
            self.assertTrue(any("ghost-local" in v.message for v in violations))

    def test_scenario_EDGE_REF_02_glossary_anchor_validation_and_missing_term_detection(self):
        """[EDGE-REF-02] Scanner validates glossary term anchors and flags missing glossary anchors as verification failure."""
        from scripts.audit_references import scan_markdown_links_and_anchors

        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            ref_dir = skill_dir / "references"
            glossary_path = (ref_dir / "../../../GLOSSARY.md").resolve()
            self.assertTrue(glossary_path.is_file(), f"Glossary missing at {glossary_path}")

            with tempfile.TemporaryDirectory() as tmpdir:
                base = Path(tmpdir)
                valid_doc = f"# Test\n\n[EA]({glossary_path}#expert-advisor-ea)\n"
                v_valid = scan_markdown_links_and_anchors(valid_doc, str(base / "valid.md"), base_dir=base)
                self.assertEqual(v_valid, [], f"Valid glossary anchor flagged unexpectedly: {v_valid}")

                invalid_doc = f"# Test\n\n[Fake]({glossary_path}#non-existent-trading-term)\n"
                v_invalid = scan_markdown_links_and_anchors(invalid_doc, str(base / "invalid.md"), base_dir=base)
                self.assertEqual(len(v_invalid), 1, "Missing glossary anchor must be flagged as a verification failure")
                self.assertIn("non-existent-trading-term", v_invalid[0].message)

    def test_scenario_EDGE_REF_02_seam_target_references_anchor_resolves(self):
        """[EDGE-REF-02] Architectural seam skills/mql4-developer/references/mql4-core.md#references resolves cleanly."""
        from scripts.audit_references import scan_markdown_links_and_anchors

        skill_dirs = get_skill_dirs()
        for skill_dir in skill_dirs:
            mql4_core = skill_dir / "references" / "mql4-core.md"
            self.assertTrue(mql4_core.is_file(), f"mql4-core.md missing at {mql4_core}")

            with tempfile.TemporaryDirectory() as tmpdir:
                base = Path(tmpdir)
                test_doc = f"# Test\n\n[Core References]({mql4_core}#references)\n"
                violations = scan_markdown_links_and_anchors(test_doc, str(base / "test.md"), base_dir=base)
                self.assertEqual(
                    violations,
                    [],
                    f"Architectural seam {mql4_core}#references failed anchor resolution: {violations}",
                )

    def test_scenario_EDGE_REF_02_cli_check_links_execution(self):
        """[EDGE-REF-02] CLI audit script execution with --check-links validates repository links and returns exit code 0."""
        script_path = PLUGIN_ROOT / "scripts" / "audit_references.py"
        self.assertTrue(script_path.is_file(), f"Audit script missing at {script_path}")

        skill_dir = PLUGIN_ROOT / "skills" / "mql4-developer"
        result = subprocess.run(
            [sys.executable, str(script_path), "--path", str(skill_dir), "--check-links"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"audit_references.py --check-links failed: {result.stderr}\n{result.stdout}",
        )


if __name__ == "__main__":
    unittest.main()
