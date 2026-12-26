import importlib.util
import unittest
from pathlib import Path

def module(name):
    p=Path(__file__).with_name(name+".py")
    s=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m

ctx=module("audit-oem-context-owners")
eff=module("audit-oem-effective-policy")

class EvidenceTest(unittest.TestCase):
    def test_registration_binderized_only(self):
        text="""===== AIDL SERVICES =====
Found 1 services:
0\tvendor.a.IFoo/default: [vendor.a.IFoo]
===== HIDL SERVICES =====
X vendor.a@1.0::IFoo/default
| All HIDL interfaces getService()
vendor.b@1.0::IBar/default
===== END =====
"""
        self.assertEqual(ctx.parse_registrations(text),({"vendor.a.IFoo/default"},{"vendor.a::IFoo"}))
    def test_genfs_longest(self):
        text='(genfscon proc "/" (u object_r proc ((s0) (s0))))\n(genfscon proc "/foo" file (u object_r foo ((s0) (s0))))'
        rows=ctx.genfs_rows(text)
        self.assertEqual(ctx.ancestor_matches(rows,"proc","/foo/bar","file")[0][3],"foo")
        self.assertEqual(ctx.ancestor_matches(rows,"proc","/foo/bar","dir")[0][3],"proc")
    def test_xperm_union(self):
        result=eff.canonical(["256\ta\tb\tc\tioctl:03:1\n","256\ta\tb\tc\tioctl:03:2\n","1\ta\tb\tc\tread\n"])
        self.assertEqual(result,{"1\ta\tb\tc\tread","256\ta\tb\tc\tioctl:03:"+format(3,"064x")})

if __name__=="__main__":unittest.main()
