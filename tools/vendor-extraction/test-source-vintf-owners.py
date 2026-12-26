#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("source_vintf", Path(__file__).with_name("source-vintf-owners.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class SourceVintfTest(unittest.TestCase):
    def test_exact_legacy_property(self):
        src = 'cc_binary {\n    name: "power",\n    vintf_fragments: ["power.xml"],\n    vendor: true,\n}\n'
        dst = m.patch_bp(src, "power.xml", "native_power")
        self.assertNotIn("vintf_fragments:", dst)
        self.assertIn('name: "power"', dst)
        self.assertIn('src: "power.xml"', dst)
        self.assertIn('name: "native_power"', dst)
        for bad in (src + src, dst, src.replace("power.xml", "other.xml")):
            with self.assertRaises(ValueError):
                m.patch_bp(bad, "power.xml", "native_power")

    def test_existing_instances(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"manifest.xml"
            p.write_text('<manifest type="device"><hal format="aidl"><name>test.hal</name><version>7</version><fqname>ITest/default</fqname></hal></manifest>')
            m.source_signature(p, "test.hal", {"ITest/default"})
            with self.assertRaises(ValueError):
                m.source_signature(p, "test.hal", {"ITest/other"})

    def test_prepare_preserves_live_source(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/"src"; out = Path(d)/"out"
            for directory, (file, module, hal, instance) in m.LEGACY.items():
                p = src/directory
                p.mkdir(parents=True)
                (p/"Android.bp").write_text('cc_binary {\n    vintf_fragments: ["'+file+'"],\n}\n')
                (p/file).write_text('<manifest type="device"><hal format="aidl"><name>'+hal+'</name><fqname>'+instance+'</fqname></hal></manifest>')
            p = src/m.AUDIO_PATH; p.mkdir(parents=True)
            (p/"Android.bp").write_text('vintf_fragment { name: "'+m.AUDIO+'", }')
            (p/m.AUDIO).write_text('<manifest type="device"><hal format="aidl"><name>android.hardware.audio.core</name>' + ''.join('<fqname>'+n+'</fqname>' for n in m.AUDIO_NAMES)+'</hal></manifest>')
            m.prepare(src,out)
            self.assertEqual(len(list(out.rglob("Android.bp"))),4)
            for directory, (file,module,hal,instance) in m.LEGACY.items():
                self.assertIn("vintf_fragments:",(src/directory/"Android.bp").read_text())
                self.assertIn(module,(out/directory/"Android.bp").read_text())
            self.assertEqual(len(set(m.packages())),5)

if __name__ == "__main__":
    unittest.main()
