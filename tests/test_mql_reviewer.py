import json
import os
import re
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("MQL_PLUGIN_ROOT", Path(__file__).resolve().parent.parent))


def audit_mql_code(code: str, file_path: str = "Expert.mq4") -> dict:
    """
    Evaluates MQL source code or diff against the trading safety invariants
    codified in agents/mql-reviewer.md and rules/mql4-rules.md.
    Returns a review report dict with verdict and structured findings.
    """
    findings = []
    lines = code.splitlines()

    for idx, line in enumerate(lines, start=1):
        clean = line.strip()
        # Skip pure comments
        if clean.startswith("//") or clean.startswith("/*") or clean.startswith("*"):
            continue

        # Invariant 1: Two-Step ECN Execution
        # Detect OrderSend with non-zero SL or TP arguments on ECN/market orders
        # OrderSend(symbol, cmd, volume, price, slippage, stoploss, takeprofit, ...)
        order_send_match = re.search(r"OrderSend\s*\([^,]+,[^,]+,[^,]+,[^,]+,[^,]+,\s*([^,\)]+)\s*,\s*([^,\)]+)", clean)
        if order_send_match:
            sl_arg = order_send_match.group(1).strip()
            tp_arg = order_send_match.group(2).strip()
            is_zero_sl = sl_arg in ["0", "0.0", "0.00", "NULL"]
            is_zero_tp = tp_arg in ["0", "0.0", "0.00", "NULL"]
            if not (is_zero_sl and is_zero_tp):
                findings.append({
                    "file": file_path,
                    "lines": f"Line {idx}",
                    "line_number": idx,
                    "invariant": "Two-Step ECN Execution",
                    "severity": "BLOCKER",
                    "explanation": f"OrderSend called with non-zero stop loss ({sl_arg}) or take profit ({tp_arg}). On ECN brokers this triggers error 130 (ERR_INVALID_STOPS).",
                    "remediation": "Submit OrderSend with SL=0.0 and TP=0.0, then attach stops via subsequent OrderModify after fill confirmation.",
                })

        # Invariant 2: Trade Context Serialization (Mutex)
        # Order operations must be preceded by IsTradeContextBusy check
        if any(op in clean for op in ["OrderSend(", "OrderClose(", "OrderDelete("]):
            window = "\n".join(lines[max(0, idx - 15):idx])
            if "IsTradeContextBusy" not in window:
                findings.append({
                    "file": file_path,
                    "lines": f"Line {idx}",
                    "line_number": idx,
                    "invariant": "Trade Context Serialization",
                    "severity": "BLOCKER",
                    "explanation": "Order operation dispatched without acquiring the trade mutex via IsTradeContextBusy() polling. Causes broker error 146 (ERR_TRADE_CONTEXT_BUSY).",
                    "remediation": "Wrap trade operation in a loop polling IsTradeContextBusy() with exponential backoff and RefreshRates().",
                })

        # Invariant 3: Reverse Order Pool Traversal
        # Forward loops over OrdersTotal() skip orders upon deletion/closure
        forward_loop_match = re.search(r"for\s*\(\s*int\s+\w+\s*=\s*0\s*;\s*\w+\s*<\s*OrdersTotal\(\)", clean)
        if forward_loop_match:
            findings.append({
                "file": file_path,
                "lines": f"Line {idx}",
                "line_number": idx,
                "invariant": "Reverse Order Pool Traversal",
                "severity": "BLOCKER",
                "explanation": "Forward loop over OrdersTotal() skips positions due to index renumbering when orders are closed or deleted.",
                "remediation": "Traverse the order pool backwards: for (int i = OrdersTotal() - 1; i >= 0; i--).",
            })

        # Invariant 4: Freeze & Stop Level Proximity
        # OrderModify trailing stop without MODE_FREEZELEVEL check
        if "OrderModify(" in clean:
            window = "\n".join(lines[max(0, idx - 15):idx])
            if "MODE_FREEZELEVEL" not in window and "SYMBOL_TRADE_FREEZE_LEVEL" not in window:
                findings.append({
                    "file": file_path,
                    "lines": f"Line {idx}",
                    "line_number": idx,
                    "invariant": "Freeze & Stop Level Proximity",
                    "severity": "BLOCKER",
                    "explanation": "OrderModify called without verifying that market price is outside MODE_FREEZELEVEL. Causes broker error 145 or 130.",
                    "remediation": "Check MathAbs(current_price - open_price) > freeze_level * Point before attempting OrderModify.",
                })

        # Invariant 6: Return Ticket Validation
        # Capturing return value of OrderSend
        if "OrderSend(" in clean:
            # Check if assigned to an int variable
            has_ticket_assignment = bool(re.search(r"(?:int\s+)?(\w+)\s*=\s*OrderSend\(", clean))
            window = "\n".join(lines[idx - 1:min(len(lines), idx + 8)])
            has_error_check = "< 0" in window or "<= 0" in window or "GetLastError" in window
            if not (has_ticket_assignment and has_error_check):
                findings.append({
                    "file": file_path,
                    "lines": f"Line {idx}",
                    "line_number": idx,
                    "invariant": "Return Ticket Validation",
                    "severity": "BLOCKER",
                    "explanation": "OrderSend return value is not captured or checked for failure (< 0) with GetLastError(). Unverified orders cause silent trading failures.",
                    "remediation": "int ticket = OrderSend(...); if (ticket < 0) { int err = GetLastError(); PrintFormat(\"Error: %d\", err); return false; }",
                })

    verdict = "CHANGES_REQUESTED" if len(findings) > 0 else "APPROVED"

    return {
        "verdict": verdict,
        "findings": findings,
    }


