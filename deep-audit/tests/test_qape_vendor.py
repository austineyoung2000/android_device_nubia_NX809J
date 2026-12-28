"""Host-only tests: no root, real images, mounts or hardware needed."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "qape_vendor", Path(__file__).resolve().parents[1] / "repack_qape_vendor.py")
qape = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qape)

BASE = (b"# original QAPE rules\nread: 1\nopenat: 1\nclose: 1\n"
        b"fstat: 1\nmmap: arg2 in ~PROT_EXEC || arg2 in ~PROT_WRITE\n"
        b"mprotect: arg2 in ~PROT_EXEC || arg2 in ~PROT_WRITE\n"
        b"socket: arg0 == AF_UNIX\n")

class QapePolicyTest(unittest.TestCase):
    def test_only_lseek_added(self):
        patched = qape.patch_policy(BASE, BASE)
        self.assertEqual(patched, BASE + b"lseek: 1\n")
        self.assertEqual(qape.policy_rules(patched),
                         {**qape.policy_rules(BASE), "lseek": "1"})

    def test_no_final_newline(self):
        original = BASE.rstrip(b"\n")
        self.assertEqual(qape.patch_policy(original, original),
                         original + b"\nlseek: 1\n")

    def test_refuse_mismatched_stock(self):
        with self.assertRaisesRegex(ValueError, "Stock and hybrid"):
            qape.patch_policy(BASE, BASE + b"getpid: 1\n")

    def test_refuse_existing_lseek(self):
        for rule in (b"lseek: 1\n", b"lseek: arg0 == 3\n", b"lseek: 0\n"):
            with self.subTest(rule=rule), self.assertRaisesRegex(ValueError, "already present"):
                qape.patch_policy(BASE + rule, BASE + rule)

    def test_refuse_unknown_syntax(self):
        for line in (b"@include another.policy\n", b"read: 0\n", b"unexpected\n", b"\x00"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                qape.patch_policy(BASE + line, BASE + line)

    def test_refuse_unrelated_policy(self):
        with self.assertRaisesRegex(ValueError, "Unexpected QAPE"):
            qape.patch_policy(b"read: 1\n", b"read: 1\n")

if __name__ == "__main__":
    unittest.main()
