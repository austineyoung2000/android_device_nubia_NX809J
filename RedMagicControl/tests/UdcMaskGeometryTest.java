package com.nubia.rmcontrol;

public final class UdcMaskGeometryTest {
    private static void eq(float actual, float expected) {
        if (Math.abs(actual - expected) > 0.0001f) {
            throw new AssertionError(actual + " != " + expected);
        }
    }

    public static void main(String[] args) {
        final float[][] max = {{608,70}, {70,608}, {608,2618}, {2618,608}};
        final float[][] high = {{532,61.25f}, {61.25f,532}, {532,2290.75f}, {2290.75f,532}};
        for (int rot = 0; rot < 4; rot++) {
            boolean sideways = rot == 1 || rot == 3;
            for (boolean reduced : new boolean[]{false, true}) {
                int w = reduced ? 1064 : 1216;
                int h = reduced ? 2352 : 2688;
                float s = UdcMaskGeometry.scale(rot, sideways ? h : w, sideways ? w : h);
                float[] expected = reduced ? high[rot] : max[rot];
                eq(s, reduced ? .875f : 1f);
                eq(UdcMaskGeometry.x(rot, s), expected[0]);
                eq(UdcMaskGeometry.y(rot, s), expected[1]);
                eq(UdcMaskGeometry.radius(s), reduced ? 42f : 48f);
            }
        }
        eq(UdcMaskGeometry.scale(0, 1080, 2400), 1f);
        eq(UdcMaskGeometry.scale(1, 1064, 2352), 1f);
        System.out.println("PASS: Max/High coordinates and radius, all four rotations; unknown sizes unchanged");
    }
}
