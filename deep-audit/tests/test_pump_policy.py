import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pump_policy as p
import pump_policy_verify as v


def fixture():
    labels = sorted(p.PUMP | {"/driver/lcd_hdr","/driver/lcd_hbm",
                               "/driver/lcd_local_hbm"})
    arr = [f'(genfscon proc "{n}" (u object_r {p.OLD} ((s0) (s0))))'
           for n in labels]
    arr += [f'(typeattributeset {a} (unrelated-type {p.OLD} other))'
            for a in sorted(p.ATTRS)]
    arr += [p.OLD_DECL,p.OLD_ROLE]
    arr += [f'(allow {d} {p.OLD} ({c} ({perms})))'
            for d,c,perms in sorted(p.STOCK_RULES)]
    arr += ["(allow vendor_init_202504 sysfs_202504 (file (read write open)))",
            '(genfscon proc "/driver/other" (u object_r proc ((s0) (s0))))']
    return ("\n".join(arr)+"\n").encode()


class PumpPolicyTest(unittest.TestCase):
    def test_only_pump_paths_change(self):
        original = fixture()
        changed = p.transform(original)
        old_set = set(original.decode().splitlines())
        new_set = set(changed.decode().splitlines())
        removed = old_set-new_set
        self.assertEqual(len(removed),6)
        for line in removed:
            self.assertTrue("/driver/micropump/" in line or
                            line.startswith("(typeattributeset "))
        labels = [line for line in new_set if line.startswith("(genfscon") and p.NEW in line]
        self.assertEqual({line.split('"')[1] for line in labels},p.PUMP)
        self.assertIn(p.EXPLICIT,new_set)
        self.assertEqual({line for line in new_set if "(allow vendor_init" in line}-
                         {line for line in old_set if "(allow vendor_init" in line},
                         {p.EXPLICIT})
        for line in old_set:
            if line.startswith("(allow") and p.OLD in line:
                self.assertIn(line,new_set)
                self.assertIn(line.replace(p.OLD,p.NEW),new_set)

    def test_must_match_exact_input(self):
        raw = fixture()
        with self.assertRaises(ValueError):
            p.patch(raw,raw)
        with patch.object(p,"STOCK_CIL_SHA",p.sha(raw)):
            self.assertEqual(p.patch(raw,raw),p.transform(raw))
            with self.assertRaises(ValueError):
                p.patch(raw,raw+b"\n")

    def test_reject_missing_duplicate_other_paths(self):
        raw = fixture()
        line = next(l for l in raw.splitlines(keepends=True) if b"/micropump/freq" in l)
        for bad in (raw.replace(line,b""),raw+line,
                    raw+line.replace(b"/freq",b"/reg"),
                    raw+line.replace(b"/freq",b"")):
            with self.subTest(bad=bad[-100:]),self.assertRaises(ValueError):
                p.transform(bad)

    def test_reject_unknown_stock_access(self):
        raw=fixture()
        extra=f"(allow shell {p.OLD} (file (write)))\n".encode()
        with self.assertRaises(ValueError):
            p.transform(raw+extra)
        with self.assertRaises(ValueError):
            p.transform(raw.replace(b"mlstrustedobject",b"otherattr"))
        with self.assertRaises(ValueError):
            p.transform(p.transform(raw))

    def test_other_split_cil_must_not_use_pump_or_lcd_type(self):
        p.check_other_policy({"platform":b"(type sysfs)","odm":b"\n"})
        for bad in (p.OLD,p.NEW,"/driver/micropump/enable"):
            with self.assertRaises(ValueError):
                p.check_other_policy({"unexpected":bad.encode()})

    def test_android_host_library_is_mandatory(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            compiler=root/"bin/secilc"
            compiler.parent.mkdir();compiler.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                v.android_host_library(compiler)
            library=root/"lib64/libsepol.so"
            library.parent.mkdir();library.write_bytes(b"fixture")
            self.assertEqual(v.android_host_library(compiler),library)

    def test_av_guard(self):
        bits={"getattr":1,"open":2,"write":4}
        before={(d,t):3 for d in v.DOMAINS for t in v.OBJECTS}
        after=dict(before)
        for d in v.DOMAINS:
            after[d,p.NEW]=7 if d=="vendor_init" else 3
        self.assertTrue(v.verify_access(before,after,bits)["stock_pump_access_preserved"])
        for bad in (("vendor_init",p.OLD),("vendor_init","sysfs"),
                    ("vendor_init",p.NEW),("system_app",p.NEW)):
            corrupt=dict(after); corrupt[bad]^=4
            with self.assertRaises(ValueError):
                v.verify_access(before,corrupt,bits)


if __name__=="__main__":
    unittest.main()
