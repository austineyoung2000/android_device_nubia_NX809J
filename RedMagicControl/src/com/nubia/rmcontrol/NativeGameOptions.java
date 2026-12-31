/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

import android.os.Bundle;
import java.util.ArrayList;
import java.util.Arrays;

/** Stable, append-only profile schema. Only existing RedMagic Control settings, never arbitrary properties. */
final class NativeGameOptions {
    static final int INHERIT = -1;
    static final int VERSION = 1;
    static final class Option {
        final String id, label, key, kind, fallback, hint;
        final String[] names, values;
        final int zone;
        Option(String id, String label, String key, String fallback, String hint,
                String[] names, String[] values, String kind, int zone) {
            this.id = id; this.label = label; this.key = key; this.fallback = fallback;
            this.hint = hint; this.names = names; this.values = values; this.kind = kind; this.zone = zone;
        }
        boolean valid(int n) {
            if ("led".equals(kind)) return NativeLedPalette.valid(zone, n);
            if ("haptic".equals(kind)) return n == 0 || (n >= 5 && n <= 60);
            return n >= 0 && n < values.length;
        }
        int decode(String raw) {
            if ("led".equals(kind)) return NativeLedPalette.decode(zone, raw);
            if ("haptic".equals(kind)) {
                try { int n = Integer.parseInt(raw); return valid(n) ? n : 0; }
                catch (NumberFormatException e) { return 0; }
            }
            if ("pump".equals(id) && ("2".equals(raw) || "3".equals(raw))) return 1;
            if (values.length == 2 && "0".equals(values[0]) && "1".equals(values[1])) {
                if ("true".equalsIgnoreCase(raw) || "on".equalsIgnoreCase(raw)) return 1;
                if ("false".equalsIgnoreCase(raw) || "off".equalsIgnoreCase(raw)) return 0;
            }
            for (int i = 0; i < values.length; i++) if (values[i].equals(raw)) return i;
            for (int i = 0; i < values.length; i++) if (values[i].equals(fallback)) return i;
            return 0;
        }
        String encode(int n) {
            if (!valid(n)) throw new IllegalArgumentException("Invalid " + id);
            if ("led".equals(kind)) return NativeLedPalette.encode(zone, n);
            if ("haptic".equals(kind)) return Integer.toString(n);
            return values[n];
        }
        int current() { return decode(Prop.get(key, fallback)); }
        Bundle describe(int def, int selected) {
            Bundle b = new Bundle();
            b.putString("id", id); b.putString("label", label); b.putString("kind", kind);
            b.putString("hint", hint); b.putStringArray("choices", names);
            b.putInt("default", def); b.putInt("selected", selected);
            if (zone != 0) {
                b.putStringArray("effects", NativeLedPalette.EFFECTS);
                b.putStringArray("colors", NativeLedPalette.names(zone));
                b.putIntArray("swatches", NativeLedPalette.colors());
            }
            return b;
        }
    }
    private static Option choice(String id, String label, String key, String fallback, String hint,
            String[] names, String... values) {
        return new Option(id, label, key, fallback, hint, names, values, "choice", 0);
    }
    private static Option toggle(String id, String label, String key, String fallback, String hint) {
        return choice(id, label, key, fallback, hint, new String[]{"Off", "On"}, "0", "1");
    }
    private static Option led(String id, String label, String key, int zone) {
        return new Option(id, label, key, "", "", new String[0], new String[0], "led", zone);
    }
    static final Option[] OPTIONS = {
        toggle("cool", "Cool while gaming", "persist.sys.rm.gamecool", "1",
                "Uses native fan and pump arbitration in Performance mode."),
        choice("fan", "Gaming fan", "persist.sys.rm.gamecool.fan", "auto",
                "Off disables the gaming fan request; automatic and charging cooling can still run.",
                new String[]{"Off", "Auto", "1", "2", "3", "4", "5"}, "0", "auto", "1", "2", "3", "4", "5"),
        toggle("pump", "Manual liquid pump request", "persist.sys.cooling.level", "0",
                "Off removes only this manual request. Gaming and charging cooling can still run the pump."),
        choice("gpu", "GPU profile", "persist.sys.rm.gamegpu.mhz", "-1",
                "Performance mode only. Higher clocks increase heat and battery use; Ultimate pins 1200 MHz and is for short benchmarks, not sustained gaming. Thermal limits remain active.",
                new String[]{"Balanced", "Performance", "Max performance", "Ultimate (1200 MHz)"}, "-1", "902", "1050", "1200"),
        choice("touch", "Touch sampling", "persist.sys.rm.gametouch.rate", "4",
                "Performance mode only; stock touch rates.",
                new String[]{"180 Hz", "300 Hz", "360 Hz", "720 Hz"}, "0", "2", "3", "4"),
        toggle("charge", "Charge separation while gaming", ChargeSeparation.PROP_GAME, "1",
                "Uses native Performance-mode, battery limit and screen-off rules."),
        toggle("map", "Map shoulders to touch", "persist.sys.rm.trig_map", "0",
                "Enables RedMagic Control's native mapper for this game. Then open the Shoulder triggers tile to position L and R."),
        toggle("left", "Left shoulder trigger", "persist.sys.rm.trigger_left", "1", ""),
        toggle("right", "Right shoulder trigger", "persist.sys.rm.trigger_right", "1", ""),
        new Option("buzz", "Trigger vibration", "persist.sys.rm.trig_haptic", "0",
                "0 is off; 5–60 ms pulse length, not sensor sensitivity.",
                new String[0], new String[0], "haptic", 0),
        led("logo", "Logo", "persist.sys.rm.led.logo", 1),
        led("shoulder", "Shoulder strip", "persist.sys.rm.led.shoulder", 2),
        led("ring", "Fan ring", "persist.sys.rm.led.fan", 3)
    };

    static int[] inherited() {
        int[] a = new int[OPTIONS.length]; Arrays.fill(a, INHERIT); return a;
    }
    static boolean valid(int[] a) {
        if (a == null || a.length != OPTIONS.length) return false;
        for (int i = 0; i < a.length; i++)
            if (a[i] != INHERIT && !OPTIONS[i].valid(a[i])) return false;
        return true;
    }
    static boolean customized(int[] a) {
        if (!valid(a)) return false;
        for (int n : a) if (n != INHERIT) return true;
        return false;
    }
    static ArrayList<Bundle> describe(int[] defaults, int[] selections) {
        ArrayList<Bundle> out = new ArrayList<>();
        for (int i = 0; i < OPTIONS.length; i++) out.add(OPTIONS[i].describe(defaults[i], selections[i]));
        return out;
    }
    private NativeGameOptions() {}
}
