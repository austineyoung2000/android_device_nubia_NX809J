// SPDX-License-Identifier: Apache-2.0
package com.nubia.nx809j.txpwrsetup;

import android.app.AppOpsManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.UserHandle;
import android.util.Log;

/** Supply the usage access expected by the stock QTI package tracker. */
public final class BootReceiver extends BroadcastReceiver {
    private static final String TAG = "NX809JTxPwrSetup";
    private static final String TARGET = "vendor.qti.data.txpwradmin";
    private static final String APK = "/vendor/app/TxPwrAdmin/TxPwrAdmin.apk";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (!"NX809J".equals(Build.DEVICE) || UserHandle.myUserId() != UserHandle.USER_SYSTEM
                || !(Intent.ACTION_LOCKED_BOOT_COMPLETED.equals(intent.getAction())
                || Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction()))) {
            return;
        }

        try {
            ApplicationInfo app = context.getPackageManager().getApplicationInfo(TARGET,
                    PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE);
            if ((app.flags & ApplicationInfo.FLAG_SYSTEM) == 0 || !APK.equals(app.sourceDir)) {
                Log.w(TAG, "Skipping unexpected TxPwrAdmin installation");
                return;
            }

            AppOpsManager ops = context.getSystemService(AppOpsManager.class);
            int op = AppOpsManager.OP_GET_USAGE_STATS;
            // Preserve explicit modes. The QTI suite shares a UID, so never use setUidMode.
            int mode = ops.unsafeCheckOpRawNoThrow(op, app.uid, TARGET);
            if (mode != AppOpsManager.MODE_DEFAULT) {
                Log.i(TAG, "Preserving existing TxPwrAdmin usage access mode " + mode);
                return;
            }
            ops.setMode(op, app.uid, TARGET, AppOpsManager.MODE_ALLOWED);
            if (ops.unsafeCheckOpRawNoThrow(op, app.uid, TARGET) == AppOpsManager.MODE_ALLOWED) {
                Log.i(TAG, "Granted TxPwrAdmin usage access");
            } else {
                Log.w(TAG, "TxPwrAdmin usage access still unavailable");
            }
        } catch (PackageManager.NameNotFoundException | RuntimeException e) {
            Log.w(TAG, "Could not configure TxPwrAdmin usage access", e);
        }
    }
}
