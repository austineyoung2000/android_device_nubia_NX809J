"""Guard the V3 cooling property bridge without modifying hardware or Android policy."""
import hashlib
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP = ROOT / "RedMagicControl/src/com/nubia/rmcontrol"
POL = ROOT / "sepolicy/system_ext"
RC = ROOT / "hwlevels/redmagic_hw_arm.rc"

class CoolingBridgeTest(unittest.TestCase):
    def test_unchanged_v3_odm_and_numeric_actions(self):
        raw = RC.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "753068a1f101489d27cd8a59a0f3dfacdb5fb17eaf334e07fbedcb9476dab4b9")
        text = raw.decode()
        self.assertEqual(re.findall(r"^on property:persist\.sys\.fan\.level=(\d+)$", text, re.M),
                         list("012345"))
        self.assertEqual(re.findall(r"^on property:persist\.sys\.cooling\.level=(\d+)$", text, re.M),
                         list("01"))

    def test_exact_property_names_and_types(self):
        contexts = {}
        for line in (POL / "property_contexts").read_text().splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                fields = line.split()
                contexts[fields[0]] = fields[1:]
        for key in ("persist.sys.fan.level", "persist.sys.cooling.level"):
            self.assertEqual(contexts[key], ["u:object_r:nx809j_manual_cooling_prop:s0", "exact", "string"])
        for key in ("persist.sys.rm.chargecool.active", "persist.sys.rm.chargecool.fan"):
            self.assertEqual(contexts[key], ["u:object_r:nx809j_charge_cooling_prop:s0", "exact", "string"])
        self.assertEqual({k for k,v in contexts.items() if v[0] == "u:object_r:nx809j_manual_cooling_prop:s0"},
                         {"persist.sys.fan.level", "persist.sys.cooling.level"})
        self.assertEqual({k for k,v in contexts.items() if v[0] == "u:object_r:nx809j_charge_cooling_prop:s0"},
                         {"persist.sys.rm.chargecool.active", "persist.sys.rm.chargecool.fan"})
        self.assertEqual(contexts["persist.sys.rm."], ["u:object_r:rm_ctrl_prop:s0"])
        self.assertEqual(contexts["sys.rm.battery.limit_hold"], ["u:object_r:nx809j_charge_control_prop:s0", "exact", "bool"])
        self.assertEqual(contexts["sys.rm.battery.owned_hold"], ["u:object_r:nx809j_charge_control_prop:s0", "exact", "bool"])

    def test_vendor_read_only_only_existing_bridge(self):
        raw = (POL / "rmcontrol.te").read_text()
        self.assertIn("system_internal_prop(rm_hw_prop)", raw)
        self.assertIn("set_prop(system_app, rm_hw_prop)", raw)
        self.assertNotIn("get_prop(vendor_init, rm_hw_prop)", raw)
        self.assertNotIn("set_prop(vendor_init, rm_hw_prop)", raw)
        hw = (POL / "hwcontrol.te").read_text()
        self.assertIn("set_prop(hwcontrol, rm_hw_prop)", hw)
        self.assertIn("system_internal_prop(rm_ctrl_prop)", hw)
        rules = [l.strip() for l in (POL / "nx809j_charge_cooling.te").read_text().splitlines()
                 if l.strip() and not l.lstrip().startswith("#")]
        self.assertEqual(rules, [
            "system_restricted_prop(nx809j_charge_cooling_prop)",
            "get_prop(vendor_init, nx809j_charge_cooling_prop)",
            "set_prop(system_app, nx809j_charge_cooling_prop)",
            "get_prop(hwcontrol, nx809j_charge_cooling_prop)",
            "system_restricted_prop(nx809j_manual_cooling_prop)",
            "get_prop(vendor_init, nx809j_manual_cooling_prop)",
            "set_prop(system_app, nx809j_manual_cooling_prop)",
            "set_prop(hwcontrol, nx809j_manual_cooling_prop)",
        ])

    def test_existing_ui_aligned_with_existing_odm(self):
        settings = (APP / "SettingsActivity.java").read_text()
        tile = (APP / "CoolingTile.java").read_text()
        startup = (APP / "RmApp.java").read_text()
        self.assertIn('levelRow(cooling, "Liquid cooling pump", CoolingTile.PROP_LEVEL,\n'
                      '                new String[]{"Off", "On"}, false);', settings)
        self.assertIn('protected int maxLevel() { return 1; }', tile)
        self.assertNotIn("migrateLegacyLevel", startup)
        self.assertIn('sp.setSelection(clamp(parseInt(Prop.get(key, "0"), 0), 0, names.length - 1));', settings)

    def test_release_stale_request_without_charging_changes(self):
        charge = (APP / "ChargeCooling.java").read_text()
        self.assertIn('if (!sHolding && "0".equals(Prop.get(PROP_ACTIVE, "0").trim())) return;', charge)
        self.assertIn('Prop.set(PROP_ACTIVE, "0");', charge)
        self.assertIn("DEFAULT_ON_UA = 2000000", charge)
        self.assertIn("OFF_MARGIN_UA = 400000", charge)
        self.assertIn("RELEASE_HOLD_MS = 120_000L", charge)
        self.assertNotRegex(charge, r'Prop\.set\("persist\.sys\.(fan|cooling)\.level"')
        self.assertNotIn("battery_charging_enabled", charge)

if __name__ == "__main__":
    unittest.main()
