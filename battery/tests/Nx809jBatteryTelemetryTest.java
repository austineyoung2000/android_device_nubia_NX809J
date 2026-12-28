// SPDX-License-Identifier: Apache-2.0
package com.android.server;
final class Nx809jBatteryTelemetryTest {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }
    public static void main(String[] args) {
        var high = Nx809jBatteryTelemetry.sample(true, 18_768_000, 0,
                4572, 3_889_000, 7, 9200);
        check(high.usbUw == -1 && high.batteryProxyUw == 17_780_508L);
        check(high.oemType == 7 && high.sohRaw == 9200);
        var bogus = Nx809jBatteryTelemetry.sample(true, 18_318_000, 3000,
                4494, 3_796_000, 7, 9200);
        check(bogus.usbUw == -1 && bogus.usbUa == -1);
        var live = Nx809jBatteryTelemetry.sample(true, 8_240_000, 1_990_000,
                4378, 2_859_000, 7, 9200);
        check(live.usbUw == 16_397_600L && live.batteryProxyUw == 12_516_702L);
        var unplugged = Nx809jBatteryTelemetry.sample(false, 8_240_000, 1_990_000,
                4378, -1_000_000, 7, -1);
        check(unplugged.usbUw == -1 && unplugged.oemType == -1
                && unplugged.batteryProxyUw == -1);
        var overflow = Nx809jBatteryTelemetry.sample(true, 20_000_000, 4_000_000,
                4495, 3_877_000, 7, 9200);
        check(overflow.usbUw == 80_000_000L && overflow.batteryProxyUw == 17_427_115L);
        var denied = Nx809jBatteryTelemetry.sample(true, Integer.MIN_VALUE,
                Integer.MIN_VALUE, 4495, 3_877_000, Integer.MIN_VALUE, Integer.MIN_VALUE);
        check(denied.usbUw == -1 && denied.sohRaw == -1 && denied.oemType == -1);
        long packed = live.packedUsbSample();
        check((int) (packed >>> 32) == 8_240_000 && (int) packed == 1_990_000);
        check(bogus.packedUsbSample() == -1 && unplugged.packedUsbSample() == -1);
        check(overflow.packedUsbSample() > 0);
        check(Nx809jBatteryTelemetry.validHealthPercent(1));
        check(Nx809jBatteryTelemetry.validHealthPercent(100));
        check(!Nx809jBatteryTelemetry.validHealthPercent(9200));
        check(!Nx809jBatteryTelemetry.validHealthPercent(0));
        check(!Nx809jBatteryTelemetry.validHealthPercent(Long.MIN_VALUE));
        // Regression sample: cached HAL discharge/idle/weak-current readings
        // cannot make high-voltage 0–3 mA input credible.
        for (int cachedUa : new int[] {-601_000, 0, 74_000, -1}) {
            var suspect = Nx809jBatteryTelemetry.sample(true, 16_704_000, 3000,
                    3916, cachedUa, 7, 9200, 1000, 1200);
            check(suspect.usbUw == -1 && suspect.usbUv == -1
                    && suspect.usbUa == -1 && suspect.packedUsbSample() == -1);
            String diagnostic = suspect.describe(1500);
            check(diagnostic.contains("rawUsbUv=16704000")
                    && diagnostic.contains("rawUsbUa=3000")
                    && diagnostic.contains("usbReason=HIGH_VOLTAGE_LOW_CURRENT")
                    && diagnostic.contains("halAgeMs=500")
                    && diagnostic.contains("sampleAgeMs=300"));
        }
        check(Nx809jBatteryTelemetry.sample(true, 16_000_000, 3000,
                3916, 0, 7, 9200).usbUw == -1);
        check(Nx809jBatteryTelemetry.sample(true, 16_704_000, 3001,
                3916, 0, 7, 9200).usbUw == 50_128L);
        check(Nx809jBatteryTelemetry.sample(true, 4_497_000, 1_037_000,
                3916, 0, 7, 9200).usbUw == 4_663_389L);
        check(Nx809jBatteryTelemetry.sample(true, 4_500_000, 3000,
                3916, 0, 7, 9200).usbUw == 13_500L);
        System.out.println("NX809J telemetry fixtures passed");
    }
}
