# SPDX-License-Identifier: Apache-2.0
"""Static guardrails for the stock Lights HAL DAC-only candidate."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
RC = "rootdir/etc/init/nx809j-rgb-hal-permissions.rc"
NODE = "/sys/class/leds/aw22xxx_led/rgb"


class RgbHalPermissionsTest(unittest.TestCase):
    def test_only_one_attribute_and_no_hardware_writes(self):
        commands = [line.strip() for line in (ROOT / RC).read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith("#")]
        grant = [f"chown system system {NODE}", f"chmod 0664 {NODE}"]
        self.assertEqual(commands, ["on post-fs-data", *grant, "on boot", *grant])

    def test_installed_to_rebuilt_system_ext_not_donor_partitions(self):
        device_mk = (ROOT / "device.mk").read_text()
        entries = [line.strip() for line in device_mk.splitlines() if RC in line]
        self.assertEqual(entries, [
            f"$(LOCAL_PATH)/{RC}:"
            "$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/nx809j-rgb-hal-permissions.rc",
        ])


if __name__ == "__main__":
    unittest.main()
