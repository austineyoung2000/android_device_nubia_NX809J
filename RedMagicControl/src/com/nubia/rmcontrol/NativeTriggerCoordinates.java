/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

/** Same canonical panel coordinate convention as TriggerMapperActivity and trigger_map.c. */
final class NativeTriggerCoordinates {
    static boolean valid(int[] v) {
        if (v == null || v.length != 4) return false;
        for (int n : v) if (n < 0 || n > 1000) return false;
        return true;
    }

    static boolean landscape(int rotation) {
        return rotation == 1 || rotation == 3;
    }

    static int[] toPanel(int[] screen, boolean land) {
        return land ? new int[]{1000 - screen[1], screen[0], 1000 - screen[3], screen[2]}
                : screen.clone();
    }

    static int[] toScreen(int[] panel, boolean land) {
        return land ? new int[]{panel[1], 1000 - panel[0], panel[3], 1000 - panel[2]}
                : panel.clone();
    }

    private NativeTriggerCoordinates() {}
}
