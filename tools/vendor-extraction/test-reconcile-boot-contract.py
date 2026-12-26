#!/usr/bin/env python3
"""Host-only unit checks; no root, donor files, or device needed."""
import importlib.util
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "bridge", Path(__file__).with_name("reconcile-boot-contract.py"))
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class BridgeTests(unittest.TestCase):
    def records(self):
        a = {"type": stat.S_IFREG, "mode": 0o644, "sha256": "a",
             "xattrs": (("security.selinux", bridge.STOCK_LABEL.hex()),)}
        b = dict(a, sha256="b")
        return a, b

    def test_avb_partition_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            stock = Path(tmp) / "vendor_a.img"
            stock.write_bytes(b"test stock")
            seen = []
            def verify(*args):
                alias = args[-1]
                self.assertEqual(args[1:3], ("verify_image", "--image"))
                self.assertEqual(alias.name, "vendor.img")
                self.assertTrue(alias.is_symlink())
                self.assertEqual(alias.resolve(), stock.resolve())
                self.assertEqual(alias.read_bytes(), b"test stock")
                seen.append(alias)
            with patch.object(bridge.v5, "run", side_effect=verify):
                bridge.verify_stock_avb(stock, Path("/fake/avbtool"))
            self.assertEqual(len(seen), 1)
            self.assertFalse(seen[0].parent.exists())
            self.assertEqual(stock.read_bytes(), b"test stock")
            self.assertFalse((stock.parent / "vendor.img").exists())

    def test_scope(self):
        a, b = self.records()
        self.assertIsNone(bridge.reason("lib64/libcameraexample.so", a, b))
        for rel in ("lib64/libgpu_tonemapper.so", "lib64/libcamxdisplay.so",
                    "lib64/libbinder.so", "lib64/hw/libcamera.so",
                    "bin/hw/vendor.qti.camera.provider-service",
                    "etc/init/init.qcom.usb.sh"):
            self.assertIsNotNone(bridge.reason(rel, a, b), rel)
        self.assertIsNotNone(bridge.reason("lib64/libcameraexample.so",
                                           dict(a, hardlinks=("one", "two")), b))
        self.assertIsNotNone(bridge.reason("lib64/libcameraexample.so",
                                           dict(a, mode=0o4644), b))

    @unittest.skipUnless(shutil.which("cc") and shutil.which("readelf"), "requires cc and readelf")
    def test_dynamic_abi(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def make(name, code):
                src, out = root/(name+".c"), root/(name+".so")
                src.write_text(code)
                subprocess.run(["cc", "-shared", "-fPIC", "-Wl,-soname,libcameraexample.so",
                                "-o", str(out), str(src)], check=True)
                return bridge.abi(out, shutil.which("readelf"), android=False)
            a = make("a", "int process(int a) { return a+1; }")
            b = make("b", "int process(int a) { return a+2; }")
            c = make("c", "int process(int a) { return a+2; } int new_fn(void) { return 0; }")
            d = make("d", "extern int puts(const char *); int process(int a) { return puts(\"test\")+a; }")
            self.assertEqual(a, b)
            self.assertNotEqual(a, c)
            self.assertNotEqual(a, d)


if __name__ == "__main__":
    unittest.main()

