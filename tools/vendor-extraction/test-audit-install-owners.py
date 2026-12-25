#!/usr/bin/env python3
"""Regression tests for the two install rule forms observed on NX809J."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("audit_install_owners", Path(__file__).with_name("audit-install-owners.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
OUT = "out/nx809j-source-vendor-probe"
V = OUT + "/target/product/NX809J/vendor/"
MAPPER = "etc/vintf/manifest/mapper.qti.xml"
SOURCE = "hardware/qcom-caf/sm8850/display/hal/gralloc/mapper.qti.xml"
STOCK = OUT + "/soong/.intermediates/vendor/nubia/NX809J/nx809j_stock_mapper_vintf_fragment/android_common/mapper.qti.xml"

class InstallOwnersTest(unittest.TestCase):
    def scan(self, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "installs.mk"
            path.write_text(content)
            return audit.duplicate_recipes(path)

    def test_checked_vintf_vs_explicit(self):
        explicit = f'{V}{MAPPER}: {STOCK}\n\t@echo "Install: $@"\n\trm -f $@ && cp -f -d $< $@\n'
        macro = f'$(eval $(call copy-vintf-manifest-checked, {SOURCE}, {V}{MAPPER}))\n'
        duplicates = self.scan(explicit + "\n" + macro)
        self.assertEqual(set(duplicates), {MAPPER})
        self.assertEqual([r["kind"] for r in duplicates[MAPPER]], ["explicit-rule", "checked-vintf-copy-macro"])
        self.assertEqual(duplicates[MAPPER][1]["source"], SOURCE)
        self.assertEqual(self.scan(macro), {})
        self.assertEqual(self.scan(explicit), {})

    def test_prerequisite_only_is_not_owner(self):
        dep = f"{V}{MAPPER}: dummy\n"
        macro = f'$(eval $(call copy-vintf-manifest-checked, {SOURCE}, {V}{MAPPER}))\n'
        self.assertEqual(self.scan(dep + macro), {})

    def test_explicit_symlink_collision(self):
        link = V + "rfs/mdm/tn/shared"
        rule = f"{link}:\n\tln -sf /mnt/vendor/persist/rfs/shared $@\n"
        self.assertEqual(set(self.scan(rule + rule)), {"rfs/mdm/tn/shared"})

    def test_two_checked_vintf_macros(self):
        macro = f'$(eval $(call copy-vintf-manifest-checked, {SOURCE}, {V}{MAPPER}))\n'
        self.assertEqual(set(self.scan(macro + macro.replace(SOURCE, "other.xml"))), {MAPPER})

if __name__ == "__main__":
    unittest.main()