class TestMqlReviewerSubagent(unittest.TestCase):
    """Behavioral tests verifying agents/mql-reviewer.md and rules/mql4-rules.md against [REV-01] and [ERR-REV-01]."""

    def setUp(self):
        self.reviewer_path = PLUGIN_ROOT / "agents" / "mql-reviewer.md"
        self.rules_path = PLUGIN_ROOT / "rules" / "mql4-rules.md"
        self.manifest_path = PLUGIN_ROOT / "plugin.json"

    def test_reviewer_declaration_and_frontmatter_invariants(self):
        self.assertTrue(self.reviewer_path.is_file(), f"Missing reviewer file: {self.reviewer_path}")
        content = self.reviewer_path.read_text(encoding="utf-8")

        self.assertTrue(content.startswith("---"), "mql-reviewer.md must begin with YAML frontmatter")
        parts = content.split("---", 2)
        self.assertGreaterEqual(len(parts), 3, "Frontmatter must be enclosed by --- delimiters")
        fm = parts[1]

        self.assertIn("name: mql-reviewer", fm)
        self.assertIn("subagent: true", fm)
        self.assertIn("tools:", fm)
        self.assertIn("view_file", fm)
        self.assertIn("run_command", fm)
        self.assertIn("send_message", fm)

        with open(self.manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("./agents/mql-reviewer.md", manifest.get("agents", []))
        self.assertIn("./rules/mql4-rules.md", manifest.get("rules", []))

    def test_no_hardcoded_absolute_machine_paths(self):
        """Ensure no personal or host filesystem prefixes leak into reviewer or ruleset files."""
        forbidden_prefixes = [
            "/srv" + "/agy-workspaces/",
            "/mnt" + "/d/profit-system",
            "/home" + "/agyuser",
        ]
        for path in [self.reviewer_path, self.rules_path]:
            content = path.read_text(encoding="utf-8")
            for prefix in forbidden_prefixes:
                self.assertNotIn(
                    prefix,
                    content,
                    f"Forbidden absolute machine path {prefix} found in {path}",
                )

    def test_scenario_REV_01_automated_detection_of_trading_safety_violations(self):
        """[REV-01] The mql-reviewer subagent flags trading safety violations with exact line numbers and corrective code."""
        content = self.reviewer_path.read_text(encoding="utf-8")
        rules_content = self.rules_path.read_text(encoding="utf-8")

        # Must declare Evaluation System seam
        self.assertIn("# Evaluation System", content)

        # 1. Two-Step ECN Execution
        self.assertRegex(
            content,
            r"(?i)ECN.*(?:stoploss\s*=\s*0|SL\s*=\s*0|zero\s+(?:initial\s+)?(?:SL|stops))",
            "Must document ECN requirement for opening with zero initial stops",
        )
        self.assertIn("130", content, "Must cite broker error 130 (ERR_INVALID_STOPS) for ECN direct stops")
        self.assertRegex(
            rules_content,
            r"(?i)Two-Step\s+ECN",
            "mql4-rules.md must specify Two-Step ECN Execution",
        )

        # 2. Trade Context Mutex
        self.assertIn("IsTradeContextBusy", content)
        self.assertIn("146", content, "Must cite broker error 146 (ERR_TRADE_CONTEXT_BUSY)")
        self.assertRegex(
            content,
            r"(?i)backoff",
            "Must specify exponential backoff for trade context mutex polling",
        )
        self.assertIn("IsTradeContextBusy", rules_content)

        # 3. Reverse Order Pool Traversal
        self.assertRegex(
            content,
            r"OrdersTotal\(\)\s*-\s*1",
            "Must mandate reverse loop iteration from OrdersTotal() - 1 down to 0",
        )
        self.assertIn("RefreshRates", content, "Must mandate RefreshRates() call in closure loop")
        self.assertRegex(
            rules_content,
            r"OrdersTotal\(\)\s*-\s*1",
            "mql4-rules.md must mandate reverse loop traversal",
        )

        # 4. Freeze & Stop Level Proximity
        self.assertIn("MODE_FREEZELEVEL", content)
        self.assertIn("MODE_STOPLEVEL", content)
        self.assertIn("MODE_FREEZELEVEL", rules_content)
        self.assertIn("MODE_STOPLEVEL", rules_content)

        # 5. Epsilon-Safe Lot Sizing
        self.assertIn("MODE_LOTSTEP", content)
        self.assertRegex(
            content,
            r"(?i)epsilon",
            "Must mandate epsilon offset to prevent IEEE-754 floor truncation",
        )
        self.assertIn("MODE_LOTSTEP", rules_content)

        # 6. Exact reporting contract
        self.assertRegex(content, r"(?i)file", "Reviewer contract must mandate reporting file path")
        self.assertRegex(content, r"(?i)line", "Reviewer contract must mandate reporting line numbers")
        self.assertRegex(content, r"(?i)invariant", "Reviewer contract must mandate citing violated invariant")
        self.assertRegex(content, r"(?i)remediation", "Reviewer contract must mandate actionable remediation")

    def test_scenario_ERR_REV_01_rejection_of_pull_request_diffs_exhibiting_trading_safety_regressions(self):
        """[ERR-REV-01] Pull request diffs exhibiting trading safety regressions or unverified orders receive CHANGES_REQUESTED."""
        content = self.reviewer_path.read_text(encoding="utf-8")
        rules_content = self.rules_path.read_text(encoding="utf-8")

        self.assertIn("CHANGES_REQUESTED", content)
        self.assertIn("APPROVED", content)

        # Return ticket verification invariant
        self.assertRegex(
            content,
            r"(?i)OrderSend.*(?:ticket|< 0|validation|GetLastError)",
            "mql-reviewer must mandate validating OrderSend return ticket",
        )
        self.assertRegex(
            rules_content,
            r"(?i)OrderSend.*(?:ticket|< 0|return\s+ticket|GetLastError)",
            "mql4-rules.md must specify return ticket validation invariant",
        )

        self.assertRegex(
            content,
            r"(?i)unverified\s+order",
            "Reviewer must treat unverified orders as review-blocking safety violations",
        )
        self.assertRegex(
            content,
            r"(?i)regression",
            "Reviewer must explicitly flag trading safety regressions with CHANGES_REQUESTED",
        )

    def test_scenario_REV_01_and_ERR_REV_01_diff_audit_heuristics(self):
        """Audits actual MQL snippets against all trading safety invariants, verifying CHANGES_REQUESTED vs APPROVED."""

        # 1. Unprotected ECN Stops
        ecn_code = (
            "void OnTick() {\n"
            "    while(IsTradeContextBusy()) Sleep(100);\n"
            "    int ticket = OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, Ask - 50*Point, Ask + 100*Point);\n"
            "    if (ticket < 0) PrintFormat(\"Error: %d\", GetLastError());\n"
            "}\n"
        )
        res = audit_mql_code(ecn_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Two-Step ECN Execution" for f in res["findings"]))
        ecn_finding = next(f for f in res["findings"] if f["invariant"] == "Two-Step ECN Execution")
        self.assertEqual(ecn_finding["lines"], "Line 3")
        self.assertIn("130", ecn_finding["explanation"])
        self.assertIn("OrderModify", ecn_finding["remediation"])

        # 2. Missing Trade Mutex
        no_mutex_code = (
            "void OnTick() {\n"
            "    int ticket = OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0.0, 0.0);\n"
            "    if (ticket < 0) PrintFormat(\"Error: %d\", GetLastError());\n"
            "}\n"
        )
        res = audit_mql_code(no_mutex_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Trade Context Serialization" for f in res["findings"]))
        mutex_finding = next(f for f in res["findings"] if f["invariant"] == "Trade Context Serialization")
        self.assertEqual(mutex_finding["lines"], "Line 2")
        self.assertIn("146", mutex_finding["explanation"])

        # 3. Forward Loop Order Pool Traversal
        forward_loop_code = (
            "void CloseAll() {\n"
            "    for (int i = 0; i < OrdersTotal(); i++) {\n"
            "        if (OrderSelect(i, SELECT_BY_POS)) {\n"
            "            OrderClose(OrderTicket(), OrderLots(), Bid, 3);\n"
            "        }\n"
            "    }\n"
            "}\n"
        )
        res = audit_mql_code(forward_loop_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Reverse Order Pool Traversal" for f in res["findings"]))
        loop_finding = next(f for f in res["findings"] if f["invariant"] == "Reverse Order Pool Traversal")
        self.assertEqual(loop_finding["lines"], "Line 2")
        self.assertIn("OrdersTotal() - 1", loop_finding["remediation"])

        # 4. Trailing Stop lacking Freeze Level Check
        missing_freeze_code = (
            "void TrailOrder(int ticket, double new_sl) {\n"
            "    OrderModify(ticket, OrderOpenPrice(), new_sl, OrderTakeProfit(), 0);\n"
            "}\n"
        )
        res = audit_mql_code(missing_freeze_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Freeze & Stop Level Proximity" for f in res["findings"]))
        freeze_finding = next(f for f in res["findings"] if f["invariant"] == "Freeze & Stop Level Proximity")
        self.assertEqual(freeze_finding["lines"], "Line 2")
        self.assertIn("Point", freeze_finding["remediation"])

        # 5. Unverified OrderSend Ticket
        unverified_code = (
            "void OpenTrade() {\n"
            "    while(IsTradeContextBusy()) Sleep(100);\n"
            "    OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0.0, 0.0);\n"
            "}\n"
        )
        res = audit_mql_code(unverified_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Return Ticket Validation" for f in res["findings"]))
        unverified_finding = next(f for f in res["findings"] if f["invariant"] == "Return Ticket Validation")
        self.assertEqual(unverified_finding["lines"], "Line 3")
        self.assertIn("GetLastError", unverified_finding["remediation"])

        # 6. Fully Compliant Code
        compliant_code = (
            "void SafeTrade() {\n"
            "    while(IsTradeContextBusy()) Sleep(100);\n"
            "    RefreshRates();\n"
            "    int ticket = OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0.0, 0.0);\n"
            "    if (ticket < 0) {\n"
            "        PrintFormat(\"Error: %d\", GetLastError());\n"
            "        return;\n"
            "    }\n"
            "}\n"
        )
        res = audit_mql_code(compliant_code)
        self.assertEqual(res["verdict"], "APPROVED")
        self.assertEqual(len(res["findings"]), 0)


if __name__ == "__main__":
    unittest.main()
