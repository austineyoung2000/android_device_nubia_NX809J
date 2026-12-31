/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

import java.util.Arrays;

public final class NativeTriggerCoordinatesTest {
    public static void main(String[] args) {
        final int[][] cases = {{0, 0, 1000, 1000}, {150, 850, 850, 850},
                {1, 999, 642, 381}, {500, 500, 500, 500}, {1000, 0, 0, 1000}};
        for (int rotation = 0; rotation < 4; rotation++) {
            boolean land = NativeTriggerCoordinates.landscape(rotation);
            for (int[] screen : cases) {
                int[] canonical = NativeTriggerCoordinates.toPanel(screen, land);
                if (!NativeTriggerCoordinates.valid(canonical)
                        || !Arrays.equals(screen, NativeTriggerCoordinates.toScreen(canonical, land))) {
                    throw new AssertionError("Round trip rotation " + rotation);
                }
                // Mirror the actual canonical-to-ABS mapping and input rotation.
                for (int i = 0; i < 4; i += 2) {
                    int x = canonical[i], y = canonical[i + 1];
                    if (rotation == 2 || rotation == 3) { x = 1000 - x; y = 1000 - y; }
                    int sx = x, sy = y;
                    if (rotation == 1) { sx = y; sy = 1000 - x; }
                    if (rotation == 2) { sx = 1000 - x; sy = 1000 - y; }
                    if (rotation == 3) { sx = 1000 - y; sy = x; }
                    if (sx != screen[i] || sy != screen[i + 1]) {
                        throw new AssertionError("Daemon convention rotation " + rotation);
                    }
                }
            }
        }
        if (NativeTriggerCoordinates.valid(null)
                || NativeTriggerCoordinates.valid(new int[]{1, 2})
                || NativeTriggerCoordinates.valid(new int[]{1, 2, 3, 1001})
                || NativeTriggerCoordinates.valid(new int[]{-1, 2, 3, 4})) {
            throw new AssertionError("Invalid coordinate accepted");
        }
        System.out.println("PASS: canonical coordinates, both orientations, all four rotations, invalid values");
    }
}
