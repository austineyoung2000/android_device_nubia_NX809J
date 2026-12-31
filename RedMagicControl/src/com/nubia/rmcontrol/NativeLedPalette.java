/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

import java.util.Arrays;
import java.util.Locale;

/** Native AW22xxx preset IDs. No RGB register programming or firmware loading. */
final class NativeLedPalette {
    static final String[] EFFECTS = {"Off", "Constant", "Breathing", "Flash"};
    private static final int[] EFFECT_IDS = {0, 2, 3, 4};
    private static final int[] COLOR_IDS = {1, 3, 4, 5, 6, 7, 8, 9, 101, 102, 103, 104, 105, 106, 107, 108};
    private static final String[] NAMES = {"Red", "Orange", "Yellow", "Green", "Cyan", "Blue",
            "Purple", "Pink", "RGB 1", "RGB 2", "RGB 3", "RGB 4", "RGB 5", "RGB 6", "RGB 7", "RGB 8"};
    // Same physical palette as the Toolbox; RGB firmware programs get a rainbow preview, not
    // a claim that a specific gradient is the actual animation.
    private static final int[] COLORS = {0xffff0000, 0xffff8000, 0xffffff00, 0xff00ff00,
            0xff00ffff, 0xff0000ff, 0xffff00ff, 0xffff007e};
    static int count(int zone) { return zone == 3 ? 16 : 8; }
    static String[] names(int zone) { return Arrays.copyOf(NAMES, count(zone)); }
    static int[] colors() { return COLORS.clone(); }
    static boolean valid(int zone, int selection) {
        return zone >= 1 && zone <= 3 && selection >= 0 && selection < EFFECT_IDS.length * count(zone);
    }
    static String encode(int zone, int selection) {
        if (!valid(zone, selection)) throw new IllegalArgumentException("Invalid LED preset");
        int n = count(zone);
        return String.format(Locale.ROOT, "0x%d%03d%03d", zone,
                EFFECT_IDS[selection / n], COLOR_IDS[selection % n]);
    }
    static int decode(int zone, String raw) {
        if (raw == null || raw.length() != 9 || !raw.startsWith("0x" + zone)) return 0;
        try {
            int effect = Integer.parseInt(raw.substring(3, 6));
            int color = Integer.parseInt(raw.substring(6, 9));
            int f = 0, c = 0;
            for (int i = 0; i < EFFECT_IDS.length; i++) if (EFFECT_IDS[i] == effect) f = i;
            for (int i = 0; i < count(zone); i++) if (COLOR_IDS[i] == color) c = i;
            return f * count(zone) + c;
        } catch (NumberFormatException ignored) { return 0; }
    }
    private NativeLedPalette() {}
}
