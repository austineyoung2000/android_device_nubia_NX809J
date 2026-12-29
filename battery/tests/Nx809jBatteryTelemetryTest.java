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
        // Regression: the prebuilt kernel's power_now has a broken scale/overflow.
        // Recalculate signed power from the two independently read electrical nodes.
        check(Nx809jBatteryTelemetry.signedBatteryPowerUw(4_300_000, -390_000)
                == -1_677_000L);
        check(Nx809jBatteryTelemetry.signedBatteryPowerUw(4_457_000, 3_111_000)
                == 13_865_727L);
        check(Nx809jBatteryTelemetry.signedBatteryPowerUw(4_300_000, 0) == 0);
        check(Nx809jBatteryTelemetry.signedBatteryPowerUw(4_300_000, Integer.MIN_VALUE)
                == Nx809jBatteryTelemetry.UNKNOWN_SIGNED_POWER);
        check(Nx809jBatteryTelemetry.signedBatteryPowerUw(0, 400_000)
                == Nx809jBatteryTelemetry.UNKNOWN_SIGNED_POWER);
        check(Nx809jBatteryTelemetry.retentionBasisPoints(6_589_000, 7_500_000) == 8785);
        check(Nx809jBatteryTelemetry.retentionBasisPoints(6_589_000, 0) == -1);
        // Stale high HAL current after a charger transition is no longer a veto.
        var fresh = Nx809jBatteryTelemetry.live(true, 5_000_000, 400_000,
                4495, 3_877_000, 7, 9200, 1000, 31000,
                4_300_000, -390_000, 6_589_000, 7_500_000);
        check(fresh.usbUw == 2_000_000L && fresh.batteryProxyUw == -1);
        check(fresh.describe(31000).contains("liveBatterySignedUw=-1677000"));
        check(fresh.describe(31000).contains("capacityRetentionBp=8785"));
        // A real positive fresh battery proxy still rejects a clearly inadequate USB pair.
        var mismatch = Nx809jBatteryTelemetry.live(true, 5_000_000, 400_000,
                4495, -390_000, 7, 9200, 1000, 31000,
                4_457_000, 3_111_000, 6_589_000, 7_500_000);
        check(mismatch.usbUw == -1 && mismatch.batteryProxyUw == 13_865_727L);
        // Unplugged read-only diagnostics retain OEM raw SOH and signed battery power.
        var offline = Nx809jBatteryTelemetry.live(false, 0, 0, 4300, -390000,
                -1, 9200, 1000, 31000, 4_300_000, -390_000, 6_589_000, 7_500_000);
        check(offline.usbUw == -1 && offline.sohRaw == 9200);
        check(offline.describe(31000).contains("liveBatterySignedUw=-1677000"));
        // A denied raw read only falls back to a recent HAL sample.
        var staleDenied = Nx809jBatteryTelemetry.live(true, 5_000_000, 400_000,
                4495, 3_877_000, 7, -1, 1000, 31000,
                Integer.MIN_VALUE, Integer.MIN_VALUE, -1, -1);
        check(staleDenied.usbUw == 2_000_000L && staleDenied.batteryProxyUw == -1);
        check(staleDenied.describe(31000).contains("liveBatterySignedUw=unknown"));
        var freshDenied = Nx809jBatteryTelemetry.live(true, 5_000_000, 400_000,
                4495, 3_877_000, 7, -1, 1000, 1500,
                Integer.MIN_VALUE, Integer.MIN_VALUE, -1, -1);
        check(freshDenied.usbUw == -1);
        System.out.println("NX809J telemetry fixtures passed");
    }
}
