import hashlib
import pathlib
import re
import sys
import unittest
HERE = pathlib.Path(__file__).resolve().parents[1]
DEVICE = HERE.parents[1]
sys.path.insert(0, str(HERE))
import repack

class Parity(unittest.TestCase):
    def test_v3_input_immutable(self):
        self.assertEqual(hashlib.sha256((DEVICE/"hwlevels/redmagic_hw_arm.rc").read_bytes()).hexdigest(),repack.V3)
    def test_no_legacy_hardware_writers(self):
        text=(DEVICE/"hwlevels/redmagic_hw_arm_parity.rc").read_text()
        for prop in ("persist.sys.fan.level","persist.sys.cooling.level",
                     "persist.sys.power_mode_perf","persist.sys.rm.chargecool.active"):
            self.assertNotRegex(text,r"(?m)^on property:"+re.escape(prop)+r"=")
        self.assertNotIn("battery_charging_enabled",text)
        for level in range(6):
            self.assertIn("on property:sys.rm.hw.fan="+str(level),text)
    def test_gpu_whitelisted_and_reset(self):
        text=(DEVICE/"hwlevels/redmagic_hw_arm_parity.rc").read_text()
        self.assertEqual(set(re.findall(r"(?m)^on property:sys.rm.game_perf=1 && property:persist.sys.rm.gamegpu.mhz=(.*)$",text)),{"-1","902","1050","1200"})
        self.assertIn("on property:sys.rm.game_perf=0",text)
    def test_prop_bridges(self):
        props=(DEVICE/"sepolicy/system_ext/property_contexts").read_text()
        policy=(DEVICE/"sepolicy/system_ext/nx809j_rmc_parity.te").read_text()
        for key in ("sys.rm.game_front","sys.rm.game_perf","sys.rm.hw.fan","sys.rm.hw.pump","sys.rm.hw.touch",
                    "persist.sys.rm.gametouch.rate","persist.sys.rm.edge_reject","sys.rm.haptic_test"):
            self.assertRegex(props,r"(?m)^"+re.escape(key)+r" u:object_r:nx809j_\w+_prop:s0 exact ")
        self.assertNotIn("set_prop(vendor_init,",policy)
        self.assertIn("set_prop(system_server, nx809j_game_session_prop)",policy)
    def test_cil_delta_only(self):
        src=b"vendor_hal_perf_client vendor_hal_perf_server init_202504 servicemanager_202504 hwservicemanager_202504\n"
        patch=repack.patch_cil(src)
        self.assertTrue(patch.startswith(src))
        self.assertIn(b"(type gameperfd)",patch)
        self.assertNotIn(b"(property_service (set))",patch)
        with self.assertRaises(ValueError): repack.patch_cil(patch)
        with self.assertRaises(ValueError): repack.patch_contexts(b"/vendor/bin/gameperfd u:object_r:old:s0\n")
    def test_daemon_does_not_own_hardware(self):
        src=(DEVICE/"gameperf/gameperfd.cpp").read_text()
        self.assertNotIn("SetProperty(",src)
        self.assertNotIn("SetNetAffinity(",src)
        self.assertNotIn("TouchBoost(",src)
        self.assertIn("8000",src)
        self.assertIn('"sys.rm.game_perf"',src)
    def test_split_leds(self):
        text=(DEVICE/"hwlevels/redmagic_hw_arm_parity.rc").read_text()
        for zone in ("logo","shoulder","fan"):
            self.assertIn("persist.sys.rm.led."+zone,text)
        self.assertIn("property:persist.sys.rm.lights_quiet=1",text)

if __name__=="__main__":
    unittest.main()
