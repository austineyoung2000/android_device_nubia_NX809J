package com.nubia.rmcontrol;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.display.DisplayManager;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;
import android.view.Display;

/**
 * Display asleep/AOD or Do Not Disturb == lights out. While DND (any interruption filter other than "all") is active
 * and the user has left the switch on, every RGB zone -- logo, shoulder strip and the fan ring,
 * including the "fan ring follows the auto fan" glow -- stays dark, so a fan spin-up at 3 am does
 * not light the nightstand.
 *
 * The existing RGB quiet request combines DND and the primary display state. The actual
 * LED handling is in hwlevels/redmagic_hw_arm.rc, whose LED triggers are all gated on
 * lights_quiet=0 and which blanks every zone on lights_quiet=1 (init can chain property
 * conditions but not evaluate them, hence the derived prop rather than the two inputs). When
 * both quiet reasons end the trigger flips back to 0 and init replays the user's own zone values, so nothing
 * is stored on our side and nothing can drift.
 */
final class QuietLights {
    private static final String TAG = "RMControl";

    /** User switch (Lighting tab); default on. */
    static final String PROP_ENABLED = "persist.sys.rm.dnd_lights_off";
    /** Volatile primary-screen sleep state; hwcontrol reads it via the existing rm_ctrl_prop. */
    static final String PROP_SCREEN_IDLE = "sys.rm.screen_idle";
    /** Derived: 1 while the screen is asleep/AOD, or DND and its switch are on. */
    static final String PROP_QUIET = "persist.sys.rm.lights_quiet";

    private QuietLights() {}

    static void start(Context ctx) {
        final Context app = ctx.getApplicationContext();
        // Protected system broadcast; NotificationManagerService sends it on every filter change
        // (manual DND, schedules, Bedtime mode).
        final IntentFilter filter = new IntentFilter(NotificationManager.ACTION_INTERRUPTION_FILTER_CHANGED);
        filter.addAction(Intent.ACTION_SCREEN_OFF);
        filter.addAction(Intent.ACTION_SCREEN_ON);
        app.registerReceiver(new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent i) {
                sync(c);
            }
        }, filter);
        // SCREEN_ON/OFF alone can precede the physical panel state. Also observe the
        // default display so entering or leaving DOZE/AOD cannot relight the RGB.
        final DisplayManager displays = app.getSystemService(DisplayManager.class);
        if (displays != null) {
            displays.registerDisplayListener(new DisplayManager.DisplayListener() {
                @Override public void onDisplayAdded(int id) { }
                @Override public void onDisplayRemoved(int id) { }
                @Override public void onDisplayChanged(int id) {
                    if (id == Display.DEFAULT_DISPLAY) sync(app);
                }
            }, new Handler(Looper.getMainLooper()));
        }
        // Persisted value may be stale after a reboot (DND ended while we were not running, or
        // the very first boot with this build, where init seeded it to 0).
        sync(app);
    }

    private static boolean screenIdle(Context ctx) {
        final PowerManager power = ctx.getSystemService(PowerManager.class);
        if (power != null && !power.isInteractive()) return true;
        final DisplayManager manager = ctx.getSystemService(DisplayManager.class);
        final Display display = manager == null ? null : manager.getDisplay(Display.DEFAULT_DISPLAY);
        // Unknown display/power state must not suppress normal cooling. The physical
        // primary panel is authoritative when present; external screens are irrelevant.
        final int state = display == null ? Display.STATE_UNKNOWN : display.getState();
        return state != Display.STATE_UNKNOWN && state != Display.STATE_ON;
    }

    /** Recompute from the live screen and DND state; write only on change. */
    static void sync(Context ctx) {
        final NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        final int filter = nm == null ? NotificationManager.INTERRUPTION_FILTER_UNKNOWN
                                      : nm.getCurrentInterruptionFilter();
        final boolean dnd = filter != NotificationManager.INTERRUPTION_FILTER_ALL
                && filter != NotificationManager.INTERRUPTION_FILTER_UNKNOWN;
        final boolean idle = screenIdle(ctx);
        final String idleValue = idle ? "1" : "0";
        if (!idleValue.equals(Prop.get(PROP_SCREEN_IDLE, ""))) {
            Prop.set(PROP_SCREEN_IDLE, idleValue);
        }
        final boolean quiet = idle || (dnd && Prop.getBool(PROP_ENABLED, true));
        final String want = quiet ? "1" : "0";
        if (want.equals(Prop.get(PROP_QUIET, ""))) return;
        Log.i(TAG, "lights_quiet -> " + want + " (interruption filter " + filter + ")");
        Prop.set(PROP_QUIET, want);
    }
}
