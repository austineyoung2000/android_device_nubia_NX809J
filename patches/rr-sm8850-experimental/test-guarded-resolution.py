#!/usr/bin/env python3
"""Host-only tests for the one additional config replacement (no device writes)."""
import importlib.util
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location(
    "v5", Path(__file__).with_name("native-display-v5.py"))
v5 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v5)

FIXTURE = b'''<?xml version="1.0" ?>
<Targets>
  <Target name="sun">
    <PanelResolution width="1080" height="2400"/>
  </Target>
  <Target name="canoe">
    <PanelResolution width="1440" height="3200">
      <ScalingResolution w="1080" h="2400"/>
    </PanelResolution>
  </Target>
</Targets>
'''
ENTRY = b'''    <PanelResolution width="1216" height="2688">
      <ScalingResolution w="1064" h="2352"/>
    </PanelResolution>
'''

class GuardedResolutionTest(unittest.TestCase):
    def test_only_one_entry(self):
        patched = v5.guarded_resolution_config(FIXTURE)
        self.assertEqual(patched.count(ENTRY), 1)
        self.assertEqual(patched.replace(ENTRY, b""), FIXTURE)
        self.assertEqual(len(v5.PINS), 8)
        self.assertNotIn(v5.RESOLUTION_XML, v5.PINS)

    def test_fail_closed(self):
        for bad in (v5.guarded_resolution_config(FIXTURE),
                    FIXTURE.replace(b'name="canoe"', b'name="not-canoe"'),
                    b'not xml'):
            with self.subTest(data=bad):
                with self.assertRaises((ValueError, ET.ParseError)):
                    v5.guarded_resolution_config(bad)

    def test_crlf(self):
        original = FIXTURE.replace(b"\n", b"\r\n")
        patched = v5.guarded_resolution_config(original)
        self.assertEqual(patched.replace(ENTRY.replace(b"\n", b"\r\n"), b""), original)

if __name__ == "__main__":
    unittest.main()
