import importlib.util
import unittest
from pathlib import Path

def load(name):
    p=Path(__file__).with_name(name+".py")
    s=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m

src=load("audit-oem-source-integration")
ctx=load("audit-oem-context-integration")
ALIASES={"proc":["proc","proc_firmware_config"],"sysfs":["sysfs"],"untrusted_app":["untrusted_app"]}
PUBLIC="\n".join(f"(typeattribute {n}_202604)" for a in ALIASES.values() for n in a)
MAP="\n".join(f"(typeattributeset {n}_202604 ({n}))" for a in ALIASES.values() for n in a)
PROJ="\n".join(f"(typeattribute nx809j_projection_{k}_202504)\n(typeattributeset nx809j_projection_{k}_202504 ({' '.join(v)}))" for k,v in ALIASES.items())+"""
(type sample-domain)
(roletype object_r sample-domain)
(typeattributeset domain (sample-domain))
(allow sample-domain nx809j_projection_proc_202504 (file (read open)))
(allowx sample-domain self (ioctl socket ((range 0xc300 0xc305))))
"""

class SourceTests(unittest.TestCase):
    def test_source_and_harness(self):
        s,d,c=src.render(PROJ,PUBLIC,MAP)
        self.assertIn("allow sample-domain { proc proc_firmware_config }:file { read open };",s)
        self.assertIn("allowxperm sample-domain self:socket ioctl { 0xc300-0xc305 };",s)
        self.assertEqual(d,["sample-domain"])
        v,_,_=src.render(PROJ,PUBLIC,MAP,True)
        self.assertIn("{ proc_202604 proc_firmware_config_202604 }",v)
    def test_missing_mapping_fails(self):
        with self.assertRaises(ValueError):
            src.render(PROJ,PUBLIC,MAP.replace("(proc_firmware_config)","(proc_firmware_config extra)"))
    def test_unknown_form_fails(self):
        with self.assertRaises(ValueError):
            src.render(PROJ+"(permissive sample-domain)\n",PUBLIC,MAP)
    def test_property_prefix_default(self):
        self.assertTrue(ctx.property_overlap(["vendor.foo","x"],["vendor.foo.bar","y","exact"]))
        self.assertFalse(ctx.property_overlap(["vendor.foo","x","exact"],["vendor.foo.bar","y","exact"]))
        self.assertTrue(ctx.property_overlap(["vendor.foo","x","prefix"],["vendor.foo","y","exact"]))
    def test_literal_labels(self):
        raw="/vendor/bin(/.*)? u:object_r:vendor_file:s0\n/vendor/bin/a\\.sh u:object_r:a_exec:s0\n"
        self.assertEqual(ctx.lookup(raw,["/vendor/bin/a.sh","/vendor/bin/axbsh"]),
                         {"/vendor/bin/a.sh":"u:object_r:a_exec:s0","/vendor/bin/axbsh":"u:object_r:vendor_file:s0"})

if __name__=="__main__":
    unittest.main()
