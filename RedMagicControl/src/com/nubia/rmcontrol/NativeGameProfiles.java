/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

import android.app.ActivityTaskManager;
import android.app.KeyguardManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;
import android.view.Display;
import android.view.InputDevice;


/**
 * Session-scoped preferences over existing native RMC settings, not a hardware daemon.
 * The durable ownership journal is written BEFORE property changes; it restores defaults
 * on exit, boot/restart, screen lock and game switches. An externally changed value is
 * never reclaimed. The existing native services still arbitrate all hardware.
 */
final class NativeGameProfiles {
    private static final String TAG = "RMControl.GameProfile";
    private static final String PREFS = "native_game_profiles_v1";
    private static final String OWNER = "owner";
    private static final NativeGameOptions.Option[] OPTIONS = NativeGameOptions.OPTIONS;
    private static Context sContext;
    private static Handler sHandler;
    private static String sForeground;
    private static String sFailedFor;
    private static final Runnable TICK = NativeGameProfiles::tick;

    static synchronized void start(Context c) {
        if (!"NX809J".equals(Build.DEVICE)) return;
        sContext = c.getApplicationContext();
        sHandler = new Handler(Looper.getMainLooper());
        restore(sContext);
        IntentFilter f = new IntentFilter();
        f.addAction(Intent.ACTION_SCREEN_OFF);
        f.addAction(Intent.ACTION_SCREEN_ON);
        f.addAction(Intent.ACTION_USER_PRESENT);
        sContext.registerReceiver(new BroadcastReceiver() {
            @Override public void onReceive(Context ctx, Intent intent) {
                synchronized (NativeGameProfiles.class) {
                    if (Intent.ACTION_SCREEN_OFF.equals(intent.getAction())) {
                        sHandler.removeCallbacks(TICK);
                        if (!restore(sContext)) sHandler.postDelayed(TICK, 1500);
                    } else { sFailedFor = null; refresh(); }
                }
            }
        }, f, Context.RECEIVER_NOT_EXPORTED);
    }

    static synchronized void onForeground(Context ctx, String pkg) {
        if (sHandler == null) return;
        if (!pkg.equals(sForeground)) sFailedFor = null;
        sForeground = pkg;
        refresh();
    }

    private static void tick() {
        synchronized (NativeGameProfiles.class) { refresh(); }
    }

    private static void refresh() {
        if (sHandler == null || sContext == null) return;
        sHandler.removeCallbacks(TICK);
        // Actual focus (not the cached task callback) decides the active app.
        String focused = focusedPackage();
        if (focused != null && !focused.equals(sForeground)) {
            sForeground = focused;
            sFailedFor = null;
        }
        String owner = prefs(sContext).getString(OWNER, null);
        int[] requested = sForeground == null ? NativeGameOptions.inherited() : load(sContext, sForeground);
        boolean eligible = sForeground != null && NativeGameOptions.customized(requested)
                && sessionAvailable(sContext, sForeground);
        if (owner != null && (!eligible || !owner.equals(sForeground))) {
            if (!restore(sContext)) {
                sHandler.postDelayed(TICK, 1500);
                return;
            }
            owner = null;
        }
        if (eligible && owner == null && !sForeground.equals(sFailedFor)) {
            if (!apply(sContext, sForeground, requested)) sFailedFor = sForeground;
        }
        // No global polling. Only a configured foreground game or a failed restore needs checks.
        if ((sForeground != null && NativeGameOptions.customized(requested)
                && interactive(sContext)) || prefs(sContext).contains(OWNER)) {
            sHandler.postDelayed(TICK, 1500);
        }
    }

    static synchronized boolean save(Context ctx, String pkg, int[] selections) {
        if (!"NX809J".equals(Build.DEVICE) || !TriggerProfiles.games(ctx).contains(pkg)
                || !NativeGameOptions.valid(selections)) return false;
        // Retire current ownership before altering its saved profile.
        if (pkg.equals(prefs(ctx).getString(OWNER, null)) && !restore(ctx)) return false;
        SharedPreferences.Editor e = prefs(ctx).edit();
        if (NativeGameOptions.customized(selections)) {
            StringBuilder text = new StringBuilder();
            for (int v : selections) {
                if (text.length() > 0) text.append(',');
                text.append(v);
            }
            e.putString("game:" + pkg, text.toString());
        } else e.remove("game:" + pkg);
        if (!e.commit()) return false;
        if (pkg.equals(sFailedFor)) sFailedFor = null;
        if (sHandler != null) {
            sHandler.removeCallbacks(TICK);
            sHandler.post(TICK);
        }
        return true;
    }

    static synchronized int[] load(Context ctx, String pkg) {
        String text = prefs(ctx).getString("game:" + pkg, null);
        if (text == null) return NativeGameOptions.inherited();
        String[] split = text.split(",", -1);
        if (split.length != OPTIONS.length) return NativeGameOptions.inherited();
        int[] values = new int[split.length];
        try {
            for (int i = 0; i < split.length; i++) values[i] = Integer.parseInt(split[i]);
        } catch (NumberFormatException e) { return NativeGameOptions.inherited(); }
        return NativeGameOptions.valid(values) ? values : NativeGameOptions.inherited();
    }

