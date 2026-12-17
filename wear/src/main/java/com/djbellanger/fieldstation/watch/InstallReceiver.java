package com.djbellanger.fieldstation.watch;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;

/** Android's answer to an install (#38). Opens its Install screen when it needs you, and reports the rest to the phone. */
public class InstallReceiver extends BroadcastReceiver {
    @Override
    @SuppressWarnings("deprecation")   // getParcelableExtra(name, class) is API 33; this watch app runs on API 30 and up
    public void onReceive(Context c, Intent i) {
        int status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        String msg = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirm == null) {
                WatchInfo.update(c, "error", "The watch asked for a tap but showed no Install screen.");
                return;
            }
            confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try {
                c.startActivity(confirm);
            } catch (Exception e) {
                WatchInfo.update(c, "error", "The watch couldn't open its Install screen: " + e.getClass().getSimpleName());
            }
        } else if (status == PackageInstaller.STATUS_SUCCESS) {
            UpdateService.ready(c).delete();
            WatchInfo.update(c, "installed", "Installed on the watch.");
            WatchInfo.publish(c);
        } else if (status == PackageInstaller.STATUS_FAILURE_ABORTED) {
            WatchInfo.update(c, "error", "Install cancelled on the watch. Tap the update on the watch to try again.");
        } else {
            WatchInfo.update(c, "error", "The watch refused the install (" + status + ")" + (msg == null ? "" : ": " + msg));
        }
    }
}
