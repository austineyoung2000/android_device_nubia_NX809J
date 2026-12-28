# SPDX-License-Identifier: Apache-2.0
"""Static checks for the NX809J RGB-only property bridge; not a sepolicy compile."""
import hashlib
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
RGB_TYPE = "nx809j_rgb_control_prop"
KEYS = {
    "persist.sys.rm.led.logo",
    "persist.sys.rm.led.shoulder",
    "persist.sys.rm.led.fan",
    "persist.sys.rm.lights_quiet",
    "persist.sys.rm.fan_rgb.active",
    "persist.sys.rm.fan_rgb.value",
    "sys.rm.settings_rev",
}
RC_SHA256 = "753068a1f101489d27cd8a59a0f3dfacdb5fb17eaf334e07fbedcb9476dab4b9"


class RgbPolicyTest(unittest.TestCase):
    def test_exact_keys_cover_all_rgb_init_actions(self):
        rc = (ROOT / "hwlevels/redmagic_hw_arm.rc").read_bytes()
        self.assertEqual(hashlib.sha256(rc).hexdigest(), RC_SHA256)
        commands = "\n".join(line for line in rc.decode().splitlines()
                             if not line.lstrip().startswith("#"))
        actions = re.split(r"(?m)^on ", commands)
        consumed = set()
        for action in actions:
            if "/sys/class/leds/aw22xxx_led/" not in action:
                continue
            header = action.splitlines()[0]
            consumed.update(re.findall(r"property:([^= ]+)=", header))
            consumed.update(re.findall(r"\$\{([^}:]+)(?::-.*?)?\}", action))
        self.assertEqual(consumed, KEYS)

    def test_exact_contexts_and_no_broad_export(self):
        context = (ROOT / "sepolicy/system_ext/property_contexts").read_text()
        mapped = set()
        for line in context.splitlines():
            fields = line.split()
            if len(fields) < 2 or fields[1] != f"u:object_r:{RGB_TYPE}:s0":
                continue
            self.assertEqual(fields[2:], ["exact", "string"])
            mapped.add(fields[0])
        self.assertEqual(mapped, KEYS)
        self.assertRegex(context, r"(?m)^persist\.sys\.rm\.\s+u:object_r:rm_ctrl_prop:s0$")
        self.assertRegex(context, r"(?m)^sys\.rm\.\s+u:object_r:rm_ctrl_prop:s0$")
        self.assertRegex(context, r"(?m)^persist\.sys\.fan\.level\s+u:object_r:nx809j_manual_cooling_prop:s0 exact string$")
        self.assertRegex(context, r"(?m)^persist\.sys\.cooling\.level\s+u:object_r:nx809j_manual_cooling_prop:s0 exact string$")
        self.assertRegex(context, r"(?m)^sys\.rm\.battery\.owned_hold\s+u:object_r:nx809j_charge_control_prop:s0 exact bool$")

    def test_vendor_init_read_only_system_writers_preserved(self):
        policy = (ROOT / "sepolicy/system_ext/nx809j_rgb_control.te").read_text()
        rules = {line.strip() for line in policy.splitlines()
                 if line.strip() and not line.lstrip().startswith("#")}
        self.assertEqual(rules, {
            f"system_restricted_prop({RGB_TYPE})",
            f"get_prop(vendor_init, {RGB_TYPE})",
            f"set_prop(system_app, {RGB_TYPE})",
            f"set_prop(hwcontrol, {RGB_TYPE})",
            f"set_prop(system_server, {RGB_TYPE})",
        })


if __name__ == "__main__":
    unittest.main()
