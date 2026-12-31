/* SPDX-License-Identifier: Apache-2.0 */
package com.nubia.rmcontrol;

import android.app.ActivityTaskManager;
import android.app.KeyguardManager;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.hardware.display.DisplayManager;
import android.net.Uri;
import android.os.Binder;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.os.Process;
import android.view.Display;
import android.view.InputDevice;

/**
 * Private same-system-UID interface for RR Game Space. It edits ONLY RedMagic
 * Control profiles; no daemon starts/stops, backend switches, or touch injection.
 */
public final class NativeTriggerProfilesProvider extends ContentProvider {
    private static final String GAME_SPACE = "io.chaldeaprjkt.gamespace";
    private static final String TOOLBOX = "com.elitedarkkaiser.redmagic";

    @Override public boolean onCreate() { return true; }

    @Override public Bundle call(String method, String pkg, Bundle extras) {
        if (!"NX809J".equals(Build.DEVICE)
                || Binder.getCallingUid() != Process.myUid()
                || !GAME_SPACE.equals(getCallingPackage())) {
            throw new SecurityException("NX809J Game Space only");
        }
        final Context ctx = getContext();
        if (ctx == null || extras == null || pkg == null) return result("unavailable");
        if ("hardware_load".equals(method) || "hardware_save".equals(method)) {
            if (!NativeGameProfiles.sessionAvailable(ctx, pkg)) return result("unavailable");
            if ("hardware_save".equals(method)) {
                if (extras.getInt("version", -1) != NativeGameOptions.VERSION) return result("unavailable");
                return result(NativeGameProfiles.save(ctx, pkg, extras.getIntArray("selections"))
                        ? "saved_profile" : "unavailable");
            }
            Bundle response = result("ready");
            response.putInt("version", NativeGameOptions.VERSION);
            response.putParcelableArrayList("options", NativeGameOptions.describe(
                    NativeGameProfiles.defaults(ctx), NativeGameProfiles.load(ctx, pkg)));
            return response;
        }
        if (!"load".equals(method) && !"save".equals(method)) {
            throw new IllegalArgumentException("Unknown profile operation");
        }
        final int rotation = extras.getInt("rotation", -1);
        final boolean land = NativeTriggerCoordinates.landscape(rotation);
        synchronized (TriggerProfiles.class) {
            final String state = state(ctx, pkg, rotation);
            if ("unavailable".equals(state)) return result(state);
            if ("load".equals(method)) {
                final String from = TriggerProfiles.hasOwn(ctx, pkg) ? pkg : TriggerProfiles.DEFAULT;
                int[] panel = TriggerProfiles.get(ctx, from, land);
                if (!NativeTriggerCoordinates.valid(panel) && land) {
                    int[] portrait = TriggerProfiles.get(ctx, from, false);
                    if (NativeTriggerCoordinates.valid(portrait)) {
                        panel = NativeTriggerCoordinates.toPanel(portrait, true);
                    }
                }
                final Bundle b = result(state);
                b.putIntArray("points", NativeTriggerCoordinates.valid(panel)
                        ? NativeTriggerCoordinates.toScreen(panel, land)
                        : new int[]{150, 850, 850, 850});
                return b;
            }
            final int[] points = extras.getIntArray("points");
            if (!NativeTriggerCoordinates.valid(points)) return result("unavailable");
            // If Toolbox is present, its root-private native ownership cannot be
            // proven from this app. Save the private profile only; do not compete.
            return result(TriggerProfiles.saveFromGameSpace(ctx, pkg, land,
                    NativeTriggerCoordinates.toPanel(points, land), "ready".equals(state)));
        }
    }

    private static String state(Context ctx, String pkg, int rotation) {
        try {
            if (rotation < 0 || rotation > 3
                    || !TriggerProfiles.games(ctx).contains(pkg)
                    || !pkg.equals(TriggerProfiles.lastGame(ctx))
                    || !Prop.getBool("sys.rm.game_front", false)
                    || !Prop.getBool("persist.sys.rm.trig_map", false)
                    || !"running".equals(Prop.get("init.svc.trigger_map", ""))
                    || Prop.getInt("sys.rm.trig_rot", -1) != rotation) return "unavailable";

            final PowerManager power = ctx.getSystemService(PowerManager.class);
            final KeyguardManager keyguard = ctx.getSystemService(KeyguardManager.class);
            if (power == null || !power.isInteractive() || keyguard == null
                    || keyguard.isKeyguardLocked()) return "unavailable";

            final DisplayManager dm = ctx.getSystemService(DisplayManager.class);
            final Display display = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
            if (display == null || display.getRotation() != rotation) return "unavailable";

            final ActivityTaskManager.RootTaskInfo task =
                    ActivityTaskManager.getService().getFocusedRootTaskInfo();
            if (task == null || task.displayId != Display.DEFAULT_DISPLAY
                    || task.topActivity == null
                    || !pkg.equals(task.topActivity.getPackageName())) return "unavailable";

            boolean nativeInput = false;
            for (int id : InputDevice.getDeviceIds()) {
                final InputDevice input = InputDevice.getDevice(id);
                if (input == null) continue;
                if ("redmagic_trigger_bridge".equals(input.getName())) return "unavailable";
                if ("trigger_map".equals(input.getName())) nativeInput = true;
            }
            if (!nativeInput) return "unavailable";

            try {
                ctx.getPackageManager().getApplicationInfo(TOOLBOX, 0);
                return "profile_only";
            } catch (PackageManager.NameNotFoundException absent) {
                return "ready";
            }
        } catch (Exception e) {
            // A state we cannot verify must not result in a live profile change.
            return "unavailable";
        }
    }

    private static Bundle result(String state) {
        Bundle result = new Bundle();
        result.putString("state", state);
        return result;
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection,
            String[] args, String sort) { throw new UnsupportedOperationException(); }
    @Override public String getType(Uri uri) { return null; }
    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }
    @Override public int delete(Uri uri, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }
}
