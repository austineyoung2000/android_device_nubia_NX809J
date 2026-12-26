import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import subprocess

spec = importlib.util.spec_from_file_location("link",Path(__file__).with_name("audit-policy-link.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class PolicyLinkTests(unittest.TestCase):
    def test_header(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"policy"
            p.write_bytes(struct.pack("<II",0xf97cff8c,8)+b"SE Linux"+struct.pack("<I",30))
            self.assertEqual(m.policy_binary_version(p),30)
            p.write_bytes(b"\x00"*20)
            with self.assertRaises(ValueError):
                m.policy_binary_version(p)

    def test_order_and_versions(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); vendor=root/"vendor"; product=root/"NX809J"
            vs=vendor/"etc/selinux";vs.mkdir(parents=True)
            for f in ("plat_sepolicy_vers.txt","genfs_labels_version.txt"):
                (vs/f).write_text("202504\n")
            for f in ("plat_pub_versioned.cil","vendor_sepolicy.cil"):
                (vs/f).touch()
            for part,prefix in (("system","plat"),("system_ext","system_ext"),("product","product"),("odm","odm")):
                d=product/part/"etc/selinux";(d/"mapping").mkdir(parents=True)
                (d/(prefix+"_sepolicy.cil")).touch()
                (d/"mapping/202504.cil").touch()
            genfs=product/"system/etc/selinux/plat_sepolicy_genfs_202504.cil"
            genfs.touch()
            mapping, genfs_version, files=m.inputs(product,vendor)
            self.assertEqual((mapping,genfs_version),("202504","202504"))
            self.assertEqual(files[0].name,"plat_sepolicy.cil")
            self.assertEqual(files[-1],genfs)
            self.assertFalse(m.cache_status(product,vendor)["hashes_match"])
            genfs.unlink()
            with self.assertRaises(FileNotFoundError):
                m.inputs(product,vendor)

    def test_runtime_flag_is_diagnostic_only(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            files=[p/"a.cil",p/"b.cil"]
            with patch.object(m.subprocess,"run",return_value=subprocess.CompletedProcess([],1,"failure")) as proc:
                m.run_link(p/"secilc", files,30,p/"strict",False)
                self.assertNotIn("-N",proc.call_args.args[0])
                m.run_link(p/"secilc", files,30,p/"fallback",True)
                self.assertIn("-N",proc.call_args.args[0])

if __name__=="__main__":
    unittest.main()
