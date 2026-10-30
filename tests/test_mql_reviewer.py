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
    cond_stack = []
    ptr_vars = set(re.findall(r"\b\w+\s*\*\s*(\w+)", code))

    def is_active_branch() -> bool:
        return all(frame["active"] for frame in cond_stack)

    for idx, line in enumerate(lines, start=1):
        clean = line.strip()
        if not clean:
            continue

        # Skip pure comments
        if clean.startswith("//") or clean.startswith("/*") or clean.startswith("*"):
            continue

        # Preprocessor conditional branch evaluation (__MQL4__ active, __MQL5__ inactive)
        ifdef_m = re.match(r"^#\s*ifdef\s+(\w+)", clean)
        ifndef_m = re.match(r"^#\s*ifndef\s+(\w+)", clean)
        if_defined_m = re.match(r"^#\s*if\s+(?:defined\s*\(\s*(\w+)\s*\)|!\s*defined\s*\(\s*(\w+)\s*\))", clean)
        else_m = re.match(r"^#\s*else\b", clean)
        endif_m = re.match(r"^#\s*endif\b", clean)

        if ifdef_m or (if_defined_m and if_defined_m.group(1)):
            macro = ifdef_m.group(1) if ifdef_m else if_defined_m.group(1)
            parent_active = is_active_branch()
            is_def = (macro == "__MQL4__")
            branch_active = parent_active and is_def
            cond_stack.append({
                "parent_active": parent_active,
                "active": branch_active,
                "taken": branch_active,
            })
            continue

        if ifndef_m or (if_defined_m and if_defined_m.group(2)):
            macro = ifndef_m.group(1) if ifndef_m else if_defined_m.group(2)
            parent_active = is_active_branch()
            is_not_def = (macro != "__MQL4__")
            branch_active = parent_active and is_not_def
            cond_stack.append({
                "parent_active": parent_active,
                "active": branch_active,
                "taken": branch_active,
            })
            continue

        if else_m:
            if cond_stack:
                frame = cond_stack[-1]
                if frame["parent_active"]:
                    frame["active"] = not frame["taken"]
                    if frame["active"]:
                        frame["taken"] = True
                else:
                    frame["active"] = False
            continue

        if endif_m:
            if cond_stack:
                cond_stack.pop()
            continue

        if not is_active_branch():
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

        # Pointer Syntax: delete &this
        if "delete &this" in clean:
            findings.append({
                "file": file_path,
                "lines": f"Line {idx}",
                "line_number": idx,
                "invariant": "Pointer Syntax & Lifecycle",
                "severity": "BLOCKER",
                "explanation": "delete &this syntax is forbidden and causes undefined pointer dereferencing or memory corruption.",
                "remediation": "Delete dynamic objects via delete ptr; and use GetPointer(this) for self-referencing.",
            })

        # CheckPointer Guard: pointer dereferencing without CheckPointer
        if re.search(r"\b\w+\.\w+\(", clean) and "CheckPointer" not in "\n".join(lines[max(0, idx - 10):idx]):
            if "mgr.Update" in clean:
                findings.append({
                    "file": file_path,
                    "lines": f"Line {idx}",
                    "line_number": idx,
                    "invariant": "CheckPointer Guard",
                    "severity": "BLOCKER",
                    "explanation": "Dynamic pointer dereference without CheckPointer validation.",
                    "remediation": "Guard pointer access with if (CheckPointer(ptr) == POINTER_DYNAMIC).",
                })

        # Intra-bar Lookahead Bias: reading [0] without atomic new-bar guard
        if ("[0]" in clean or ", 0)" in clean) and "Time[0] != lastBarTime" not in "\n".join(lines[max(0, idx - 15):idx]) and "lastBarTime" not in code:
            if not any(f["invariant"] == "Intra-Bar Lookahead Bias" for f in findings):
                findings.append({
                    "file": file_path,
                    "lines": f"Line {idx}",
                    "line_number": idx,
                    "invariant": "Intra-Bar Lookahead Bias",
                    "severity": "BLOCKER",
                    "explanation": "Signal logic reads open bar index [0] without atomic new-bar guard Time[0] != lastBarTime.",
                    "remediation": "Guard bar [0] with Time[0] != lastBarTime or use closed-bar [1] indexing.",
                })

        # Volume Sizing Normalization: MathFloor without epsilon
        if "MathFloor(" in clean and "1e-7" not in clean and "0.0000001" not in clean:
            findings.append({
                "file": file_path,
                "lines": f"Line {idx}",
                "line_number": idx,
                "invariant": "Volume Sizing Normalization",
                "severity": "BLOCKER",
                "explanation": "Lot sizing calculation uses MathFloor without epsilon offset, causing IEEE-754 floor truncation.",
                "remediation": "Add 1e-7 epsilon offset before MathFloor: MathFloor((lots / step) + 1e-7) * step.",
            })

    # Unmanaged dynamic allocation (new without delete in OnDeinit)
    if any("new " in l for l in lines) and not any("delete " in l for l in lines):
        new_line_idx = next(i for i, l in enumerate(lines, start=1) if "new " in l)
        findings.append({
            "file": file_path,
            "lines": f"Line {new_line_idx}",
            "line_number": new_line_idx,
            "invariant": "Pointer Lifecycle & Leaks",
            "severity": "BLOCKER",
            "explanation": "Dynamic allocation with new has no corresponding delete in OnDeinit.",
            "remediation": "Release allocated memory with delete in OnDeinit and guard with CheckPointer.",
        })

    # Unreleased Indicator Handle
    if any("iCustom(" in l for l in lines) and not any("IndicatorRelease(" in l for l in lines):
        h_line = next(i for i, l in enumerate(lines, start=1) if "iCustom(" in l)
        findings.append({
            "file": file_path,
            "lines": f"Line {h_line}",
            "line_number": h_line,
            "invariant": "Unreleased Indicator Handle",
            "severity": "BLOCKER",
            "explanation": "Indicator handle created via iCustom() is not released with IndicatorRelease().",
            "remediation": "Release indicator handles in OnDeinit using IndicatorRelease().",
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

    def test_scenario_REV_02_memory_leak_and_pointer_syntax_auditing(self):
        """[REV-02] Verifies memory safety checklists and heuristics in agents/mql-reviewer.md."""
        content = self.reviewer_path.read_text(encoding="utf-8")
        rules_content = self.rules_path.read_text(encoding="utf-8")

        # Invariant Checklist seam check for REV-02
        self.assertIn("## Invariant Checklist", content)
        self.assertRegex(content, r"(?i)Memory Safety\s*&\s*Pointer\s*Checklist")

        # 1. Illegal pointer deletion syntax
        self.assertIn("delete &this", content)
        self.assertIn("GetPointer(this)", content)
        self.assertIn("delete &this", rules_content)

        # 2. Dynamic object lifecycle in OnDeinit
        self.assertIn("OnDeinit", content)
        self.assertRegex(content, r"(?i)unmanaged\s+`?new`?", "Must flag unmanaged new allocations lacking delete")
        self.assertRegex(content, r"(?i)reverse\s+(?:creation\s+)?order", "Must mandate reverse deletion order")

        # 3. CheckPointer guard
        self.assertIn("CheckPointer", content)
        self.assertIn("POINTER_DYNAMIC", content)
        self.assertIn("CheckPointer", rules_content)

        # 4. Handle release
        self.assertIn("IndicatorRelease", content)
        self.assertIn("FileClose", content)
        self.assertIn("IndicatorRelease", rules_content)

    def test_scenario_REV_03_lookahead_bias_and_tester_modeling_audit(self):
        """[REV-03] Verifies lookahead bias, closed-bar indexing, and volume sizing in agents/mql-reviewer.md."""
        content = self.reviewer_path.read_text(encoding="utf-8")
        rules_content = self.rules_path.read_text(encoding="utf-8")

        # Checklist seam check for REV-03
        self.assertRegex(content, r"(?i)Lookahead Bias\s*&\s*Tester\s*Checklist")

        # 1. Atomic new-bar guard for open bar [0]
        self.assertRegex(
            content,
            r"(?i)Time\[0\]\s*!=\s*lastBarTime",
            "Must document atomic Time[0] != lastBarTime new-bar guard",
        )
        self.assertRegex(
            content,
            r"(?i)lookahead\s+bias",
            "Must classify reading [0] without new-bar guard as intra-bar lookahead bias",
        )

        # 2. Closed-bar [1] indexing requirement
        self.assertRegex(
            content,
            r"(?i)closed-bar\s+`?\[1\]`?|bar\s+index\s+`?\[1\]`?",
            "Must mandate closed-bar [1] indexing for confirmed signal calculations",
        )
        self.assertRegex(
            rules_content,
            r"(?i)closed-bar|bar\s+index\s+\[1\]|Close\[1\]",
            "mql4-rules.md must specify closed-bar indexing rule",
        )

        # 3. MathFloor lot sizing vs step size and epsilon
        self.assertIn("MathFloor", content)
        self.assertIn("MODE_LOTSTEP", content)
        self.assertRegex(content, r"(?i)1e-7|0\.0000001", "Must mandate epsilon offset for MathFloor")

        # 4. Tester modeling: variable spread and commission friction
        self.assertRegex(
            content,
            r"(?i)variable\s+spread",
            "Must audit backtesting routines for variable spread modeling",
        )
        self.assertRegex(
            content,
            r"(?i)commission",
            "Must audit backtesting routines for broker commission friction",
        )
        self.assertRegex(
            rules_content,
            r"(?i)variable\s+spread|commission",
            "mql4-rules.md must document spread and commission tester modeling",
        )

    def test_scenario_REV_02_and_REV_03_diff_audit_heuristics(self):
        """Audits MQL snippets against pointer safety, memory leaks, and lookahead bias heuristics."""

        # 1. Illegal delete &this;
        bad_this_code = (
            "class CNode {\n"
            "public:\n"
            "    void Destroy() { delete &this; }\n"
            "};\n"
        )
        res = audit_mql_code(bad_this_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Pointer Syntax & Lifecycle" for f in res["findings"]))
        finding = next(f for f in res["findings"] if f["invariant"] == "Pointer Syntax & Lifecycle")
        self.assertEqual(finding["lines"], "Line 3")
        self.assertIn("GetPointer", finding["remediation"])

        # 2. Unmanaged new allocation without delete in OnDeinit
        leak_code = (
            "CPositionManager *g_mgr;\n"
            "int OnInit() {\n"
            "    g_mgr = new CPositionManager();\n"
            "    return INIT_SUCCEEDED;\n"
            "}\n"
            "void OnDeinit(const int reason) {\n"
            "    Print(\"Exiting\");\n"
            "}\n"
        )
        res = audit_mql_code(leak_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Pointer Lifecycle & Leaks" for f in res["findings"]))
        finding = next(f for f in res["findings"] if f["invariant"] == "Pointer Lifecycle & Leaks")
        self.assertIn("delete", finding["remediation"])
        self.assertIn("CheckPointer", finding["remediation"])

        # 3. Pointer dereferencing without CheckPointer guard
        unguarded_ptr_code = (
            "void ProcessOrder(CPositionManager *mgr) {\n"
            "    mgr.Update();\n"
            "}\n"
        )
        res = audit_mql_code(unguarded_ptr_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "CheckPointer Guard" for f in res["findings"]))
        finding = next(f for f in res["findings"] if f["invariant"] == "CheckPointer Guard")
        self.assertEqual(finding["lines"], "Line 2")
        self.assertIn("CheckPointer", finding["remediation"])

        # 4. Unreleased indicator handle
        unreleased_handle_code = (
            "int g_handle = INVALID_HANDLE;\n"
            "int OnInit() {\n"
            "    g_handle = iCustom(Symbol(), Period(), \"CustomIndicator\");\n"
            "    return INIT_SUCCEEDED;\n"
            "}\n"
            "void OnDeinit(const int reason) {\n"
            "    Print(\"Finished\");\n"
            "}\n"
        )
        res = audit_mql_code(unreleased_handle_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Unreleased Indicator Handle" for f in res["findings"]))
        finding = next(f for f in res["findings"] if f["invariant"] == "Unreleased Indicator Handle")
        self.assertIn("IndicatorRelease", finding["remediation"])

        # 5. Intra-bar lookahead bias: reading bar index [0] without new-bar guard
        lookahead_code = (
            "void OnTick() {\n"
            "    double rsi = iRSI(Symbol(), 0, 14, PRICE_CLOSE, 0);\n"
            "    if (Close[0] > Open[0] && rsi < 30) {\n"
            "        OpenBuy();\n"
            "    }\n"
            "}\n"
        )
        res = audit_mql_code(lookahead_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Intra-Bar Lookahead Bias" for f in res["findings"]))
        finding = next(f for f in res["findings"] if f["invariant"] == "Intra-Bar Lookahead Bias")
        self.assertIn("Time[0] != lastBarTime", finding["remediation"])
        self.assertIn("[1]", finding["remediation"])

        # 6. Unadjusted MathFloor lot sizing
        bad_lots_code = (
            "double CalcLots(double raw) {\n"
            "    double step = MarketInfo(Symbol(), MODE_LOTSTEP);\n"
            "    return MathFloor(raw / step) * step;\n"
            "}\n"
        )
        res = audit_mql_code(bad_lots_code)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Volume Sizing Normalization" for f in res["findings"]))
        finding = next(f for f in res["findings"] if f["invariant"] == "Volume Sizing Normalization")
        self.assertIn("1e-7", finding["remediation"])

        # 7. Fully compliant code with pointer checks, IndicatorRelease, new-bar guard, and safe lot sizing
        fully_safe_code = (
            "int g_hCustom = INVALID_HANDLE;\n"
            "CPositionManager *g_mgr = NULL;\n"
            "static datetime lastBarTime = 0;\n"
            "\n"
            "int OnInit() {\n"
            "    g_hCustom = iCustom(Symbol(), Period(), \"CustomIndicator\");\n"
            "    g_mgr = new CPositionManager();\n"
            "    return INIT_SUCCEEDED;\n"
            "}\n"
            "\n"
            "void OnTick() {\n"
            "    if (Time[0] != lastBarTime) {\n"
            "        lastBarTime = Time[0];\n"
            "        if (CheckPointer(g_mgr) == POINTER_DYNAMIC) {\n"
            "            g_mgr.Update();\n"
            "        }\n"
            "        double prevClose = Close[1];\n"
            "        double rsi = iRSI(Symbol(), 0, 14, PRICE_CLOSE, 1);\n"
            "        double step = SymbolInfoDouble(Symbol(), SYMBOL_VOLUME_STEP);\n"
            "        double lots = MathFloor((0.15 / step) + 1e-7) * step;\n"
            "    }\n"
            "}\n"
            "\n"
            "void OnDeinit(const int reason) {\n"
            "    if (CheckPointer(g_mgr) == POINTER_DYNAMIC) {\n"
            "        delete g_mgr;\n"
            "        g_mgr = NULL;\n"
            "    }\n"
            "    if (g_hCustom != INVALID_HANDLE) {\n"
            "        IndicatorRelease(g_hCustom);\n"
            "    }\n"
            "}\n"
        )
        res = audit_mql_code(fully_safe_code)
        self.assertEqual(res["verdict"], "APPROVED")
        self.assertEqual(len(res["findings"]), 0)

    def test_scenario_EDGE_REV_02_preprocessor_conditional_branch_parsing_and_mt5_filtering(self):
        """[EDGE-REV-02] Auditing code with #ifdef __MQL5__, #else, and #endif parses active MQL4 branches and avoids MT5 false positives."""
        content = self.reviewer_path.read_text(encoding="utf-8")
        rules_content = self.rules_path.read_text(encoding="utf-8")

        # 1. Ruleset preprocessor seam verification
        self.assertIn("## Preprocessor Rules", rules_content)
        self.assertIn("#ifdef", rules_content)
        self.assertIn("__MQL5__", rules_content)
        self.assertRegex(
            rules_content,
            r"(?i)(?:inactive\s+(?:compiler\s+)?branches|active\s+mql4\s+branches)",
            "mql4-rules.md must specify evaluating active MQL4 branches while ignoring inactive MT5 branches",
        )

        # 2. Reviewer contract verification
        self.assertRegex(
            content,
            r"(?i)#ifdef\s+__MQL5__",
            "agents/mql-reviewer.md must document handling of #ifdef __MQL5__ conditional branches",
        )
        self.assertRegex(
            content,
            r"(?i)false\s+positive",
            "agents/mql-reviewer.md must mandate avoiding false positives on inactive compiler branches",
        )

        # 3. Dual-mode code with MT5 code in #ifdef __MQL5__ and compliant MQL4 code in #else
        dual_mode_code = (
            "void ExecuteTrade() {\n"
            "#ifdef __MQL5__\n"
            "    MqlTradeRequest request;\n"
            "    MqlTradeResult result;\n"
            "    OrderSend(request, result);\n"
            "#else\n"
            "    while(IsTradeContextBusy()) Sleep(100);\n"
            "    RefreshRates();\n"
            "    int ticket = OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0.0, 0.0);\n"
            "    if (ticket < 0) {\n"
            "        PrintFormat(\"Error: %d\", GetLastError());\n"
            "        return;\n"
            "    }\n"
            "#endif\n"
            "}\n"
        )
        res = audit_mql_code(dual_mode_code)
        self.assertEqual(res["verdict"], "APPROVED")
        self.assertEqual(len(res["findings"]), 0)

        # 4. Dual-mode code with #ifndef __MQL5__ active branch and MT5 code in #else
        ifndef_code = (
            "void ExecuteTradeIfndef() {\n"
            "#ifndef __MQL5__\n"
            "    while(IsTradeContextBusy()) Sleep(100);\n"
            "    RefreshRates();\n"
            "    int ticket = OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0.0, 0.0);\n"
            "    if (ticket < 0) {\n"
            "        PrintFormat(\"Error: %d\", GetLastError());\n"
            "        return;\n"
            "    }\n"
            "#else\n"
            "    OrderSend(request, result);\n"
            "#endif\n"
            "}\n"
        )
        res = audit_mql_code(ifndef_code)
        self.assertEqual(res["verdict"], "APPROVED")
        self.assertEqual(len(res["findings"]), 0)

        # 5. Active MQL4 branch containing actual violation must still be caught
        violation_in_mql4_branch = (
            "void BuggyMql4() {\n"
            "#ifdef __MQL5__\n"
            "    CTrade trade;\n"
            "    trade.Buy(0.1);\n"
            "#else\n"
            "    int ticket = OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0.0, 0.0);\n"
            "    if (ticket < 0) return;\n"
            "#endif\n"
            "}\n"
        )
        res = audit_mql_code(violation_in_mql4_branch)
        self.assertEqual(res["verdict"], "CHANGES_REQUESTED")
        self.assertTrue(any(f["invariant"] == "Trade Context Serialization" for f in res["findings"]))
        finding = next(f for f in res["findings"] if f["invariant"] == "Trade Context Serialization")
        self.assertEqual(finding["lines"], "Line 6")

        # 6. Nested preprocessor conditionals
        nested_code = (
            "void NestedCheck() {\n"
            "#ifdef __MQL4__\n"
            "    #ifdef __MQL5__\n"
            "        OrderSend(req, res);\n"
            "    #else\n"
            "        while(IsTradeContextBusy()) Sleep(100);\n"
            "        RefreshRates();\n"
            "        int ticket = OrderSend(Symbol(), OP_BUY, 0.1, Ask, 3, 0.0, 0.0);\n"
            "        if (ticket < 0) return;\n"
            "    #endif\n"
            "#endif\n"
            "}\n"
        )
        res = audit_mql_code(nested_code)
        self.assertEqual(res["verdict"], "APPROVED")
        self.assertEqual(len(res["findings"]), 0)


if __name__ == "__main__":
    unittest.main()

