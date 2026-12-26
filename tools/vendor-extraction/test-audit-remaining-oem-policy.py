#!/usr/bin/env python3
"""Tests for the diagnostic-only remaining OEM policy audit."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "remaining", Path(__file__).with_name("audit-remaining-oem-policy.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class RemainingTests(unittest.TestCase):
    def test_groups_cover_gate_and_explicit_hal_dependencies(self):
        self.assertEqual(set(audit.GROUPS), set(audit.contract.PENDING_OEM_DOMAINS.values()))
        self.assertIn("alipayServiced_server", audit.GROUPS["alipayServiced"][0].split())
        self.assertIn("hal_ifaa_hwservice", audit.GROUPS["alipayServiced"][1].split())
        self.assertIn("hal_subsys_client", audit.GROUPS["ssdaemon_vendor"][0].split())
        self.assertIn("hal_subsys_service", audit.GROUPS["ssdaemon_vendor"][1].split())

    def test_context_inventory_is_exact_and_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            stock, native = Path(temp)/"stock", Path(temp)/"native"
            stock.mkdir()
            native.mkdir()
            for name in audit.CONTEXT_FILES:
                (stock/name).touch()
                (native/name).touch()
            donor = (stock/"vendor_file_contexts")
            target = (native/"vendor_file_contexts")
            donor.write_text("# example\n/vendor/bin/ltm u:object_r:ltm_exec:s0\n"
                             "/vendor/bin/apdpswitch u:object_r:vendorapdpswitch_exec:s0\n"
                             "/vendor/bin/variantid u:object_r:variantidBin_exec:s0\n"
                             "/vendor/bin/unrelated u:object_r:unrelated_exec:s0\n")
            target.write_text("/vendor/bin/ltm u:object_r:another_exec:s0\n"
                              "/vendor/bin/variantid u:object_r:variantidBin_exec:s0\n")
            before = target.read_bytes()
            report = audit.context_inventory(stock, native)["vendor_file_contexts"]
            self.assertEqual(report["counts"], {"conflict": 1, "retained": 1, "missing-exact-selector": 1})
            self.assertEqual(target.read_bytes(), before)

    def test_genfs_inventory_reports_protected_touchscreen_without_relabeling(self):
        stock = ['(genfscon proc "/touchscreen/single_aod" (u object_r syna_proc ((s0) (s0))))',
                 '(genfscon proc "/touchscreen/aod_blind" (u object_r syna_proc ((s0) (s0))))']
        native = ['(genfscon proc "/touchscreen/single_aod" (u object_r native_touch ((s0) (s0))))']
        report = audit.genfs_inventory(stock, native)
        self.assertEqual([r["status"] for r in report], ["conflict", "missing-exact-selector"])
        self.assertEqual(report[0]["native_types"], ["native_touch"])

    def test_attribute_set_requires_declared_names(self):
        source = ["(typeattribute domain)", "(type native_type)"]
        good = "(type new_type)\n(typeattributeset domain (and (native_type) (not (new_type))))"
        self.assertEqual(audit.unresolved_attribute_sets(good, source), [])
        bad = "(type new_type)\n(typeattributeset missing_attr (new_type missing_type))"
        self.assertEqual(audit.unresolved_attribute_sets(bad, source)[0]["missing"],
                         ["missing_attr", "missing_type"])


if __name__ == "__main__":
    unittest.main()