    static synchronized int[] defaults(Context ctx) {
        SharedPreferences p = prefs(ctx);
        int[] out = new int[OPTIONS.length];
        for (int i = 0; i < OPTIONS.length; i++) {
            String base = p.getString("base:" + i, null);
            String applied = p.getString("applied:" + i, null);
            String live = Prop.get(OPTIONS[i].key, "");
            out[i] = OPTIONS[i].decode(base != null && live.equals(applied) ? base :
                    (live.isEmpty() ? OPTIONS[i].fallback : live));
        }
        return out;
    }

    /** Used by the private provider. A stopped native trigger mapper does NOT block hardware controls. */
    static boolean sessionAvailable(Context ctx, String pkg) {
        if (!"NX809J".equals(Build.DEVICE) || !interactive(ctx) || pkg == null
                || !TriggerProfiles.games(ctx).contains(pkg)
                || !Prop.getBool("sys.rm.game_front", false) || !pkg.equals(focusedPackage())) return false;
        try {
            ctx.getPackageManager().getApplicationInfo("com.elitedarkkaiser.redmagic", 0);
            return false;  // Toolkit's separate hardware ownership is root-private.
        } catch (PackageManager.NameNotFoundException notInstalled) {
            for (int id : InputDevice.getDeviceIds()) {
                InputDevice device = InputDevice.getDevice(id);
                if (device != null && "redmagic_trigger_bridge".equals(device.getName())) return false;
            }
            return true;
        } catch (Exception e) { return false; }
    }

    private static boolean interactive(Context c) {
        PowerManager p = c.getSystemService(PowerManager.class);
        KeyguardManager k = c.getSystemService(KeyguardManager.class);
        return p != null && p.isInteractive() && k != null && !k.isKeyguardLocked();
    }

    private static String focusedPackage() {
        try {
            ActivityTaskManager.RootTaskInfo task =
                    ActivityTaskManager.getService().getFocusedRootTaskInfo();
            return task != null && task.displayId == Display.DEFAULT_DISPLAY && task.topActivity != null
                    ? task.topActivity.getPackageName() : null;
        } catch (Exception e) { return null; }
    }

    private static boolean apply(Context c, String pkg, int[] selections) {
        if (!sessionAvailable(c, pkg) || !NativeGameOptions.valid(selections)) return false;
        SharedPreferences p = prefs(c);
        if (p.contains(OWNER)) return false;
        SharedPreferences.Editor journal = p.edit().putString(OWNER, pkg);
        boolean any = false;
        for (int i = 0; i < OPTIONS.length; i++) {
            if (selections[i] == NativeGameOptions.INHERIT) continue;
            String current = Prop.get(OPTIONS[i].key, "");
            String want = OPTIONS[i].encode(selections[i]);
            if (current.equals(want)) continue;
            // Unset properties have native default semantics; materialize the exact supported
            // equivalent on restore rather than attempting to set an empty typed property.
            String base = current.isEmpty() ? OPTIONS[i].encode(OPTIONS[i].decode(OPTIONS[i].fallback)) : current;
            journal.putString("base:" + i, base).putString("applied:" + i, want);
            any = true;
        }
        if (!any) return true;
        if (!journal.commit()) return false;
        boolean led = false;
        for (int i = 0; i < OPTIONS.length; i++) {
            String want = p.getString("applied:" + i, null);
            if (want == null) continue;
            if (!sessionAvailable(c, pkg)) { restore(c); return false; }
            Prop.set(OPTIONS[i].key, want);
            led |= OPTIONS[i].zone != 0;
            if (!want.equals(Prop.get(OPTIONS[i].key, ""))) {
                Log.w(TAG, "Native property refused: " + OPTIONS[i].id);
                restore(c);
                return false;
            }
        }
        publish(led);
        Log.i(TAG, "Applied " + pkg);
        return true;
    }

    private static boolean restore(Context c) {
        SharedPreferences p = prefs(c);
        if (!p.contains(OWNER)) return true;
        SharedPreferences.Editor e = p.edit();
        boolean ok = true, led = false;
        for (int i = 0; i < OPTIONS.length; i++) {
            String base = p.getString("base:" + i, null);
            String applied = p.getString("applied:" + i, null);
            if (base == null || applied == null) continue;
            // Preserve a newer setting changed by the user or another legitimate owner.
            if (applied.equals(Prop.get(OPTIONS[i].key, ""))) {
                Prop.set(OPTIONS[i].key, base);
                led |= OPTIONS[i].zone != 0;
                if (!base.equals(Prop.get(OPTIONS[i].key, ""))) { ok = false; continue; }
            }
            e.remove("base:" + i).remove("applied:" + i);
        }
        if (ok) e.remove(OWNER);
        boolean committed = e.commit();
        publish(led);
        if (ok && committed) Log.i(TAG, "Restored device defaults");
        return ok && committed;
    }

    private static void publish(boolean led) {
        if (led) Prop.set("sys.rm.settings_rev", Long.toString(System.currentTimeMillis()));
        ChargeSeparation.reevaluate();
    }
    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
    private NativeGameProfiles() {}
}
