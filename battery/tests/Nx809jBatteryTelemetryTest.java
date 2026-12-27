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
        System.out.println("NX809J telemetry fixtures passed");
    }
}
