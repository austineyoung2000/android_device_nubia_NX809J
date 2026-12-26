#!/usr/bin/env python3
"""Host-only checks for the NX809J boot-contract corrections."""
import hashlib
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import boot_contract_policy as policy


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.qspa_lib = b"\x7fELF\x02\x01" + b"\0"*10 + b"\x03\x00\xb7\x00"
        self.pinned = patch.object(policy, "QSPA_LIB_SHA", hashlib.sha256(self.qspa_lib).hexdigest())
        self.pinned.start()
        self.addCleanup(self.pinned.stop)

    def test_fsgen_only_nx809j_vendor(self):
        before = ("func partitionSpecificFsProps(ctx int) {\n" + policy.ANCHOR + "\n}\n")
        after = policy.patch_fsgen(before)
        self.assertIn('if ctx.Config().DeviceName() == "NX809J"', after)
        for name in policy.MOUNT_DIRS:
            self.assertIn('"' + name + '"', after)
        self.assertEqual(after.count('case "vendor":'), 1)
        self.assertIn("fsProps.Dirs.AppendSimpleValue", after)
        for bad in (before + policy.ANCHOR, before.replace('case "vendor":','case "system":'), after):
            with self.assertRaises(ValueError):
                policy.patch_fsgen(bad)

    def stock_fixture(self, root):
        values = {
            policy.QSPA[0]: b"\x7fELF\x02\x01" + b"\0"*12 + b"\xb7\x00",
            policy.QSPA[1]: b"service vendor.qspa-service /vendor/bin/vendor.qti.qspa-service\n",
            policy.QSPA[2]: b"on boot\n",
            policy.QSPA[3]: b'<manifest version="1.0" type="device"><hal><name>example</name></hal></manifest>',
            policy.QSPA_LIB: self.qspa_lib,
            policy.CONFIG: b"<config/>",
            **{name: b"202504\n" for name in policy.VERSIONS},
        }
        for name, data in values.items():
            p = root/name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        for name in policy.MOUNT_DIRS:
            (root/name).mkdir()

    def test_qspa_receipt_and_generation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stock, generated = root/"stock", root/"generated"
            self.stock_fixture(stock)
            generated.mkdir()
            for name in ("NX809J-vendor.mk", "Android.bp"):
                (generated/name).touch()
            receipt = policy.qspa_receipt(stock)
            policy.generate_qspa(generated, stock, receipt)
            self.assertIn('vintf_fragment {', (generated/"Android.bp").read_text())
            self.assertIn("PRODUCT_PACKAGES += " + policy.MODULE, (generated/"NX809J-vendor.mk").read_text())
            self.assertIn(":$(TARGET_COPY_OUT_VENDOR)/" + policy.QSPA_LIB, (generated/"NX809J-vendor.mk").read_text())
            for name in policy.QSPA:
                self.assertEqual(policy.sha(generated/"stock-runtime"/name), receipt[name])
            with self.assertRaises(ValueError):
                policy.generate_qspa(generated, stock, receipt)
            (stock/policy.QSPA[2]).write_text("tampered")
            self.assertNotEqual(policy.qspa_receipt(stock), receipt)
            with self.assertRaises(ValueError):
                policy.generate_qspa(generated, stock, receipt)
            (stock/policy.QSPA[2]).unlink()
            (stock/policy.QSPA[2]).symlink_to(stock/policy.QSPA[1])
            with self.assertRaises(ValueError):
                policy.qspa_receipt(stock)

    def test_qspa_dependency_pin(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.stock_fixture(root)
            self.assertIn(policy.QSPA_LIB, policy.qspa_receipt(root))
            (root/policy.QSPA_LIB).write_bytes(self.qspa_lib+b"tamper")
            with self.assertRaisesRegex(ValueError, "audited 11.5.6 stock hash"):
                policy.qspa_receipt(root)
            (root/policy.QSPA_LIB).unlink()
            with self.assertRaises(ValueError):
                policy.qspa_receipt(root)

    def test_live_service_closures(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stock, generated = root/"stock", root/"generated"
            generated.mkdir()
            for name in ("NX809J-vendor.mk", "Android.bp"):
                (generated/name).touch()
            values = {rel:self.qspa_lib for rel in policy.SERVICE_ELF_SHA}
            for service,(binary,rc,_) in policy.SERVICE_GROUPS.items():
                prefix = "/system/vendor/" if service == "vendor.ipacm" else "/vendor/"
                values[rc] = ("service " + service + " " + prefix + binary + "\n").encode()
            values[policy.CLEARKEY_MANIFEST] = b'<manifest><hal format="aidl"><name>android.hardware.drm</name><fqname>IDrmFactory/clearkey</fqname></hal></manifest>'
            for rel,data in values.items():
                dst = stock/rel
                dst.parent.mkdir(parents=True,exist_ok=True)
                dst.write_bytes(data)
            with patch.object(policy,"SERVICE_ELF_SHA",{rel: hashlib.sha256(data).hexdigest() for rel,data in values.items() if rel in policy.SERVICE_ELF_SHA}):
                receipt = policy.service_receipt(stock)
                policy.generate_services(generated,stock,receipt)
                for rel,digest in receipt.items():
                    self.assertEqual(policy.sha(generated/"stock-runtime"/rel),digest)
                self.assertIn(policy.CLEARKEY_MODULE,(generated/"Android.bp").read_text())
                mk = (generated/"NX809J-vendor.mk").read_text()
                self.assertIn("PRODUCT_PACKAGES += " + policy.CLEARKEY_MODULE,mk)
                for rel in policy.SERVICE_FILES:
                    if rel != policy.CLEARKEY_MANIFEST:
                        self.assertIn(":$(TARGET_COPY_OUT_VENDOR)/"+rel,mk)
                with self.assertRaises(ValueError):
                    policy.generate_services(generated,stock,receipt)
                target = stock/"lib64/libnfnetlink.so"
                target.write_bytes(self.qspa_lib+b"tampered")
                with self.assertRaisesRegex(ValueError,"digest differs"):
                    policy.service_receipt(stock)

    def test_mounts_policy_metadata_and_v5(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.stock_fixture(root)
            inventory = {name: {"type": stat.S_IFDIR} for name in policy.MOUNT_DIRS}
            for name in policy.QSPA + (policy.CONFIG,) + policy.VERSIONS:
                inventory[name] = {"type": stat.S_IFREG, "sha256": policy.sha(root/name)}
            pins = {"lib64/libsdmcore.so": "pinned"}
            inventory.update({name: {"sha256": digest} for name, digest in pins.items()})
            self.assertEqual(policy.stock_contract(root, inventory)[policy.CONFIG], policy.sha(root/policy.CONFIG))
            self.assertEqual(policy.contract_differences(inventory, inventory, pins), [])
            candidate = dict(inventory)
            candidate.pop("dsp")
            candidate[policy.QSPA[0]] = dict(candidate[policy.QSPA[0]], uid=99)
            candidate[policy.VERSIONS[0]] = {"sha256": "wrong"}
            candidate["lib64/libsdmcore.so"] = {"sha256": "wrong"}
            errors = "\n".join(policy.contract_differences(inventory, candidate, pins))
            for marker in ("missing mount directory: dsp", "uid", "stock policy file differs", "V5 digest differs"):
                self.assertIn(marker, errors)
            with self.assertRaises(ValueError):
                policy.stock_contract(root, candidate)

    def test_fstab_and_rpmb_effective_rules(self):
        with tempfile.TemporaryDirectory() as td:
            a, b = Path(td)/"a", Path(td)/"b"
            for root in (a, b):
                (root/"etc").mkdir(parents=True)
                (root/"etc/fstab.qcom").write_text("device /vendor/dsp ext4 ro wait\n")
                (root/"etc/ueventd.rc").write_text("/dev/0:0:0:49476 0600 system system\n")
                for rel in ("etc/init/qseecomd.rc", "etc/init/android.hardware.security.onekeymint-service-qti.rc",
                            "etc/init/android.hardware.gatekeeper-service-qti.rc"):
                    (root/rel).parent.mkdir(exist_ok=True)
                    (root/rel).write_text("service example /vendor/bin/example\n")
            (b/"etc/fstab.qcom").write_text("# different comment\ndevice   /vendor/dsp ext4 ro wait\n")
            self.assertEqual(policy.runtime_config_differences(a, b), [])
            (b/"etc/ueventd.rc").write_text("/dev/0:0:0:49476 0600 root root\n")
            self.assertIn("RPMB permissions differ or missing", policy.runtime_config_differences(a, b))


if __name__ == "__main__":
    unittest.main()
