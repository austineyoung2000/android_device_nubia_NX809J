#!/usr/bin/env python3
"""Host-only fixtures; no firmware, device, root, network or Android build."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("closure", Path(__file__).with_name("audit-offline-closure.py"))
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def test_android_aliases_and_cycles(self):
        paths = {
            "/vendor/lib64/real.so":{"kind":"file"},
            "/vendor/lib64/alias.so":{"kind":"link","target":"real.so"},
            "/vendor/lib64/absolute.so":{"kind":"link","target":"/system/vendor/lib64/real.so"},
            "/vendor/lib64/loop.so":{"kind":"link","target":"loop.so"},
            "/vendor/other":{"kind":"link","target":"/odm/lib64"},
            "/odm/lib64/foo.so":{"kind":"file"},
        }
        self.assertEqual(audit.resolve_path("/vendor/lib64/alias.so", paths), "/vendor/lib64/real.so")
        self.assertEqual(audit.resolve_path("/vendor/lib64/absolute.so", paths), "/vendor/lib64/real.so")
        self.assertEqual(audit.resolve_path("/vendor/other/foo.so", paths), "/odm/lib64/foo.so")
        self.assertIsNone(audit.resolve_path("/vendor/lib64/loop.so", paths))
        self.assertIsNone(audit.resolve_path("/host/file", paths))

    def test_init_and_vintf(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            rc = root/"qspa.rc"
            rc.write_text('service vendor.qspa-service /vendor/bin/vendor.qti.qspa-service\n    class hal\n    user system\n    interface aidl name/default\non boot\n    start foo\nimport /vendor/etc/init/a.rc\n')
            services, imports, errors = audit.init_records([("/vendor/etc/init/qspa.rc", rc)])
            self.assertFalse(errors)
            self.assertEqual(services["vendor.qspa-service"][0]["options"], ["class hal","user system","interface aidl name/default"])
            self.assertEqual(imports[0]["target"], "/vendor/etc/init/a.rc")
            manifest = root/"manifest.xml"
            manifest.write_text('<manifest><hal format="aidl"><name>vendor.qti.hardware.qspa</name><version>1</version><fqname>IQspa/default</fqname></hal></manifest>')
            hals, errors = audit.vintf_records([("/vendor/etc/vintf/manifest.xml",manifest)])
            self.assertFalse(errors)
            self.assertEqual(hals["vendor.qti.hardware.qspa"][0]["versions"], ["1"])

    @unittest.skipUnless(shutil.which("cc") and Path("/usr/bin/readelf").is_file(), "requires binutils and cc")
    def test_real_elf_missing_and_incompatible_provider(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            stock, candidate, external = (root/x for x in ("stock","candidate","system"))
            for d in (stock,candidate,external):
                (d/"lib64").mkdir(parents=True)
                (d/"bin").mkdir()
            def compile_lib(dest, source, args=()):
                src=root/"input.c"
                src.write_text(source)
                subprocess.run(["cc","-shared","-fPIC","-nostdlib", str(src), *args, "-o",str(dest)], check=True)
            old=stock/"lib64/libdep.so"
            compile_lib(old,"int used(void){return 1;}",["-Wl,-soname,libdep.so"])
            lib=stock/"lib64/libconsumer.so"
            compile_lib(lib,"extern int used(void); int consumer(void){return used();}",
                        ["-Wl,-soname,libconsumer.so","-L"+str(old.parent),"-Wl,--no-as-needed","-ldep"])
            shutil.copyfile(lib,candidate/"lib64/libconsumer.so")
            shutil.copyfile(old,external/"lib64/libdep.so")
            shutil.copyfile(lib,stock/"bin/vendor.qti.qspa-service")
            cache={}
            a=audit.scan(stock,"vendor",cache)
            b=audit.scan(candidate,"vendor",cache)
            e=audit.scan(external,"system",cache,external=True)
            self.assertEqual(a["errors"],{})
            self.assertIn("used",a["elf"]["/vendor/lib64/libconsumer.so"]["undefined"])
            self.assertIn("used",a["elf"]["/vendor/lib64/libdep.so"]["defined"])
            r=audit.analyze(a,b,e)
            edges=r["stock_vendor_provider_gaps_for_candidate_consumers"]["libdep.so"]
            self.assertEqual(edges[0]["consumer"],"/vendor/lib64/libconsumer.so")
            self.assertEqual(edges[0]["external_stage_providers"],["/system/lib64/libdep.so"])
            self.assertIn("libdep.so",r["stock_service_dependency_closures"][audit.QSPA_ROOT]["vendor_provider_gaps"])
            compile_lib(candidate/"lib64/libdep.so","int unused(void){return 2;}",["-Wl,-soname,libdep.so"])
            b=audit.scan(candidate,"vendor",cache)
            r=audit.analyze(a,b,e)
            self.assertNotIn("libdep.so",r["stock_vendor_provider_gaps_for_candidate_consumers"])
            self.assertEqual(r["changed_provider_missing_imported_stock_symbols"][0]["missing_stock_exports"],["used"])

    def test_arch_mismatch(self):
        consumer={"class":"ELF64","machine":"AArch64"}
        provider={"class":"ELF32","machine":"ARM"}
        self.assertFalse(audit.compatible(consumer,provider))

if __name__ == "__main__":
    unittest.main()
