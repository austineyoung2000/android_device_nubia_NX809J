#!/usr/bin/env python3
"""Host-only checks for the NX809J boot-contract corrections."""
import hashlib
import configparser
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

    def test_direct_hal_manifests_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stock, stage = root/"stock", root/"stage"
            stage.mkdir()
            for name in ("NX809J-vendor.mk", "Android.bp"):
                (stage/name).touch()
            direct = set()
            for rel, (_, hal, instance, version, binary, rc) in policy.DIRECT_HAL.items():
                for path, data in (
                    (rel, ('<manifest type="device"><hal format="aidl"><name>'+hal+
                           '</name><version>'+version+'</version><fqname>'+instance+
                           '</fqname></hal></manifest>').encode()),
                    (binary, self.qspa_lib),
                    (rc, ("service demo /vendor/"+binary+"\n").encode()),
                ):
                    dest = stock/path
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                direct.update(("vendor/"+binary, "vendor/"+rc))
            receipt = policy.direct_hal_receipt(stock)
            with self.assertRaisesRegex(ValueError, "direct-copy owner"):
                policy.generate_direct_hal(stage, stock, receipt, set())
            policy.generate_direct_hal(stage, stock, receipt, direct)
            bp = (stage/"Android.bp").read_text()
            mk = (stage/"NX809J-vendor.mk").read_text()
            self.assertEqual(bp.count("vintf_fragment"), 2)
            self.assertNotIn("PRODUCT_COPY_FILES", mk)
            for rel, item in policy.DIRECT_HAL.items():
                self.assertEqual(policy.sha(stage/"stock-runtime"/rel),receipt[rel])
                self.assertIn(item[0],mk)
                self.assertFalse((stage/"stock-runtime"/item[-2]).exists())
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                policy.generate_direct_hal(stage, stock, receipt, direct)
            (stock/next(iter(policy.DIRECT_HAL))).write_text('<manifest/>')
            with self.assertRaisesRegex(ValueError, "Unexpected donor VINTF"):
                policy.direct_hal_receipt(stock)

    def test_owner_config_matches_audited_ids(self):
        cfg = configparser.ConfigParser()
        cfg.read(Path(__file__).resolve().parents[2]/"config.fs")
        ids = {1000:"AID_SYSTEM",1001:"AID_RADIO"}
        metadata = {}
        for rel, uid in policy.STOCK_OWNER.items():
            section = cfg["vendor/"+rel]
            self.assertEqual(section["mode"], "0755")
            self.assertEqual(section["user"], ids[uid])
            self.assertEqual(section["group"], ids[uid])
            self.assertEqual(policy.expected_cap_xattr(section["caps"]), policy.STOCK_CAPS[rel])
            metadata[rel] = {"type":stat.S_IFREG,"mode":0o755,"uid":uid,"gid":uid,"xattrs":[("security.capability",policy.STOCK_CAPS[rel])]}
        policy.verify_owner_config(Path(__file__).resolve().parents[2]/"config.fs")
        policy.verify_stock_owners(metadata)
        metadata["bin/cnd"]["xattrs"] = [("security.capability","01")]
        with self.assertRaisesRegex(ValueError, "metadata requires review"):
            policy.verify_stock_owners(metadata)
        metadata["bin/cnd"]["xattrs"] = []
        with self.assertRaisesRegex(ValueError, "metadata requires review"):
            policy.verify_stock_owners(metadata)

    def test_mounts_policy_metadata_and_v5(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.stock_fixture(root)
            inventory = {name: {"type": stat.S_IFDIR} for name in policy.MOUNT_DIRS}
            for name in policy.QSPA + (policy.CONFIG,) + policy.VERSIONS:
                inventory[name] = {"type": stat.S_IFREG, "sha256": policy.sha(root/name)}
            for rel, uid in policy.STOCK_OWNER.items():
                inventory[rel] = {"type": stat.S_IFREG, "uid": uid, "gid": uid, "mode": 0o755, "xattrs": [("security.capability", policy.STOCK_CAPS[rel])]}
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

    def test_native_policy_contract_is_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            directory = root/"etc/selinux"
            directory.mkdir(parents=True)
            with patch.object(policy, "NATIVE_POLICY", {
                "vendor_sepolicy.cil": hashlib.sha256(b"(type demo)\n").hexdigest(),
                "vendor_file_contexts": hashlib.sha256(b"/a label\n").hexdigest(),
            }):
                (directory/"vendor_sepolicy.cil").write_text(";; compiler path A\n(type demo)\n")
                (directory/"vendor_file_contexts").write_text("/a label\n")
                for rel in policy.VERSIONS:
                    (root/rel).write_text("202604\n")
                for rel in policy.NATIVE_EMPTY_CONTEXTS:
                    (root/rel).write_text("# compiler path\n")
                self.assertEqual(policy.native_policy_errors(root), [])
                (directory/"vendor_sepolicy.cil").write_text(";; compiler path B\n(type demo)\n")
                self.assertEqual(policy.native_policy_errors(root), [])
                (directory/"vendor_file_contexts").write_text("#line 1 path B\n/a label\n")
                self.assertEqual(policy.native_policy_errors(root), [])
                (directory/"vendor_sepolicy.cil").write_text("(type altered)\n")
                self.assertTrue(policy.native_policy_errors(root))
                (directory/"vendor_sepolicy.cil").write_text("(type demo)\n")
                (root/next(iter(policy.NATIVE_EMPTY_CONTEXTS))).write_text("active label\n")
                self.assertTrue(policy.native_policy_errors(root))
                (directory/"vendor_file_contexts").unlink()
                self.assertTrue(policy.native_policy_errors(root))

    def test_verified_native_policy_does_not_waive_other_metadata(self):
        donor = {rel: {"type": stat.S_IFREG, "sha256": "stock"} for rel in policy.NATIVE_POLICY_PATHS}
        donor["etc/selinux/vendor_seapp_contexts"] = {"type": stat.S_IFREG, "sha256": "stock"}
        candidate = {rel: dict(record, sha256="native") for rel, record in donor.items()}
        candidate["etc/selinux/vendor_sepolicy.cil"]["uid"] = 99
        errors = policy.contract_differences(donor, candidate, {}, native_verified=True)
        self.assertIn("etc/selinux/vendor_sepolicy.cil: uid", errors)
        self.assertIn("stock policy file differs: etc/selinux/vendor_seapp_contexts", errors)
        self.assertNotIn("stock policy file differs: etc/selinux/vendor_sepolicy.cil", errors)
        self.assertIn("stock policy file differs: etc/selinux/vendor_sepolicy.cil",
                      policy.contract_differences(donor, candidate, {}))

    def test_retained_source_labels_only_after_native_verification(self):
        rel = "lib64/libdisplaydebug.so"
        def record(label, **extra):
            return dict(type=stat.S_IFREG, mode=0o644, uid=0, gid=0,
                        xattrs=[("security.selinux", (f"u:object_r:{label}:s0" + chr(0)).encode().hex())], **extra)
        with patch.object(policy, "NATIVE_RETAINED_LABELS", {rel: "same_process_hal_file"}):
            stock = {rel: record("vendor_file")}
            candidate = {rel: record("same_process_hal_file")}
            self.assertFalse(policy.retained_native_label_errors(stock, candidate))
            self.assertNotIn(rel + ": security.selinux", policy.contract_differences(stock, candidate, {}, native_verified=True))
            self.assertIn(rel + ": security.selinux", policy.contract_differences(stock, candidate, {}))
            self.assertTrue(policy.retained_native_label_errors(stock, {}))
            candidate[rel]["gid"] = 99
            self.assertIn(rel + ": gid", policy.contract_differences(stock, candidate, {}, native_verified=True))
            candidate[rel]["xattrs"].append(("security.capability", "01"))
            self.assertIn(rel + ": gid, security.capability", policy.contract_differences(stock, candidate, {}, native_verified=True))
            candidate[rel] = record("vendor_file")
            self.assertTrue(policy.retained_native_label_errors(stock, candidate))
            self.assertIn("V5 digest differs: " + rel, policy.contract_differences(stock, candidate, {rel: "expected"}, native_verified=True))

    def test_pending_oem_transitions_cannot_be_satisfied_by_generic_label(self):
        self.assertEqual(len(policy.PENDING_OEM_DOMAINS), 16)
        self.assertEqual(len(policy.missing_oem_transitions("")), 16)
        self.assertIn("bin/variantid", policy.missing_oem_transitions(
            "(typetransition init_202604 vendor_file process variantidBin)"))
        valid = "\n".join(f"(typetransition init_202604 {d}_exec process {d})"
                           for d in policy.PENDING_OEM_DOMAINS.values())
        self.assertFalse(policy.missing_oem_transitions(valid))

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
