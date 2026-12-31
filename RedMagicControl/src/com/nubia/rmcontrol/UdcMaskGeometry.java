package com.nubia.rmcontrol;

/** Native NX809J panel coordinates mapped to the two supported framebuffer sizes. */
final class UdcMaskGeometry {
    private static final int PANEL_W = 1216;
    private static final int PANEL_H = 2688;
    private static final int HIGH_W = 1064;
    private static final int HIGH_H = 2352;
    private static final float CX = 608f;
    private static final float CY = 70f;
    // Preserve the measured V5 tolerance (stock estimate: 42 px).
    private static final float RADIUS = 48f;

    // Android Surface.ROTATION_0/90/180/270 use values 0/1/2/3.
    static float scale(int rotation, int width, int height) {
        final boolean sideways = rotation == 1 || rotation == 3;
        final int portraitWidth = sideways ? height : width;
        final int portraitHeight = sideways ? width : height;
        // Do not infer panel dimensions or apply NX809J scaling to unknown sizes.
        return portraitWidth == HIGH_W && portraitHeight == HIGH_H
                ? (float) HIGH_W / PANEL_W : 1f;
    }

    static float x(int rotation, float scale) {
        switch (rotation) {
            case 1: return CY * scale;
            case 2: return (PANEL_W - CX) * scale;
            case 3: return (PANEL_H - CY) * scale;
            default: return CX * scale;
        }
    }

    static float y(int rotation, float scale) {
        switch (rotation) {
            case 1: return (PANEL_W - CX) * scale;
            case 2: return (PANEL_H - CY) * scale;
            case 3: return CX * scale;
            default: return CY * scale;
        }
    }

    static float radius(float scale) {
        return RADIUS * scale;
    }

    private UdcMaskGeometry() {}
}
