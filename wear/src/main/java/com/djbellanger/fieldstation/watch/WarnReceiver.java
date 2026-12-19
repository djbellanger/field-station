package com.djbellanger.fieldstation.watch;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** The 30 second alarm for one note, and the restart catch-up (#38, Part B). */
public class WarnReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        if (Sync.WARN.equals(i.getAction())) {
            String id = i.getStringExtra("id");
            if (id != null) Sync.warn(c, id);
        } else if (Intent.ACTION_BOOT_COMPLETED.equals(i.getAction())) {
            Sync.rescheduleAll(c);
            Sync.resendAll(c);
        }
    }
}
