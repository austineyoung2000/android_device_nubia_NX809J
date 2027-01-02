package com.nubia.rmcontrol;

import android.content.Context;
import android.content.Intent;
import android.os.BatteryManager;
import android.os.PowerManager;
import android.util.Log;

/** Event-only temperature feed for the screen-off fan/pump policy. */
final class ScreenThermals {
    private static final String TAG = "RMControl";
    private static final String BATTERY = "sys.rm.screen_battery_temp";
    private static final String STATUS = "sys.rm.screen_thermal_status";
    private ScreenThermals() {}

    private static void publish(String key, int value) {
        final String want = Integer.toString(value);
        if (!want.equals(Prop.get(key, ""))) Prop.set(key, want);
    }

    static void start(Context context) {
        // Until both producers deliver valid data, hwcontrol keeps existing
        // requests rather than assuming the phone is cool.
        publish(BATTERY, -1000);
        publish(STATUS, -1);
        final PowerManager power = context.getSystemService(PowerManager.class);
        if (power == null) return;
        try {
            power.addThermalStatusListener(status -> {
                publish(STATUS, status >= PowerManager.THERMAL_STATUS_NONE
                        && status <= PowerManager.THERMAL_STATUS_SHUTDOWN ? status : -1);
            });
        } catch (RuntimeException e) {
            Log.w(TAG, "Thermal status callback unavailable; retain cooling requests", e);
        }
    }

    // Called by ChargeCooling's existing sticky ACTION_BATTERY_CHANGED receiver.
    // Read the value already supplied by BatteryService; no separate sensor poll.
    static void onBatteryChanged(Intent intent) {
        final int value = intent.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1000);
        publish(BATTERY, value > 0 && value <= 1200 ? value : -1000);
    }
}
