package com.djbellanger.fieldstation;

import android.Manifest;
import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

/** Spin's 10 minute timer: an alarm that posts a "time's up" notification, even with the app closed. */
public class SpinTimer extends BroadcastReceiver {
    static final String CHANNEL = "spin";
    static final int NOTE_ID = 50;

    @Override
    public void onReceive(Context c, Intent i) {
        String task = i.getStringExtra("task");
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        if (Build.VERSION.SDK_INT >= 33
                && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return;
        channel(nm);
        Notification n = new Notification.Builder(c, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_lock_idle_alarm)
                .setContentTitle("Time's up. Done is better than perfect.")
                .setContentText(task == null ? "Spin" : task)
                .setContentIntent(QuickNoteWidget.open(c, "spin", 51))
                .setAutoCancel(true)
                .setCategory(Notification.CATEGORY_ALARM)
                .build();
        nm.notify(NOTE_ID, n);
    }

    static void channel(NotificationManager nm) {
        NotificationChannel ch = new NotificationChannel(CHANNEL, "Spin timer", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("Tells you when the 10 minute Spin timer ends");
        nm.createNotificationChannel(ch);
    }

    static PendingIntent pending(Context c, String task) {
        Intent i = new Intent(c, SpinTimer.class).putExtra("task", task);
        return PendingIntent.getBroadcast(c, 52, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Fires at `whenMillis` (wall clock). Exact when the phone allows it, otherwise as close as Android lets us. */
    static void start(Context c, long whenMillis, String task) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        PendingIntent p = pending(c, task);
        boolean exact = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms();
        try {
            if (exact) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, whenMillis, p);
            else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, whenMillis, p);
        } catch (SecurityException e) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, whenMillis, p);
        }
    }

    static void cancel(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am != null) am.cancel(pending(c, null));
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.cancel(NOTE_ID);
    }
}
